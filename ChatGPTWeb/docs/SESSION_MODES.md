# 绘图会话：batch / ephemeral

本地归档是主要持久化载体，ChatGPT 对话只是生成执行环境。只保留下面两种模式，不建立额外生命周期系统。未指定时使用 `batch`；对照实验、一次性测试和临时独立任务使用 `ephemeral`，显式选择优先。

| 模式 | 执行规则 |
|---|---|
| `batch` | 连续生成、连续修图、同角色差分、同项目插画在同一个或少数几个对话内完成。默认优先复用本工程已创建并登记的绘图对话，不按图片或实验组逐一新建。上下文过长或明显干扰结果时可拆分，并记录原因，尽量减少对话数量。保留对话，不自动删除。 |
| `ephemeral` | 每个独立任务新建普通绘图对话并登记；不是 ChatGPT 的“临时聊天”产品功能。全部请求生成完毕，下载并完成本地归档和校验后，自动通过正常网页删除该对话。任一步失败或证据不完整均不删除，保留现场供人工检查。 |

## 最小登记与删除边界

只管理本工程创建并登记的绘图对话，不操作用户其他普通聊天。登记放在本地 `ChatGPTWeb/outputs/conversations.json`：顶层为对象，初始内容为 `{"conversations":[]}`。在 conversations 数组中追加记录，保留既有条目。每条记录包含 `conversation_url`、`created_by_project: true`、`session_mode`、关联 `runs` 和创建时间；删除后在同一条记录补充删除时间和页面确认凭据。历史未登记、来源不明或仅名称相似的对话不得自动纳管或删除。通过已登记 URL 恢复 `batch`，无需遍历用户普通聊天；不存在可用登记时新建并立即登记。

删除前必须逐项确认：

1. 登记明确证明该确切 URL 对应本工程创建的 `ephemeral` 对话；全部关联任务均为 `ephemeral`。禁止删除 `batch`、未登记对话或用户其他普通聊天；禁止批量清理、按标题模糊匹配删除。
2. 全部请求轮次已生成完成并逐张下载；无失败、遗漏或待处理任务。确切发送的提示词、实际参考图文件、原图、逐轮回收凭据、网页下载来源证据及校验结果均已本地保存。参考图在删除前归档到各 run 的 `references/`，保留原职责/图号与 SHA256 映射，不建立新资产库。
3. 逐一重读本地文件并复核哈希；所有原图格式、尺寸、SHA256 和像素解码校验通过。将覆盖全部关联 run/turn 的检查结果与文件清单保存为本地 `archive_verification.json`。`collect` 成功只是其中一步，不单独代表可删；仅保存路径、网页预览或口头判断均不够。
4. 使用正常网页打开登记的确切对话，核对当前 URL 后才执行删除并保存页面确认凭据。删除失败也保留已有归档和错误记录，不扩大删除范围。生成、下载、回收、校验或登记存在疑问时一律保留现场，不能先删后补证据。

不以 `web_task.session_mode` 单个字段作为删除授权或创建证明。不把已有 `batch` 对话改成 `ephemeral` 来删除。浏览器操作仍遵守当前公开工具文档，不用私有接口。

## 任务与实验配置

普通任务默认 `batch`，可直接指定：

```powershell
.venv/Scripts/python.exe ChatGPTWeb/scripts/web_task.py prepare --prepared <bundle.json> --run <run> --session-mode batch
.venv/Scripts/python.exe ChatGPTWeb/scripts/web_task.py prepare --prepared <bundle.json> --run <run> --config ChatGPTWeb/tasks/batch.example.json
```

单任务优先级：显式 `--session-mode` > 任务配置 `session_mode` > `batch`。模式保存到 `web_task.json` 和逐轮回执；旧任务缺字段按 `batch` 处理，不能因此允许删除。

实验脚本仅准备离线交接文件。先替换示例中的 bundle 路径和 run，再执行：

```powershell
.venv/Scripts/python.exe ChatGPTWeb/scripts/prepare_experiment.py --config ChatGPTWeb/tasks/experiment.example.json
```

实验组优先级：组内 `session_mode` > 命令行 `--session-mode` > 实验配置 `session_mode` > `ephemeral`。组数是实验组织，不等同于对话数：`batch` 组可共用已登记绘图对话；`ephemeral` 独立任务新建对话。脚本不生成、不操纵浏览器、不删除对话；中途失败保留已准备组及其打印路径，修正配置后为未完成组继续准备，不覆盖已有 run。
