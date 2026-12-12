# codex生图强化 V0.1

## 2026-12-10 ChatGPTWeb 会话管理简化
仅保留 `batch` 和 `ephemeral`，具体执行见 `ChatGPTWeb/docs/SESSION_MODES.md`。默认 `batch`，同批连续生成、修图、角色差分和项目插画优先复用本工程创建并登记的少数绘图对话，不每张图新建；上下文过长或明显干扰时允许少量拆分。对照实验、一次性测试和临时独立任务用 `ephemeral`：新建并登记，全部提示词、实际参考图、原图、回收凭据与校验结果本地保存并复核成功后才自动删除该确切对话；生成、下载、回收或校验失败均保留现场。删除仅限本工程创建并登记的 ephemeral 对话，不操作用户其他普通聊天。以本地归档为主要持久化载体，不建立复杂会话生命周期系统。本约定覆盖旧文档中“新任务新聊天/每组独立对话”的默认规则。

## 2026-12-10 日常默认分工（所有新对话均适用）
用户已将 ChatGPT 网页（用户称 ImageGen2.6）指定为日常最终渲染终端，默认走 chatgpt-imagegen / chatgpt-web-route，不重复询问后端。Codex 继续负责需求拆解、Hero/Style/Pose/Composition、建模、骨架/FK姿势、相机、构图、参考导出、提示词、审核和原图回收；ChatGPT 负责按参考生成最终画面及同聊视觉修改。几何/姿态/机位变更回到 Codex 修改源场景并重新导出，不以网页重画代替结构工作。入口 ChatGPTWeb/docs/DAILY_WORKFLOW.md，约定快照 ChatGPTWeb/workflow.json。模型版本仅记录正常网页可见证据，不能把用户称呼或聊天模型控件当成已验证的底层绘图版本。用户明确指定内置 ImageGen 或 ComfyUI 时仍走原路线；禁止失败自动切换。

## 2026-12-10 DeepSeek 请求体防爆（图片审核硬约束）

已实测定位：在 Codex code mode/`exec` 中批量执行 `view_image(...)` 再 `image(...)`，会把每张原图的 data URL 作为 6–7 MB 工具输出写进历史；连续两三次后，下一轮发往 `https://api.deepseek.com/responses` 的请求体超过网关限制并返回 413。该错误发生在模型推理前，不能用重试解决。

- 禁止在 `exec`、`mcp__cua_repl` 或任何 code-mode 脚本中调用 `view_image(...)+image(...)` 回传图片。禁止一次循环回传多张原图。
- 模型审核图片前，先用共享工具生成体积受限的 JPEG 预览，再把该预览交给直接图片查看工具：

```powershell
.\.venv\Scripts\python.exe Shared/scripts/postprocess.py review `
  <一张或多张实际图片> --output Shared/outputs/drafts/codex_reviews/<唯一名称>.jpg `
  --columns 2 --cell-size 768 --max-bytes 350000
```

- 默认每个模型回合最多看 2 张审核预览；面部、手部或服装细节先裁小区域后再生成单独预览。原始生成图、参考图仍按原路径保存和校验，审核预览不是交付物。
- 命令和检索必须限制回传量：优先使用 `rg -m`、`Select-Object -First`、`Get-Content -TotalCount`，排除 `outputs`、`.cache`、session 日志、注册搜集的大 JSON 和二进制文件。
- 若本轮即将加入超过 1 MB 的工具输出，或已经出现 413，停止继续堆上下文；把当前状态写入紧凑 manifest，新开对话并从该 manifest/磁盘产物恢复。
- 不通过修改 Codex 全局配置、会话 JSONL 或 DeepSeek key 规避问题；防护属于工作流和共享图片工具。

## 2026-12-10 ChatGPT Web 后端授权补充
用户明确授权调研、安装并测试正常登录 ChatGPT 网页生图后端。新增独立 ChatGPTWeb/ 路线，入口 `.agents/skills/chatgpt-web-route/SKILL.md`；复用共享 Hero/Style/Pose/Composition 及既有准备器，不改原有后端行为。该路线不受下文“ImageGen 只用内置工具”的实现约束，但不得使用私有 API、读取/复制凭据、绕过限制、关闭安全保护或切换付费 API。输出仅到 ChatGPTWeb/outputs；保留原图、逐轮 prompt 和来源记录，仍全部候选。未另指定后端时使用上述日常网页默认，不重复询问；不自动失败回退。

本项目使用 Codex 编排结构工作，默认由正常登录的 ChatGPT 网页完成最终渲染；内置 ImageGen 和 ComfyUI 保留为显式选择，不开发 Agent Runtime，不使用额外付费 API。
绘图、参考资产注册与审核任务先读 `.agents/skills/enhanced-imagegen/SKILL.md`。任意新对话调用 enhanced-imagegen、chatgpt-web-route 或 chatgpt-imagegen，均从 ChatGPTWeb/docs/NEW_CHAT_START.md 恢复完整流程；用户要求成图时必须执行到真实原图下载/回收，不能只交准备文件。
正式库只收用户确认的参考；生成结果先放 `outputs/drafts`，原图与后处理分开保存。
资产参考路径一律相对项目根，角色、画风、姿势独立。禁止把提示词中的文件路径当成图片输入。
Python 使用 `.venv/Scripts/python.exe`；验证命令见 README。不得改官方 Skill、用户全局配置或其他工程。
如生图工具不可用，保留准备文件与失败记录，不切换付费 API、不声称成功。

V0.2a 用户已授权在 E:/AI/ 部署共享 ComfyUI 并下载 docs/V02A_MODEL_MANIFEST.json 的七个文件，其他 agent 可通过标准 API/普通 Python 客户端复用。E:/AI/ 是本次明确授权的部署目录；不因此扩大到其他工程或全局配置。实际版本、入口与已测范围见 docs/V02A_DEPLOYMENT.md。新增大型模型仍须先列大小、用途、许可和空间需求，等待确认。节点/权重存在不等于对应管线已验收。


# 原有两后端规则（仅适用于用户明确选择该后端）
用户可以明确指定 Codex 内置 ImageGen 或 ComfyUI；分别读 `.agents/skills/imagegen-route/SKILL.md` 或 `.agents/skills/comfyui-route/SKILL.md`。未另指定时仍使用当前日常网页默认；“ImageGen2.6／Chat 中 ImageGen”不是内置工具选择。禁止自动跨路线调用或失败回退。ImageGen 只用内置生成工具；ComfyUI 只用本地服务生成，不能依赖 ImageGen 参考或编辑。
共享工具唯一实现为 Shared/scripts；assets 和公共任务 YAML 保留项目根规范路径（Shared/RESOURCE_MAP.json），不复制资产库。新输出必须写到所选路线 outputs；根 outputs/experiments 为保留的历史证据。旧 scripts 仅兼容转发。
ComfyUI 专属模型参数/LoRA/采样/节点图归 ComfyUI；ImageGen 提示词和参考组织归 ImageGen。两路线各维护 ROADMAP、CHANGELOG、tests/results/REPORT.md。测试实际生成，不以接口存在宣称通过。
上述只迁移与验证是早期阶段；当前可执行用户授权的日常完整绘图流程，结果仍等待人工验收。


I-V0.2当前授权：推进纯ImageGen三类参考输入、10种画风配置和Shared结构参考库；不调用ComfyUI、不开发Blender绑定或自动评估。用户本轮安排先构建，注册新人物/怪物后再做真实生图矩阵；不得宣称未执行的控制提升已通过。


## 2026-12-09 当前阶段授权（覆盖此前仅构建/不做Blender实验的限制）
用户恢复面向Agent的绘图工作流开发，依次进行真实ImageGen验收、AI Library人形最小导出、Blender自绘四足独立双翼原型、多主体构图。先实测再适配，不建通用编辑器/绑骨/图生3D/自动评估。已允许使用已审MIT纯FK实现并保留许可来源；未授权新增大模型、付费API、共享服务环境改写或许可不明资产。Blender已安装4.5.10 LTS，项目实验输出仍在ImageGen。用户指出结城理腿略长，冰呪龙多腿修复留到三维阶段；二维不再追加修复重试。所有结果候选，不自动晋升身份锚点。当前入口docs/AGENT_WORKFLOW.md，阶段实际证据以manifest与原图为准。


## 2026-12-10 按需求选择完整流程或轻量微调（用户最新约定）

根据改动规模选择流程，不再每次强制完整准备。追求整体质量的大型改动，以及动作、机位、几何和构图重做，使用完整的结构准备与网页最终渲染流程；已有图的细节修正、局部外观微调默认直接使用内置 image_gen.imagegen 编辑，携带原图与必要参考，不重新建模、不重新跑整套prepare/网页流程。用户明确指定路线时服从用户。本条是用户授权的按任务分流，不是失败后的自动跨后端回退。轻量编辑仍须保留原图，另存修订图及实际提示词/输入/引擎记录，保持候选状态。

## 2026-12-10 Hero 注册交付硬约束（所有新对话生效）

每个新注册或正式更新的 Hero 都必须把“干净人物三视图”作为注册交付的一部分：正面、角色自身左侧 90 度侧面、180 度背面，同一衣装、同一比例、完整全身、中性背景。资料搜集、身份参考或准备包本身都不等于三视图已完成。

角色若有常驻武器、法器或召唤器，还必须交付一张绑定到该角色的武器参考图。武器不建立独立资产 ID、不写入独立武器注册表，不混入其他版本或编造配件；必须优先使用新检索的官方素材、官方商品图或游戏实拍并保留来源。角色明确没有武器时，记录 `weapon_not_applicable` 及依据，不为了凑格式虚构武器。

三视图与武器图生成后均为 `candidate / Needs Review`；未获用户明确批准，不晋升为正式身份锚点。开新对话时按 AGENTS.md、`docs/AGENT_WORKFLOW.md`、`docs/CHARACTER_REGISTRATION_REFERENCE.md`、`ChatGPTWeb/docs/NEW_CHAT_START.md` 和 `ChatGPTWeb/workflow.json` 恢复并执行本约束，不依赖旧聊天记忆。

## 2026-12-11 结构与解剖质量门（所有生图对话生效）

涉及人形手部、动态腿、兽类附肢、物种比例或复杂服装轮廓时，必须读取 `ChatGPTWeb/docs/STRUCTURE_AND_ANATOMY_QA.md` 和 `ChatGPTWeb/assets/hero_generation_contracts.yaml`。准备器必须自动注入肢体/手指计数、主体特化比例、服装轮廓上限和当前用户已知漂移；不能只在聊天中记约束。

中性 `fine_v3` 骨架只证明骨长、骨链拓扑和附肢数量，不是 ControlNet，也不是逐图动作锁定。没有动作专用结构时，bundle 必须记录 `pose_control=text_only_neutral_skeleton`；膝向、上举臂长、前后肢比例和大动作投影不得被中性骨架“保证”。

画面涉及背面衣摆、披风开衩或转身轮廓时，必须使用从三视图隔离出的独立正面/背面裁片，禁止重新上传三列设定板。强风只能移动已有衣片，不能新增布片、衣摆层、飘带或翼状外套。回收后必须从完整原图做手、腿、附肢、头颈比例和衣摆区域复核；文件哈希通过不等于视觉通过。

跨图稳定出现的骨长/附肢比例错误必须先审计注册 rig 源模板。黑龙案例已确认旧 fine_v3 前肢链本身过长，不能把资产缺陷误写成网页漂移；修正模板后才允许重发姿势参考。

## 2026-12-11 龙类链覆盖与体块包络

高风险龙类动作不能只控制少数脊柱或颈骨。黑龙 7 段脊柱、8 段颈骨，泡狐龙 10 段脊柱、8 段颈骨；只要动作涉及躯干弯折、腾跃或大幅回旋，就必须在姿势 JSON 中显式覆盖整条目标链，并记录关节折角与总转角校验。`instantiate_hero_rig.py` 的 `chain_validation` 会在缺段或超限时拒绝实例化，不能再让未列出的骨段以零局部旋转被动继承并冒充完整摆姿。

风险动作的逐 shot 结构参考应同时提供半透明躯干/头部体块包络，不能只交细碎彩色骨架线。体块包络用于让网页理解胸腹腔与头颈体量，但仍是视觉参考，不是 ControlNet。泡狐龙注册库 3.1.0 已缩短躯干和颈链、适度增大头部；旧模板结果不得据此标成已修复。
