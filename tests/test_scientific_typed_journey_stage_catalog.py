"""The desktop stage catalog must be an ordered artifact handoff contract."""
import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / 'schemas/scientific-typed-stage-actions.v1.json'


class TypedStageCatalogTests(unittest.TestCase):
    def test_next_stage_consumes_a_declared_parent_output(self):
        catalog = json.loads(CATALOG.read_text(encoding='utf-8'))
        self.assertEqual(catalog['schemaVersion'], 1)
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


if __name__ == '__main__':
    unittest.main()
