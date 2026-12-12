# EnhancedImageGenForCodex

Codex 图像工作流的工程源码。Shared 负责注册校验、Hero 姿态重定向、Blender 结构渲染与审核。ChatGPTWeb、ImageGen 和 ComfyUI 提供独立的任务准备与结果校验入口。

## 本地运行

使用 Python 3.11 或更新版本，在仓库根目录执行下列命令。离线测试不访问绘图服务。

~~~powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
.venv/Scripts/python.exe -m unittest Shared.tests.test_pose_retarget.IntentTests Shared.tests.test_images ChatGPTWeb.tests.test_migrate_hero_poses ChatGPTWeb.tests.test_web_task
~~~

## 本地资产边界

此分支仅发布工程。角色、画风、动作库、注册档案、骨架和模型、贴图、生成记录、参考图及历史实验留在本地。完整集成测试与出图需要另行准备相应数据。文档中提及的本机测试结果和示例路径仅作流程说明。

- 按 [资源映射](Shared/RESOURCE_MAP.json) 和 [资产规范](docs/ASSET_SPEC.md) 在本地配置 assets/ 和 Shared/assets/。
- Hero 工作流需要 Shared/assets/rigs/ 下配套的注册目录、动作限制、模板与校验清单。详见 [骨架库](docs/HERO_RIG_LIBRARY.md) 和 [重定向审计](docs/HERO_POSE_RETARGET_AUDIT.md)。三维导出使用 Blender，注册动作适配器使用 Node.js。
- 网页流程还需要本地 ChatGPTWeb/assets/hero_generation_contracts.yaml 和已登录的浏览器。参见 [工作流](ChatGPTWeb/docs/DAILY_WORKFLOW.md) 和 [结构审核](ChatGPTWeb/docs/STRUCTURE_AND_ANATOMY_QA.md)。
- 第三方代码许可见 [FK 引擎](ImageGen/tests/experiments/humanoid_export/vendor/LICENSE) 与 [原图校验器](ChatGPTWeb/vendor/codex-with-chatimage/LICENSE)。
