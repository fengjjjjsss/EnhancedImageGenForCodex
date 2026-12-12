# Hero 姿态重定向审计 · 2026-12-12

适用范围为 fine_v3 注册库 3.2.0、Shared 结构导出和日常 ChatGPTWeb 路线。原注册、模板和历史候选保持原样。

[四类交互对照](../Shared/outputs/drafts/retarget_audit_1212/index.html) · [测量、拓扑、残差和渲染清单](../Shared/outputs/drafts/retarget_audit_1212/manifest.json) · [冰呪龙真实动作任务](../ChatGPTWeb/outputs/drafts/retarget_audit_1212_19_velkhana_bank/web_task.json)

## 追踪结果

1. `hero_rig_library.resolve_subject` 从角色注册、`hero_body_types.yaml` 和 `library_manifest.json` 解析类型、模板、可选通道和缺失肢体。多个角色可合法共享同一模板。身份差异只以已登记数据为准。
2. `registered_actions.export_action` → `humanoid_pose_retarget.yaml` → `retarget_human_pose_blender.py` 原本就用方向，没有发现全局加权融合。旧适配器直接打开体型模板，未应用角色通道，直接保存的 blend 与后续重新实例化不等价。root_lift 在导出的 JSON 中也会丢失。现在先启用角色通道，再提取归一化方向并走统一求解器。模板映射中的禁用段记录为 skipped_disabled，明确指定不存在的目标则报错。输出继续是可供 tune_fine_pose 使用的 v1 局部旋转与根偏移。
3. `instantiate_hero_rig.apply_pose` 曾允许任意骨骼写 location。即使骨段长度完全正确，关节仍可脱离父骨的登记位置。原位置路径还漏检禁用骨。并发生成同角色不同镜头曾共用一个配置名，现按输出路径隔离，返回时核对实际输入摘要。
4. `pose_retarget.py` 只在角色实例上执行局部 FK、按父到子顺序对齐方向、按末端到近端的 CCD 旋转。禁用 IK 拉伸。每次检查登记骨数、激活通道、父子拓扑、静止骨端、缩放、骨长、关节锚点与已声明的轴限。关节误差取实际骨头与父骨当前矩阵乘以登记局部连接点之间的欧氏距离，保留合法的非共点关节。骨长及锚点各自必须小于 1e-5 米。龙类继续执行脊柱和颈链完整性及角度上限。记录库版本、模板和目录摘要、姿势版本与内容摘要、附肢父节点、残差及未达目标。
5. `render_pose_structure.py` 核对实例和当前注册，`render_hero_rig_preview.py` 重新打开 blend 实测。骨架和体块均从同一姿态读取。旧体块中骨长推导下限会盖过代理半径，龙尾只画前三段，人形尾未进入连续体块，头部线球使用静止中心。现在优先读取注册代理半径，缺失时才从本体几何估算，完整启用尾链随姿态扫掠，头球跟随头骨。完整正交构图纳入体块顶点，记录实际相机变换和正交尺度。输入相机位置与目标决定方向，取景自动居中。torso 仍可有意裁切。
6. `prepare_hero_showcase.py` → ImageGen reference_inputs 准备包 → `web_task.py prepare/verify/collect`。旧实现检查了部分注册字段和附件哈希，但没有把姿势源内容绑定到求解结果，直接使用通用结构附件也可绕过 showcase。现在校验可识别的 Hero 结构附件、实际 PNG、实例、审计、当前注册和快照中的姿势源。中性与动作不可互换，多角色需要分别绑定。正背裁片须与登记清单一致。上传前执行 `web_task.py verify --task <项目相对路径>`。网页只接收图像和提示词，无法强制其内部执行 FK。此次只做结构渲染和离线任务校验。

## 姿势输入

旧 v1 继续支持 bones、locations、use_limb_ik 和 chain_validation。非零平移只允许 root 或现有 IK、POLE 控制器。旧版无审计的实例和网页结构凭据需从原 pose 重新实例化、渲染和 prepare，不能直接补签。v2 示例可保存为项目相对路径的 JSON。

```json
{
  "schema_version": 2,
  "semantic": "左侧前肢上抬",
  "rotations": {"anterior.upper.L": [24, 0, 0]},
  "contacts": {"anterior.lower.L": [0.35, -0.25, 1.15]}
}
```

- anterior / posterior 分别映射人形上肢、下肢或四足前、后肢，upper / lower / end 映射近段、远段和手足。L / R 为角色自身侧。其余通道用目标注册骨名，如 wing_root.L。不会给无翼角色补翼。semantic 仅留档，不从自然语言猜动作。
- rotations 为本地 XYZ 度数，directions 为骨架空间方向，root_translation 为根骨局部偏移。targets 和 contacts 是骨架空间米制末端骨尾软目标，后者单独记录接触语义。不同尺寸角色需设置合适的目标。旋转先给初值，再求方向与末端。禁止同骨重复方向与旋转，单肢只支持一个目标。普通链最多 32 轮，超过 5 段的长链最多 128 轮，误差超过 0.0001 米标为未达。不可达仍可保留最接近的候选姿态，不宣称接触成立。
- 使用 `hero_rig_library.py instantiate --subject <id> --pose <json> --output <blend>`，随后 `render_pose_structure.py --blend <blend> --id <shot> --output <png> --camera-position 2 -5 2 --target 0 0 1 --continuous-envelope`。两脚本位于 Shared/scripts，使用项目 .venv/Scripts/python.exe。
- 新测试运行 `.venv/Scripts/python.exe -m unittest discover -s Shared/tests -p test_pose_retarget.py`。网页门测试在 ChatGPTWeb/tests/test_web_task.py。

## 实验和证据边界

选取结城理、塔露拉、泡狐龙、黑龙。每个角色均向左上臂或左前肢近段传递本地 X 轴 24°。旧版压力组额外写入 0.18 m 的局部横移，旧版对照组移除横移，新版仅传旋转语义。相同镜头方向，按各自外包尺寸自动取景。额外横移为人工注入的失效样例，不能据此认定历史画面都发生过该错位。

| 组别 | 最大骨长误差 m | 最大父骨连接误差 m |
|---|---:|---:|
| 旧版注入平移 | 4.36e-7 | 0.18000007 |
| 旧版纯旋转 | 4.36e-7 | 9.56e-7 |
| 新版四类 | 4.36e-7 | 9.56e-7 |
| 全库 17 个不可达目标 | 4.36e-7 | 9.91e-7 |

四组纯旋转骨架与旧版对照逐像素一致。新版明确拒绝旧版非法平移。随后对全库使用 [50, -20, 30] 米的远端目标，17 个均保留残差，检查 34 张骨架与体块 PNG 的解码、尺寸、非空内容和各自翼面、肢体体块计数。塔露拉另测 forward_lunge，映射跳过右侧上臂、前臂和手。冰呪龙复用旧版侧倾滑翔姿势完成连续体块、网页准备和 verify，庄方宜实测中性路径。证据目录内 run.py、measure.py、report.py 及旧脚本快照用于复现实验，各阶段 before、control、after、all 的重新执行会覆盖该阶段草稿。

## 第二阶段修复和验证

- [活动范围](../Shared/assets/rigs/hero_motion_limits.json) 与 [约束实现](../Shared/scripts/hero_constraints.py) 共用。配置按注册拓扑和骨名选择，数值表示相对静止姿态的总旋转角上限。它们是候选工程限幅，不是生理测量。显式越界 FK 被拒绝，CCD 和方向求解会投影到允许范围，已有 Blender 轴限继续生效。配置摘要写入实例，旧实例要重新导出。规格 JSON 使用固定 CRLF 保持原注册摘要，独立检出复核了 8 套模板。
- wing.end.L/R 对应翼掌，wing_digit01.05.L 等明确末段按祖先链回溯到翼根。tail.tip 选择已启用的最后一节。分支共用运动骨时拒绝相互冲突的目标。两个或更多同平面 foot / paw 接触先以平均偏移移动根，再将骨盆投影约束到支撑凸包，最后逐肢 CCD。不同高度的支撑面会报错。
- 碰撞检测以注册代理半径的 65% 构造躯干、四肢、翼主链和尾部内部胶囊。已重叠的静止连接处留 10% 小半径的余量。目标求解有穿插时向初始姿态回退，纯旋转 v2 候选则局部收小相关附肢转角。保留调整前值、残差及未解决的碰撞对。保留 v1 精确 FK，不强改历史源。网页门拦截未解穿插、失约接触和失衡，普通软目标允许带残差。裸角色加结构附件必须可识别角色，或使用有身份绑定的完整准备包。
- [迁移工具](../ChatGPTWeb/scripts/migrate_hero_poses.py) 核对旧图与回执，生成新意图、实例、连续体块和计划，重新执行 validate-only。输出目录必须全新。仅显式 FK 可从 v1 自动迁移，不猜测 IK 或局部平移。默认不补缺段。启用 --resample-chains 时，只有包括末端、从第一段开始连续且至少两段的龙类短链才会重采样。按归一化段区间积分各轴角度增量，保留总角度分量及原值，再过整链折角校验。三维旋转不可交换，候选须复核投影。
- 网页 collect 对有 Hero 审计的任务保留结构与回收原图的对照预览、原始审计与逐区域检查项，状态保持 pending_visual_review。测试用本地夹具验证回收行为。真实网页任务仅准备和执行 verify，未发送生图请求。

### 复现迁移

在项目根用 PowerShell 运行，输出名应换成尚未使用的草稿目录。

```powershell
.venv/Scripts/python.exe ChatGPTWeb/scripts/migrate_hero_poses.py `
  --plan ChatGPTWeb/tasks/hero_rig_turnaround_showcase_20261211.yaml `
  --output ChatGPTWeb/outputs/drafts/migration_example --resample-chains
```

### 本机验证

[全库测量](../Shared/outputs/drafts/hero_constraints_1212/manifest.json) 覆盖 17 个 Hero。14 个远端压力目标均记录未达，另外三个分别执行双脚、翼尾并行、无翼长尾求解。全库最大骨长误差 3.76e-7 m，最大关节偏移 1.13e-6 m。四类均重新渲染并校验回执。

| 案例 | 结果 |
|---|---|
| [结城理双脚](../Shared/outputs/drafts/hero_constraints_1212/makoto_yuki/structure.png) | 两侧误差均低于 0.035 mm |
| [黑龙翼尾](../Shared/outputs/drafts/hero_constraints_1212/fatalis/structure.png) | 左翼掌 0.084 mm，尾端 0.096 mm |
| [泡狐龙长尾](../Shared/outputs/drafts/hero_constraints_1212/mizutsune_wilds/structure.png) | 第 26 节尾端 0.088 mm |
| [塔露拉](../Shared/outputs/drafts/hero_constraints_1212/talulah/structure.png) | 不可达目标保留残差，未启用右臂 |

[主计划](../ChatGPTWeb/outputs/drafts/migration_1212_rig_turnaround_showcase_final/manifest.json) 校验 32/32，其中 6 镜重建动作，26 镜保持中性工作流。第 6、20 镜分别重采样为 8、7 段颈链，另做[网页提交前复核](../ChatGPTWeb/outputs/drafts/constraints_1212_check/batch_manifest.json)。[四人组](../ChatGPTWeb/outputs/drafts/migration_1212_calibration_four_final/manifest.json) 和[三人组](../ChatGPTWeb/outputs/drafts/migration_1212_calibration_samples_final/manifest.json) 分别通过 4/4、3/3。三人组结城理左上臂发生碰撞修正，具体值见实例 residuals。历史草稿未被覆盖。

## 仍需区分的能力边界

- 骨盆投影是静态支撑近似，不包含动态质量、斜坡、摩擦或外力。胶囊检查不涵盖皮肤、衣物、翼膜、同链自交及环境网格。连续体块是分部扫掠代理。方向本身不能唯一恢复扭转。
- 网页只消费像素与文字。项目能核验上传准备与回收证据，不能强制外部渲染器服从每个关节，也不能识别手动绕开项目上传的内容。未把数值测试或本地回收夹具当作真实成图验收。
