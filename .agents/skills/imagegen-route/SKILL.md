---
name: imagegen-route
description: codex生图强化的纯 ImageGen 路线；参考图生成、局部编辑与非生成式辅助。禁止调用 ComfyUI。
---

# ImageGen 独立路线 I-V0.2／三维参考实验（质量验收仍有未通过项）

仅 ImageGen 负责生成式操作。不得调用 ComfyUI 或加载扩散模型、LoRA、IP-Adapter、ControlNet；失败只记录，不跨路线回退。Python/Blender 仅作非生成式辅助。用户选择此 Skill 即选择 ImageGen。

项目根为 `Path(SKILL.md).resolve().parents[3]`（含 assets、templates、scripts），即从 Skill 所在目录往上三级。执行命令时使用项目根为工作目录；Windows 优先 `.venv/Scripts/python.exe`。

## 日常任务必须先做的决策（优先于下文历史实验入口）

简单需求不是省略工作流的理由。用户只说“同框／画一张”时，Agent自主补全构图、动作、镜头、景深层次、环境、光色、画风和叙事，并记录哪些来自用户、哪些是自行构思；只有身份不清或明确要求冲突才询问。先检索注册主体／身份组、画风和已注册动作，以及`Shared/scripts/subject_rigs.py list`的兼容配置。不因未指定动作跳过结构，也不能未经检查断言没有骨架。

新图的单／多主体场景优先：已有兼容日常预设用prepare-daily；无该主体组合预设时，按`ImageGen/docs/COMPOSITION_WORKFLOW.md`由Agent写完整brief，使用`reference_inputs.py prepare-composition --plan ... --blender ... --allow-candidates`。此轮用户已授权中性结构候选实验，不能将候选提升为正式资产。初次构建后保存daily_preset.yaml，随后复用缓存／模板；不每次重建模型。执行过的FK、只作文字意图的动作、未实现的控制必须分别说明。人形AI Library与项目自制四足零翼／双翼粗模不能混用；非人形目前只实现中性拓扑及整体变换。

调用内置ImageGen前必须有validate通过的本次bundle，并逐张查看实际图片；完整prompt／参考图列表直接来自tool_arguments。普通编辑／明确无结构任务继续既有编辑入口。只有用户明确要求文字基线／跳过结构时才能仅用身份＋文字；工具缺失或物种不支持则记录具体blocked和可继续部分，不能静默降级为纯提示词。旧task_record create可建记录，但不替代新场景准备。完成报告附简短复用收据：主体组、实际动作、空间参考路径、调用参与的固定开源版本、未执行项。提到开源名称不算运行了对应能力。

Agent仍能绕开本地脚本直接调用内置工具，因此本条是项目调用约定，不是引擎层权限拦截或已证明的跨Agent遵从保证。

## 资产与任务

读取 `docs/ASSET_SPEC.md` 和相关 `registry.yaml`，只加载本次选中的 profile 与必要图片。新资产先用 `Shared/scripts/register_asset.py --help` 获取真实命令，再填写模板；用户提供并确认的图方可加入 references。注册不会制造正式参考图。

通用库条目 `status: pending` 表示正式参考未齐，不得报成已完成；用户可选择仅用文字约束进行绘图，并在记录中说明。姿势动作与 `views` 镜头分别读取，选 `default_view_id` 或本次用户指定视图，从顶层 references 中只选该视图路径。candidates 是未审核素材，不能作为已批准的正式引用。素材来源许可与缺失快照见 `docs/STARTER_LIBRARIES.md`，仅在导入/补图时读取。

区分生成与编辑，确定 character_id/style_id/pose_id、用途、构图、输出数量、规格、保留内容和可改内容。未知身份约束先询问，不创造用户已有角色；非关键参数可采用明确记录的默认值。读取 `ImageGen/WORKFLOW.md` 及本次对应的 ImageGen/workflows 文件。

用 `ImageGen/scripts/task_record.py create --request ...` 建立 UUID 任务记录。记录所选资产 ID/版本、原始需求、每张参考的 path/purpose、实际完整提示词、调用参数、输出及处理操作。字段见 `templates/generation_record.yaml`。无本地文件的会话图片引用写 `source: conversation`、`image_number`、`purpose`、`path: null`、`note`（说明无法本地归档及复现限制），不可捏造路径；此类引用不能直接注册正式库。数量较多时逐张调用并记录；失败后停止自动重试，向用户报告并等待进一步指令。

## I-V0.2 主体／画风／结构输入

先读 `ImageGen/docs/REFERENCE_INPUTS_I_V02.md`。结构库为 `Shared/assets/structures/`，旧pose库继续保留。主体只决定身份/外观/物种/肢体数量，画风只决定美术表现，结构只决定动作/相机/透视/基础布局。用户明确要求优先；冲突按维度分工，不按整张参考盲排。画风composition不覆盖结构；不兼容解剖先确认。

用 `ImageGen/scripts/reference_inputs.py prepare --subject ID --style ID --structure ID --request "实际需求"` 生成完整prompt、逐图职责/哈希、真实referenced_image_paths与prepared记录。默认仅批准图；`--allow-candidates`只为明确授权的画风/结构候选实验，不自动批准，不替代主体身份；`--allow-text-style`不计完整三图；`--structure-text-only`只作无结构图动作基线。validate复核后仍须逐张查看并由会话真实调用内置工具，prepare绝不是生成。

唯一模板 `ImageGen/prompt_template.md` 由脚本实际读取。原source_purpose保留审计，不作为当前角色职责，避免旧混合用途污染。以bundle图序为工具输入顺序；不拿新结构图当身份图，也不拿风格图当动作图。禁止自动回退其他路线。人工记录模板 `ImageGen/templates/manual_review.yaml`。

当前画风与结构候选仍未自动批准。2026-12-09用户恢复分阶段实测：I-V0.2有13次真实调用，人形参考形式3次、非人形三维4次、双主体3次，分别见ImageGen/tests/results/i_v02_20261209/REPORT.md及ImageGen/tests/experiments下对应*_trials/REPORT.md。二维五腿和人物腿偏长均未全面修复；三维少量四足正确样本不代表拓扑硬约束。先读当前报告和主体known_generation_drifts再选输入，不把历史I-V0.1或prepared当本轮成果。

## 图片输入与调用

下述内置工具调用约定适用于 ImageGen 路线。

先读当前环境官方 imagegen Skill（从会话可用技能目录定位），以实际工具 schema 为准。只用内置工具；本项目不允许付费 API 回退。
当前会话已暴露 `image_gen.imagegen`：`prompt`、`transparent_background`、`referenced_image_paths`、`num_last_images_to_include`。
本地参考/编辑目标先 `view_image` 检查；所有目标有本地路径时传 `referenced_image_paths` 的绝对路径列表。含无本地路径的会话图片时，仅使用能够包含全部目标的最小 `num_last_images_to_include`（最多 5）；两个参数不可同时传。无法包含全部目标时请用户重新附图。无参考的新图省略这两个参数。
为每张输入标清序号与职责：身份图只借身份，姿势图不继承身份，画风图不继承服装，编辑原图是修改目标。提示词里的路径不是输入机制。
独立多图输入优先。仅当当前工具确有兼容限制时，用 `prepare_references.py` 做带编号及用途清单的联系表，先查看再实际传图。不要默认合图。
工具参数可能变化，以上是 2026-12-08 的会话观察，不是自建 API 契约。缺失工具时标记 blocked 并报告，不模拟成功。

按 `ImageGen/prompt_template.md` 组织可读指令。编辑先说明只改哪里、其余哪些不变；人物左右是角色自身左右，画面左右独立标注。输出尺寸、格式与数量是目标要求，除非 schema 支持，不作为虚构工具参数。精确尺寸可后处理，但应记录缩放或填充并保留原图；不声称原生工具保证严格姿态或逐像素局部锁定。

## 结果、失败与审核

工具返回后只按实际响应处理。若提供本地输出路径，复制到 `ImageGen/outputs/drafts/<task_id>/raw/`；若只有 data URL，解码返回内容到该目录；不可假定下载路径或伪造文件。可使用标准库保存真实返回内容。保留原始内容；后处理存 sibling `processed/`。以 `view_image` 检查输出，并核对角色/左右方向/风格/透明通道/实际尺寸。
记录实际引擎 `image_gen.imagegen`，未知 seed/model/steps 为 null。响应中只有内联图而不能落盘时记录限制，状态不能标为 saved。失败保存错误与当时状态。`task_record.py validate` 检查记录后再提交结果。
完成不代表用户审核。默认 `user_confirmed: false`。用户明确指定结果并确认后，可复制到 `ImageGen/outputs/approved/<task_id>/` 并填写 reviewed_at/approval_note。若用户明确要求提升为正式角色参考，再复制到该角色 approved，修改 references 和用途/priority/approved；不覆盖原始文件，执行资产校验。普通生成指令不授权自动提升。

## 已授权的代码修图

用户已明确将代码处理加入本项目工作流。在本项目已授权的图像和修改范围内，镜像、裁切、拼接等确定性像素操作可以使用 Pillow，无需就相同授权反复确认；此授权不覆盖其他工程或未指定图像。新绘制、补画缺失内容与语义重绘仍默认使用 ImageGen。前述“只用内置工具”针对生成引擎，不排除这里的本地确定性处理。

局部代码处理先查看原图并按原像素坐标圈定选区或掩膜，明确左右是画面左右还是角色自身左右。保留原图，输出另存 `processed/`，不覆盖。镜像只翻转已有像素的朝向，不会自动修复原本错误的指骨、关节或手指数量。局部镜像入口为 `Shared/scripts/postprocess.py mirror-region INPUT OUTPUT --box X0 Y0 X1 Y1`；可用 `--axis-top X --axis-bottom X` 指定倾斜镜像轴以衔接手腕，`--feather N` 控制边缘融合（默认2）。参数含义与边界以 CLI `--help` 为准。

记录真实引擎 `Pillow`、源图、选区/掩膜、轴、融合参数及处理结果；纯代码任务的 prompt 保存实际处理指令，不能声称调用了 ImageGen。保存源图为 raw、处理结果为 processed，状态可以从 running 直接到 saved；generated 仍只用于真实生图返回。用无损 PNG 保存并逐像素比较选区外内容，只有实际检查通过才声明区域外未变。放大检查手腕衔接、拇指侧与小拇指，再提交整图和必要局部预览。失败如实记录，不盲目回到整图重绘。

## 主体形态／服装选择

主体支持可选 `--subject-set`；先读 Shared/docs/SUBJECT_REFERENCE_SETS.md，选择一个reference_set，不把全套不同服装/形态一起输入。共享resolve_subject会记录所选组而不改变原身份配置。Velkhana是四足独立双翼，不可套用人类或wyvern结构；Makoto的武器、耳机、Persona和背景光翼不是固定身份或身体。当前注册可用图按本次自主筛选委托登记，approval注明非用户逐图审核；此委托不扩大到以后新图，也不授予版权再利用许可。

## Agent可移植入口与实验范围

已注册动作先用`reference_inputs.py list-actions`读取difficulty／可执行状态／限制／tunable_joints，再用`prepare-daily --preset ImageGen/tasks/presets/makoto_velkhana_actions_v03.yaml --action human_01=running`选择。21项中16个静态FK候选、5个unsupported，详见`ImageGen/docs/REGISTERED_ACTIONS.md`及`docs/ACTION_CAPABILITIES.md`。生产微调用现有--adjustments中的实例tuning（joint_deltas、root_lift_delta），相对版本化基础动作计算，不累计或静默截断；记录实际参数并查看渲染。候选不自动批准，动作／镜头分开；不保证接触、平衡或ImageGen遵从。手指／武器／双人摔投与非人形迁移未实现；无显示效果的末端旋转明确拒绝。旧v02绑定已过期，保留历史收据，使用v03重新准备。

日常优先复用标准身份组、预制骨架和场景；不每次重建模型。prepare-daily无调整直接复用图，需要时调整实例／相机／已注册动作并缓存。旧neutral模板仅支持整体变换；v03支持上述有界动作微调。身份图仍作为真实图片输入，用户无需重复提供。超出模板能力明确说明，不能只改提示词就宣称骨架执行。

多主体整体场景任务走现有`ImageGen/scripts/reference_inputs.py prepare-scene --task 相对项目任务YAML --allow-candidates`，格式与可执行示例见`ImageGen/docs/SCENE_TASKS.md`。它从已注册身份组解析图号与版本，绑定独立instance_id，并检查场景图／快照哈希；用同一validate子命令校验schema3 bundle。逐张查看后仍需真实调用内置工具，prepared不算生图；结果继续按现有UUID记录与审核流程归档。场景模式暂不附独立画风资产，也不验证相机数值或骨架物理。无需再为每项实验写prepare脚本。

当前累计31次真实生成；用户认为最近人物腿长可接受。前文23次及相关失败是早期实测历史，当前状态以docs/NEXT_STAGE_RESULTS.md和profile反馈为准。工程推进优先统一可复用入口及归档，暂停连续留白／姿势微调；本次prepare-scene改动没有新生图，不宣称质量增强。
按需读docs/AGENT_WORKFLOW.md与当前实验manifest。ImageGen/tests/experiments中的Blender脚本、JSON和渲染是最小实验收据，不是Shared正式库或通用适配器。使用它们时检查来源、哈希、物种与比例；模型不必遵从其骨骼和相机。Shared轻量适配器仅在重复实验证实收益后开发。主体known_generation_drifts不自动并入准备器prompt，适用时显式补充并保存真实最终实参。
