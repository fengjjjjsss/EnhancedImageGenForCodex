# Hero 三层模型系统

## 目标

模型不是最终插画的替代品。它负责给生图提供稳定的比例、骨架、遮挡和部件边界，降低以下错误：

- 头身比、肩宽、髋宽、肢体长度和脚底高度漂移。
- 手、腿、尾巴、翅膀或衣摆相互融合。
- 角色右臂等固有缺失肢体被重新生成。
- 武器被误画成第三条腿、翅膀被当成前肢、尾巴被画成额外肢体。

## 三层契约

| 层 | 内容 | 禁止事项 |
|---|---|---|
| `L1_RIG` | 主骨架、尾部辅助骨架、Rigify 元骨架、IK/FK 控件和控件形状 | 不允许混入角色身体、头发、服装或武器网格 |
| `L2_BODY` | 每个共享体型一份连续中性身体网格，以及必要的眼、牙等解剖部件 | 不允许混入身份服装、发型、角、耳、尾巴、光环或武器 |
| `L3_IDENTITY` | 角色专属头发、服装、鞋袜、手套、耳角、尾巴、翼饰、光环、武器和附件槽位 | 不得合并进 `L2_BODY`，身份对象之间也不得先合并再失去部件边界 |

第三层可以含自己的骨架、Armature modifier 或骨骼父级，但它仍是独立对象层。当前轮完成了 `L3_IDENTITY` 的槽位、锚点和禁止合并契约；具体 Hero 的服装/头发网格尚未全部制作。

## 已构建基座

### 人形

人形使用 MakeHuman MPFB2 2.0.18 的 CC0 核心资产生成，并使用 Rigify `human_toes` 绑定。

| 基座 | 身高约值 | 身体顶点 | 骨架骨数 |
|---|---:|---:|---:|
| 成年女性修长 | 1.73 m | 19,158 | 1,090 |
| 清瘦少年男性 | 1.73 m | 19,158 | 1,090 |
| 娇小中性少年 | 1.52 m | 19,158 | 1,090 |

人形 `L3_IDENTITY` 槽位包括头发、上装、下装、尾巴、耳、角、头鳍、光环和右手武器握持关系。

### 龙类

龙类使用 Blender Studio `Scales (adult dragon) v2`，许可证为 CC-BY-4.0。可复用部分是该 Studio 车辆生产资产的拓扑、蒙皮和主/尾骨架。

| 基座 | 生成方式 | 主骨/尾骨 |
|---|---|---:|
| 修长有翼龙 | 原始 Scales 基础比例，中性材质 | 668 + 23 |
| 厚重有翼龙 | 横向加宽、纵向压缩的派生实例 | 668 + 23 |
| 无翼四足海龙 | 按翼骨权重删除 1,580 个翼顶点、补 214 条边界孔、关闭翼变形骨 | 668 + 23 |

无翼海龙是实验候选。它确实移除了翼面几何，不是简单隐藏翅膀；但体型仍由通用龙派生，不等于泡狐龙的完整物种解剖。

### 独立外部龙类候选

为避免把五条龙继续压成一个生产龙体，另建立 `Shared/assets/rigs/external_hero_dragons/`。五条龙分别来自五套不同骨架：Scales 668 骨、European Dragon 169 骨、Mesh2Motion Dragon 99 骨、GuieA7 Dragon 44 骨、Crocodile 31 骨。来源、许可证、作者和要求署名见 [外部龙类模型来源](EXTERNAL_DRAGON_MODEL_SOURCES.md)。

这批归一化基座只执行导入、清理、分层、缩放、锚点和 Blender 重载/摆姿验证，不把来源模型直接宣称为成品。当前 `L3_IDENTITY` 仍是独立锚点；物种头冠、翼边、肢体甲片和泡狐龙鳍等细节尚未验收。

Blender Studio 原始包缺少 `sculpt_data/dragon_adult.btx` 外部雕刻层。构建时移除了损坏的 Multires/Mesh Deform/Displace 引用，保留可加载的基础拓扑、骨架和蒙皮，并统一替换为中性材质。

## 命令

```powershell
# 项目内隔离安装 MPFB 扩展
.venv/Scripts/python.exe Shared/scripts/three_layer_rigs.py bootstrap `
  --blender "C:/Program Files/Blender Foundation/Blender 4.5/blender.exe"

# 生成三套人形与三套龙类基座
.venv/Scripts/python.exe Shared/scripts/three_layer_rigs.py build-humans --force
.venv/Scripts/python.exe Shared/scripts/three_layer_rigs.py build-dragons --force

# 查询和验证
.venv/Scripts/python.exe Shared/scripts/three_layer_rigs.py list
.venv/Scripts/python.exe Shared/scripts/three_layer_rigs.py resolve --subject talulah
.venv/Scripts/python.exe Shared/scripts/three_layer_rigs.py validate
.venv/Scripts/python.exe Shared/scripts/three_layer_rigs.py verify
```

机器清单：`Shared/assets/rigs/three_layer/manifest.json`<br>
验证结果：`Shared/tests/results/three_layer/verification.json`

## 当前能力与缺口

已实际验证：

- 6/6 基座可由新 Blender 进程重新加载。
- `L1_RIG`、`L2_BODY`、`L3_IDENTITY` 三个集合互斥。
- 所有场景中相关网格、骨架和锚点均被归入且只归入一个层。
- 人形和龙类控制骨旋转后矩阵实际变化。
- 17 个 Hero 都能解析到一个共享三层基座、可选身份槽位和固有缺失肢体规则。

仍需后续完成：

- 为 17 个 Hero 实际制作并绑定 `L3_IDENTITY` 的头发、服装、耳角、尾巴和武器网格。
- 把三层 `L2_BODY` 接入现有 `prepare-composition` 的场景渲染器；当前仍是独立建模库，不自动替换旧粗 FK。
- 接触、布料碰撞、鞋底贴地、手指抓握和物种解剖审核。

## 来源与许可

- MakeHuman / MPFB2：扩展 GPL-3.0-or-later；MakeHuman 核心身体、目标、皮肤等资产 CC0-1.0。
- Blender Rigify：Blender 内置 GPL 工具；生成绑定不改变身体网格的 CC0 来源。
- Blender Studio Scales adult dragon v2：CC-BY-4.0。必须保留 `Scales adult dragon © Blender Foundation | studio.blender.org` 归属。

本项目不把第三方游戏提取角色或 Editorial-only 模型写入该库。
