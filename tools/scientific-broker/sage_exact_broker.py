"""Candidate Sage exact profile on the standard localhost scientific broker routes.

Only the nine fixed managed qualification cases are transportable. This profile
does not promote a capability or accept user supplied Sage/Python expressions.
"""

import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import threading
import time
import uuid

from source_snapshot import capture_sources, repository_snapshot

import importlib.util


ROOT = Path(__file__).resolve().parents[2]
QUALIFY_PATH = ROOT / 'tools/scientific-sage-qualify.py'
SPEC = importlib.util.spec_from_file_location('scientific_sage_qualify', QUALIFY_PATH)
QUALIFY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(QUALIFY)
CASES = {case_id: (capability, operation, parameters, rejection)
         for case_id, capability, operation, parameters, rejection in QUALIFY.CASES}
SOURCES = ('tools/scientific-sage-wsl.py', 'tools/scientific-sage-worker.py',
           'tools/scientific-sage-qualify.py', 'tools/scientific-broker/sage_exact_broker.py',
           'tools/scientific-broker/broker.py', 'tools/scientific-broker/source_snapshot.py')
ARTIFACTS = ('results.json', 'worker-request.json')
HEX = re.compile(r'^[0-9a-f]{64}$')
COMMIT = re.compile(r'^(?:[0-9a-f]{40}|[0-9a-f]{64})$')
RUN = re.compile(r'^[0-9a-f]{32}$')
DISTRO = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$')


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(65536), b''):
            digest.update(block)
    return digest.hexdigest()


def read(path, limit=1024 * 1024):
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size > limit:
        raise ValueError('Sage broker evidence is missing, linked, or oversized.')
    return json.loads(path.read_text(encoding='utf-8'))


def save(path, value):
    path = Path(path)
    temporary = path.with_name('.' + path.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        temporary.write_text(json.dumps(value, separators=(',', ':'), allow_nan=False), encoding='utf-8')
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


class SageExactBroker:
    def __init__(self, config):
        expected = {'schemaVersion', 'profileKind', 'runtimeId', 'sourceRoot', 'jobsRoot',
                    'python', 'pythonSha256', 'distro', 'sourceCommit', 'sourceHashes'}
        if (not isinstance(config, dict) or set(config) != expected
                or config['schemaVersion'] != 1 or config['profileKind'] != 'sage-exact'
                or config['runtimeId'] != 'sage-wsl'):
            raise ValueError('Unsupported Sage exact broker profile.')
        self.source_root = Path(config['sourceRoot']).resolve(strict=True)
        if self.source_root != ROOT:
            raise ValueError('Sage broker must execute from its pinned source checkout.')
        self.jobs_root = Path(config['jobsRoot']).resolve()
        self.python = Path(config['python']).resolve(strict=True)
        self.distro = config['distro']
        self.source_commit = config['sourceCommit']
        self.source_hashes = config['sourceHashes']
        if (not isinstance(self.distro, str) or not DISTRO.fullmatch(self.distro)
                or not isinstance(self.source_commit, str) or not COMMIT.fullmatch(self.source_commit)
                or not isinstance(config['pythonSha256'], str) or not HEX.fullmatch(config['pythonSha256'])
                or not isinstance(self.source_hashes, dict) or set(self.source_hashes) != set(SOURCES)
                or any(not isinstance(value, str) or not HEX.fullmatch(value)
                       for value in self.source_hashes.values())):
            raise ValueError('Sage exact broker identities are invalid.')
        self.python_sha256 = config['pythonSha256']
        self.lock = threading.RLock()
        self.jobs = {}
        self.verify()
        self.jobs_root.mkdir(parents=True, exist_ok=True)
        for path in self.jobs_root.glob('*/broker-result.json'):
            try:
                record = read(path)
                if not RUN.fullmatch(record.get('jobId', '')) or path.parent.name != record['jobId']:
                    continue
                if record['state'] == 'running':
                    record.update(state='failed', stage='restart-unverified', progress=0,
                                  artifacts=[], diagnostics=['Broker exited before the Sage job outcome was known; no artifacts admitted.'])
                    save(path, record)
                record['cancel'] = threading.Event()
                record['process'] = None
                self.jobs[record['jobId']] = record
            except (OSError, ValueError, KeyError, json.JSONDecodeError):
                continue

    def verify(self):
        snapshot = repository_snapshot(self.source_root)
        if snapshot['dirty'] or snapshot['commit'] != self.source_commit:
            raise ValueError('Sage broker source commit is dirty or changed.')
        if sha(self.python) != self.python_sha256:
            raise ValueError('Sage broker Python interpreter changed.')
        for name, expected in self.source_hashes.items():
            path = self.source_root / name
            if path.is_symlink() or not path.is_file() or sha(path) != expected:
                raise ValueError('Sage broker source changed: ' + name)
        return snapshot

    def discover(self):
        self.verify()
        capabilities = []
        for capability in sorted({item[0] for item in CASES.values()}):
            capabilities.append({'capabilityId': capability, 'level': 'candidate',
                                 'caseIds': [key for key, item in CASES.items() if item[0] == capability],
                                 'promotion': 'blocked-until-qualified-release'})
        return {'schemaVersion': 1, 'providers': [{'runtimeId': 'sage-wsl',
                'backend': 'wsl', 'capabilities': capabilities}]}

    @staticmethod
    def snapshot(job):
        return {key: value for key, value in job.items() if key not in ('cancel', 'process')}

    def submit(self, body):
        if not isinstance(body, dict) or set(body) != {'schemaVersion', 'runtimeId', 'capabilityId', 'caseId', 'timeoutSeconds'}:
            raise ValueError('Sage broker accepts only a fixed case request.')
        case = CASES.get(body['caseId']) if isinstance(body['caseId'], str) else None
        if (body['schemaVersion'] != 1 or body['runtimeId'] != 'sage-wsl' or case is None
                or body['capabilityId'] != case[0] or isinstance(body['timeoutSeconds'], bool)
                or not isinstance(body['timeoutSeconds'], int) or not 1 <= body['timeoutSeconds'] <= 300):
            raise ValueError('Sage broker case, capability, or timeout is invalid.')
        source = self.verify()
        with self.lock:
            if any(job['state'] == 'running' for job in self.jobs.values()):
                raise ValueError('Sage broker already has a running job.')
            job_id = uuid.uuid4().hex
            directory = self.jobs_root / job_id
            directory.mkdir(parents=True, exist_ok=False)
            snapshot = capture_sources({'devshell': self.source_root})
            snapshot_path = directory / 'source-snapshot.json'
            save(snapshot_path, snapshot)
            save(directory / 'request.json', {'schemaVersion': 1, 'runId': job_id,
                'runtimeId': 'sage-wsl', 'recipeId': 'sage.exact.v1',
                'operation': case[1], 'parameters': case[2], 'timeoutSeconds': body['timeoutSeconds']})
            job = {'jobId': job_id, 'runtimeId': 'sage-wsl', 'capabilityId': case[0],
                   'caseId': body['caseId'], 'state': 'running', 'stage': 'queued', 'progress': 0,
                   'contractVersion': 1, 'artifacts': [], 'diagnostics': [],
                   'directory': str(directory), 'sourceCommit': source['commit'],
                   'sourceSnapshotSha256': sha(snapshot_path), 'cancel': threading.Event(),
                   'process': None}
            self.jobs[job_id] = job
            save(directory / 'broker-result.json', self.snapshot(job))
        threading.Thread(target=self._run, args=(job, case, body['timeoutSeconds']), daemon=True).start()
        return self.snapshot(job)

    @staticmethod
    def _stop(process):
        if process is None or process.poll() is not None:
            return
        if os.name == 'nt':
            subprocess.run(['taskkill', '/T', '/F', '/PID', str(process.pid)], capture_output=True, timeout=15)
        else:
            os.killpg(process.pid, signal.SIGKILL)
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()

    def cancel(self, job_id):
        with self.lock:
            job = self.jobs.get(job_id)
            if job is None:
                raise KeyError(job_id)
            if job['state'] == 'running':
                job['cancel'].set()
                self._stop(job['process'])
            return self.snapshot(job)

    def _run(self, job, case, timeout):
        directory = Path(job['directory'])
        try:
            if job['cancel'].is_set():
                raise InterruptedError('Sage broker job was cancelled.')
            self.verify()
            job.update(stage='wsl-adapter', progress=10)
            command = [str(self.python), str(self.source_root / SOURCES[0]), '--distro', self.distro,
                       'run', '--request', str(directory / 'request.json'), '--timeout', str(timeout)]
            env = dict(os.environ, PYTHONNOUSERSITE='1')
            env.pop('PYTHONPATH', None)
            with (directory / 'full.log').open('wb') as log:
                process = subprocess.Popen(command, cwd=self.source_root, env=env, stdout=log, stderr=log,
                    creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == 'nt' else 0,
                    start_new_session=os.name != 'nt')
                with self.lock:
                    job['process'] = process
                deadline = time.monotonic() + timeout + 30
                while process.poll() is None:
                    if job['cancel'].is_set() or time.monotonic() > deadline:
                        self._stop(process)
                        if job['cancel'].is_set():
                            raise InterruptedError('Sage broker job was cancelled.')
                        raise TimeoutError('Sage broker job exceeded its bounded timeout.')
                    time.sleep(0.1)
                with self.lock:
                    job['process'] = None
            if job['cancel'].is_set():
                raise InterruptedError('Sage broker job was cancelled.')
            self._verify_result(job, case, process.returncode)
        except InterruptedError as error:
            job.update(state='cancelled', stage='cancelled', progress=0, artifacts=[], diagnostics=[str(error)])
        except TimeoutError as error:
            job.update(state='timed-out', stage='timed-out', progress=0, artifacts=[], diagnostics=[str(error)])
        except Exception as error:
            job.update(state='failed', stage='failed', progress=0, artifacts=[], diagnostics=[str(error)[:500]])
        finally:
            with self.lock:
                job['process'] = None
                save(directory / 'broker-result.json', self.snapshot(job))

    def _verify_result(self, job, case, exit_code):
        directory = Path(job['directory'])
        request = read(directory / 'request.json', 65536)
        worker_request = read(directory / 'worker-request.json', 65536)
        result = read(directory / 'results.json')
        if (worker_request.get('runId') != job['jobId'] or worker_request.get('runtimeId') != 'sage-wsl'
                or worker_request.get('recipeId') != 'sage.exact.v1'
                or worker_request.get('operation') != case[1] or worker_request.get('parameters') != case[2]
                or request.get('parameters') != case[2] or request.get('operation') != case[1]
                or result.get('runId') != job['jobId'] or result.get('runtimeId') != 'sage-wsl'
                or result.get('recipeId') != 'sage.exact.v1' or result.get('operation') != case[1]
                or result.get('provenance', {}).get('requestSha256') != sha(directory / 'worker-request.json')
                or result.get('provenance', {}).get('workerSha256') != self.source_hashes[SOURCES[1]]):
            raise ValueError('Sage worker request, result, or provenance changed.')
        rejection = case[3]
        if rejection:
            diagnostics = result.get('diagnostics', [])
            if (exit_code == 0 or result.get('state') != 'failed' or len(diagnostics) != 1
                    or diagnostics[0].get('code') != rejection):
                raise ValueError('Sage rejection did not match its fixed case.')
            job.update(state='rejected', stage='verified-rejection', progress=100,
                       artifacts=[], diagnostics=diagnostics)
            return
        if exit_code != 0 or result.get('state') != 'succeeded' or not QUALIFY.positive_check(job['caseId'], result.get('result')):
            raise ValueError('Sage positive case failed independent exact verification.')
        artifacts = []
        for name in ARTIFACTS:
            path = directory / name
            artifacts.append({'name': name, 'path': name, 'bytes': path.stat().st_size, 'sha256': sha(path)})
        job.update(state='succeeded', stage='verified', progress=100, artifacts=artifacts,
                   diagnostics=[], verification={'verdict': 'verified-sage-exact-case',
                                                  'caseId': job['caseId'], 'candidate': True})

    def artifact(self, job_id, alias):
        with self.lock:
            job = self.jobs.get(job_id)
            if job is None:
                raise KeyError(job_id)
            if job['state'] != 'succeeded' or alias not in ARTIFACTS:
                raise ValueError('Only registered successful Sage artifacts may be transported.')
            self.verify()
            record = next((item for item in job['artifacts'] if item['name'] == alias and item['path'] == alias), None)
            if record is None:
                raise ValueError('Sage artifact is not registered.')
            path = Path(job['directory']) / alias
            if path.is_symlink() or path.stat().st_size != record['bytes'] or sha(path) != record['sha256']:
                raise ValueError('Registered Sage artifact changed.')
            case = CASES[job['caseId']]
            self._verify_result_copy(job, case)
            return path.read_bytes()

    def _verify_result_copy(self, job, case):
        # Recheck the semantic relation at read time, without changing saved job state.
        directory = Path(job['directory'])
        value = read(directory / 'results.json')
        request = read(directory / 'worker-request.json', 65536)
        broker_request = read(directory / 'request.json', 65536)
        if (job['capabilityId'] != case[0] or broker_request.get('parameters') != case[2]
                or broker_request.get('runId') != job['jobId']
                or request.get('parameters') != case[2] or request.get('operation') != case[1]
                or request.get('runId') != job['jobId'] or value.get('runId') != job['jobId']
                or value.get('recipeId') != 'sage.exact.v1' or value.get('operation') != case[1]
                or value.get('state') != 'succeeded'
                or value.get('provenance', {}).get('requestSha256') != sha(directory / 'worker-request.json')
                or value.get('provenance', {}).get('workerSha256') != self.source_hashes[SOURCES[1]]
                or not QUALIFY.positive_check(job['caseId'], value.get('result'))):
            raise ValueError('Saved Sage exact relation changed.')

    def source(self, job_id):
        job = self.jobs.get(job_id)
        if job is None:
            raise KeyError(job_id)
        path = Path(job['directory']) / 'source-snapshot.json'
        if sha(path) != job['sourceSnapshotSha256']:
            raise ValueError('Sage source snapshot changed.')
        return read(path, 2 * 1024 * 1024)

    def telemetry(self, job_id):
        if job_id not in self.jobs:
            raise KeyError(job_id)
        return {'schemaVersion': 1, 'jobId': job_id, 'state': 'unavailable',
                'reason': 'Candidate Sage exact transport does not issue resource qualification.'}

    def promote(self, job_id):
        job = self.jobs.get(job_id)
        if job is None:
            raise KeyError(job_id)
        return {'schemaVersion': 1, 'jobId': job_id, 'decision': 'blocked', 'candidate': True,
                'reasons': ['Sage exact broker has no current qualified release or signed promotion bundle.']}
