"""Pinned polynomial handoff and cold verifier checks without a Sage installation."""

import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
import uuid


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('sage_handoff', ROOT / 'tools/sage_jupyter_handoff.py')
HANDOFF = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(HANDOFF)


def rational(n):
    return {'numerator': str(n), 'denominator': '1'}


def write_sage(directory, operation='polynomial.factor'):
    directory.mkdir()
    run_id = uuid.uuid4().hex
    if operation == 'polynomial.factor':
        parameters = {'coefficients': [rational(-1), rational(0), rational(1)]}
        result = {'coefficients': parameters['coefficients'], 'unit': rational(1),
                  'factors': [{'coefficients': [rational(-1), rational(1)], 'multiplicity': 1},
                              {'coefficients': [rational(1), rational(1)], 'multiplicity': 1}],
                  'verified': True}
    else:
        parameters = {'left': {'numerator': '1', 'denominator': '3'},
                      'right': {'numerator': '1', 'denominator': '6'}}
        result = {**parameters, 'sum': {'numerator': '1', 'denominator': '2'}}
    request = {'schemaVersion': 1, 'runId': run_id, 'runtimeId': 'sage-wsl',
               'recipeId': 'sage.exact.v1', 'operation': operation, 'parameters': parameters}
    request_path = directory / 'worker-request.json'
    request_path.write_text(json.dumps(request), encoding='utf-8')
    source = {'schemaVersion': 1, 'runId': run_id, 'runtimeId': 'sage-wsl',
              'recipeId': 'sage.exact.v1', 'operation': operation, 'state': 'succeeded',
              'result': result,
              'provenance': {'requestSha256': HANDOFF.digest(request_path),
                             'workerSha256': HANDOFF.digest(HANDOFF.WORKER)}}
    path = directory / 'results.json'
    path.write_text(json.dumps(source), encoding='utf-8')
    return path


class PolynomialHandoffChecks(unittest.TestCase):
    def test_polynomial_handoff_cold_verification_and_tampering(self):
        with tempfile.TemporaryDirectory(prefix='sage polynomial ') as folder:
            root = Path(folder)
            sage = write_sage(root / 'sage')
            output = root / 'handoff'
            verdict = HANDOFF.run(SimpleNamespace(sage_result=sage, output_root=output, run_id=uuid.uuid4().hex))
            self.assertEqual(verdict['verdict'], 'verified-typed-handoff')
            record = json.loads((output / 'results.json').read_text(encoding='utf-8'))
            self.assertEqual(record['schemaVersion'], 2)
            self.assertEqual(record['operation'], 'polynomial.factor')
            self.assertEqual(record['result']['factorCount'], 2)
            self.assertEqual(HANDOFF.verify(output), verdict)

            notebook = output / 'executed.ipynb'
            saved = notebook.read_bytes()
            notebook.write_bytes(saved + b' ')
            with self.assertRaisesRegex(ValueError, 'executed.ipynb hash changed'):
                HANDOFF.verify(output)
            notebook.write_bytes(saved)

            copied = output / 'sage-result.json'
            source = json.loads(copied.read_text(encoding='utf-8'))
            source['result']['factors'][0]['coefficients'][0] = rational(-2)
            copied.write_text(json.dumps(source), encoding='utf-8')
            record['hashes']['sage-result.json'] = HANDOFF.digest(copied)
            record_path = output / 'results.json'
            record_path.write_text(json.dumps(record), encoding='utf-8')
            (output / 'results.json.sha256').write_text(HANDOFF.digest(record_path), encoding='ascii')
            with self.assertRaisesRegex(ValueError, 'reconstruct'):
                HANDOFF.verify(output)

    def test_request_relation_and_unsupported_operation(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            sage = write_sage(root / 'sage')
            value = json.loads(sage.read_text(encoding='utf-8'))
            value['result']['coefficients'][0] = rational(-2)
            sage.write_text(json.dumps(value), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'differs from its request'):
                HANDOFF.sage_input(sage)
            value['operation'] = 'matrix.solve'
            sage.write_text(json.dumps(value), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'operation does not match'):
                HANDOFF.sage_input(sage)

    def test_rational_v1_remains_verifiable(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            sage = write_sage(root / 'sage', 'rational.add')
            output = root / 'handoff'
            HANDOFF.run(SimpleNamespace(sage_result=sage, output_root=output, run_id=uuid.uuid4().hex))
            self.assertEqual(json.loads((output / 'results.json').read_text())['schemaVersion'], 1)
            self.assertEqual(HANDOFF.verify(output)['verdict'], 'verified-typed-handoff')


if __name__ == '__main__':
    unittest.main()
