"""Candidate Sage reproducibility rejects repeated runs, drift, and changed seals."""

import argparse
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('sage_reproduce', ROOT / 'tools/scientific-sage-reproduce.py')
REPRO = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(REPRO)


class ReproducibilityContractChecks(unittest.TestCase):
    def test_requires_distinct_matching_runs(self):
        left = {'directory': 'first', 'resultSha256': 'a' * 64, 'runId': 'a' * 32,
                'distro': 'Ubuntu', 'sageVersion': '9.5',
                'cases': [{'caseId': 'rational-positive', 'state': 'succeeded',
                           'result': {'sum': {'numerator': '1', 'denominator': '2'}}}]}
        right = {**left, 'directory': 'second', 'resultSha256': 'b' * 64, 'runId': 'b' * 32}
        snapshot = {'dirty': False, 'commit': 'c' * 40}
        with patch.object(REPRO, 'repository_snapshot', return_value=snapshot):
            with patch.object(REPRO, 'suite', side_effect=[left, right]):
                record = REPRO.build(ROOT, ROOT / 'first', ROOT / 'second', sys.executable)
            self.assertEqual(record['qualificationLevel'], 'candidate-L4')
            self.assertFalse(record['certified'])
            self.assertEqual(len(record['runs']), 2)
            for changed in ({**right, 'runId': left['runId']},
                            {**right, 'sageVersion': '10.0'},
                            {**right, 'cases': [{'caseId': 'rational-positive', 'state': 'rejected'}]},
                            {**right, 'distro': 'Other'}):
                with self.subTest(changed=changed):
                    with patch.object(REPRO, 'suite', side_effect=[left, changed]):
                        with self.assertRaisesRegex(ValueError, 'did not reproduce'):
                            REPRO.build(ROOT, ROOT / 'first', ROOT / 'second', sys.executable)

    def test_record_seal_is_checked_before_replay(self):
        record = {'schemaVersion': 1, 'kind': 'sage.exact-reproducibility-candidate',
                  'qualificationLevel': 'candidate-L4', 'certified': False,
                  'sourceCommit': 'c' * 40, 'caseCount': 12, 'python': sys.executable,
                  'runs': [{'directory': 'first'}, {'directory': 'second'}]}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'reproducibility.json'
            args = argparse.Namespace(source_root=ROOT, first=ROOT / 'first', second=ROOT / 'second',
                                      python=Path(sys.executable), output=path)
            with patch.object(REPRO, 'build', return_value=record):
                REPRO.seal(args)
                self.assertEqual(REPRO.verify(path), record)
                path.write_text(json.dumps({**record, 'certified': True}), encoding='utf-8')
                with self.assertRaisesRegex(ValueError, 'seal changed'):
                    REPRO.verify(path)


if __name__ == '__main__':
    unittest.main()
