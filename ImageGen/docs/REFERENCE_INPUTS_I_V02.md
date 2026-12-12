# I-V0.2 三类参考输入约定

主体只决定身份、物种、肢体拓扑和外观；画风只决定美术表现；结构只决定动作、透视、相机与基础布局。优先级按维度划分，不把某一张图设为所有维度的绝对优先。用户本次明确要求优先；主体的身份标志色/肢体数量不能被画风/结构改写。画风 composition 只借节奏和留白，不覆盖结构相机。解剖不兼容时先人工确认，代码不能理解并证明物种解剖正确。

`ImageGen/scripts/reference_inputs.py` 按主体→画风→结构排序，多张同类按 priority 升序。它读取唯一 `ImageGen/prompt_template.md`，生成完整提示词和真实 `referenced_image_paths`，不调用生成工具。原资产用途保留在 source_purpose 审计字段，不把旧混合用途直接写入本次提示词。

正式参考默认只选批准图。`--allow-candidates` 明确启用已核实许可的画风候选/项目自绘结构候选，仅供实验；不会修改 approved、不会使 pending 变 ready，也不允许用主体候选替代正式身份。`--allow-text-style` 显式降为文字画风，不能计作完整三类图片验收。

在项目根准备现有主体的输入（仅准备，不生图）：

```powershell
.\.venv\Scripts\python.exe ImageGen/scripts/reference_inputs.py prepare --subject zhuang_fangyi --style art_nouveau --structure running --request "保持主体身份，采用指定画风和奔跑结构" --allow-candidates
.\.venv\Scripts\python.exe ImageGen/scripts/reference_inputs.py validate ImageGen/outputs/drafts/实际UUID/reference_bundle.json
```

输出 `ImageGen/outputs/drafts/<UUID>/reference_bundle.json`、prompt.txt、空 raw/processed 目录及 `ImageGen/outputs/records/<UUID>.yaml`。任务仍 prepared、engine=null、outputs=[]。bundle 内 execution_status=not_called、generation_quality=not_tested。只包含当前schema真实支持的 prompt、referenced_image_paths、transparent_background；不虚构seed/steps/model/尺寸参数。

保存相对路径、职责、来源原用途、逐图SHA256、资产ID/版本、候选状态、限制和绝对工具输入路径。validate回查当前注册表的批准集合、资产版本与来源，并检查编号、顺序、重复内容和准备后被替换的文件；复制工程到新位置后须重新prepare，不能沿用旧绝对路径。相同像素图不能跨职责重复塞入；应选择职责清晰的不同图。

真正执行前仍由Codex逐张 view_image 检查输入，再用内置工具传实际图片；路径文本不是图像输入。工具schema变化时重新核对，不自动调用另一生成路线。生成后把原始返回保存raw，填写实际engine/outputs/失败，人工记录成功点、失败点、动作准确性、身份和画风；不自动批准。生成编辑沿用原局部编辑工作流，本工具当前是三类生成参考的准备入口，不把编辑原图静默误归入三类参考。

对动作提升的基线，可增加 `--structure-text-only`：保留同一结构文字，只省去结构图和其逐图职责行。明确标记 text_only_baseline、full_three_image_roles=false。不是降级后仍宣称三图通过。

新人物/怪物沿用 Shared/scripts/register_asset.py character ID --name "名称"；character 为历史主体类型名，字段可描述人类/生物/机械，空人类特征不必虚构。注册后填写真实外观和不可变特征，添加经确认的身份图，再校验。新结构用 Shared/scripts/structure_assets.py register ID --type humanoid --name "结构名称"；仅创建pending空配置，不生成图片。

2026-12-09状态：三个主体已注册；用户已恢复开发并授权本阶段实际生成实验。正式画风图片尚未逐图批准，结构参考仍为待审自绘候选；本轮可显式启用已核许可候选实验，不自动批准、不把pending改ready。矩阵在 tests/cases/i_v02_matrix.yaml，保留原5＋4对照并补三主体身份基线；人工记录模板在 templates/manual_review.yaml。未实际调用仍记not_run，prepared不等于验收通过。


主体服装/形态可用 `--subject-set` 明确选择；Shared/docs/SUBJECT_REFERENCE_SETS.md 为共享约定。当前velkhana与makoto_yuki已注册，注册本身不自动启动生图矩阵。

阶段一补充身份only与身份＋风格对照是人工执行规范，不假定准备器已有省略全部画风条件的CLI。每次保存真实传入图片及图序、哈希、完整提示词；配对保持身份图、服装／形态组、文字动作、镜头和输出目标一致。仅身份图仍可有常规文字动作；加入画风时只改变画风条件；加入结构图时保留相同结构文字，仅增加图片与图号职责。不得从准备包删除引用后伪称原包校验仍覆盖改后的真实调用。

最新实测（2026-12-09）：Blender已验证4.5.10 LTS；I-V0.2本轮13次真实生成完成，质量验收因五腿/比例问题未通过。详见ImageGen/tests/results/i_v02_20261209/REPORT.md。人形参考形式另有3次实测，depth额外收益未证实。历史构建数据保持原样。
