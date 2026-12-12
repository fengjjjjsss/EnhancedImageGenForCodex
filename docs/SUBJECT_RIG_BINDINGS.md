# 主体骨架兼容绑定

2026-12-09。入口为 `Shared/scripts/subject_rigs.py`，唯一兼容配置为 `Shared/assets/rigs/subject_bindings.yaml`。覆盖当前17项主体，绑定的是可复用中性结构类别，不是17份已完成的角色模型。所有条目仍为candidate，未由此次配置证明ImageGen质量提高。

2026-12-11 补充：`resolve_subject_rig()` 同时返回 `detailed_rig`，指向 [Hero 共享精细骨架库](HERO_RIG_LIBRARY.md) 的 7 个 `fine_v3` 可摆姿体型模板。三套人形共享比例；冰呪龙与原初爵银龙共用一套结构，黑龙、灭尽龙和泡狐龙各有独立物种骨架。下文 `subject_bindings.yaml` 仍描述旧 `prepare-daily` / 注册动作使用的粗 FK 兼容层；精细骨架不改变旧动作适配器，也不会被旧 `prepare-composition` 静默采用。需要五指五趾、圆球头、骨盆/肘膝踝控制、三轴脊柱、龙翼开合、物种头肢差异、可选尾耳角或自由关节摆姿时，按新库入口实例化并保存实际 `.blend`/姿势/哈希。

| 主体 | 结构/动作能力 | 尚需确认或未实现 |
|---|---|---|
| 庄方宜、结城理、水月、诀、女性管理员、洛茜、夕、余、荒芜拉普兰德、新约能天使、塔露拉、W | `humanoid_ai_library_v1`；已审MIT AI Library MB-01单人FK、现有16个注册候选动作 | 主体各自比例、服装/道具、手指接触、耳角尾或光翼控制未实现；不是主体专属模型 |
| 冰呪龙、原初爵银龙、歼世灭尽龙、黑龙 | `quadruped_winged_v1`中性四足+独立双翼；历史固定冰呪龙实验模板仅作出处证据 | 物种比例、蒙皮、固定骨长动作适配及精确翼膜未验收；不得移植人形动作 |
| 泡狐龙（荒野） | `quadruped_wingless_v1`中性四足零翼，长颈尾 | 不继承双翼模板；海龙比例与鳍/绒尾特征不由中性关节自动复现；没有可调用的注册非人形动作适配器 |

非人形结构定义指向本轮构图准备实现的 `Shared/assets/rigs/neutral_topologies.yaml`。绑定查询不渲染、不自动创建该文件；构图准备器应核验并保存实际使用的结构定义和渲染参数。历史 `.blend` 路径并不表示可直接将其中两个实例任意替换成新物种。中性几何不是身份参考，不能复制其粗细、头身比、翼形到目标主体。

`template_path`是现有通用人形预制场景；`legacy_template_path`只保留兼容拓扑的历史固定双翼场景。二者均锁定SHA-256。`topology_definition_path`是通用非人形粗模类别定义。`registered_actions_supported: false`明确表示当前人形动作注册表不能用于对应非人形，不等于静止中性空间参考不可渲染。

庄方宜旧profile没有anatomy，本次根据已注册身份资料明确分类为人形，而非将所有缺少anatomy的未来主体都默认认作人类。洛茜、夕、荒芜拉普兰德的尾来自已注册appearance；其人形MB-01只有双臂双腿，不能声称已经控制尾部。新约能天使的背部光构造不是龙翼或承重附肢。

每条记录保存profile字节哈希、结构数目、适配器、限制和所需调整。profile更新、模板变化、新增主体漏绑定、已注册物种拓扑冲突均显式报错，不能静默降级成另一种骨架。身份图仍通过原资产系统读取，不复制身份库或改变原注册/审批状态。

```powershell
.venv/Scripts/python.exe Shared/scripts/subject_rigs.py list
.venv/Scripts/python.exe Shared/scripts/subject_rigs.py resolve --subject mizutsune_wilds
.venv/Scripts/python.exe Shared/scripts/subject_rigs.py validate
```

供已有工作流调用的函数：`resolve_subject_rig(root, subject_id)`、`list_subject_rigs(root)`、`validate_subject_bindings(root)`。前两者遇到过期/缺失绑定抛ValueError；最后一个返回错误列表。未新增依赖、模型或外部服务。此次五项单元测试检查全量覆盖、四足零翼隔离、缺失绑定、profile/template漂移与跨物种动作拒绝；渲染和生图证据由构图准备器及真实调用另行记录。
