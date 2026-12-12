# Agent 绘图工作流入口

新对话从 [NEW_CHAT_START](../ChatGPTWeb/docs/NEW_CHAT_START.md) 恢复上下文。项目三个默认 Skill 入口均要求完整执行至用户请求的终点，不依赖旧聊天变量；只有明确要求准备/检查或存在具体阻塞时才停在中间阶段。

ChatGPTWeb 会话只保留 [`batch` / `ephemeral`](../ChatGPTWeb/docs/SESSION_MODES.md)。默认 batch，优先复用本工程创建并登记的少数绘图对话；对照实验、一次性测试和临时独立任务用 ephemeral，新建并登记，全部本地归档与校验成功后才自动删除该确切对话，失败保留现场。只管理本工程绘图对话，不操作用户其他普通聊天。

**当前日常默认（2026-12-10）：Codex 负责建模、骨架姿势、相机与构图，ChatGPT 网页 ImageGen（用户称 ImageGen2.6）负责最终渲染。** 直接执行 [Codex→ChatGPT 日常工作流](../ChatGPTWeb/docs/DAILY_WORKFLOW.md)，无需每次重新确认后端。保持 Hero/Style/Pose/Composition、源场景、参考图及回收记录；内置 ImageGen/ComfyUI 仅在用户明确指定时选择。下文“未指定先问”是历史约定，由本条覆盖；实际底层绘图版本只按正常网页可见证据记录。

2026-12-10 新增独立 ChatGPT Web 后端：用户指定网页生图时读 [.agents/skills/chatgpt-web-route](../.agents/skills/chatgpt-web-route/SKILL.md) 与 [ChatGPTWeb](../ChatGPTWeb/README.md)，复用下文的参考准备逻辑，不调用内置 ImageGen；通过正常登录网页上传与下载，输出归 ChatGPTWeb/outputs。下文 ImageGen/ComfyUI 规则继续适用于原有后端，不自动换路线。实际验收见 [Web 测试报告](../ChatGPTWeb/tests/results/REPORT.md)。

2026-12-10 虚黑城双龙任务：歼世灭尽龙与黑龙已有两套专属候选骨架、用户部分认可的 v2 战斗起点及两项 v3 风格／动作探索。复用入口、用户反馈和实际偏差见 [双龙调整与复用记录](../ImageGen/tasks/fatalis_ruiner_schrade_20261209/dedicated_rigs_v1/REUSE.md)。候选预设 `ImageGen/tasks/presets/fatalis_ruiner_battle_v2.yaml` 已实测不重新渲染的 prepare-daily 复用；本预设的通用关节微调和新机位导出未验收。两项 v3 各真实 ImageGen 一次，仍有姿态漂移，不晋升正式身份锚点。

2026-12-09 Hero 批量注册：新增14个主体的数量、版本和参考组见[注册汇总](HERO_REGISTRATION_20261209.md)。名称检索先查 assets/characters/aliases.yaml，将中英文与别名映射到ID，再沿用现有主体导出与参考输入命令。

2026-12-09当前日常动作入口：先list-actions读取分级、支持状态、局限和可微调节点；prepare-daily使用makoto_velkhana_actions_v03.yaml，再以--action或实例adjustments选择动作与tuning。16个粗FK候选、5项unsupported；微调按基础动作重新计算并记录实际值，不能累计、越界或冒充接触／物理求解。步骤与例子见ImageGen/docs/REGISTERED_ACTIONS.md。下文首批5项／v02路径均为历史接入状态。

最新工程入口：多主体任务使用[SCENE_TASKS](../ImageGen/docs/SCENE_TASKS.md)及现成YAML示例，通过现有reference_inputs的prepare-scene／validate准备；不再复制实验专用prepare脚本。它已接入注册身份、实例图号映射、场景／快照哈希与UUID记录；真实调用和候选审核保持原流程，暂未统一结果归档命令。31次生成是此前质量证据，本工程改动没有新生图。

本项目提供可复用工作流，不是独立绘图软件。Agent不需要私有记忆：从本文件、AGENTS.md、所选路线Skill及真实资产注册表读取上下文。

1. 日常默认 ChatGPT Web 最终渲染；用户明确指定内置 ImageGen 或 ComfyUI 时选择对应路线。各路线不自动串联、回退。
2. 读取Shared/RESOURCE_MAP.json，按主体／物种／画风／动作／相机／空间布局拆解需求。可用`rg`搜索各registry及profile的name、tags、appearance、anatomy等；候选命中后读取实际profile和图片，不能仅按名称断言可用。
3. 主体先选择形态或服装reference_set，再选择身份图；保持immutable_traits，临时服装、动作和背景不成为身份。参考登记approved与本次生成结果获用户批准是不同事实。许可证verified也不是开放再分发授权。
4. ImageGen沿用reference_inputs准备／validate与真实内置工具；ComfyUI沿用已有标准HTTP客户端和本路线API图。prepare或JSON文件不是生成。图像路径必须进入真实图片参数／上传机制。
5. 多参考按身份、风格、结构分别标明图号和职责。多主体需要每实例身份与画面位置映射；没有实现的能力如实说明，不能凭新增字段宣称控制成立。三维图片和深度图均为视觉参考，不是骨骼硬约束。
6. 逐图检查真实输入，保存完整prompt、参数、引用哈希、版本及返回原图；根据生成结果判断身份、服装、色彩、风格、动作、比例、相机、拓扑与整体质量。原图／后处理分开。用户反馈高于Agent初步观察。
7. 生成默认候选。没有明确批准不得进入正式参考库，更不能用最新结果自动替换原始锚点。发生失败先保存，禁止隐式换引擎或自动重提。

读取主体profile中的`known_generation_drifts`及其evidence，区分已观察、用户反馈和未确认修复。当前准备器不自动把这些元数据并入提示；如任务相关，由Agent显式组织并保存最终实参。不要把历史失败写成身份特征，也不要重写旧结果的资产版本。

现有工具已覆盖注册、审核、版本、联系表、确定性后处理和后端调用，不重建平行系统。实验不证明收益时，不开发适配器。

当前质量状态见docs/NEXT_STAGE_RESULTS.md及ImageGen/tests/experiments/interaction_followup/REPORT.md：累计31次真实生成，最新简单互动有可用样本，稳定控制仍未证明；用户认为最近人物腿长可接受。I-V0.2及人形depth报告是历史对照，不当成最新阻塞。实验输出不是正式资产；具体路径由对应manifest定位。

外部代码来源和许可见docs/OSS_RESEARCH.md及实验provenance。Blender路径为`C:/Program Files/Blender Foundation/Blender 4.5/blender.exe`，已验证4.5.10 LTS；此路径是当前机器观察，不是跨机器硬编码要求。新机器应检测本机路径。新增大模型、共享服务环境变更和外部付费API仍须人工批准。

## 2026-12-10 Hero 共享精细骨架库

17 个 Hero 已使用项目自制 Blender `fine_v3` 骨架：3 套人形各 151 骨；冰呪龙与原初爵银龙共用 214 骨模板，黑龙 230 骨，歼世灭尽龙 214 骨，泡狐龙 179 骨。人形加入可传递动作的骨盆/肩/肘/腕/髋/膝/踝关节控制、五段 XYZ 三维脊柱、圆球头代理、五指各三段、五趾各两段和十段可选尾；龙类加入各自独立或按用户指定的共用解剖签名。有翼龙每侧有 4 根五节长翼指、两节拇指及可带动子链的翼关节；黑龙为长后肢短前肢，灭尽龙四足厚重，泡狐龙为无翼 10 段主干、8 段颈和 26 段尾。

入口见 [Hero 共享精细骨架库](HERO_RIG_LIBRARY.md)。权威分配为 `Shared/assets/rigs/hero_body_types.yaml`，生成模板与哈希为 `Shared/assets/rigs/library/library_manifest.json`。塔露拉的右臂在实例化时关闭，其他角色按已登记特征开启尾巴、耳、角等通道；不得把共享模板的存在当成角色身份或物种解剖已批准。

现有 `prepare-daily` / 16 个注册动作仍使用历史 `humanoid_ai_library_v1` 粗 FK；新库已接入 `subject_rigs.resolve_subject_rig()['detailed_rig']`，但旧 `prepare-composition` 不会静默改用新骨架。需要手部、足趾、圆球头、物种化龙翼或自由关节构图时，先用 `hero_rig_library.py instantiate` 生成实例，再在 Blender 修改并导出。`make_all_hero_skeleton_gallery.py` 会同时生成 17 个 Hero 总览与局部关节/头翼/主干近景；自动场景渲染器对新库的接入仍是未实现项。

### 三层模型基座

用户要求从“只有骨架”升级为避免生图比例与部位融合的三层模型：[三层 Hero 模型系统](THREE_LAYER_MODEL_SYSTEM.md)。`L1_RIG` 保存 MPFB2/Rigify 或 Scales 主/尾骨架；`L2_BODY` 保存每个共享体型一份中性连续身体；`L3_IDENTITY` 只保存角色头发、服装、尾翼、耳角、武器等独立附件。任何身份对象都不得 Join 到身体或彼此合并。

当前已生成并重载验证 3 套 MPFB2/Rigify 人形和 3 套 Blender Studio Scales CC-BY 派生龙类基座，覆盖全部 17 个 Hero 的共享体型映射。无翼海龙是从龙体按翼骨权重删除翼几何的候选派生，不是完整解剖修复。具体 Hero 的 `L3_IDENTITY` 服装/发型网格仍需继续制作；不得把当前“槽位和锚点已配置”说成 17 套成品模型。

另有一套不作为默认替换项的独立外部龙类结构来源，入口为 `Shared/scripts/external_hero_dragons.py`，来源和许可见 [外部龙类模型来源](EXTERNAL_DRAGON_MODEL_SOURCES.md)。五条龙分配五套不同骨数的来源结构；通过 `subject_rigs.resolve_subject_rig()['external_dragon']` 读取。它们仍为候选归一化基座，不取代原三层库，也不代表物种解剖或 Hero 身份已批准。

# 日常准备补充（2026-12-09）

已注册身份与预制姿势优先走`ImageGen/scripts/reference_inputs.py prepare-daily`，见`ImageGen/docs/DAILY_PRESETS.md`。无调整复用已有图；按明确布局参数从固定模板导出并缓存。用户无需重复提供身份图，Agent仍须将其作为真实图片输入。当前只能变换整体实例和相机，尚未实现任意关节动作；不能把固定中性几何叫作完整标准骨架。候选与人工批准不变。
# 已注册动作入口补充（2026-12-09）

使用reference_inputs.py list-actions发现已注册动作支持状态，再用prepare-daily --preset ImageGen/tasks/presets/makoto_velkhana_actions.yaml --action human_01=running准备。首批5种人形动作驱动预制部件，镜头独立、缓存复用；具体命令／边界见ImageGen/docs/REGISTERED_ACTIONS.md。未映射动作与非人形明确拒绝，保持pending与人工审核。下方旧“无关节动作”说明只适用于旧neutral模板。

## 角色注册标准参考补充（2026-12-10）

用户明确要求：注册环节应依据搜集资料制作标准干净三视图。按[注册三视图流程](CHARACTER_REGISTRATION_REFERENCE.md)完成来源分组、正侧背制作、官方对照及三面一致性审核；生成候选不自动晋升，未知背面细节不能冒充官方事实。已有主体没有这项产物时应记录缺口，不能将素材搜集完成等同于标准参考完成。

Hero 注册与正式更新的交付门槛固定为：人物三视图 + 条件武器参考。三视图必须包含正面、角色自身左侧 90 度侧面、180 度背面。角色有常驻武器、法器或召唤器时，必须在同一注册批次中提供人物绑定武器参考；武器只绑定人物，不建立独立武器资产，不混用不同版本，来源必须可追溯。明确无武器时记录 `weapon_not_applicable`，不得虚构。准备包、身份参考或资料搜集数量均不能替代上述实际交付。该约束由 `AGENTS.md`、`ChatGPTWeb/docs/NEW_CHAT_START.md`、`ChatGPTWeb/workflow.json` 和所选路线 Skill 在新对话中恢复。


## 2026-12-10 按需求选择完整流程或轻量微调（用户最新约定）

根据改动规模选择流程，不再每次强制完整准备。追求整体质量的大型改动，以及动作、机位、几何和构图重做，使用完整的结构准备与网页最终渲染流程；已有图的细节修正、局部外观微调默认直接使用内置 image_gen.imagegen 编辑，携带原图与必要参考，不重新建模、不重新跑整套prepare/网页流程。用户明确指定路线时服从用户。本条是用户授权的按任务分流，不是失败后的自动跨后端回退。轻量编辑仍须保留原图，另存修订图及实际提示词/输入/引擎记录，保持候选状态。

## 2026-12-11 结构与解剖质量门

Hero 生图涉及手部、动态腿、兽类附肢、物种比例或复杂服装轮廓时，按 [ChatGPTWeb 结构质量门](../ChatGPTWeb/docs/STRUCTURE_AND_ANATOMY_QA.md) 执行。准备器从 `ChatGPTWeb/assets/hero_generation_contracts.yaml` 自动注入肢体/手指计数、黑龙短前肢、泡狐龙紧凑短腿等主体约束、服装边界和用户反馈漂移。

中性 `fine_v3` 骨架只提供骨长、骨链拓扑和附肢数量，不能被称为逐图动作锁定。没有姿势专用结构时必须记录 `text_only_neutral_skeleton`。背面衣摆、披风开衩和转身轮廓使用单独正面/背面裁片，不重新上传三列设定板。强风不增加衣片数量。收集原图后必须做手、腿、附肢和衣摆区域复核，文件完整性检查不等于视觉通过。

龙类高风险动作如果要弯折脊柱或颈部，姿势 JSON 必须显式覆盖完整目标链。当前校验要求黑龙 7 段脊柱、8 段颈骨，泡狐龙 10 段脊柱、8 段颈骨全部进入 `chain_validation` 范围；缺段、单关节突折或总转角超限时由 `instantiate_hero_rig.py` 拒绝实例化。结构图还应显示半透明体块包络，避免网页只从细碎骨架线猜测胸腹腔。泡狐龙注册库 3.1.0 已缩短躯干与颈链并增大头部，结果仍须重新视觉验收。
