"""Execute one pinned notebook with a verified, typed Sage exact result."""

import argparse
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import uuid
import zipfile

import nbclient
import nbformat
import ipykernel


REPO = Path(__file__).resolve().parent.parent
TEMPLATE = REPO / 'JupyterWorkspace/notebooks/sage_exact_handoff.ipynb'
POLYNOMIAL_TEMPLATE = REPO / 'JupyterWorkspace/notebooks/sage_polynomial_handoff.ipynb'
MATRIX_TEMPLATE = REPO / 'JupyterWorkspace/notebooks/sage_matrix_handoff.ipynb'
WORKER = REPO / 'tools/scientific-sage-worker.py'
EXPECTED = 'SAGE_HANDOFF=1/2'
EVIDENCE_FILES = ('sage-result.json', 'sage-request.json', 'source.ipynb', 'executed.ipynb',
                  'kernels/sage-handoff/kernel.json', 'results.json', 'results.json.sha256')
MAX_EVIDENCE_FILE = 2 * 1024 * 1024
MAX_EVIDENCE_ARCHIVE = 16 * 1024 * 1024


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def exact(value):
    if not isinstance(value, dict) or set(value) != {'numerator', 'denominator'}:
        raise ValueError('A rational requires numerator and denominator.')
    for part in value.values():
        if not isinstance(part, str) or len(part) > 18 or not part.lstrip('-').isdigit():
            raise ValueError('Rational components must be bounded decimal strings.')
    return Fraction(int(value['numerator']), int(value['denominator']))


def polynomial(coefficients):
    if not isinstance(coefficients, list) or not 1 <= len(coefficients) <= 7:
        raise ValueError('Polynomial coefficients exceed the bounded contract.')
    values = [exact(item) for item in coefficients]
    while len(values) > 1 and values[-1] == 0:
        values.pop()
    return values


def multiply(left, right):
    product = [Fraction(0)] * (len(left) + len(right) - 1)
    for i, a in enumerate(left):
        for j, b in enumerate(right):
            product[i + j] += a * b
    return polynomial([{'numerator': str(item.numerator), 'denominator': str(item.denominator)} for item in product])


def checked_polynomial(source, value):
    parameters = source.get('parameters', {})
    if not isinstance(parameters, dict) or set(parameters) != {'coefficients'}:
        raise ValueError('Sage polynomial request has unexpected parameters.')
    requested = polynomial(parameters['coefficients'])
    if len(requested) < 2 or requested[-1] == 0:
        raise ValueError('Sage polynomial request is not bounded degree one to six.')
    result = value['result']
    if set(result) != {'coefficients', 'unit', 'factors', 'verified'} or result['verified'] is not True:
        raise ValueError('Sage polynomial result has an unexpected shape.')
    if polynomial(result['coefficients']) != requested:
        raise ValueError('Sage polynomial result differs from its request.')
    reconstructed = [exact(result['unit'])]
    factors = result['factors']
    if not isinstance(factors, list) or not 1 <= len(factors) <= 6:
        raise ValueError('Sage polynomial factor count is invalid.')
    degree = 0
    for factor in factors:
        if set(factor) != {'coefficients', 'multiplicity'}:
            raise ValueError('Sage polynomial factor shape is invalid.')
        coefficients = polynomial(factor['coefficients'])
        multiplicity = factor['multiplicity']
        if len(coefficients) < 2 or not isinstance(multiplicity, int) or isinstance(multiplicity, bool) or not 1 <= multiplicity <= 6:
            raise ValueError('Sage polynomial factor degree or multiplicity is invalid.')
        degree += (len(coefficients) - 1) * multiplicity
        if degree > 6:
            raise ValueError('Sage polynomial factorization exceeds degree six.')
        for _ in range(multiplicity):
            reconstructed = multiply(reconstructed, coefficients)
    if reconstructed != requested:
        raise ValueError('Sage polynomial factors did not reconstruct the request.')
    return {'type': 'polynomial', 'coefficients': result['coefficients'], 'factorCount': len(factors)}


def checked_matrix(source, value):
    parameters = source.get('parameters', {})
    result = value['result']
    if (not isinstance(parameters, dict) or set(parameters) != {'matrix', 'rhs'}
            or not isinstance(result, dict) or set(result) != {'matrix', 'rhs', 'solution', 'verified'}
            or result['verified'] is not True):
        raise ValueError('Sage matrix request or result has an unexpected shape.')
    source_rows = parameters['matrix']
    if not isinstance(source_rows, list) or not 1 <= len(source_rows) <= 6:
        raise ValueError('Sage matrix dimension must be one to six.')
    size = len(source_rows)
    if any(not isinstance(row, list) or len(row) != size for row in source_rows):
        raise ValueError('Sage matrix must be square.')
    if any(not isinstance(item, list) or len(item) != size for item in (parameters['rhs'], result['rhs'], result['solution'])):
        raise ValueError('Sage matrix vector length changed.')
    result_rows = result['matrix']
    if not isinstance(result_rows, list) or len(result_rows) != size or any(not isinstance(row, list) or len(row) != size for row in result_rows):
        raise ValueError('Sage result matrix shape changed.')
    matrix = [[exact(item) for item in row] for row in source_rows]
    rhs = [exact(item) for item in parameters['rhs']]
    if matrix != [[exact(item) for item in row] for row in result_rows] or rhs != [exact(item) for item in result['rhs']]:
        raise ValueError('Sage matrix result differs from its request.')
    solution = [exact(item) for item in result['solution']]
    if any(sum((matrix[i][j] * solution[j] for j in range(size)), Fraction(0)) != rhs[i] for i in range(size)):
        raise ValueError('Sage matrix solution did not reconstruct the right-hand side.')
    # A*x=b alone does not prove uniqueness. Exact Gaussian elimination does.
    reduced = [row.copy() for row in matrix]
    for column in range(size):
        pivot = next((row for row in range(column, size) if reduced[row][column] != 0), None)
        if pivot is None:
            raise ValueError('Sage matrix is singular; no unique solution exists.')
        reduced[column], reduced[pivot] = reduced[pivot], reduced[column]
        for row in range(column + 1, size):
            factor = reduced[row][column] / reduced[column][column]
            for entry in range(column, size):
                reduced[row][entry] -= factor * reduced[column][entry]
    return {'type': 'matrix-solution', 'size': size, 'solution': result['solution']}


def checked_result(source, value):
    operation = value['operation']
    if source.get('operation') != operation:
        raise ValueError('Sage request operation does not match its result.')
    if operation == 'polynomial.factor':
        result = checked_polynomial(source, value)
        expected = 'SAGE_POLYNOMIAL=' + json.dumps([str(item) for item in polynomial(result['coefficients'])], separators=(',', ':'))
        return POLYNOMIAL_TEMPLATE, expected, result
    if operation == 'matrix.solve':
        result = checked_matrix(source, value)
        expected = 'SAGE_MATRIX=' + json.dumps([str(exact(item)) for item in result['solution']], separators=(',', ':'))
        return MATRIX_TEMPLATE, expected, result
    if operation != 'rational.add':
        raise ValueError('Only rational.add, polynomial.factor and matrix.solve typed results are admitted.')
    result = value['result']
    requested = source.get('parameters', {})
    if set(requested) != {'left', 'right'} or exact(requested['left']) != exact(result['left']) or exact(requested['right']) != exact(result['right']):
        raise ValueError('Sage rational request differs from its result.')
    if exact(result['left']) + exact(result['right']) != exact(result['sum']):
        raise ValueError('Sage exact arithmetic did not reconstruct.')
    if exact(result['sum']) != Fraction(1, 2):
        raise ValueError('This rational notebook qualifies only the 1/2 fixture.')
    return TEMPLATE, EXPECTED, {'type': 'rational', 'numerator': '1', 'denominator': '2'}


def sage_input(path):
    path = Path(path).resolve(strict=True)
    if path.stat().st_size > 65536:
        raise ValueError('Sage result exceeds 64 KiB.')
    value = json.loads(path.read_text(encoding='utf-8'))
    if (value.get('runtimeId'), value.get('recipeId'), value.get('state')) != (
            'sage-wsl', 'sage.exact.v1', 'succeeded'):
        raise ValueError('Only a succeeded typed Sage exact result is admitted.')
    if value.get('provenance', {}).get('workerSha256') != digest(WORKER):
        raise ValueError('Sage worker source has changed.')
    request = path.with_name('worker-request.json')
    if not request.is_file() or digest(request) != value['provenance'].get('requestSha256'):
        raise ValueError('Sage request hash does not match its result.')
    source = json.loads(request.read_text(encoding='utf-8'))
    if source.get('runId') != value.get('runId'):
        raise ValueError('Sage request identity does not match its result.')
    template, expected, checked = checked_result(source, value)
    return value, request, template, expected, checked


def outputs(notebook, expected):
    if len(notebook.cells) != 2 or notebook.cells[1].cell_type != 'code':
        raise ValueError('The executed notebook has a different cell contract.')
    if notebook.cells[1].execution_count != 1:
        raise ValueError('The fixed cell did not execute once.')
    if any(item.output_type == 'error' for item in notebook.cells[1].outputs):
        raise ValueError('The notebook saved a kernel error.')
    streams = [item.text.strip() for item in notebook.cells[1].outputs if item.output_type == 'stream']
    if streams != [expected]:
        raise ValueError('The notebook output did not match exact reconstruction.')


def verify(directory):
    directory = Path(directory).resolve(strict=True)
    record_path = directory / 'results.json'
    record = json.loads(record_path.read_text(encoding='utf-8'))
    if digest(record_path) != (directory / 'results.json.sha256').read_text().strip():
        raise ValueError('Notebook record hash changed.')
    operation = record.get('operation')
    templates = {'rational.add': (TEMPLATE, 1), 'polynomial.factor': (POLYNOMIAL_TEMPLATE, 2),
                 'matrix.solve': (MATRIX_TEMPLATE, 3)}
    template, schema = templates.get(operation, (TEMPLATE, 1))
    if (record.get('schemaVersion') != schema or record.get('kind') != f'sage.jupyter.typed-handoff.v{schema}'
            or record.get('state') != 'succeeded' or record.get('runtimeId') != 'sage-wsl'
            or record.get('recipeId') != 'sage.notebook-handoff'
            or operation not in templates):
        raise ValueError('Notebook record is not a successful typed handoff.')
    expected_files = {'sage-result.json', 'sage-request.json', 'source.ipynb', 'executed.ipynb',
                      'kernels/sage-handoff/kernel.json'}
    if set(record['hashes']) != expected_files:
        raise ValueError('Notebook artifact manifest is incomplete or unexpected.')
    for name, expected in record['hashes'].items():
        if digest(directory / name) != expected:
            raise ValueError(name + ' hash changed.')
    if record['sourceHashes'] != {'worker': digest(WORKER), 'notebook': digest(template), 'runner': digest(__file__)}:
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
    current_template = nbformat.read(template, as_version=4)
    if [cell.source for cell in source.cells] != [cell.source for cell in current_template.cells]:
        raise ValueError('Notebook source changed.')
    executed = nbformat.read(directory / 'executed.ipynb', as_version=4)
    if executed.metadata.kernelspec.name != 'sage-handoff':
        raise ValueError('Saved notebook kernel identity changed.')
    if [cell.source for cell in executed.cells] != [cell.source for cell in source.cells]:
        raise ValueError('Executed notebook code changed.')
    copied = json.loads((directory / 'sage-result.json').read_text(encoding='utf-8'))
    request = json.loads((directory / 'sage-request.json').read_text(encoding='utf-8'))
    if (copied.get('runId') != request.get('runId') or copied.get('runId') != record['sageRunId']
            or copied['provenance']['requestSha256'] != digest(directory / 'sage-request.json')
            or copied['provenance']['workerSha256'] != digest(WORKER)):
        raise ValueError('Copied Sage request and result diverged.')
    checked_template, expected, checked = checked_result(request, copied)
    if checked_template != template or checked != record.get('result'):
        raise ValueError('Typed Sage result changed.')
    outputs(executed, expected)
    return {'verdict': 'verified-typed-handoff', 'runId': record['runId'], 'sageRunId': record['sageRunId'],
            'notebookSha256': record['hashes']['executed.ipynb']}


def run(args):
    source, request, template, expected, checked = sage_input(args.sage_result)
    directory = Path(args.output_root).resolve()
    directory.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(args.sage_result, directory / 'sage-result.json')
    shutil.copyfile(request, directory / 'sage-request.json')
    shutil.copyfile(template, directory / 'source.ipynb')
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
        outputs(notebook, expected)
        nbformat.write(notebook, directory / 'executed.ipynb')
    finally:
        if previous is None:
            os.environ.pop('JUPYTER_PATH', None)
        else:
            os.environ['JUPYTER_PATH'] = previous
    names = ('sage-result.json', 'sage-request.json', 'source.ipynb', 'executed.ipynb',
             'kernels/sage-handoff/kernel.json')
    schema = {'rational.add': 1, 'polynomial.factor': 2, 'matrix.solve': 3}[source['operation']]
    record = {'schemaVersion': schema, 'kind': f'sage.jupyter.typed-handoff.v{schema}', 'state': 'succeeded',
        'runId': args.run_id, 'sageRunId': source['runId'], 'runtimeId': 'sage-wsl',
        'recipeId': 'sage.notebook-handoff', 'operation': source['operation'],
        'python': {'executable': str(Path(sys.executable).resolve()), 'sha256': digest(sys.executable),
            'version': sys.version.split()[0], 'nbclient': nbclient.__version__,
            'nbformat': nbformat.__version__, 'ipykernel': ipykernel.__version__},
        'sourceHashes': {'worker': digest(WORKER), 'notebook': digest(template), 'runner': digest(__file__)},
        'hashes': {name: digest(directory / name) for name in names},
        'result': checked,
        'scope': 'Bounded typed Sage exact handoff; no arbitrary notebook execution.'}
    record_path = directory / 'results.json'
    record_path.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
    (directory / 'results.json.sha256').write_text(digest(record_path) + '\n', encoding='ascii')
    return verify(directory)


def bundle(directory, archive):
    directory = Path(directory).resolve(strict=True)
    archive = Path(archive).resolve()
    if archive.is_relative_to(directory):
        raise ValueError('Notebook archive must be outside the evidence directory.')
    verify(directory)
    for name in EVIDENCE_FILES:
        path = directory / name
        if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_EVIDENCE_FILE:
            raise ValueError('Notebook evidence file is missing, linked, or too large: ' + name)
    archive.parent.mkdir(parents=True, exist_ok=True)
    temporary = archive.with_name('.' + archive.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        with zipfile.ZipFile(temporary, 'w') as output:
            for name in EVIDENCE_FILES:
                info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_STORED
                info.external_attr = 0o100644 << 16
                output.writestr(info, (directory / name).read_bytes())
        if temporary.stat().st_size > MAX_EVIDENCE_ARCHIVE:
            raise ValueError('Notebook archive exceeds 16 MiB.')
        os.replace(temporary, archive)
    finally:
        temporary.unlink(missing_ok=True)
    return digest(archive)


def verify_bundle(archive):
    archive = Path(archive).resolve(strict=True)
    if archive.stat().st_size > MAX_EVIDENCE_ARCHIVE:
        raise ValueError('Notebook archive exceeds 16 MiB.')
    with tempfile.TemporaryDirectory(prefix='sage-handoff-verify-') as folder, zipfile.ZipFile(archive) as source:
        entries = source.infolist()
        if len(entries) != len(EVIDENCE_FILES) or set(item.filename for item in entries) != set(EVIDENCE_FILES):
            raise ValueError('Notebook archive inventory changed.')
        for item in entries:
            if (item.compress_type != zipfile.ZIP_STORED or item.flag_bits & 1
                    or (item.external_attr >> 16) & 0o170000 != 0o100000
                    or item.file_size > MAX_EVIDENCE_FILE):
                raise ValueError('Notebook archive contains an unsupported entry.')
            path = Path(folder) / item.filename
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(source.read(item))
        verdict = verify(folder)
    return {**verdict, 'archiveSha256': digest(archive)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=('run', 'verify', 'bundle', 'verify-bundle'))
    parser.add_argument('--sage-result', type=Path)
    parser.add_argument('--output-root', type=Path)
    parser.add_argument('--run-id')
    parser.add_argument('--archive', type=Path)
    args = parser.parse_args()
    if args.command != 'verify-bundle' and not args.output_root:
        parser.error(args.command + ' requires --output-root')
    if args.command == 'run':
        if not args.sage_result or not args.run_id:
            parser.error('run requires --sage-result and --run-id')
        result = run(args)
    elif args.command == 'verify':
        result = verify(args.output_root)
    elif args.command == 'bundle':
        if not args.archive:
            parser.error('bundle requires --archive')
        result = {'archiveSha256': bundle(args.output_root, args.archive)}
    else:
        if not args.archive:
            parser.error('verify-bundle requires --archive')
        result = verify_bundle(args.archive)
    print(json.dumps(result, separators=(',', ':')))


if __name__ == '__main__':
    main()
