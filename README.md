# EnhancedImageGenForCodex

多张独立镜头默认使用[低成本批处理](ChatGPTWeb/docs/BATCH.md)。每个登记聊天首镜全量，目视核验后 collect 记录 verified_anchor 和实际 uploaded_numbers，后续 handoff --cards 自动沿用同聊一致角色参考。结构图逐镜上传。注册、强制背面裁片、漂移或上下文不明时用 --full。恢复先查 status 和网页，再取 packet，禁止自动重发。

一个让 Codex 复用角色、画风、姿势和构图的 ImageGen Skill。**默认由 ChatGPT 网页完成最终渲染**。你可以直接在 Codex 对话中交代需求，或按下方命令逐步检查每个阶段。

## 工作流程

```mermaid
flowchart LR
    A[用户提供并确认参考] --> B[Shared 注册与校验]
    B --> C[ImageGen 准备角色、风格、姿势与镜头]
    C --> D[检查参考顺序与文件哈希]
    D --> E[ChatGPTWeb 上传前校验]
    E --> F[ChatGPT 网页生成]
    F --> G[下载原图、回收与人工复核]
    G -->|姿势或机位需调整| C
    G -->|局部外观需调整| F
```

| 入口 | 作用 |
|---|---|
| `$enhanced-imagegen` | 推荐入口。从需求、素材检查到原图回收 |
| `$chatgpt-web-route` | 同一流程的网页渲染入口。`ChatGPTWeb/` 单独保存任务与回执 |
| `$imagegen-route` | 仅在明确要求 Codex 内置 ImageGen 时使用 |

仓库只提供工程和空白模板。角色库、画风库、模型、参考图和成图保存在本机。公开版首次使用可以从三张自有图片开始，无需预装三维资产。

## 1. 依赖与安装

| 依赖 | 何时需要 |
|---|---|
| Git（支持 SHA-256 仓库）、Python 3.11+ | 获取工程和执行脚本。下面使用 Windows PowerShell 7 |
| Pillow ≥10.4 且 <13、PyYAML ≥6.0.2 且 <7 | 由 requirements.txt 安装，用于图像读写和注册表 |
| Codex、可操作的浏览器、已登录且可生图的 ChatGPT 账号 | 自动上传、网页生成和下载。只运行离线验证时无需登录 |
| Blender 4.5 LTS、配套本地 rig 和模板 | 使用三维动作、相机或连续体块时需要 |
| Node.js | 执行注册动作的 JavaScript FK 适配器时需要 |

```powershell
git clone https://github.com/fengjjjjsss/EnhancedImageGenForCodex.git
Set-Location EnhancedImageGenForCodex
python -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements.txt
& $py Shared/scripts/init_library.py
& $py Shared/scripts/environment_check.py
```

在 Codex 中打开整个仓库。后续命令都在根目录执行。换终端时重新定义 `$py`。macOS 或 Linux 使用 `.venv/bin/python`。初始化只创建缺失的注册表和空白模板，不覆盖现有档案。环境检查只检查本地文件和 Python 依赖。

**网页自动操作**还使用 [Grey-G/chatgpt-imagegen](https://github.com/Grey-G/chatgpt-imagegen/tree/ba2ce7a5d9c66f19dbb7f5b00576bfb62e3936db)。该第三方 Skill 未随仓库分发。请先审查来源，按本机 Codex 的 skill-installer 位置执行一次，已有安装可跳过。

```powershell
$installer = "$HOME/.codex/skills/.system/skill-installer/scripts/install-skill-from-github.py"
& $py $installer --repo Grey-G/chatgpt-imagegen --path . --ref ba2ce7a5d9c66f19dbb7f5b00576bfb62e3936db --dest .agents/skills --name chatgpt-imagegen
```

重新打开 Codex 对话，确认能发现 Skill 和浏览器工具。如需登录，自己在正常网页完成。无需提供 Cookie 或 API 密钥。也可以手动完成第 4 步的上传与下载。

## 2. 在 Codex 中从注册到生图

准备三张内容不同、允许使用的图片，放入仓库的 `local/` 目录。下面的角色与文件名均为示例。

**第一次对话，注册并检查素材**

> $enhanced-imagegen 请用 local/hero.png 注册原创角色“林澄”，ID 为 lin_cheng。用 local/style.png 注册画风 soft_ink，用 local/pose.png 注册人形结构 wave。逐张列明来源、用途和不应复制的部分，先让我确认。保留短黑发、绿色外套与角色自身的手臂比例。

确认后让 Codex 写入档案并校验。下次直接引用 ID 即可。普通角色注册只建立参考档案。若要建立专属 Hero，还要完成三视图、适用的配件参考、骨架绑定和结构审核，见[注册说明](docs/CHARACTER_REGISTRATION_REFERENCE.md)。

**第二次对话，生成并回收**

> $enhanced-imagegen 用 lin_cheng、soft_ink 和 wave 画一张竖幅全身插画。林澄在雨后站台向镜头挥右手，双脚完整入画。按默认网页终端渲染，下载原图并检查身份、手指和重心。保留候选，等我确认。

只修改配色或材质时可以在原绘图对话继续。换姿势、视角或构图时回到本地调整结构，重新导出并验证参考。

## 3. 手动注册与准备参考包

以下是上面两次对话的可复现步骤。**如果 Codex 已经注册这些 ID，请跳过重复注册。**

```powershell
& $py Shared/scripts/register_asset.py character lin_cheng --name "林澄"
& $py Shared/scripts/register_asset.py style soft_ink --name "淡墨"
& $py Shared/scripts/structure_assets.py register wave --type humanoid --name "挥右手"
Copy-Item local/hero.png assets/characters/lin_cheng/references/identity/hero.png
Copy-Item local/style.png assets/styles/soft_ink/references/style.png
Copy-Item local/pose.png Shared/assets/structures/humanoid/wave/references/pose.png
```

注册命令创建空档案。打开下列三个 `profile.yaml`，保留其余字段，将原来的空列表替换为参考条目。路径统一相对仓库根目录。

| 档案目录 | 列表键 | 图片路径与用途 |
|---|---|---|
| `assets/characters/lin_cheng/` | `references` | `assets/characters/lin_cheng/references/identity/hero.png`，身份、服装和比例 |
| `assets/styles/soft_ink/` | `references` | `assets/styles/soft_ink/references/style.png`，线条、明暗和色彩 |
| `Shared/assets/structures/humanoid/wave/` | `reference_images` | `Shared/assets/structures/humanoid/wave/references/pose.png`，动作、视角和重心 |

以下为画风条目。另两份也按表替换键、路径、用途和来源。仅在你已核实来源、允许使用并确认该图后填写 `verified` 与 `approved: true`。尖括号内容必须替换为真实信息。

```yaml
references:
  - path: assets/styles/soft_ink/references/style.png
    purpose: 只参考墨线和淡彩，不沿用画中人物
    priority: 0
    approved: true
    provenance:
      source_url: "<来源链接或自有原稿标识>"
      author: "<作者>"
      license: "<实际使用许可>"
      license_url: "<许可说明或本地授权记录路径>"
      checked_at: "<YYYY-MM-DD>"
      license_status: verified
```

补全角色的 `appearance`、`immutable_traits`，画风的 `linework`、`coloring`，以及结构的 `summary`、`camera_angle`、`body_orientation`、`limb_notes`、`perspective_notes` 和 `source`。审核完成的画风与结构可将 `status` 设为 `ready`。`--structure` 读取结构注册表；单独注册的 `pose` 动作 ID 用于动作适配器。

```powershell
& $py Shared/scripts/validate_assets.py
if ($LASTEXITCODE) { throw "请先修复注册错误" }
$job = & $py ImageGen/scripts/reference_inputs.py prepare --subject lin_cheng --style soft_ink --structure wave --request "雨后站台挥右手，竖幅全身，双脚入画" | ConvertFrom-Json
if (-not $job.directory) { throw "未生成参考包" }
$bundle = Join-Path $job.directory "reference_bundle.json"
& $py ImageGen/scripts/reference_inputs.py validate $bundle
if ($LASTEXITCODE) { throw "参考包校验失败" }
```

检查 `$job.warnings`、`$job.full_three_image_roles` 和包里的实际图片。`generation: not_called` 表示已准备好输入，尚未调用绘图工具。不要用同一张图兼任多个职责。

## 4. 交给 ChatGPT 网页渲染

```powershell
$run = "wave-" + (Get-Date -Format "yyyyMMdd-HHmmss")
$task = & $py ChatGPTWeb/scripts/web_task.py prepare --prepared $bundle --run $run --session-mode batch
if (-not $task) { throw "网页任务准备失败" }
& $py ChatGPTWeb/scripts/web_task.py verify --task $task
if ($LASTEXITCODE) { throw "停止上传并检查参考文件" }
$dir = Split-Path $task
(Get-Content $task -Raw -Encoding utf8 | ConvertFrom-Json).inputs | Format-Table image_number,role,path
Get-Content "$dir/prompt.txt" -Raw -Encoding utf8
```

`prepare` 和 `verify` 只操作本地文件。让 Codex 通过浏览器打开 ChatGPT，按 `image_number` 逐张上传表中的**真实图片**，发送 `prompt.txt` 的内容，等生成完成后下载原图。手动操作时也按此顺序执行。路径字符串无法代替附件。

日常使用 `batch` 复用本项目绘图对话。一次性对照可用 `ephemeral`，仅在全部回收复核成功后清理本项目登记的对应对话。见[会话规则](ChatGPTWeb/docs/SESSION_MODES.md)。

## 5. 回收原图并复核

将下载路径改为实际文件。若发送前改过提示词，把最终发送的完整文字另存为 UTF-8 文件，并将 `--prompt` 指向该文件。不要修改已校验的 `prompt.txt`。

```powershell
$image = "$HOME/Downloads/wave.png"
& $py ChatGPTWeb/scripts/web_task.py collect --task $task --image $image --turn 01 --prompt "$dir/prompt.txt"
```

- `ImageGen/outputs/drafts/<UUID>/` 保存原始参考包，`ImageGen/outputs/records/` 保存准备记录。
- `ChatGPTWeb/outputs/drafts/<run>/` 保存网页任务、`originals/` 原图和 `turns/` 回执。同聊第二轮使用 `--turn 02 --parent 01`，提供本轮图片与实际提示词。
- 回收校验文件、尺寸和哈希。再按[视觉核对清单](ChatGPTWeb/docs/STRUCTURE_AND_ANATOMY_QA.md)检查脸、身体比例、手脚、附肢、衣装和裁切。候选图未经确认不写入正式库。

## 专属 Hero 与离线测试

普通三参考示例可以在空库工作。使用专属骨架时，按[资源映射](Shared/RESOURCE_MAP.json)恢复完整本地库，包括 [Hero 骨架配置](docs/HERO_RIG_LIBRARY.md)、关节限制、模板、校验清单和 `ChatGPTWeb/assets/hero_generation_contracts.yaml`。已有库缺文件时请恢复对应版本，不要用空目录替代。动作只提供运动意图，骨长和拓扑归 Hero。网页重绘仍可能偏离参考。

下列测试使用临时输入，覆盖空库注册、三参考准备、网页任务校验和模拟原图回收。无需登录，不产生在线图片。其余集成测试部分依赖本地库。

```powershell
& $py -m unittest ImageGen.tests.test_reference_inputs ImageGen.tests.test_route Shared.tests.test_images Shared.tests.test_pose_retarget.IntentTests ChatGPTWeb.tests.test_migrate_hero_poses ChatGPTWeb.tests.test_web_task
```

[资产规范](docs/ASSET_SPEC.md) · [详细流程](ChatGPTWeb/docs/DAILY_WORKFLOW.md) · [FK 引擎许可](ImageGen/tests/experiments/humanoid_export/vendor/LICENSE) · [原图校验器许可](ChatGPTWeb/vendor/codex-with-chatimage/LICENSE)
