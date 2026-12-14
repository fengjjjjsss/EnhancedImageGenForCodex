# 日常工作流：Codex 准备，ChatGPT 最终渲染

多张独立镜头默认使用 [批量准备、网页交接和回收](BATCH.md)。保留下文逐镜结构、完整附件与视觉审核要求。

已有 .blend 的多镜头优先[单进程导出](BLENDER_BATCH.md)。同聊同角色首镜全量回收并目视核验后，按[同聊复用](BATCH.md#减少同聊上传)记录 verified_anchor 和 uploaded_numbers，默认使用 handoff --cards 试一镜，只省略内容和职责完全一致的角色图。每镜结构图照常上传，发现漂移立即停用。

这是本工程的当前默认，用户无需每次重述后端。用户称网页绘图终端为 ImageGen2.6；它通过正常登录的 ChatGPT 网页使用，实际底层版本仅按网页公开可见证据记录。`GPT-*` 聊天模型、High/中等推理档位不是绘图版本证明。未显示版本则记录“未验证”，明确显示不匹配时告知用户，不擅自声称已用指定版本。

## 分工

| 工作 | 负责方与工程产物 |
|---|---|
| 需求和美术设计 | Codex 从用户要求补全镜头、空间层次、叙事、光色和画风，区分用户要求与自行设计 |
| Hero / Style | Codex 检索规范注册库、别名和身份组，保持外观、服装、比例、解剖；画风不替换身份 |
| Pose / 骨架 / 建模 | Codex 检索兼容 rig 与动作，复用已有模型；按需用现有 FK/Blender 修改和导出，保存源场景、实际参数及快照 |
| Composition | Codex 调整实例位置、相机、透视、前后关系与画幅，导出局部姿势与整体构图参考 |
| 最终画面 | ChatGPT 网页按上传参考和 Codex 组织的提示词生成材质、光照、背景和完整插画；仍是生成式重绘，无法保证硬骨架锁定 |
| 检查与回收 | Codex 下载原图，核对格式/尺寸/哈希，检查身份、姿态、构图与拓扑偏差，记录用户反馈；结果默认候选 |

Codex 负责结构工作不代表任意建模/骨架能力都已实现。人形和四足独立双翼必须用兼容的各自实现；已有能力、粗 FK、文字意图和未实现项分别记录。当前不新建通用编辑器、自动 IK/接触求解或自动质量打分。

## 1. Codex 先准备

1. 读 Shared/RESOURCE_MAP.json、主体别名及相应 profile，选择本次身份组与画风，查看真实参考。
2. 检索 `ImageGen/scripts/reference_inputs.py list-actions`、`Shared/scripts/subject_rigs.py list`、`Shared/scripts/hero_rig_library.py list` 与 `Shared/scripts/three_layer_rigs.py list`，检查物种兼容和已实现控制。需要十指、五趾、可选尾耳角、缺失肢体抑制或自由 FK/IK 摆姿时，使用 [Hero 共享精细骨架库](../../docs/HERO_RIG_LIBRARY.md) 的实例化入口；需要真实蒙皮身体并避免服装、头发、尾巴和身体被合并时，使用 [Hero 三层模型系统](../../docs/THREE_LAYER_MODEL_SYSTEM.md) 的 `L1_RIG / L2_BODY / L3_IDENTITY`。不要把旧中立粗模或仅有槽位的身份层说成已完成角色模型。
3. 有兼容日常预设用 prepare-daily；无预设按 [构图工作流](../../ImageGen/docs/COMPOSITION_WORKFLOW.md) 组织完整 brief / plan，用 prepare-composition；专属场景按 [SCENE_TASKS](../../ImageGen/docs/SCENE_TASKS.md) 用 prepare-scene。均是本地参考准备，不调用内置 ImageGen。
4. 已有模型优先复用；结构变化才调整和导出，命中缓存不重建。无兼容模型时由 Codex 在已授权的本地 Blender 能力内建立候选并保存源文件；遇未实现能力明确说明，不静默用纯提示词代替。
5. 查看局部姿势和整体结构图并 validate。身份、画风、局部姿势、构图逐图编号；保留主体实例到图号的映射。只有用户明确要求无结构或普通视觉编辑，才采用相应轻量入口。
6. 读取 [STRUCTURE_AND_ANATOMY_QA](STRUCTURE_AND_ANATOMY_QA.md) 和 `ChatGPTWeb/assets/hero_generation_contracts.yaml`。准备器必须写入肢体计数、五指规则、物种比例、服装轮廓上限和已知用户漂移。中性骨架只能声明骨长与拓扑参考；没有逐图姿势结构时明确记录 `text_only_neutral_skeleton`。

   龙类的躯干/颈部高风险动作必须完整覆盖目标链并通过 `chain_validation`。黑龙 7 段脊柱、8 段颈骨，泡狐龙 10 段脊柱、8 段颈骨缺一段即阻止实例化。结构图应同时显示半透明躯干/头部体块；网页重跑必须上传该体块参考，不能只给细碎骨架线。

示例：复用当前预设，不启动最终生图。`--action` 和 `--adjustments` 按具体需求添加；首次结构调整可能需要显式 Blender 路径。

```powershell
$dailyPrepared = & .venv/Scripts/python.exe ImageGen/scripts/reference_inputs.py prepare-daily --preset ImageGen/tasks/presets/makoto_velkhana_actions_v03.yaml --request "结城理与冰呪龙平静对视，保留中立动作与当前机位，日系半厚涂" --allow-candidates | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw 'Daily preparation failed' }
$dailyBundle = Join-Path $dailyPrepared.directory 'reference_bundle.json'
& .venv/Scripts/python.exe ImageGen/scripts/reference_inputs.py validate $dailyBundle
if ($LASTEXITCODE -ne 0) { throw 'Reference validation failed' }
& .venv/Scripts/python.exe ChatGPTWeb/scripts/web_task.py prepare --prepared $dailyBundle --run daily_scene_001
```

源准备包和缓存继续使用原准备器的位置，避免复制资产库；网页最终原图和逐轮回执归 `ChatGPTWeb/outputs/drafts/<run>/`。web_task.json 保存本次 workflow.json 快照，包含 Codex/网页分工与用户期望的渲染器名称；这不是已经生成或已经核实模型版本。

## 2. 网页作为最终渲染终端

读 [chatgpt-imagegen](../../.agents/skills/chatgpt-imagegen/SKILL.md) 和当前浏览器文档。复用“绘图工程 ChatGPT Imagegen”项目；按 [会话模式](SESSION_MODES.md) 仅使用 `batch` / `ephemeral`。默认 `batch`，同批图片优先复用本工程创建并登记的绘图对话，只有上下文过长或明显干扰才拆到少数几个对话，不每张图新建。对照实验、一次性测试和临时独立任务用 `ephemeral`，新建并登记。两种模式均不依赖历史聊天永久记住身份。

批处理按 packet 实际附件顺序，其他任务按 web_task.inputs 的图号经文件选择器上传实际图片，确认完成后发完整 prompt。不能上传 `.blend` 路径字符串充当姿势图，也不把动作设计完全交给网页猜测。网页只接收实际导出的视觉参考；源场景/参数仍由 Codex 持有。保存确切发送文本及可见模型/入口证据，不读账号存储或使用后台接口。

必要时使用独立正面/背面单视图裁片，不把三列三视图设定板整体上传。画面涉及背面衣摆或披风时，缺少隔离背面裁片应阻止该 shot 准备。

等待本轮生成完成，排除输入附件及旧图。优先公开 pageAssets，匹配不到则用当前支持的 downloadMedia 或可见下载按钮；不使用旧 CDP fallback、截图交付或额外权限设置。遇认证、额度、错误停在当前路线并记录，不隐式换后端。

## 3. 下载、检查与回收

```powershell
.venv/Scripts/python.exe ChatGPTWeb/scripts/web_task.py collect --task ChatGPTWeb/outputs/drafts/daily_scene_001/web_task.json --image '<工具实际返回的原图路径>' --turn pic_01 --prompt '<本次确切发送的prompt.txt>'
```

检查完整下载的身份、服装、颜色、比例、四肢/独立双翼/尾巴、动作投影、机位、遮挡、画幅和风格。原始下载字节进入 originals；后处理另存，不覆盖。记录实际观察与用户评价，不自动晋升 Hero 或参考库。

区域质量门与文件校验分开：人形逐手确认五指和腕肘关系，逐腿确认髋膝踝方向；龙类逐侧确认四肢、双翼和单尾；服装确认没有新增悬浮布片。手部和附肢在全景中较小时，从最终原图另裁局部复核。

DeepSeek 后端下，原图先作为磁盘证据保留，不直接批量塞进模型上下文。使用共享工具生成审核预览：

```powershell
.\.venv\Scripts\python.exe Shared/scripts/postprocess.py review `
  ChatGPTWeb/outputs/drafts/<run>/originals/<turn>.png `
  --output Shared/outputs/drafts/codex_reviews/<run>_<turn>.jpg `
  --cell-size 768 --max-bytes 350000
```

查看该预览并记录结论；需要检查面部、手部或局部纹样时，再裁出小区域另存预览。禁止在 `exec`/code mode 中用 `view_image(...)+image(...)` 回传原图。若已返回 413，保留 `web_task.json`、prompt、原图和轮次回执，新开对话从磁盘继续。

本地归档是主要持久化载体。`ephemeral` 全部轮次的提示词、实际参考图、原图、回收凭据及校验结果均本地保存并重读校验成功后，才自动通过正常网页删除本工程创建并登记的确切对话。生成、下载、回收或校验失败均保留现场。完整删除边界与最小登记见 [SESSION_MODES](SESSION_MODES.md)；`collect` 本身不删除对话，也不单独证明满足删除条件。

## 4. 修改循环

| 用户修改 | 下一步 |
|---|---|
| 角色位置、相机、身体朝向、关节动作、骨长/比例或模型几何 | Codex 修改源场景，实际重导出并 validate，新建 web run 保存新的结构输入；可在原聊天明确上传新版并声明旧结构被替代。另记上轮 run/turn 关系，不改历史回执 |
| 光照、天空、材质、画风或非结构细节 | 同聊明确限定修改，保留原参考职责；使用同 run 的新 turn 和 `--parent pic_01` 回收 |
| 身份/服装组切换或新角色 | Codex 重新解析注册组并准备新 bundle，检查实例图号，不能让网页自由猜造新身份；新注册或正式更新的 Hero 还必须完成人物三视图，有常驻武器时同时完成人物绑定武器参考 |

结构新 run 的 source bundle、图片和 prompt 都是新快照，旧文件保持不可变。当前 collect 的 --parent 仅支持同 run；跨 run 关系写入本地 group_state/evidence，不伪造同 run parent。视觉修改也可能带来结构漂移，发现后回到 Codex 阶段，不能声称编辑保证像素不变。

## 当前证据

已实测 Grey-G 单项目、单组五参考上传与原图回收，见 [Grey-G 报告](../tests/results/GREY_G_REPORT.md)；此前同聊语义编辑见 [最小验收](../tests/results/REPORT.md)。本次只接入日常分工与离线准备链，没有追加真实生图，也没有新增模型控制能力。

## Hero 注册交付门槛

人物三视图与武器参考是新注册或正式更新 Hero 的固定交付内容。三视图至少包含正面、角色自身左侧 90 度侧面和 180 度背面；有常驻武器、法器或召唤器时必须另有人物绑定武器参考，且不创建独立武器资产。角色明确无武器时记录 `weapon_not_applicable`。两类结果均为 `candidate / Needs Review`，分别交由用户审核。完整规范见 [角色注册三视图规范](../../docs/CHARACTER_REGISTRATION_REFERENCE.md)，新对话通过 `NEW_CHAT_START.md` 与 `workflow.json` 恢复本约束。


## 2026-12-10 按需求选择完整流程或轻量微调（用户最新约定）

根据改动规模选择流程，不再每次强制完整准备。追求整体质量的大型改动，以及动作、机位、几何和构图重做，使用完整的结构准备与网页最终渲染流程；已有图的细节修正、局部外观微调默认直接使用内置 image_gen.imagegen 编辑，携带原图与必要参考，不重新建模、不重新跑整套prepare/网页流程。用户明确指定路线时服从用户。本条是用户授权的按任务分流，不是失败后的自动跨后端回退。轻量编辑仍须保留原图，另存修订图及实际提示词/输入/引擎记录，保持候选状态。
