# 日常复用：身份标准图与预制三维参考

2026-12-10：本工程日常最终渲染默认交给 ChatGPT 网页，下文 prepare-daily 继续作为 Codex 的本地结构准备器，不调用内置生图。准备和 validate 后衔接 [Codex→ChatGPT 日常流程](../../ChatGPTWeb/docs/DAILY_WORKFLOW.md)；源模型、骨架姿势、相机和构图仍由 Codex 完成。下文内置工具调用仅适用于用户明确选择的原 ImageGen 后端。

当前动作库更新为21项（16可执行候选／5未支持），基础／进阶／复杂动作及生产微调见[注册动作入口](REGISTERED_ACTIONS.md)；当前使用makoto_velkhana_actions_v03.yaml。下文旧模板与首批5项说明保留为早期状态。

日常默认从现有注册表选择已批准的身份组，复用预制姿势与场景；不重新建模，不为每次需求写实验脚本。不需要三维结构的任务可继续走身份／画风参考流程，无需启动Blender。

身份图仍需作为真实图片传入ImageGen；工具不会因前一次看过而永久记住身份。这里自动读取已有标准参考，用户无需重新提供。现阶段标准参考就是已注册身份组；没有把新生成图自动变成标准图，也不意味着项目拥有原角色版权。以后用户明确批准的标准图可通过现有注册机制加入指定组，保留原始锚点及来源。

## 默认复用

```powershell
.venv/Scripts/python.exe ImageGen/scripts/reference_inputs.py prepare-daily --preset ImageGen/tasks/presets/makoto_velkhana_neutral.yaml --request "结城理与冰呪龙平静对视，灰色背景的清晰插画" --allow-candidates
```

这条命令自动解析两个身份组、沿用现有场景图及快照，生成UUID记录、完整提示词和真实图片参数；不启动Blender。后续仍须查看、validate、真实调用内置工具及归档审核。prepared不等于已生成。

## 按需调整，命中缓存即跳过渲染

```powershell
.venv/Scripts/python.exe ImageGen/scripts/reference_inputs.py prepare-daily --preset ImageGen/tasks/presets/makoto_velkhana_neutral.yaml --adjustments ImageGen/tasks/presets/camera_adjustment.yaml --blender "C:/Program Files/Blender Foundation/Blender 4.5/blender.exe" --request "人物向左移动，稍微扩大取景，其余沿用模板" --allow-candidates
```

Agent把自然语言中明确的布局要求写成调整YAML；不是新增自然语言解析服务。字段：

```yaml
instances:
  human_01:
    translation: [-0.2, 0, 0]  # 相对模板，世界坐标
    yaw_degrees: 0             # 绕实例原点的世界Z轴
    scale: 1                  # 正数，整体等比
camera:
  lens_mm: 48
  # position: [x, y, z]      # 可选，绝对世界坐标
  # target: [x, y, z]        # 可选，看向点
```

使用固定模板.blend及其SHA256，保持原几何；不根据身份图重建模型。首次调整从已安装的Blender后台导出中性PNG和参数快照；相同模板、参数与导出脚本复用`ImageGen/outputs/scene_cache/`，换需求文字不重复渲染。缓存文件有哈希校验；模板或导出脚本变更生成新缓存。缓存为本机派生产物，不提交Git，换机器重新准备。失败日志保留在pending目录，不自动重试或换后端。

只有实际需要结构控制时才使用这条路径。新任务沿用已有姿势，参数修改以原模板为基准，不以最近一次结果递增，避免积累漂移。

## 当前能力与未完成项

2026-12-09更新：已接入5个现有动作ID与预制人形FK骨架，使用下述新模板。以下“固定姿势、无关节动作”的说明仅适用于旧`makoto_velkhana_neutral.yaml`模板；新模板的已支持动作和剩余缺口以[注册动作接入](REGISTERED_ACTIONS.md)为准。

本轮可复用的是**预制中性几何与固定姿势**。支持整体位置、朝向、尺度和相机；不支持关节旋转、任意动作解算、自动对视、物理接触或骨长约束。修改`position`文字不会使几何自动改变；动作需求超出模板能力必须明确说明并另行准备姿势，不能冒充已执行。

后续真正的标准骨架应按物种复用：人形与四足独立双翼分开，用明确关节参数调整并导出。先在已有Poseforge人形姿势能力与项目四足双翼原型上形成少量可复用动作，再接入同一入口，不建新的资产注册／审核系统。现有原型不能声称已完成该骨架能力。

模板引用现有项目自产几何及固定MIT Poseforge姿势输出，许可证保留于`tests/experiments/poseforge_pose/vendor/LICENSE`；没有新增第三方代码、模型或依赖。候选显式启用不代表人工批准。结构图仍是视觉参考，不能强制ImageGen遵从骨骼。

## 实际验证

`tests/results/daily_workflow/REPORT.md`记录原场景直接复用、首次调整渲染与跨需求缓存命中。29项ImageGen测试通过，资产校验通过。本轮没有新增ImageGen调用，累计仍31次；这里只确认流程减少重复操作，不宣称生成质量提升。
