"""The desktop stage catalog must be an ordered artifact handoff contract."""
import json
import importlib.util
from pathlib import Path
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / 'schemas/scientific-typed-stage-actions.v2.json'


class TypedStageCatalogTests(unittest.TestCase):
    def test_workers_reject_unlisted_choices_before_opening_artifacts(self):
        base = {'schemaVersion': 1, 'runId': 'a' * 32, 'sourceRunId': 'b' * 32,
                'sourceCommit': 'c' * 40, 'sourceSnapshotSha256': 'd' * 64,
                'lengthUnit': 'mm', 'frame': 'world'}
        with tempfile.TemporaryDirectory() as directory:
            request_path = Path(directory) / 'request.json'
            for script, operation, input_id, choice, rejected in (
                ('scientific-vtk-boundary-inspect.py', 'mesh.inspect', 'gmsh-boundary', 'previewStyle', 'x-ray'),
                ('scientific-scipy-surface-measure.py', 'scipy.measure', 'vtk-analysis', 'measurementKind', 'enclosed-volume')):
                spec = importlib.util.spec_from_file_location('typed_worker', ROOT / 'tools' / script)
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                request_path.write_text(json.dumps({**base, 'operation': operation,
                    'inputId': input_id, 'workingDirectory': str(request_path.resolve().parent),
                    choice: rejected}), encoding='utf-8')
                with self.assertRaisesRegex(ValueError, 'guarded typed-stage catalog'):
                    (module.inspect if operation == 'mesh.inspect' else module.measure)(request_path)

    def test_next_stage_consumes_a_declared_parent_output(self):
        catalog = json.loads(CATALOG.read_text(encoding='utf-8'))
        self.assertEqual(catalog['schemaVersion'], 2)
        self.assertEqual(catalog['kind'], 'scientific.typed-stage-actions')
        stages = catalog['stages']
        self.assertEqual([stage['id'] for stage in stages], ['gmsh', 'vtk', 'scipy', 'math3d'])
        self.assertEqual(stages[0]['parentRecipe'], 'cgal.boolean')
        self.assertEqual(stages[0]['inputArtifact'], 'boolean-obj')
        all_outputs = set()
        for index, stage in enumerate(stages):
            self.assertTrue(stage['outputs'])
            for artifact in stage['outputs']:
                self.assertFalse(artifact.startswith(('/', '\\')) or '\\' in artifact or ':' in artifact
                                 or any(part in ('', '.', '..') for part in artifact.split('/')))
                self.assertNotIn(artifact, all_outputs)
                all_outputs.add(artifact)
            if index:
                self.assertEqual(stage['parentStage'], stages[index - 1]['id'])
                self.assertIn(stage['inputArtifact'], stages[index - 1]['outputs'])
        self.assertIn('gmsh/volume.msh', stages[0]['outputs'])
        self.assertIn('boundary/boundary.obj', stages[0]['outputs'])
        self.assertNotEqual('gmsh/volume.msh', stages[1]['inputArtifact'])
        self.assertIn('product/read.m3dm', stages[-1]['outputs'])
        self.assertIn('cold-reopen.json', stages[-1]['outputs'])
        self.assertEqual(stages[0]['options']['meshSizeMm'], [0.35, 0.5, 0.75])
        self.assertEqual(stages[1]['options']['previewStyle'], ['solid', 'wireframe'])
        self.assertEqual(stages[2]['options']['measurementKind'], ['surface-area'])


if __name__ == '__main__':
    unittest.main()
