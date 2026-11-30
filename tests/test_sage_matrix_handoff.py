"""Pinned matrix handoff checks without requiring Sage in CI."""

import importlib.util
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
import uuid
import zipfile


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('sage_handoff', ROOT / 'tools/sage_jupyter_handoff.py')
HANDOFF = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(HANDOFF)


def exact(numerator, denominator=1):
    return {'numerator': str(numerator), 'denominator': str(denominator)}


def write_sage(directory):
    directory.mkdir()
    run_id = uuid.uuid4().hex
    matrix = [[exact(2), exact(1)], [exact(1), exact(1)]]
    rhs = [exact(5), exact(3)]
    request = {'schemaVersion': 1, 'runId': run_id, 'runtimeId': 'sage-wsl',
               'recipeId': 'sage.exact.v1', 'operation': 'matrix.solve',
               'parameters': {'matrix': matrix, 'rhs': rhs}}
    request_path = directory / 'worker-request.json'
    request_path.write_text(json.dumps(request), encoding='utf-8')
    source = {'schemaVersion': 1, 'runId': run_id, 'runtimeId': 'sage-wsl',
              'recipeId': 'sage.exact.v1', 'operation': 'matrix.solve', 'state': 'succeeded',
              'result': {'matrix': matrix, 'rhs': rhs, 'solution': [exact(2), exact(1)],
                         'verified': True},
              'provenance': {'requestSha256': HANDOFF.digest(request_path),
                             'workerSha256': HANDOFF.digest(HANDOFF.WORKER)}}
    path = directory / 'results.json'
    path.write_text(json.dumps(source), encoding='utf-8')
    return path


class MatrixHandoffChecks(unittest.TestCase):
    def test_pinned_kernel_and_cold_verifier(self):
        with tempfile.TemporaryDirectory(prefix='sage matrix ') as folder:
            root = Path(folder)
            sage = write_sage(root / 'sage')
            output = root / 'handoff'
            verdict = HANDOFF.run(SimpleNamespace(sage_result=sage, output_root=output, run_id=uuid.uuid4().hex))
            self.assertEqual(verdict['verdict'], 'verified-typed-handoff')
            record = json.loads((output / 'results.json').read_text(encoding='utf-8'))
            self.assertEqual(record['schemaVersion'], 3)
            self.assertEqual(record['kind'], 'sage.jupyter.typed-handoff.v3')
            self.assertEqual(record['result']['size'], 2)
            self.assertEqual(HANDOFF.verify(output), verdict)
            first = root / 'handoff-one.zip'
            second = root / 'handoff-two.zip'
            self.assertEqual(HANDOFF.bundle(output, first), HANDOFF.bundle(output, second))
            self.assertEqual(first.read_bytes(), second.read_bytes())
            self.assertEqual(HANDOFF.verify_bundle(first)['archiveSha256'], HANDOFF.digest(first))
            extra = root / 'extra.zip'
            with zipfile.ZipFile(first) as original, zipfile.ZipFile(extra, 'w') as changed:
                for item in original.infolist():
                    changed.writestr(item, original.read(item))
                changed.writestr('../outside', b'bad')
            with self.assertRaisesRegex(ValueError, 'inventory changed'):
                HANDOFF.verify_bundle(extra)
            notebook = output / 'executed.ipynb'
            notebook.write_bytes(notebook.read_bytes() + b' ')
            with self.assertRaisesRegex(ValueError, 'executed.ipynb hash changed'):
                HANDOFF.verify(output)

    def test_forged_solution_and_singular_matrix_are_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            sage = write_sage(root / 'sage')
            source = json.loads(sage.read_text(encoding='utf-8'))
            source['result']['solution'][0] = exact(3)
            sage.write_text(json.dumps(source), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'did not reconstruct'):
                HANDOFF.sage_input(sage)
            source['result']['solution'][0] = exact(2)
            source['result']['matrix'] = [[exact(1), exact(1)], [exact(2), exact(2)]]
            sage.write_text(json.dumps(source), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'differs from its request'):
                HANDOFF.sage_input(sage)
            request_path = sage.with_name('worker-request.json')
            request = json.loads(request_path.read_text(encoding='utf-8'))
            request['parameters']['matrix'] = source['result']['matrix']
            request['parameters']['rhs'] = [exact(3), exact(6)]
            request_path.write_text(json.dumps(request), encoding='utf-8')
            source['result']['rhs'] = request['parameters']['rhs']
            source['result']['solution'] = [exact(1), exact(2)]
            source['provenance']['requestSha256'] = HANDOFF.digest(request_path)
            sage.write_text(json.dumps(source), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'singular'):
                HANDOFF.sage_input(sage)

    def test_bounded_shape_and_exact_request_relation(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            sage = write_sage(root / 'sage')
            source = json.loads(sage.read_text(encoding='utf-8'))
            source['result']['matrix'][0][0] = exact(9)
            sage.write_text(json.dumps(source), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'differs from its request'):
                HANDOFF.sage_input(sage)
            source['result']['matrix'] = [[exact(2), exact(1)], [exact(1), exact(1)]]
            source['result']['solution'].append(exact(0))
            sage.write_text(json.dumps(source), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'vector length'):
                HANDOFF.sage_input(sage)


if __name__ == '__main__':
    unittest.main()
