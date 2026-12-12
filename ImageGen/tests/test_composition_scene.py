"""Real pinned FK compilation and portable brief safety, no image generation."""
import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'ImageGen/scripts'))
import reference_inputs
import composition_scene as scene


class CompositionTests(unittest.TestCase):
    def setUp(self):
        self.plan=yaml.safe_load((ROOT/'ImageGen/tasks/examples/mizuki_mizutsune_composition.yaml').read_text(encoding='utf-8'))

    def test_real_fk_and_wingless_binding(self):
        result=scene.compile_plan(ROOT,self.plan)
        self.assertEqual(result['instances'][0]['action']['action_id'],'standing_neutral')
        self.assertEqual(result['instances'][1]['binding']['wings'],0)
        self.assertNotIn('action',result['instances'][1])
        scene.validate_composition(ROOT,result,{'composition':result})
        changed=copy.deepcopy(result);changed['source_hashes']['ImageGen/scripts/render_composition_scene.py']='stale'
        with self.assertRaises(ValueError):scene.validate_composition(ROOT,changed,{'composition':changed})

    def test_incomplete_brief_invalid_space_and_unimplemented_action_rejected(self):
        cases=[]
        p=copy.deepcopy(self.plan);del p['design']['narrative'];cases.append(p)
        p=copy.deepcopy(self.plan);p['camera']['position']=p['camera']['target'];cases.append(p)
        p=copy.deepcopy(self.plan);p['instances'][0]['scale']=float('nan');cases.append(p)
        p=copy.deepcopy(self.plan);p['instances'][1]['action_id']='running';cases.append(p)
        p=copy.deepcopy(self.plan);p['instances'][1]['tuning']={'root_lift_delta':.1};cases.append(p)
        p=copy.deepcopy(self.plan);p['instances'][1]['instance_id']='mizuki_01';cases.append(p)
        for p in cases:
            with self.subTest(plan=p), self.assertRaises(ValueError):scene.compile_plan(ROOT,p)

    def test_missing_blender_cannot_silently_use_identity_only(self):
        p=copy.deepcopy(self.plan);p['request']+=' uncached safety test'
        compiled=scene.compile_plan(ROOT,p)
        with patch.object(scene,'compile_plan',return_value=compiled), patch.object(scene.subprocess,'run') as run:
            with self.assertRaisesRegex(ValueError,'do not silently skip structure'):scene.prepare_composition(ROOT,p)
            run.assert_not_called()

    def test_topology_keeps_four_feet_independent_of_wings(self):
        data=yaml.safe_load((ROOT/scene.TOPOLOGIES).read_text(encoding='utf-8'))
        for name,rig in data['rigs'].items():
            self.assertEqual(len(rig['locomotor_feet']),4)
            self.assertEqual(len(rig['wings']),0 if name=='quadruped_wingless_v1' else 2)
            self.assertEqual(set(rig['joints']),set(rig['parents']))
            for child,parent in rig['parents'].items():
                if parent:
                    self.assertIn(parent,rig['joints'])
                    self.assertNotEqual(rig['joints'][parent],rig['joints'][child])


if __name__=='__main__':unittest.main()
