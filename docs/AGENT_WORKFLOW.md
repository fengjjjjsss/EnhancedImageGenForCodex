# ImageGen 工作流程

1. 从[使用说明](../README.md)检查依赖和本地库。区分普通三参考输入与已绑定 Hero。首次运行没有示例资产，读取用户提供的图片，按用途登记来源和确认状态。
2. 根据需求设计画面，确定角色、姿态、环境、镜头和画风。普通角色使用 `reference_inputs.py prepare`。专属 Hero 使用本地注册骨架、动作意图和相机生成参考，按[骨架流程](HERO_RIG_LIBRARY.md)验证。多主体任务按[场景任务](../ImageGen/docs/SCENE_TASKS.md)逐一绑定。
3. 校验参考包与所有真实附件，确认身份、画风和结构职责。画风不能改变身体结构，姿态不能改变关节拓扑。发现冲突回到源场景处理。
4. 按[网页流程](../ChatGPTWeb/docs/DAILY_WORKFLOW.md)运行 `web_task.py prepare` 和 `verify`。上传顺序与任务清单一致，发送实际提示词。网页是 ImageGen 默认渲染终端。明确指定内置工具时按[内置流程](../ImageGen/WORKFLOW.md)执行。
5. 下载原图，使用 `collect` 留存真实文件与逐轮回执。检查角色一致性、动作、比例、构图和裁切。记录偏差，原图与后处理分开，未经批准不写入正式参考。
