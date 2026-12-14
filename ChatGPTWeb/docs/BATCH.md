# 网页批量生图

同批多张独立镜头默认用 web_batch.py。一次准备，一组交接，一组回收。单图、带 parent 的连续修图、ephemeral 仍用原流程。只操作本地文件，网页由已登录的公开浏览器工具操作。

## 准备和恢复

已有 .blend 的多机位、帧或多场景任务，优先用 [Blender 批量导出](BLENDER_BATCH.md)。按返回的镜号和 PNG 路径接入原准备器，保留源场景、骨架审计、姿势与质量契约。导出器只渲染已有场景，不负责摆姿。

先按 DAILY_WORKFLOW.md 完成结构与契约校验。同场景复用模型、灯光和角色设置，按镜号集中保存姿势与机位参数，只有结构变动才重新导出。先试代表镜头，发现比例或方向漂移先修源，再铺开同类镜头。多镜共用约束在源准备器里维护一次，每个 bundle 保留完整文本、图号职责和专用结构。

以下命令从项目根运行。示例目录中放经 validate 的 09A.json、10B.json 等独立 bundle，也可以传多个文件。目录包含子目录的 reference_bundle.json 时仅使用这些子目录包，镜号取父目录名。镜号与批名使用 ASCII 字母数字、下划线或短横线，合并后的 run 最长 100 字符。目录模式按名称排序，指定文件则按传入顺序。

~~~powershell
$py = '.venv/Scripts/python.exe'
$batch = 'ChatGPTWeb/scripts/web_batch.py'
& $py $batch prepare scene01 ChatGPTWeb/outputs/drafts/my_scene/prompts
& $py $batch status scene01
~~~

运行目录为 ChatGPTWeb/outputs/drafts/<批名>_<镜号>，批次资料在同级 _batches/<批名>/。prepare 固定镜号、顺序和源摘要，复用 web_task.prepare 和 verify_task。原命令可补齐中断的准备，已有任务不会覆盖。变更源包请为变更镜头另起批名，保留旧回执。

- ready 是未交接镜头。check_web 表示已留交接记录或发现其他轮次，先查网页。collected 表示已核对本地回执、任务、源、附件、提示词和原图哈希。所有图片仍待目视审核。
- references/pages.json 按 SHA256 首次出现顺序列出每格参考及其镜号、图号与角色。prepare 自动生成预览，也可用 references scene01 重建。每回合最多看两页，细节另裁。每镜核对附件用途，网页按 packet 的实际顺序上传。
- 恢复时只读取 status 和所需镜头的 packet。避免打印大 JSON、整页 DOM、原图数据或长日志。

## 网页交接

按 SESSION_MODES.md 复用并登记项目 batch 对话与关联 runs。下例展示两个独立聊天各自首镜的交接和恢复，$chatA、$chatB 使用从登记表核实的完整 conversation_url。单聊连续镜头直接跳至下一节。可使用同一个对话逐张发送。只交接即将处理的镜头。

~~~powershell
& $py $batch handoff scene01 "09A=$chatA" "10B=$chatB"
& $py $batch packet scene01 09A 10B
~~~

handoff 先独占写各 run 的 handoff.json，再返回交接数据。第二行仅用于恢复，重复读取不会再次发送。交接记录只证明分配，不能证明已提交。中断后核对对应聊天的提示词和生成状态，已发则等候或下载，确认未发才继续。禁止按超时自动重发。

交接数据 P 中每项 j 属于 P.jobs。按 j.files 中的零基索引依次取 P.files[i]，相对项目根解析为真实附件。等所有附件就绪，发送 P.prefix + j.text + P.suffix，原样拼接，不加换行或空格。每个对话一次只处理一个正在生成的镜头。合并同阶段的页面检查，等待完成信号，避免频繁轮询。核对每张下载与网页轮次，保留网页来源证据。

## 减少同聊上传

同一批次、同一登记聊天默认沿用最近一次已核验全量上传的角色参考。首次先单独交接一镜，核对网页原始附件、图号和生成图的身份与比例。下载原图，目视通过后在回收清单 first.json 中明确记录实际图号和 verified_anchor。该标记仅表示本次可复用原始附件，成图仍待用户验收。以下假定图 1 为构图，图 2–4 为角色。

~~~json
{"09A":{"image":"D:/Downloads/frame09.png","as_prepared":true,"uploaded_numbers":[1,2,3,4],"verified_anchor":true}}
~~~

~~~powershell
# 从尚未交接的首镜开始。已交接时用 packet 恢复，勿重复 handoff
& $py $batch handoff scene01 "09A=$chatA" --cards
# 完成网页生成、下载和目视检查后
& $py $batch collect scene01 ChatGPTWeb/outputs/drafts/my_scene/first.json
& $py $batch handoff scene01 "10B=$chatA" --cards
~~~

只省略 role 为 subject 且整组文件摘要、图号、资产和用途等元数据一致的纯身份图。结构、动作和其他参考照常上传。没有已核验记录、没有其他新附件或身份改变时默认全量。交接或原图校验异常则停止。旧批次可在网页重新核实同聊全量附件后显式用 --reuse-from 09A，跨聊天与链式引用会被拒绝。首个精简镜头核验通过后再继续。

注册、强制背面裁片、角色漂移或聊天上下文不确定时，下一次 handoff 加 --full，旧首镜随即停用。恢复时必须核对网页最近的全量附件，脚本无法发现其他批次或人工消息造成的上下文变化。

### 减少上下文消耗

handoff 和 packet 默认返回完整交接数据。日常加 --cards，仅回显路径和图号。只在本机临时提供该批 cards 子目录，在独立浏览器标签读取对应页面 pre 的 textContent 并 JSON.parse，直接按 files 顺序选择附件，核对 chat、turn、实际附件后粘贴 prompt。不要把本地卡片、路径或整个 JSON 发给网页。示例命令在单独终端运行，结束后关闭服务。

~~~powershell
& $py -m http.server 8765 --bind 127.0.0.1 --directory ChatGPTWeb/outputs/drafts/_batches/scene01/cards
~~~

同聊串行。已有独立分组可在两个登记聊天分别推进，每组先核验自己的首镜。稳定后每次处理 2–3 镜，只回传镜号、时间、下载位置和异常。等待生成完成信号，按最后一条用户消息后的图片定位，避免用整页图片数量判断。多候选先分别下载再继续，额外版本另存并记录来源。空回复先核对网页，不自动重发。每组使用限大小预览筛查，手脚、服装和遮挡按原图裁片复核。

packet 返回的 files 已按实际上传顺序精简。仍按 prefix + text + suffix 逐字发送，包含附件与原图号映射。每个 run 的 handoff.prompt.txt 保留精简交接的完整文本。回收时对精简镜头额外填写 uploaded_numbers，使用原图号，从 1 开始。例如本次只上传原图 1 的结构图时使用下面的文件。

~~~json
{"10B":{"image":"D:/Downloads/frame10.png","as_prepared":true,"uploaded_numbers":[1]}}
~~~

inputs 保留完整逻辑参考，batch_upload.plan 区分本轮上传和沿用的原图号，并绑定首镜回执。status 的 transfer 汇总有交接证据的已回收轮次。脚本不能观察网页实际采用了哪些图，依赖操作员按交接结果上传并核实。出现外观漂移、串色或动作沿用时停止复用，新镜恢复全量。已交接镜头先核对网页，需改方案时另起新 run，禁止自动重发。

## 批量回收

把已下载的镜号显式映射到文件，不按文件时间猜测。仅在确实逐字发送准备文本时使用 as_prepared。修改过的文本使用 sent_prompt 指向实际发送的 UTF-8 文件。示例 downloads.json 如下。

~~~json
{
  "09A": {"image": "D:/Downloads/frame09.png", "as_prepared": true, "uploaded_numbers": [1,2,3,4], "verified_anchor": true},
  "10B": {"image": "D:/Downloads/frame10.png", "uploaded_numbers": [1], "sent_prompt": "ChatGPTWeb/outputs/drafts/my_scene/sent10.txt"}
}
~~~

~~~powershell
& $py $batch collect scene01 ChatGPTWeb/outputs/drafts/my_scene/downloads.json
& $py $batch gallery scene01
~~~

collect 按镜头调用原有校验和回收逻辑，允许分批。相同文件和文本重跑会跳过，重复下载跨镜复用或与已回收记录冲突会停止。不同图片互换镜号仍需人工核对。失败时检查 status，已成功的镜头保留，修正后续收。自动刷新 index.html 和 previews 下的四图预览页，gallery 用于独立复核重建。每页至多 350000 字节。画廊依赖原 run 目录，勿单独移走。逐张检查原图关键区域，记录证据和结论，遵循 STRUCTURE_AND_ANATOMY_QA.md。没有自动验收或自动删聊。

已有 batch 原图可用 adopt 建只读索引，例如下行。需要唯一镜号。不会改写旧 run 或重新发送。

~~~powershell
& $py $batch adopt history01 frcin13_09A=09A frcin13_10B=10B
~~~


## 额度复盘

以每 20 张消耗五小时账户额度约 20 个百分点以内为优化目标。用明确指定的本次本地会话文件和带时区起止时间，仅读取额度与 token 快照。省略 --until 时统计到最新快照。

~~~powershell
& $py ChatGPTWeb/scripts/batch_cost.py $rollout $startIso --until $endIso
~~~

起点取开始时刻或之前的最近快照，终点取截止时刻或之前的最后快照。检查返回的实际时间。跨重置或缺少快照时不计算。账户读数可能滞后或包含其他并发使用，不能换算单图账单。分别记录准备、网页生产和审核归档范围。参考[实测结果](BATCH_REPORT.md)。

## 离线测试

公开版先按根目录 README 初始化空库，再运行以下命令。测试使用临时文件和模拟渲染，不请求网页生成。

~~~powershell
& $py -m unittest ChatGPTWeb.tests.test_web_batch ChatGPTWeb.tests.test_batch_cost ChatGPTWeb.tests.test_batch_gallery ChatGPTWeb.tests.test_web_task Shared.tests.test_export_blender_batch
~~~

完整资产库还可运行 `& $py -m unittest discover -s ChatGPTWeb/tests`。其中 generation_contract 和 pose_specific_references 的历史用例需要本地角色契约、骨架和旧版导出文件。
