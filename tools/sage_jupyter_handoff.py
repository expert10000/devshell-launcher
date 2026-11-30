"""Execute one pinned notebook with a verified, typed Sage rational result."""

import argparse
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import nbclient
import nbformat
import ipykernel


REPO = Path(__file__).resolve().parent.parent
TEMPLATE = REPO / 'JupyterWorkspace/notebooks/sage_exact_handoff.ipynb'
WORKER = REPO / 'tools/scientific-sage-worker.py'
EXPECTED = 'SAGE_HANDOFF=1/2'


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def exact(value):
    if set(value) != {'numerator', 'denominator'}:
        raise ValueError('A rational requires numerator and denominator.')
    for part in value.values():
        if not isinstance(part, str) or len(part) > 18 or not part.lstrip('-').isdigit():
            raise ValueError('Rational components must be bounded decimal strings.')
    return Fraction(int(value['numerator']), int(value['denominator']))


def sage_input(path):
    path = Path(path).resolve(strict=True)
    if path.stat().st_size > 65536:
        raise ValueError('Sage result exceeds 64 KiB.')
    value = json.loads(path.read_text(encoding='utf-8'))
    if (value.get('runtimeId'), value.get('recipeId'), value.get('operation'), value.get('state')) != (
            'sage-wsl', 'sage.exact.v1', 'rational.add', 'succeeded'):
        raise ValueError('Only a succeeded typed Sage rational.add result is admitted.')
    if value.get('provenance', {}).get('workerSha256') != digest(WORKER):
        raise ValueError('Sage worker source has changed.')
    request = path.with_name('worker-request.json')
    if not request.is_file() or digest(request) != value['provenance'].get('requestSha256'):
        raise ValueError('Sage request hash does not match its result.')
    source = json.loads(request.read_text(encoding='utf-8'))
    if source.get('runId') != value.get('runId') or source.get('operation') != 'rational.add':
        raise ValueError('Sage request identity does not match its result.')
    result = value['result']
    if exact(result['left']) + exact(result['right']) != exact(result['sum']):
        raise ValueError('Sage exact arithmetic did not reconstruct.')
    if exact(result['sum']) != Fraction(1, 2):
        raise ValueError('This notebook qualifies only the 1/2 fixture.')
    return value, request


def outputs(notebook):
    if len(notebook.cells) != 2 or notebook.cells[1].cell_type != 'code':
        raise ValueError('The executed notebook has a different cell contract.')
    if notebook.cells[1].execution_count != 1:
        raise ValueError('The fixed cell did not execute once.')
    if any(item.output_type == 'error' for item in notebook.cells[1].outputs):
        raise ValueError('The notebook saved a kernel error.')
    streams = [item.text.strip() for item in notebook.cells[1].outputs if item.output_type == 'stream']
    if streams != [EXPECTED]:
        raise ValueError('The notebook output did not match exact rational reconstruction.')


def verify(directory):
    directory = Path(directory).resolve(strict=True)
    record_path = directory / 'results.json'
    record = json.loads(record_path.read_text(encoding='utf-8'))
    if digest(record_path) != (directory / 'results.json.sha256').read_text().strip():
        raise ValueError('Notebook record hash changed.')
    if (record.get('schemaVersion') != 1 or record.get('kind') != 'sage.jupyter.typed-handoff.v1'
            or record.get('state') != 'succeeded' or record.get('runtimeId') != 'sage-wsl'
            or record.get('recipeId') != 'sage.notebook-handoff' or record.get('operation') != 'rational.add'
            or record.get('result') != {'type': 'rational', 'numerator': '1', 'denominator': '2'}):
        raise ValueError('Notebook record is not a successful typed handoff.')
    expected_files = {'sage-result.json', 'sage-request.json', 'source.ipynb', 'executed.ipynb',
                      'kernels/sage-handoff/kernel.json'}
    if set(record['hashes']) != expected_files:
        raise ValueError('Notebook artifact manifest is incomplete or unexpected.')
    for name, expected in record['hashes'].items():
        if digest(directory / name) != expected:
            raise ValueError(name + ' hash changed.')
    if record['sourceHashes'] != {'worker': digest(WORKER), 'notebook': digest(TEMPLATE), 'runner': digest(__file__)}:
        raise ValueError('Sage or notebook source drifted.')
    if record['python']['sha256'] != digest(sys.executable) or Path(record['python']['executable']) != Path(sys.executable).resolve():
        raise ValueError('Jupyter interpreter drifted.')
    if (record['python']['version'] != sys.version.split()[0]
            or record['python']['nbclient'] != nbclient.__version__
            or record['python']['nbformat'] != nbformat.__version__
            or record['python']['ipykernel'] != ipykernel.__version__):
        raise ValueError('Jupyter package identity drifted.')
    kernel = json.loads((directory / 'kernels/sage-handoff/kernel.json').read_text(encoding='utf-8'))
    if kernel['argv'] != [sys.executable, '-m', 'ipykernel_launcher', '-f', '{connection_file}']:
        raise ValueError('Pinned kernel command changed.')
    source = nbformat.read(directory / 'source.ipynb', as_version=4)
    template = nbformat.read(TEMPLATE, as_version=4)
    if [cell.source for cell in source.cells] != [cell.source for cell in template.cells]:
        raise ValueError('Notebook source changed.')
    executed = nbformat.read(directory / 'executed.ipynb', as_version=4)
    if executed.metadata.kernelspec.name != 'sage-handoff':
        raise ValueError('Saved notebook kernel identity changed.')
    if [cell.source for cell in executed.cells] != [cell.source for cell in source.cells]:
        raise ValueError('Executed notebook code changed.')
    outputs(executed)
    copied = json.loads((directory / 'sage-result.json').read_text(encoding='utf-8'))
    request = json.loads((directory / 'sage-request.json').read_text(encoding='utf-8'))
    if (copied.get('runId') != request.get('runId') or copied.get('runId') != record['sageRunId']
            or copied['provenance']['requestSha256'] != digest(directory / 'sage-request.json')
            or copied['provenance']['workerSha256'] != digest(WORKER)):
        raise ValueError('Copied Sage request and result diverged.')
    result = copied['result']
    if exact(result['left']) + exact(result['right']) != exact(result['sum']) or exact(result['sum']) != Fraction(1, 2):
        raise ValueError('Typed Sage result changed.')
    return {'verdict': 'verified-typed-handoff', 'runId': record['runId'], 'sageRunId': record['sageRunId'],
            'notebookSha256': record['hashes']['executed.ipynb']}


def run(args):
    source, request = sage_input(args.sage_result)
    directory = Path(args.output_root).resolve()
    directory.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(args.sage_result, directory / 'sage-result.json')
    shutil.copyfile(request, directory / 'sage-request.json')
    shutil.copyfile(TEMPLATE, directory / 'source.ipynb')
    kernel_dir = directory / 'kernels' / 'sage-handoff'
    kernel_dir.mkdir(parents=True)
    (kernel_dir / 'kernel.json').write_text(json.dumps({'argv': [sys.executable, '-m', 'ipykernel_launcher', '-f', '{connection_file}'],
        'display_name': 'Pinned Sage handoff Python', 'language': 'python'}), encoding='utf-8')
    previous = os.environ.get('JUPYTER_PATH')
    os.environ['JUPYTER_PATH'] = str(directory) + (os.pathsep + previous if previous else '')
    try:
        notebook = nbformat.read(directory / 'source.ipynb', as_version=4)
        notebook.metadata.kernelspec.name = 'sage-handoff'
        client = nbclient.NotebookClient(notebook, timeout=60, kernel_name='sage-handoff',
            resources={'metadata': {'path': str(directory)}}, allow_errors=False)
        client.execute()
        outputs(notebook)
        nbformat.write(notebook, directory / 'executed.ipynb')
    finally:
        if previous is None:
            os.environ.pop('JUPYTER_PATH', None)
        else:
            os.environ['JUPYTER_PATH'] = previous
    names = ('sage-result.json', 'sage-request.json', 'source.ipynb', 'executed.ipynb',
             'kernels/sage-handoff/kernel.json')
    record = {'schemaVersion': 1, 'kind': 'sage.jupyter.typed-handoff.v1', 'state': 'succeeded',
        'runId': args.run_id, 'sageRunId': source['runId'], 'runtimeId': 'sage-wsl',
        'recipeId': 'sage.notebook-handoff', 'operation': 'rational.add',
        'python': {'executable': str(Path(sys.executable).resolve()), 'sha256': digest(sys.executable),
            'version': sys.version.split()[0], 'nbclient': nbclient.__version__,
            'nbformat': nbformat.__version__, 'ipykernel': ipykernel.__version__},
        'sourceHashes': {'worker': digest(WORKER), 'notebook': digest(TEMPLATE), 'runner': digest(__file__)},
        'hashes': {name: digest(directory / name) for name in names},
        'result': {'type': 'rational', 'numerator': '1', 'denominator': '2'},
        'scope': 'Fixed rational.add 1/3 + 1/6 only; no arbitrary notebook execution.'}
    record_path = directory / 'results.json'
    record_path.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
    (directory / 'results.json.sha256').write_text(digest(record_path) + '\n', encoding='ascii')
    return verify(directory)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=('run', 'verify'))
    parser.add_argument('--sage-result', type=Path)
    parser.add_argument('--output-root', type=Path, required=True)
    parser.add_argument('--run-id')
    args = parser.parse_args()
    if args.command == 'run':
        if not args.sage_result or not args.run_id:
            parser.error('run requires --sage-result and --run-id')
        result = run(args)
    else:
        result = verify(args.output_root)
    print(json.dumps(result, separators=(',', ':')))


if __name__ == '__main__':
    main()
