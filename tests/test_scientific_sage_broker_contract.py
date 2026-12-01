"""Sage broker policy and evidence checks without a WSL runtime."""

import json
from pathlib import Path
import sys
import tempfile
import unittest
import uuid


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/scientific-broker'))
from sage_exact_broker import CASES, SOURCES, SageExactBroker, sha  # noqa: E402
from source_snapshot import repository_snapshot  # noqa: E402


def exact(numerator, denominator='1'):
    return {'numerator': str(numerator), 'denominator': str(denominator)}


class SageBrokerContractChecks(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='sage-broker-contract-')
        root = Path(self.temporary.name)
        self.config = {'schemaVersion': 1, 'profileKind': 'sage-exact', 'runtimeId': 'sage-wsl',
                       'sourceRoot': str(ROOT), 'jobsRoot': str(root / 'jobs'),
                       'python': str(Path(sys.executable).resolve()), 'pythonSha256': sha(sys.executable),
                       'distro': 'Ubuntu', 'sourceCommit': repository_snapshot(ROOT)['commit'],
                       'sourceHashes': {name: sha(ROOT / name) for name in SOURCES}}
        self.broker = SageExactBroker(self.config)

    def tearDown(self):
        self.temporary.cleanup()

    def test_candidate_discovery_and_fixed_submission_policy(self):
        capabilities = self.broker.discover()['providers'][0]['capabilities']
        self.assertEqual(len(capabilities), 4)
        self.assertEqual(sum(len(item['caseIds']) for item in capabilities), 12)
        self.assertTrue(all(item['level'] == 'candidate' for item in capabilities))
        body = {'schemaVersion': 1, 'runtimeId': 'sage-wsl',
                'capabilityId': CASES['rational-positive'][0], 'caseId': 'rational-positive',
                'timeoutSeconds': 120}
        for invalid in ({**body, 'caseId': 'unregistered'}, {**body, 'parameters': {'code': '2+2'}},
                        {**body, 'timeoutSeconds': True}, {**body, 'capabilityId': 'math.matrix.solve'}):
            with self.assertRaises(ValueError):
                self.broker.submit(invalid)
        with self.assertRaises(ValueError):
            SageExactBroker({**self.config, 'sourceHashes': {**self.config['sourceHashes'], SOURCES[0]: '0' * 64}})

    def _job(self, case_id, result, state='succeeded'):
        job_id = uuid.uuid4().hex
        directory = Path(self.broker.jobs_root) / job_id
        directory.mkdir()
        capability, operation, parameters, _ = CASES[case_id]
        broker_request = {'schemaVersion': 1, 'runId': job_id, 'runtimeId': 'sage-wsl',
                          'recipeId': 'sage.exact.v1', 'operation': operation, 'parameters': parameters}
        worker_request = {**broker_request, 'workingDirectory': '/mnt/sage-case'}
        (directory / 'request.json').write_text(json.dumps(broker_request), encoding='utf-8')
        worker_path = directory / 'worker-request.json'
        worker_path.write_text(json.dumps(worker_request), encoding='utf-8')
        value = {'schemaVersion': 1, 'runId': job_id, 'runtimeId': 'sage-wsl',
                 'recipeId': 'sage.exact.v1', 'operation': operation, 'state': state,
                 'result': result, 'diagnostics': [],
                 'provenance': {'requestSha256': sha(worker_path),
                                'workerSha256': self.config['sourceHashes'][SOURCES[1]]}}
        result_path = directory / 'results.json'
        result_path.write_text(json.dumps(value), encoding='utf-8')
        job = {'jobId': job_id, 'caseId': case_id, 'capabilityId': capability, 'directory': str(directory),
               'state': 'running', 'artifacts': [], 'diagnostics': []}
        self.broker.jobs[job_id] = job
        return job, result_path

    def test_semantic_result_and_artifact_recheck(self):
        value = {'left': exact(1, 3), 'right': exact(1, 6), 'sum': exact(1, 2)}
        job, path = self._job('rational-positive', value)
        self.broker._verify_result(job, CASES[job['caseId']], 0)
        self.assertEqual(job['state'], 'succeeded')
        self.assertEqual(self.broker.artifact(job['jobId'], 'results.json'), path.read_bytes())
        self.assertEqual(self.broker.promote(job['jobId'])['decision'], 'blocked')
        saved = path.read_bytes()
        path.write_bytes(saved + b' ')
        with self.assertRaisesRegex(ValueError, 'changed'):
            self.broker.artifact(job['jobId'], 'results.json')
        path.write_bytes(saved)
        value['sum'] = exact(2, 3)
        forged, _ = self._job('rational-positive', value)
        with self.assertRaisesRegex(ValueError, 'independent exact verification'):
            self.broker._verify_result(forged, CASES[forged['caseId']], 0)

    def test_expanded_exact_fixtures_reject_changed_relations(self):
        fixtures = [
            ('rational-signed-positive',
             {'left': exact(-7, 12), 'right': exact(5, 8), 'sum': exact(1, 24)},
             lambda value: value['sum'].update(numerator='2')),
            ('polynomial-repeated-positive',
             {'coefficients': [exact(1), exact(-2), exact(1)], 'unit': exact(1),
              'factors': [{'coefficients': [exact(-1), exact(1)], 'multiplicity': 2}],
              'verified': True},
             lambda value: value['factors'][0].update(multiplicity=1)),
            ('matrix-rational-positive',
             {'matrix': [[exact(1), exact(1), exact(1)],
                         [exact(2), exact(1), exact(-1)],
                         [exact(1), exact(-1), exact(2)]],
              'rhs': [exact(13, 6), exact(-4, 3), exact(29, 6)],
              'solution': [exact(1, 2), exact(-1, 3), exact(2)], 'verified': True},
             lambda value: value['rhs'][0].update(numerator='14')),
        ]
        for case_id, value, corrupt in fixtures:
            with self.subTest(case_id=case_id):
                job, path = self._job(case_id, value)
                self.broker._verify_result(job, CASES[case_id], 0)
                self.assertEqual(self.broker.artifact(job['jobId'], 'results.json'), path.read_bytes())
                corrupt(value)
                forged, _ = self._job(case_id, value)
                with self.assertRaisesRegex(ValueError, 'independent exact verification'):
                    self.broker._verify_result(forged, CASES[case_id], 0)

    def test_expected_rejection_has_no_artifacts(self):
        job, path = self._job('rational-rejection', None, 'failed')
        value = json.loads(path.read_text(encoding='utf-8'))
        value['diagnostics'] = [{'severity': 'error', 'code': 'zero-denominator', 'message': 'invalid'}]
        path.write_text(json.dumps(value), encoding='utf-8')
        self.broker._verify_result(job, CASES[job['caseId']], 1)
        self.assertEqual(job['state'], 'rejected')
        self.assertEqual(job['artifacts'], [])
        with self.assertRaises(ValueError):
            self.broker.artifact(job['jobId'], 'results.json')

    def test_interrupted_saved_job_is_unverified_after_restart(self):
        job_id = uuid.uuid4().hex
        directory = Path(self.broker.jobs_root) / job_id
        directory.mkdir()
        (directory / 'broker-result.json').write_text(json.dumps({
            'jobId': job_id, 'caseId': 'matrix-positive', 'capabilityId': 'math.matrix.solve',
            'directory': str(directory), 'state': 'running', 'stage': 'wsl-adapter',
            'artifacts': [{'name': 'results.json', 'path': 'results.json', 'bytes': 1, 'sha256': '0' * 64}],
            'diagnostics': []}), encoding='utf-8')
        reopened = SageExactBroker(self.config)
        saved = reopened.jobs[job_id]
        self.assertEqual(saved['state'], 'failed')
        self.assertEqual(saved['stage'], 'restart-unverified')
        self.assertEqual(saved['artifacts'], [])
        with self.assertRaises(ValueError):
            reopened.artifact(job_id, 'results.json')


if __name__ == '__main__':
    unittest.main()
