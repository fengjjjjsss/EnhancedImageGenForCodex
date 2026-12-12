# Hero 共享精细骨架库

## 结论

2026-12-10 后续已将“只有骨架/刚性素体”升级为三层模型系统：MPFB2/Rigify 人形和 Blender Studio Scales 龙类提供真实 `L2_BODY`，原有精细骨架作为 `L1_RIG` 经验与可选摆姿参考，角色外观进入独立 `L3_IDENTITY`。入口见 [Hero 三层模型系统](THREE_LAYER_MODEL_SYSTEM.md)。本页余下内容仍准确描述独立精细骨架库，但不再视作最终身体模型。

17 个已注册 Hero 现使用 8 套项目自制 `fine_v3` Blender 骨架。3.2.0 新增结城理校准骨架，其余人形仍使用三套共享比例。冰呪龙与原初爵银龙按用户要求共用一套骨架，黑龙、歼世灭尽龙和泡狐龙各自使用独立的物种骨架。

所有模板状态均为 `candidate_unapproved`。它们用于构图和姿势空间参考，不等于角色模型、身份锚点、生产蒙皮、物种解剖验收或最终图像质量保证。

| 体型模板 | Hero | 骨数 |
|---|---|---:|
| `humanoid_adult_slim_feminine_v1` | 庄方宜、诀、女性管理员、夕、荒芜拉普兰德、新约能天使、塔露拉、W | 151 |
| `humanoid_young_slim_masculine_v1` | 余 | 151 |
| `humanoid_makoto_yuki_v1` | 结城理 | 151 |
| `humanoid_petite_youth_v1` | 洛茜、水月 | 151 |
| `dragon_velkhana_malzeno_v1` | 冰呪龙、原初爵银龙 | 214 |
| `dragon_fatalis_v1` | 黑龙 | 230 |
| `dragon_nergigante_v1` | 歼世灭尽龙 | 214 |
| `dragon_mizutsune_v1` | 泡狐龙（荒野） | 179 |

权威分配位于 `Shared/assets/rigs/hero_body_types.yaml`；生成模板和哈希位于 `Shared/assets/rigs/library/library_manifest.json`。

## 骨架内容

人形模板 `fine_v3` 包含：

- 骨盆轮廓、四段脊柱加胸椎、三段颈、圆球头部代理、颌、双眼、眉、上下眼睑、脸颊、嘴角、鼻和舌控制。
- `spine.01` 至 `spine.04` 与 `chest` 均使用 XYZ Euler，允许俯仰、侧弯和沿身体轴的扭转组合。
- `CONTROL_JOINTS` 中标记髋根、肩、肘、腕、膝和踝；这些关节骨实际位于相应子链的父级位置，旋转会把动作传给后续骨链，不是纯展示标记。
- 锁骨、上臂、上臂扭转、前臂、前臂扭转、手掌骨与十指各三段骨链。
- 大腿、大腿扭转、小腿、小腿扭转、足、足趾平台与五趾各两段骨链。
- 可选手尾十段、双耳三段、双角三段、头侧鳍三段和光环通道。
- 手腕、足踝 IK 目标、极向目标和可配置的 `use_limb_ik` 驱动。

四套龙类模板均使用独立物种参数和骨骼签名：

- `dragon_velkhana_malzeno_v1`：冰呪龙与原初爵银龙共用；7 段脊柱、7 段颈、20 段尾、修长四足、每侧 4 根五节翼指。
- `dragon_fatalis_v1`：长后肢、低短前肢、8 段长颈、21 段尾、更宽的头吻与三组角链、加长翅膀。2026-12-11 用户确认旧模板前肢链仍过长后，库版本升至 3.0.1：前肢长度比例降到后肢的约 0.56，附着高度下移且厚度降低。
- `dragon_nergigante_v1`：胸肩与前臂更厚、四足共同承重、13 枚背棘、6 段颈、四组前向头角。
- `dragon_mizutsune_v1`：无翼、短腿、10 段主干、8 段颈、26 段尾、窄长狐样吻部和双侧三层头鳍。2026-12-11 用户确认长躯干、长颈和小头问题后，库版本升至 3.1.0：`body_length` 从 3.20 缩短到 2.85，`neck_length` 从 1.15 缩短到 0.88，并适度增大头骨与吻部；其他六套模板字节不变。

有翼模板每侧包含翼根、翼上段、翼前臂、翼腕、翼掌、两节拇指和 4 根五节翼指。翼根/翼肘/翼前臂/翼腕控制骨会实际带动后续子链，便于调整展开、半收和折叠姿势。每足有三或四趾，每趾两节加爪；四腿均有 IK。

每个模板还带分段刚性素体代理，使用 Armature modifier 驱动，仅用于查看姿势和构图。它不是角色网格，也没有生产级平滑蒙皮、衣摆、头发、羽膜或肌肉变形。

## 使用

列出和校验：

```powershell
.venv/Scripts/python.exe Shared/scripts/hero_rig_library.py list
.venv/Scripts/python.exe Shared/scripts/hero_rig_library.py validate
.venv/Scripts/python.exe Shared/scripts/hero_rig_library.py resolve --subject makoto_yuki
```

生成全部 17 个 Hero 的纯骨架预览（身份参考 + 彩色骨链，不显示外部成品网格）：

```powershell
.venv/Scripts/python.exe Shared/scripts/make_all_hero_skeleton_gallery.py
```

该命令同时输出 17 张单人骨架、4 张汇总图及 `hero_joint_detail_fine_v3.jpg` 局部近景。局部图覆盖人体五指/五趾/骨盆/三轴脊柱/圆球头面部控制，以及龙骨、四指五节翼链、黑龙头肢比例、灭尽龙重肢和泡狐龙多关节主干。

输出目录为 `Shared/outputs/drafts/hero_rig_library/preview/hero_skeletons/`。每张单人预览左侧为注册身份参考，右侧为骨架和该 Hero 启用的可选骨链；塔露拉按实例规则隐藏右臂。

从共享体型模板生成一个 Hero 实例：

```powershell
.venv/Scripts/python.exe Shared/scripts/hero_rig_library.py instantiate `
  --subject makoto_yuki `
  --output Shared/outputs/drafts/hero_rig_library/instances/makoto_yuki.blend `
  --pose Shared/assets/rigs/examples/relaxed_three_quarter_pose.json `
  --blender "C:/Program Files/Blender Foundation/Blender 4.5/blender.exe"
```

打开实例 `.blend` 后进入 Pose Mode：

1. `CORE_BODY`：躯干、颈、头、颌。
2. `CORE_ARM_L/R`、`CORE_LEG_L/R`：四肢和末端骨链。
3. `CONTROL_FACE`：眉、眼睑、脸颊、嘴角、鼻和舌控制。
4. `CONTROL_JOINTS`：髋根、肩、肘、腕、膝、踝以及龙的翼关节。
5. `OPTIONAL_TAIL/EARS/HORNS/HEAD_FIN/HALO`：只对声明了对应特征的 Hero 可见。
6. `CONTROL_IK`：默认隐藏。将 Armature 自定义属性 `use_limb_ik` 设为 `True`，再显示该骨集合，即可移动手腕/足踝或四足龙爪目标和极向目标。
7. `DISABLED_ANATOMY`：角色固有缺失肢体，例如塔露拉的右臂。

IK 是摆姿便利，不是接触、穿模、重心或碰撞求解。FK 始终可直接使用；IK 驱动需要正常启用项目本地 `.blend` 的自动执行。

## Pose JSON

示例见 `Shared/assets/rigs/examples/relaxed_three_quarter_pose.json`：

```json
{
  "schema_version": 1,
  "bones": {
    "upper_arm.L": [0.0, 0.0, -24.0],
    "forearm.L": [-24.0, 0.0, 0.0]
  },
  "locations": {
    "root": [0.0, 0.0, 0.0]
  },
  "use_limb_ik": false
}
```

角度单位为度，转换后写入 Pose Bone 的局部 XYZ Euler。`locations` 使用 Blender 骨骼局部坐标。实例化会另存 `.instance.json`，记录输入模板哈希、输出哈希、启用的可选通道、禁用的固有缺失肢体、实际姿势和未实现边界。

有翼龙和泡狐龙的脊柱或颈链一旦有非零局部旋转，实例化会自动要求覆盖被修改的整条链，并检查局部旋转、单关节折角和总转角。Pose JSON 可用 `chain_validation` 指定更严的上限。实测角度和相对 rest 的转角差会写入 `.instance.json`。

结构交接可用 `render_pose_structure.py --show-body-envelope`，在彩色骨链外显示经同一 Armature 驱动的半透明躯干和头部体块。该体块只帮助网页理解胸腹腔，仍是视觉参考，不是 ControlNet。

三个样本用 `--continuous-envelope --resolution 1200 --resolution-y 850` 导出由当前姿势驱动的连续躯干、颈、尾根、四肢包络和有翼龙膜面。取景使用相机投影范围，`--envelope-framing torso` 可另导躯干近景。黑龙、泡狐龙、结城理的分段代理也已重建并验证实际蒙皮位移，其他模板下次构建时使用修正后的绑定。

3.2.0 的 Blender 测量保留了黑龙前后肢链长比约 0.56，以及泡狐龙颈链与躯干链长比约 0.37。结城理专属模板将髋高由 0.91 m 调至 0.87 m，大腿加小腿链由 0.798 m 调至 0.758 m。该调整是根据用户反馈和候选三视图做的初校，独立三层基座仍解析到清瘦少年体型。三个样本的准备入口为 `ChatGPTWeb/tasks/hero_calibration_samples_20261211.yaml`。

龙翼示例见 `Shared/assets/rigs/examples/dragon_wing_fold_pose.json`。它同时调整左右翼根、翼肘、翼前臂、翼腕和四根翼指，用于验证半收/折叠状态。可直接将路径传给 `hero_rig_library.py instantiate --pose ...`，再按构图继续修改单侧或单个翼指。局部近景图最后一排保存了黑龙展开起点与该示例折叠状态的实际对照。

## 历史人形动作迁入 fine_v3

历史 `humanoid_ai_library_v1` 动作不通过合并 Armature 使用。`Shared/scripts/retarget_human_pose.py` 读取实际导出关节位置，将每段源骨方向迁移到对应 fine_v3 骨链；目标骨长、五指、脊柱和可选肢链保持不变。

```powershell
.venv/Scripts/python.exe Shared/scripts/retarget_human_pose.py `
  --subject lappland_the_decadenza `
  --action forward_lunge `
  --output-pose Shared/outputs/drafts/hero_pose_retarget_20261211/example/pose.json `
  --output-blend Shared/outputs/drafts/hero_pose_retarget_20261211/example/instance.blend `
  --output-receipt Shared/outputs/drafts/hero_pose_retarget_20261211/example/receipt.json `
  --blender "C:/Program Files/Blender Foundation/Blender 4.5/blender.exe"
```

映射表为 `Shared/assets/rigs/humanoid_pose_retarget.yaml`。需要对细骨架做明确增量时使用 `tune_fine_pose.py`，再通过 `hero_rig_library.py instantiate --pose` 生成最终实例。结构参考使用 `render_pose_structure.py` 按 shot 相机方向渲染。

非人形物种没有通用动作重定向：黑龙、原初爵银龙和泡狐龙直接驱动各自的前后肢、脊柱、颈、翼指和尾链，源姿势只保存为候选 Pose JSON。

## 角色例外

- 塔露拉使用女性修长骨架，但实例化时关闭完整右臂链和右臂代理，保留空袖身份约束；不把共享骨架的双臂拓扑误报为角色身体事实。
- 庄方宜、夕、洛茜、荒芜拉普兰德、塔露拉启用共享尾链。庄方宜的麒麟尾依据注册三视图侧面和背面启用；共享尾链控制附着位置和弯曲，鳞片、毛簇和衣摆外观仍由身份参考决定。
- 能天使的光环是可选展示通道，不把背部羽翼状光构造成承重翼。
- 史莱姆触手、气泡、人格面具和武器不自动成为额外身体肢链。武器/手持物只使用手部姿势和空间关系。

## 与旧动作链路的关系

`prepare-daily` 和现有 16 个注册动作继续使用固定的 `humanoid_ai_library_v1` 粗 FK 部件；它们已实测且历史回执不可改写。新的精细骨架库已通过 `subject_rigs.resolve_subject_rig()['detailed_rig']` 暴露，适合直接 Blender 构图、关节微调和新的结构导出。

现有 `prepare-composition` 不会静默切换到新骨架。要求使用精细骨架的任务应先用 `hero_rig_library.py instantiate` 生成实例并完成构图；在未接入新的自动场景渲染器前，不声称旧 `prepare-composition` 已获得手指、足趾或 IK 控制。

## 实际验证

Blender 4.5.10 LTS 已重新加载并验证全部 7 个模板：

- 7/7 模板可加载，姿势测试目标骨骼矩阵全部发生变化。
- 7/7 模板的每套 4 个 IK 约束均可由 `use_limb_ik` 在 0 和 1 之间切换。
- 关节父链验证确认旋转肘控制会实际带动前臂，旋转翼肘控制会实际带动翼上段。
- 有翼模板的测试姿势同时改变翼根、翼上段、翼前臂、翼腕和内外翼指。
- 可选通道和 `DISABLED_ANATOMY` 默认隐藏。
- 实例验证覆盖全部 17 个 Hero，包括独臂角色和五条不同龙类映射。
- 本轮未调用生图后端；骨架验证不产生最终图像或身份批准。

机器可读记录见 [verification.json](../Shared/tests/results/hero_rig_library/verification.json)。

## 2026-12-12 角色姿态重定向

新版姿势语义、旧凭据迁移与实测见 [Hero 姿态重定向审计](HERO_POSE_RETARGET_AUDIT.md)。
