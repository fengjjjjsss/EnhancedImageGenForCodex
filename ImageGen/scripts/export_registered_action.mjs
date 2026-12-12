// Local audited AI Library FK only. No packages, renderer, provider or network.
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
const input = JSON.parse(readFileSync(0, 'utf8'));
const root = new URL('../../', import.meta.url);
const enginePath = 'ImageGen/tests/experiments/humanoid_export/vendor/engine.mjs';
const licensePath = 'ImageGen/tests/experiments/humanoid_export/vendor/LICENSE';
const fixed = {
  [enginePath]: '2eb2b111eb26723709c635d1c027810a9244c60abd8ec809af9c15ee53b704fc',
  [licensePath]: '300ce7f7bc6150e0357c1720bf067ca7e83169273d8617b0a19577c9c525aaec',
};
for (const [path, expected] of Object.entries(fixed)) {
  const actual = createHash('sha256').update(readFileSync(new URL(path, root))).digest('hex');
  if (actual !== expected || input.source_hashes[path] !== expected) throw Error('Pinned source hash changed: ' + path);
}
globalThis.fetch = () => { throw Error('Network disabled in registered action exporter'); };
const { RIG } = await import(new URL(enginePath, root));
const sourcePose = RIG.POSES.find(p => p.name === input.execution.preset_name);
const body = RIG.BODIES.find(b => b.id === input.execution.body_id);
if (!sourcePose || !body || sourcePose.figures.length !== 1) throw Error('Unsupported local pose/body');
const pose = structuredClone(sourcePose);
Object.assign(pose.figures[0].rot, input.execution.rotation_overrides || {});
for (const [joint, delta] of Object.entries(input.tuning.joint_deltas)) {
  const base = pose.figures[0].rot[joint] || [0,0,0];
  pose.figures[0].rot[joint] = base.map((n,i)=>n+delta[i]);
}
const neutral = RIG.POSES.find(p => p.name === 'Rest pose');
const scene = RIG.buildScene(pose, body, null, {});
const rest = RIG.buildScene(neutral, body, null, {});
const lift = (input.execution.root_lift || 0) + input.tuning.root_lift_delta;
const xyz = (p, dz=0) => [p[0], -p[2], p[1] + dz];
const parents = {root:null,spine:'root',chest:'spine',neck:'chest',head:'neck',
  shL:'chest',shR:'chest',elL:'shL',elR:'shR',wrL:'elL',wrR:'elR',haL:'wrL',haR:'wrR',
  hipL:'root',hipR:'root',knL:'hipL',knR:'hipR',anL:'knL',anR:'knR',toL:'anL',toR:'anR'};
const mapJoints = (rig, dz) => Object.fromEntries(Object.entries(rig.P).map(([key,p])=>[key,xyz(p,dz)]));
const supports = scene.prims.filter(p=>p.k==='box').map(p=>{
  const corners = [xyz(p.min,lift),xyz(p.max,lift)];
  return {type:'box',min:[0,1,2].map(i=>Math.min(...corners.map(p=>p[i]))),max:[0,1,2].map(i=>Math.max(...corners.map(p=>p[i])))};
});
const data = {schema_version:1,action_id:input.action_id,rig_type:input.rig_type,
  rotation_convention:'Source local Euler degrees, Ry * Rz * Rx; L/R are subject sides; world mapping X,-Z,Y',
  coordinates:'Blender X,-Z,Y; world metres with ground at Z=0, not pelvis-relative',
  parents,joints:mapJoints(scene.rigs[0],lift),neutral_joints:mapJoints(rest.rigs[0],0),
  rotations:pose.figures[0].rot,effective_rotations:pose.figures[0].rot,supports,root_lift:lift,tuning:input.tuning,
  description:input.description,execution:input.execution,
  provenance:{repository:'https://github.com/opensegra/ai-library',commit:'22ba148db7e7714920b08fecd9b33aa564881915',license:'MIT',
    source_hashes:input.source_hashes,profile_path:input.profile_path,profile_sha256:input.profile_sha256,
    profile_version:input.version,upstream_pose_id:pose.id,upstream_pose_name:pose.name,
    body_id:body.id,exporter:'ImageGen/scripts/export_registered_action.mjs'},
  limitations:[...input.limitations,'Bounded Euler edits are not anatomical safety limits; no IK/physics/contact or balance verification','Registered action remains pending; no reference approval or ImageGen quality claim']};
process.stdout.write(JSON.stringify(data));
