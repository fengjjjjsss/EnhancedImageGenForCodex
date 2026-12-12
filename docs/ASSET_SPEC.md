# 资产规范

2026-12-09执行动作扩展：pose增加顶层difficulty（basic/intermediate/complex）；execution记录status（candidate/unsupported）、fidelity、limitations、单人体preset_name、可选rotation_overrides、root_lift和tuning_policy。candidate不改变pending／references审核状态，unsupported明确原因且不能微调绕过。每任务的tuning属于实例输入，不回写基础profile；实际effective_rotations／关节／源版本与哈希进入任务快照。细则见ImageGen/docs/REGISTERED_ACTIONS.md。

2026-12-09动作执行补充：pose profile可含execution映射，现有注册ID绑定已审查的确定性骨架适配器（adapter、preset_name、body_id、root_lift、candidate状态）。它不改变references／views／pending审核语义。list-actions可发现可执行状态，参见ImageGen/docs/REGISTERED_ACTIONS.md；动作注册、适配器可执行、参考正式批准与成图质量验收是分别记录的状态。

2026-12-09：主体profile可含`known_generation_drifts`列表，记录问题、状态、观察、建议及实验evidence路径；它是历史生成问题，不是身份不变量。三主体此项元数据更新到1.0.1，原始参考及批准集合未改。现有三职责准备器不自动把此字段写入prompt；Agent读profile后结合任务选择适用修正，若调整prompt必须保存真实最终参数。历史已生成任务保留当时1.0.0版本，不覆盖为新版本；尚未执行的旧准备包须重新准备。

路径相对项目根，不允许越界。ID 用小写字母、数字、下划线或连字符；具体以 register_asset.py 的 CLI 校验为准。registry.yaml 使用 `schema_version: 1` 和 `assets: [{id, path}]`，path 指向 profile.yaml。

三个 `_template/profile.yaml` 是完整字段模板，不能作为正式资产使用。注册只创建配置和目录；空配置必须由用户补全才适合绘图。字段存在并不证明语义完整或参考足够。

reference 项包含 `path`、`purpose`、整数 `priority`（数值越小越优先）、`approved: true`；只收经用户确认的图，不把候选图标为正式参考。每次选图还应结合用途，不能仅按优先级盲选。

character 的 immutable_traits 是身份约束；mutable_traits 明确可以改动的部分。clothing/accessories 表示默认服饰，任务覆盖时不要改变身份。default_style 为 style ID 或 null，不将 style 强制绑定角色。
style 不要求后端参数。原 backend.checkpoint/loras/parameters 已迁到 ComfyUI/config/legacy_style_backends.json；旧 profile 带此可选字段仍可读取，共享层忽略它。
pose 的左右手脚均为角色自身左右；body_direction/head_direction 描述相对镜头方向。camera/framing 描述镜头与画面位置，画面左侧请明确写“画面左侧”。原 extensions 后端预留已迁到 ComfyUI/config/legacy_pose_extensions.json，不再是 Shared 必填字段；未来通用几何/骨架资产用中立格式记录，执行参数由对应路线管理。

首次导入：先注册 ID → 填 profile → 将自己拥有且确认的图复制到对应 references 子目录 → 增加带用途与优先级的 references → 校验。不要在未提供图片时填虚假引用。

用户明确审核候选结果后，先复制到 outputs/approved；仅在另有明确“加入某角色参考库”的指令时，才复制到角色 approved 并更新引用。记录批准对象、时间与用户说明。

## 通用库扩展（2026-12-08）

新通用姿势/画风用 `status: pending|ready`。pending 表示参考未齐；ready 必须有正式参考。旧角色配置无 status 字段仍兼容，不自动迁移。
姿势 `views` 各项包含 view_id、azimuth_degrees、elevation_degrees、roll_degrees、framing、status、references（顶层正式引用路径列表）；default_view_id 必须指向其中一项。同一姿势的动作字段不随镜头改变。ready 姿势不得含 pending 视图。
通用库正式 references 还要求 provenance 映射包含 source_url、author、license、license_url、checked_at、license_status: verified。用户自有作品也记录真实来源和授权说明；无作者信息请如实写明，不能臆造。
候选来源保存在 source_candidates 或 docs/REFERENCE_SOURCES.yaml；候选图片的 approved 为 false，不放进顶层 references。候选许可核实和用户画面审核是两件事。待核实许可不下载。完整规则和首次缺失快照见 STARTER_LIBRARIES.md。


I-V0.2新增结构使用 Shared/assets/structures/registry.yaml 和 <type>/<structure_id>/profile.yaml。字段及审批约定见 ImageGen/docs/REFERENCE_INPUTS_I_V02.md 与 Shared/assets/structures/README.md；reference_images 是批准参考，candidates是未批准实验素材。新style analysis_version:2要求linework/shading/palette/proportions/texture/edges/detail_distribution/composition/lighting/negative_features，palette与negative_features为非空字符串列表；旧style不强制新增字段。
