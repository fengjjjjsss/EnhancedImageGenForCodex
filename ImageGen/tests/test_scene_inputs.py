"""Scene contract tests: identity leakage, stale bindings and evidence changes."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import unittest
import yaml
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'ImageGen/tests'))
import test_reference_inputs as fixtures
from reference_inputs import build_scene_bundle, validate_bundle, save_bundle
from asset_lib import load_yaml
from PIL import Image


class SceneInputTests(unittest.TestCase):
    save_profile = fixtures.ReferenceInputTests.save_profile
    profile = fixtures.ReferenceInputTests.profile
    set_reference = fixtures.ReferenceInputTests.set_reference

    def setUp(self):
        fixtures.ReferenceInputTests.setUp(self)
        self.snapshot = self.root/'scene.json'
        self.snapshot.write_text(json.dumps({'instances': [{'instance_id': 'first', 'subject_id': 'subject'}, {'instance_id': 'second', 'subject_id': 'subject'}], 'camera': {'projection': 'synthetic test fixture'}}), encoding='utf-8')
        image=self.root/'scene.png';Image.new('RGB',(16,12),'yellow').save(image)
        digest=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
        self.task={'schema_version':1,'request':'Two placements of one identity, with independent poses',
            'subject_instances':[{'instance_id':'first','subject_id':'subject','position':'left, waving'}, {'instance_id':'second','subject_id':'subject','position':'right, arms down'}],
            'scene_reference':{'path':'scene.png','sha256':digest(image),'approved':False,'provenance':{'license_status':'project_created','license':'project synthetic fixture'},
                'snapshot':{'path':'scene.json','sha256':digest(self.snapshot)}}}

    def scene(self):return build_scene_bundle(self.root,self.task,allow_candidates=True)

    def test_shared_identity_deduplicates_images_and_keeps_instance_mapping(self):
        b=self.scene();self.assertEqual(len(b['references']),2)
        self.assertEqual([s['reference_image_numbers'] for s in b['subject_instances']],[[1],[1]])
        self.assertTrue(validate_bundle(self.root,b))
        directory,path=save_bundle(self.root,b);r=load_yaml(path)
        self.assertEqual(r['subject_instances'],b['subject_instances'])
        self.assertEqual(r['status'],'prepared');self.assertIsNone(r['engine']);self.assertFalse(r['user_confirmed'])
        self.assertTrue(validate_bundle(self.root,json.loads((directory/'reference_bundle.json').read_text(encoding='utf-8'))))

    def test_scene_requires_explicit_candidate_opt_in(self):
        with self.assertRaisesRegex(ValueError,'allow-candidates'):build_scene_bundle(self.root,self.task)
        self.task['scene_reference']['approved']=True
        with self.assertRaises(ValueError):self.scene()

    def test_scene_registered_style_keeps_roles_and_rejects_version_drift(self):
        self.task['style_id']='style'
        bundle=self.scene()
        self.assertEqual([r['role'] for r in bundle['references']],['subject','style','structure'])
        self.assertEqual(bundle['style_id'],'style')
        self.assertIn('style:style',bundle['asset_versions'])
        profile=self.profile('style');profile['version']='9.0.0';self.save_profile('style',profile)
        with self.assertRaises(ValueError):validate_bundle(self.root,bundle)

    def test_scene_style_cannot_duplicate_identity_image(self):
        self.task['style_id']='style'
        profile=self.profile('style');profile['references']=self.profile('subject')['references'];self.save_profile('style',profile)
        with self.assertRaisesRegex(ValueError,'duplicates'):self.scene()

    def test_scene_rejects_swapped_duplicate_or_missing_bindings(self):
        for change in ['swap','duplicate','missing']:
            task=copy.deepcopy(self.task)
            if change=='swap':task['subject_instances'][1]['subject_id']='unregistered'
            if change=='duplicate':task['subject_instances'][1]['instance_id']='first'
            if change=='missing':task['subject_instances'].pop()
            with self.subTest(change=change),self.assertRaises(ValueError):build_scene_bundle(self.root,task,allow_candidates=True)

    def test_scene_rejects_unregistered_reference_subset(self):
        self.task['subject_instances'][0]['reference_paths']=['scene.png']
        with self.assertRaisesRegex(ValueError,'approved images'):self.scene()

    def test_scene_revalidates_profile_version_image_and_snapshot(self):
        for change in ['version','image','snapshot','prompt','mapping']:
            with self.subTest(change=change):
                b=self.scene()
                if change=='version':
                    p=self.profile('subject');p['version']='1.0.1';self.save_profile('subject',p)
                elif change=='image':Image.new('RGB',(16,12),'purple').save(self.root/'scene.png')
                elif change=='snapshot':self.snapshot.write_text('{}',encoding='utf-8')
                elif change=='prompt':b['tool_arguments']['prompt']+=' altered'
                else:b['subject_instances'][1]['reference_image_numbers']=[2]
                with self.assertRaises(ValueError):validate_bundle(self.root,b)
                if change=='version':p['version']='1.0.0';self.save_profile('subject',p)
                elif change=='image':Image.new('RGB',(16,12),'yellow').save(self.root/'scene.png')
                elif change=='snapshot':self.snapshot.write_text(json.dumps({'instances':[{'instance_id':'first','subject_id':'subject'},{'instance_id':'second','subject_id':'subject'}],'camera':{'projection':'synthetic test fixture'}}),encoding='utf-8')

    def test_scene_paths_cannot_escape_project(self):
        self.task['scene_reference']['path']='../outside.png'
        with self.assertRaises(ValueError):self.scene()

    def pose_ref(self):
        path=self.root/'pose.png';Image.new('RGB',(20,14),'cyan').save(path)
        return {'path':'pose.png','sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
                'instance_id':'first','purpose':'raised left forelimb, separate wing root',
                'approved':False,'provenance':{'license_status':'project_created'}}

    def test_instance_pose_reference_has_structure_role_and_keeps_layout_last(self):
        self.task['pose_references']=[self.pose_ref()]
        self.task['style_id']='style'
        b=self.scene();self.assertTrue(validate_bundle(self.root,b))
        self.assertEqual([r['role'] for r in b['references']],['subject','structure','style','structure'])
        self.assertEqual(b['references'][1]['instance_id'],'first')
        self.assertEqual(b['references'][-1]['path'],'scene.png')
        Image.new('RGB',(20,14),'pink').save(self.root/'pose.png')
        with self.assertRaisesRegex(ValueError,'hash changed'):validate_bundle(self.root,b)

    def test_pose_reference_rejects_unbound_unattributed_duplicate_and_escape(self):
        for change in ['binding','license','duplicate','escape']:
            pose=self.pose_ref()
            if change=='binding':pose['instance_id']='unknown'
            elif change=='license':pose['provenance']['license_status']='unknown'
            elif change=='duplicate':
                pose.update(path='scene.png',sha256=self.task['scene_reference']['sha256'])
            else:pose['path']='../outside.png'
            self.task['pose_references']=[pose]
            with self.subTest(change=change),self.assertRaises(ValueError):self.scene()

    def test_distinct_subjects_keep_separate_reference_numbers(self):
        from register_asset import register
        folder=register(self.root,'character','other','Other identity')
        image=folder/'references/other.png';Image.new('RGB',(12,8),'orange').save(image)
        p=copy.deepcopy(self.profile('subject'));p.update(id='other',name='Other identity')
        p['references'][0]['path']=image.relative_to(self.root).as_posix()
        (folder/'profile.yaml').write_text(yaml.safe_dump(p),encoding='utf-8')
        self.task['subject_instances'][1]['subject_id']='other'
        snapshot=json.loads(self.snapshot.read_text());snapshot['instances'][1]['subject_id']='other'
        self.snapshot.write_text(json.dumps(snapshot),encoding='utf-8')
        self.task['scene_reference']['snapshot']['sha256']=hashlib.sha256(self.snapshot.read_bytes()).hexdigest()
        b=self.scene();self.assertEqual([s['reference_image_numbers'] for s in b['subject_instances']],[[1],[2]])
        self.assertEqual(set(b['asset_versions']),{'character:subject','character:other'})
        # Identical pixels under two registered IDs must not silently merge identities.
        image.write_bytes((self.paths['subject']/'references/test.png').read_bytes())
        with self.assertRaisesRegex(ValueError,'different subjects'):self.scene()


if __name__=='__main__':unittest.main()
