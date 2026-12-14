# Blender 批量导出结构参考

在项目根目录运行，使用已有的可信 .blend。每批最多启动一次 Blender，同一个源文件只打开一次。全命中时跳过 Blender。此步骤只产出结构参考，不调用网页生图。

```powershell
.\.venv\Scripts\python.exe Shared/scripts/export_blender_batch.py ChatGPTWeb/outputs/drafts/blender_batch_check/batch.json
```

本机默认使用 Blender 4.5，可通过 `--blender "完整可执行文件路径"` 指定其他安装位置。标准输出为 JSON，按原顺序读取 `shots[].png` 作为下游输入。Blender 日志写入标准错误。

## 配置示例

所有资源路径相对项目根。将以下 JSON 保存到本地，命令最后一个参数换为自己的配置文件路径。

```json
{
  "output": "ChatGPTWeb/outputs/drafts/my_shots/structure",
  "shots": [
    {
      "id": "09A",
      "blend": "ChatGPTWeb/outputs/drafts/fatalis_ruiner_cinematic_v1_2/blender/09.blend",
      "scene": "Scene",
      "camera": "09A",
      "frame": 1,
      "resolution": [320, 180]
    },
    {
      "id": "09X",
      "blend": "ChatGPTWeb/outputs/drafts/fatalis_ruiner_cinematic_v1_2/blender/09.blend",
      "frame": 2,
      "resolution": [320, 180],
      "xray": true,
      "dependencies": []
    }
  ]
}
```

- 每镜必填 id、blend、frame、resolution。id 允许字母、数字、下划线和短横线，最长 80 个字符，批内忽略大小写去重。
- 可选 scene 和 camera 默认取打开源文件时的活动场景及该场景保存的相机。使用时间线切换相机时，逐镜指定相机名。
- 沿用场景渲染引擎。xray 默认关闭，透视显示适用于 Workbench。结构导出关闭合成器、序列编辑器、边界裁切和多视图，禁用脚本自动执行，不保存源场景。
- 外链贴图、链接库、模拟缓存等依赖需逐文件列入 dependencies。工具不会自动发现外部依赖，漏填时外部文件变动可能继续命中缓存。
- 缓存键包含单镜参数、源及声明依赖的 SHA-256、脚本内容、Blender 安装路径、大小和修改时间。参数变化生成新目录，旧版保留。每个目录有 render.png 和 manifest.json。检测到旧图被修改或目录不完整会停下保护现有文件，可换 output 子目录重新导出。
- 输出限于 ChatGPTWeb/outputs/drafts 下的子目录。渲染结束后重新检查输入，发现变化则放弃本批临时渲染。PNG 尺寸和解码检查无法判断构图、骨架或解剖质量，使用前仍要审核。

## 实测

本机 Blender 4.5.10 LTS 使用 09.blend 和 10.blend，三镜初始分辨率为 320×180。记录位于本地 ChatGPTWeb/outputs/drafts/blender_batch_check 下。以下为单次脚本内部耗时，含 Blender 启动与缓存校验，不含 Python 启动和网页出图。

| 配置和操作 | 重渲 | 命中 | 秒 | 记录 |
| --- | ---: | ---: | ---: | --- |
| batch.json 首次导出 | 3 | 0 | 1.1140 | cold.json |
| batch.json 原样复跑 | 0 | 3 | 0.0196 | warm.json |
| change.json 只把 09X 调至 384×216 | 1 | 2 | 1.0679 | changed.json |

以上实测使用两个文件各自的相机。另用 multi_scene/multi.json 验证同一文件切换 Main 和 Other 场景，分别有、无立方体。单进程输出两张 160×90 PNG，像素差异位于画面中央，记录见 multi_scene/results.json。不同设备、引擎、面数和贴图规模都会影响耗时。

回归测试命令为 `.\.venv\Scripts\python.exe -m unittest Shared.tests.test_export_blender_batch -v`。测试以模拟渲染进程检查缓存、输入变更、目录约束和手改保护。
