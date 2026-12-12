# 多主体场景任务入口

2026-12-09动作重试补充：scene task可选`pose_references`列表，为每个实例附独立动作近景。每项须有`instance_id`、项目相对`path`、实际`sha256`、本次`purpose`、`approved: false`及`provenance.license_status: project_created|verified`。它们只负责该实例的关节动作，不替换批准身份图，也不决定整体布局；输入顺序为身份图→实例动作图→可选画风图→最后的整体场景图。校验拒绝未绑定实例、越界路径、内容变化、许可不明或与身份／场景重复的图。本机内置工具本轮实际拒绝超过5张输入；准备器不自动删图，需按实际工具限制明确选取并记录。案例及失败收据见`tasks/fatalis_ruiner_schrade_20261209/retry_rig/manifest.json`。这次手工静态骨架实验没有实现通用非人形FK或生成骨架硬锁定。

日常相同身份／姿势不必复制此任务或重新建模，优先使用[prepare-daily预设及缓存入口](DAILY_PRESETS.md)。本页prepare-scene保留为明确外部场景交付入口。

现有reference_inputs命令支持`prepare-scene`，沿用Shared注册表、单一提示模板、UUID记录及候选审核。用途是让Agent复用外部确定性场景图；不是渲染器、场景编辑器或自动生图后端。单主体prepare／schema2保持兼容，场景bundle使用schema3。

## 一次准备，不再为每轮写脚本

项目根运行现成示例：

```powershell
.venv/Scripts/python.exe ImageGen/scripts/reference_inputs.py prepare-scene --task ImageGen/tasks/examples/makoto_velkhana_scene.yaml --allow-candidates
```

输出包括任务目录和UUID记录路径。目录内有reference_bundle.json、prompt.txt、raw、processed；记录为prepared，engine=null，outputs为空，user_confirmed=false。这条命令不调用ImageGen。

调用前校验输出bundle，例如本轮实际准备收据：

```powershell
.venv/Scripts/python.exe ImageGen/scripts/reference_inputs.py validate ImageGen/outputs/drafts/d3fc5af0-8f1a-414b-b5fb-a60c032e9948/reference_bundle.json
```

Agent逐张查看tool_arguments.referenced_image_paths，然后把tool_arguments完整传给内置ImageGen工具。工具不可用则记录blocked，不换后端。真实返回仍按现有task_record规范保存，候选审核流程不变。本里程碑尚未统一结果归档命令，不把准备链路描述为全自动闭环。

## 任务内容

复制示例YAML并修改：

- request：本次自然语言需求，不把文件路径当成图片输入。
- subject_instances：每实例独立instance_id、已注册subject_id、服装／形态reference_set及position朝向说明。
- reference_paths：可选，只能缩小该主体／形态内的已批准身份图，不能引入未注册图。
- scene_reference：项目相对图片路径、实际SHA256、来源及许可证状态；当前外部场景只按approved=false候选处理，需要显式--allow-candidates。
- snapshot：参数JSON路径与SHA256；必须有camera及instances列表，每实例显式instance_id、subject_id，与任务一一对应。

同一主体多次摆放可共享去重后的身份图，但每实例保留单独图号映射和空间说明。不同主体不允许以相同图片内容冒充不同身份。身份描述来自所选实时profile，不依赖Agent私有记忆。整体场景仅借位置、尺度、动作和相机，不借身份或材质。

场景任务可选style_id，复用注册画风配置与合格参考；无图时明确为文字画风，不计完整三图验收。新组合可用[构图brief入口](COMPOSITION_WORKFLOW.md)准备，已有兼容模板继续prepare-daily。场景相机元数据只用于复现及溯源，不保证ImageGen遵从。

## 校验与失效

validate会重新读取注册表／profile、所选图片与快照、提示模板并重新构造预期bundle。版本变化、图片／快照哈希变化、实例缺失或错绑、图序／提示被篡改均拒绝继续；修改需求后重新prepare，历史结果和版本不重写。单独登记一个“最新生成图”不能替换原身份锚点。

路径不能越出项目根。许可证状态未知的场景不接入；元数据声明不替代人工许可审查。快照检查目前只确认实例绑定与相机元数据存在，不验证相机数值、真实骨架拓扑、骨长、物理接触或渲染图是否忠实于参数；这些仍由导出工具和人工复核负责。

## 当前工程验收

示例已实际完成准备、bundle校验与记录校验，见tests/results/scene_workflow_smoke.json。此任务未实际生图，不计入31次生成。测试覆盖共享身份去重、不同身份图号映射、候选显式启用、错绑／缺失、越界路径、版本／内容失效和未生成状态。

下一项工程工作是把现有结果归档方式收敛到同一入口，消除每实验单独save脚本；之后再接明确格式的外部渲染产物。不会先造新资产库或通用编辑器。
