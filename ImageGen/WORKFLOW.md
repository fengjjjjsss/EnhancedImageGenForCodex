# 显式选择 Codex 内置 ImageGen 时的流程

日常使用请从[根目录说明](../README.md)开始。以下实验入口需要对应的本地库。

当前日常入口：先读[简单需求构图工作流](docs/COMPOSITION_WORKFLOW.md)。需求简略时Agent自主构思，先查身份／画风／动作／物种骨架；已有模板prepare-daily，无组合模板prepare-composition。只有用户明确文字基线可跳过结构，工具缺失不静默降级。后文历史入口不取代此约定。

当前动作库更新为21项（16可执行候选／5未支持），基础／进阶／复杂动作及生产微调见[注册动作入口](docs/REGISTERED_ACTIONS.md)；当前使用makoto_velkhana_actions_v03.yaml。下文旧模板与首批5项说明保留为早期状态。

已注册动作走[动作入口](docs/REGISTERED_ACTIONS.md)：list-actions发现支持状态，prepare-daily使用actions模板与--action实例绑定；首批5种人形动作驱动预制骨架／部件，未支持动作不冒充执行。候选审核不变，姿势与镜头独立。

日常任务优先复用已注册身份组与预制姿势，使用[日常预设入口](docs/DAILY_PRESETS.md)。无结构变化不启动Blender；明确的整体位置／朝向／尺度／相机调整按固定模板导出并缓存。无需每次创建三维模型；当前尚非任意动作的可绑定标准骨架。

三类参考输入请先读 [约定与命令](docs/REFERENCE_INPUTS_I_V02.md)，构建证据及未验收项见 [报告](docs/I_V02_BUILD_REPORT.md)。新入口准备角色/画风/结构职责后，仍由会话内置ImageGen真实生成。编辑原图继续使用下列既有局部编辑工作流。

# ImageGen · I-V0.1
入口 `.agents/skills/imagegen-route/SKILL.md`。生成式操作只调用会话内置 ImageGen。无需GPU、本地权重、API Key 或本地扩散依赖。
1. 使用 Shared 注册/读取主体、画风和姿势；pending 条目只采用明确记录的文字约束或实验候选，不冒充正式参考。
2. `ImageGen/scripts/task_record.py create --request "完整需求"`，任务记录在 ImageGen/outputs/records。
3. 先查看本地输入，再按真实工具 schema 独立传图，区分身份、画风、姿势和编辑目标。按 `prompt_template.md` 记录完整提示词，不把路径当图像输入。
4. 真实调用后保留原图到 ImageGen/outputs/drafts/<UUID>/raw，确定性处理另存 processed，记录实际参数并用 Shared/scripts/task_record.py validate 校验。未调用/未保存不得声称成功。
5. 人工审核之前 user_confirmed=false，不自动提升正式资产；工具失败不切换引擎。
旧五个工作流见 workflows/；其内容引用的根 scripts 是保留的 Shared 兼容入口，新任务统一使用本路线输出路径。
