"""Cold-verify two independent Sage exact L3 runs as candidate reproducibility evidence."""

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/scientific-broker'))
from source_snapshot import repository_snapshot  # noqa: E402

SPEC = importlib.util.spec_from_file_location('scientific_sage_qualify', ROOT / 'tools/scientific-sage-qualify.py')
QUALIFY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(QUALIFY)
SOURCES = ('tools/scientific-sage-worker.py', 'tools/scientific-sage-wsl.py',
           'tools/scientific-sage-qualify.py', 'tools/scientific-sage-reproduce.py')
HEX = re.compile(r'^[0-9a-f]{64}$')
RUN = re.compile(r'^[0-9a-f]{32}$')


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(65536), b''):
            digest.update(block)
    return digest.hexdigest()


def read(path, limit=1024 * 1024):
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size > limit:
        raise ValueError('Sage reproducibility evidence is missing, linked, or oversized: ' + str(path))
    return json.loads(path.read_text(encoding='utf-8-sig'))


def suite(directory, commit):
    directory = Path(directory).resolve(strict=True)
    parent = read(directory / 'request.json', 65536)
    result_path = directory / 'results.json'
    result = read(result_path)
    acceptance = read(directory / 'acceptance.json', 65536)
    evidence = result.get('sageExactEvidence', {})
    if (parent.get('schemaVersion') != 1 or not RUN.fullmatch(parent.get('runId', ''))
            or parent.get('recipeId') != 'sage.qualify-exact'
            or parent.get('runtimeId') != 'sage-wsl' or result.get('runId') != parent['runId']
            or result.get('schemaVersion') != 1 or result.get('recipeId') != 'sage.qualify-exact'
            or result.get('runtimeId') != 'sage-wsl' or result.get('operation') != 'sage.qualify-exact'
            or result.get('state') != 'succeeded' or result.get('exitCode') != 0
            or result.get('validatedCapabilities') != sorted({case[1] for case in QUALIFY.CASES})
            or evidence.get('suiteId') != QUALIFY.SUITE or evidence.get('fixtureRevision') != 2
            or evidence.get('verdict') != 'passed' or len(evidence.get('cases', [])) != len(QUALIFY.CASES)
            or evidence.get('workerSha256') != sha(ROOT / SOURCES[0])
            or evidence.get('adapterSha256') != sha(ROOT / SOURCES[1])
            or evidence.get('suiteSha256') != sha(ROOT / SOURCES[2])
            or evidence.get('schemaSha256') != sha(ROOT / 'schemas/scientific-sage-exact.v1.json')
            or acceptance.get('schemaVersion') != 1 or acceptance.get('kind') != 'sage.exact-l3-acceptance'
            or acceptance.get('sourceCommit') != commit or acceptance.get('suiteId') != QUALIFY.SUITE
            or acceptance.get('cases') != len(QUALIFY.CASES)
            or acceptance.get('resultSha256') != sha(result_path)):
        raise ValueError('Sage L3 suite identity or acceptance changed.')
    normalized = []
    for entry, (case_id, capability, operation, parameters, rejection) in zip(evidence['cases'], QUALIFY.CASES):
        case_dir = directory / 'cases' / case_id
        request_path = case_dir / 'worker-request.json'
        worker_path = case_dir / 'results.json'
        request = read(request_path, 65536)
        worker = read(worker_path, 262144)
        if (entry.get('caseId') != case_id or entry.get('capabilityId') != capability
                or entry.get('operation') != operation
                or entry.get('expected') != (rejection or 'succeeded')
                or entry.get('state') != ('failed' if rejection else 'succeeded')
                or entry.get('requestPath') != f'cases/{case_id}/worker-request.json'
                or entry.get('resultPath') != f'cases/{case_id}/results.json'
                or entry.get('requestSha256') != sha(request_path)
                or entry.get('resultSha256') != sha(worker_path)
                or entry.get('workerSha256') != evidence['workerSha256']
                or request.get('schemaVersion') != 1 or not RUN.fullmatch(request.get('runId', ''))
                or request.get('runtimeId') != 'sage-wsl' or request.get('recipeId') != 'sage.exact.v1'
                or request.get('operation') != operation or request.get('parameters') != parameters
                or worker.get('schemaVersion') != 1 or worker.get('runId') != request['runId']
                or worker.get('runtimeId') != 'sage-wsl'
                or worker.get('recipeId') != 'sage.exact.v1' or worker.get('operation') != operation
                or worker.get('provenance', {}).get('requestSha256') != sha(request_path)
                or worker.get('provenance', {}).get('workerSha256') != evidence['workerSha256']
                or worker.get('artifacts') != []):
            raise ValueError('Sage case request, result, or provenance changed: ' + case_id)
        if rejection:
            diagnostics = worker.get('diagnostics', [])
            if (worker.get('state') != 'failed' or worker.get('exitCode') != 2
                    or worker.get('result') is not None or len(diagnostics) != 1
                    or diagnostics[0].get('code') != rejection):
                raise ValueError('Sage rejection changed: ' + case_id)
            normalized.append({'caseId': case_id, 'state': 'rejected', 'code': rejection})
        else:
            value = worker.get('result')
            if (worker.get('state') != 'succeeded' or worker.get('exitCode') != 0
                    or worker.get('versions', {}).get('sage') != result.get('versions', {}).get('sage')
                    or not QUALIFY.positive_check(case_id, value)):
                raise ValueError('Sage exact relation changed: ' + case_id)
            normalized.append({'caseId': case_id, 'state': 'succeeded', 'result': value})
    if not result.get('versions', {}).get('sage'):
        raise ValueError('Sage runtime version is missing.')
    return {'directory': str(directory), 'resultSha256': sha(result_path),
            'runId': parent['runId'], 'distro': evidence.get('distro'),
            'sageVersion': result['versions']['sage'], 'cases': normalized}


def build(source_root, first, second, python):
    source = Path(source_root).resolve(strict=True)
    executable = Path(python).resolve(strict=True)
    if source != ROOT:
        raise ValueError('Sage reproducibility must use its source checkout.')
    snapshot = repository_snapshot(source)
    if snapshot['dirty']:
        raise ValueError('Commit Sage sources before reproducibility acceptance.')
    if Path(first).resolve() == Path(second).resolve():
        raise ValueError('Two independent Sage runs are required.')
    left, right = suite(first, snapshot['commit']), suite(second, snapshot['commit'])
    if (left['runId'] == right['runId'] or not isinstance(left['distro'], str) or not left['distro']
            or left['distro'] != right['distro'] or left['sageVersion'] != right['sageVersion']
            or left['cases'] != right['cases']):
        raise ValueError('Fresh Sage runs did not reproduce the same exact results and rejections.')
    payload = json.dumps(left['cases'], sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
    return {'schemaVersion': 1, 'kind': 'sage.exact-reproducibility-candidate',
            'qualificationLevel': 'candidate-L4', 'certified': False,
            'sourceCommit': snapshot['commit'],
            'sourceHashes': {name: sha(source / name) for name in SOURCES},
            'python': str(executable), 'pythonSha256': sha(executable),
            'sageVersion': left['sageVersion'], 'caseCount': len(QUALIFY.CASES),
            'normalizedCasesSha256': hashlib.sha256(payload).hexdigest(),
            'runs': [{key: value for key, value in item.items() if key != 'cases'} for item in (left, right)]}


def seal(args):
    record = build(args.source_root, args.first, args.second, args.python)
    output = Path(args.output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('x', encoding='utf-8') as stream:
        json.dump(record, stream, indent=2)
        stream.write('\n')
    Path(str(output) + '.sha256').write_text(sha(output) + '\n', encoding='utf-8')
    return record


def verify(path):
    path = Path(path).resolve(strict=True)
    record = read(path)
    sidecar = Path(str(path) + '.sha256')
    if not HEX.fullmatch(sidecar.read_text(encoding='utf-8').strip()) or sha(path) != sidecar.read_text(encoding='utf-8').strip():
        raise ValueError('Sage reproducibility record seal changed.')
    if (record.get('schemaVersion') != 1 or record.get('kind') != 'sage.exact-reproducibility-candidate'
            or record.get('qualificationLevel') != 'candidate-L4' or record.get('certified') is not False
            or not isinstance(record.get('python'), str)
            or not isinstance(record.get('runs'), list) or len(record['runs']) != 2
            or any(not isinstance(item, dict) or not isinstance(item.get('directory'), str)
                   for item in record['runs'])):
        raise ValueError('Unsupported Sage reproducibility record.')
    current = build(ROOT, record['runs'][0]['directory'], record['runs'][1]['directory'], record['python'])
    if current != record:
        raise ValueError('Sage reproducibility source, runtime, or case evidence changed.')
    return record


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=('seal', 'verify'))
    parser.add_argument('--source-root', type=Path)
    parser.add_argument('--first', type=Path)
    parser.add_argument('--second', type=Path)
    parser.add_argument('--python', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--record', type=Path)
    args = parser.parse_args()
    if args.command == 'seal':
        if not all((args.source_root, args.first, args.second, args.python, args.output)):
            parser.error('seal requires source-root, first, second, python, and output')
        value = seal(args)
    else:
        if not args.record:
            parser.error('verify requires record')
        value = verify(args.record)
    print(json.dumps({'verdict': 'reproduced', 'candidate': True,
                      'sourceCommit': value['sourceCommit'], 'caseCount': value['caseCount']},
                     separators=(',', ':')))
