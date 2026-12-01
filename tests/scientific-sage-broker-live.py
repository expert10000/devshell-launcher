"""Opt-in localhost HTTP acceptance of all fixed Sage exact broker cases."""

import hashlib
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import sys
import threading
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/scientific-broker'))
from broker import handler_for  # noqa: E402
from sage_exact_broker import CASES, SageExactBroker  # noqa: E402


def exchange(url, method='GET', body=None, expected=200):
    raw = json.dumps(body).encode() if body is not None else None
    request = Request(url, data=raw, headers={'Content-Type': 'application/json'} if raw else {}, method=method)
    try:
        with urlopen(request, timeout=30) as response:
            status, data = response.status, response.read()
    except HTTPError as error:
        status, data = error.code, error.read()
    assert status == expected, (url, status, data[:500])
    return data if '/artifacts/' in url and status == 200 else json.loads(data)


def complete(base, job_id, timeout=360):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = exchange(f'{base}/v1/jobs/{job_id}')
        if job['state'] != 'running':
            return job
        time.sleep(0.2)
    raise AssertionError('Sage broker job did not finish.')


def main():
    config_path = os.environ.get('DEVSHELL_SAGE_BROKER_CONFIG')
    assert config_path, 'Set DEVSHELL_SAGE_BROKER_CONFIG to a pinned local profile.'
    config = json.loads(Path(config_path).read_text(encoding='utf-8'))
    broker = SageExactBroker(config)
    server = ThreadingHTTPServer(('127.0.0.1', 0), handler_for(broker))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f'http://127.0.0.1:{server.server_port}'
    accepted = []
    rejected = []
    try:
        discovery = exchange(base + '/v1/providers')
        capabilities = discovery['providers'][0]['capabilities']
        assert len(capabilities) == 4 and all(item['level'] == 'candidate' for item in capabilities)
        for case_id, (capability, _, _, rejection) in CASES.items():
            request = {'schemaVersion': 1, 'runtimeId': 'sage-wsl', 'capabilityId': capability,
                       'caseId': case_id, 'timeoutSeconds': 180}
            job = exchange(base + '/v1/jobs', 'POST', request, 202)
            finished = complete(base, job['jobId'])
            if rejection:
                assert finished['state'] == 'rejected' and finished['artifacts'] == [], finished
                assert finished['diagnostics'][0]['code'] == rejection
                rejected.append(job['jobId'])
            else:
                assert finished['state'] == 'succeeded', finished
                assert finished['verification']['verdict'] == 'verified-sage-exact-case'
                for artifact in finished['artifacts']:
                    data = exchange(f"{base}/v1/jobs/{job['jobId']}/artifacts/{artifact['name']}")
                    assert len(data) == artifact['bytes']
                    assert hashlib.sha256(data).hexdigest() == artifact['sha256']
                snapshot = exchange(f"{base}/v1/jobs/{job['jobId']}/source")
                assert snapshot['repositories']['devshell']['commit'] == finished['sourceCommit']
                assert exchange(f"{base}/v1/jobs/{job['jobId']}/promote", 'POST', {})['decision'] == 'blocked'
                accepted.append(job['jobId'])
            print(f"{case_id}: {finished['state']}", flush=True)
        bad = {'schemaVersion': 1, 'runtimeId': 'sage-wsl', 'capabilityId': 'math.rational.add',
               'caseId': 'rational-positive', 'timeoutSeconds': 180,
               'parameters': {'expression': '2+2'}}
        assert 'error' in exchange(base + '/v1/jobs', 'POST', bad, 400)
        first = broker.jobs[accepted[0]]
        path = Path(first['directory']) / 'results.json'
        saved = path.read_bytes()
        try:
            path.write_bytes(saved + b'changed')
            assert 'error' in exchange(f"{base}/v1/jobs/{accepted[0]}/artifacts/results.json", expected=409)
        finally:
            path.write_bytes(saved)
        cancellation = exchange(base + '/v1/jobs', 'POST', {
            'schemaVersion': 1, 'runtimeId': 'sage-wsl', 'capabilityId': 'math.matrix.solve',
            'caseId': 'matrix-positive', 'timeoutSeconds': 180}, 202)
        exchange(f"{base}/v1/jobs/{cancellation['jobId']}/cancel", 'POST', {})
        cancelled = complete(base, cancellation['jobId'])
        assert cancelled['state'] == 'cancelled' and cancelled['artifacts'] == [], cancelled
        reopened = SageExactBroker(config)
        assert reopened.jobs[accepted[0]]['state'] == 'succeeded'
        assert reopened.artifact(accepted[0], 'results.json') == saved
        print(json.dumps({'verdict': 'sage-broker-http-passed', 'accepted': len(accepted),
                          'rejected': len(rejected), 'cancelledJobId': cancellation['jobId'],
                          'sourceCommit': config['sourceCommit']}, separators=(',', ':')))
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


if __name__ == '__main__':
    main()
