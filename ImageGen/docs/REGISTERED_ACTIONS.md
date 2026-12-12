# 已注册动作与生产微调

当前21项注册：基础6、进阶7、复杂3，共16个可执行静态FK候选；5项暂不支持。完整分级、来源与每项局限见[能力表](../../docs/ACTION_CAPABILITIES.md)。状态仍为pending，不因可执行就批准参考或宣称成图质量通过。

## 日常调用

```powershell
.venv/Scripts/python.exe ImageGen/scripts/reference_inputs.py list-actions
.venv/Scripts/python.exe ImageGen/scripts/reference_inputs.py prepare-daily --preset ImageGen/tasks/presets/makoto_velkhana_actions_v03.yaml --action human_01=jumping --request "结城理原地腾空，冰呪龙保持站姿，沿用场景机位" --blender "C:/Program Files/Blender Foundation/Blender 4.5/blender.exe" --allow-candidates
```

动作ID来自原有registry，按实例绑定。仍复用同一个已预制人形骨架与中性部件，不根据身份图重建模型。姿势、整体摆位和相机分别控制；standing_3q复用站立骨架，45°镜头须另选，不计镜头已自动实现。Node只做固定本地FK；Blender只作确定性渲染，无新依赖或外部服务。

## 生产微调

用现有--adjustments传YAML，可同时调整位置、朝向、尺度、相机及关节；示例为tasks/presets/production_tuning.yaml：

```yaml
instances:
  human_01:
    action: running
    tuning:
      joint_deltas:
        shR: [10, 0, 0]
      root_lift_delta: 0.03
```

```powershell
.venv/Scripts/python.exe ImageGen/scripts/reference_inputs.py prepare-daily --preset ImageGen/tasks/presets/makoto_velkhana_actions_v03.yaml --adjustments ImageGen/tasks/presets/production_tuning.yaml --request "根据本次摆臂要求微调奔跑姿势，其余沿用模板" --blender "C:/Program Files/Blender Foundation/Blender 4.5/blender.exe" --allow-candidates
```

已有基础动作的实例可以省略action，只给tuning；没有已绑定动作则明确拒绝。同实例action不要再同时通过--action指定。每次调参均从版本化基础动作重新计算，不向上次结果累加；仅改相机时保留已有动作／微调。相同配置换需求文字会复用缓存。

list-actions返回每项difficulty、fidelity、limitations、tuning_policy及tunable_joints。可微调16个能影响显示关节的节点：root/spine/chest/neck、shL/shR（肩）、elL/elR（肘）、wrL/wrR（腕）、hipL/hipR（髋）、knL/knR（膝）、anL/anR（踝）。L/R是角色自身左右，角度沿上游局部Euler轴，单位度、顺序Ry*Rz*Rx；不是世界轴。渲染器不显示末端独立旋转，因此head/haL/haR/toL/toR的增量明确拒绝，避免参数被接受却无显示效果；头部位置用neck微调，精确头面朝向仍未实现。

一般每轴允许±30°，jumping为±20°；root_lift_delta一般±0.3米，动作基准离地量（不含场景translation）不能小于动作下限：running 0.1米、jumping 0.15米、其他0。负数可用于减少已有离地量，不能使普通站姿穿入基准地面。未知参数、非有限值、布尔数值和越界值拒绝，不静默截断。这些是工程幅度限制，不能当作解剖学关节极限。骨长固定，整体尺度沿用现有scale，不任意拉伸单根骨骼。

Agent可根据明确生产需求或可见失败原因写入增量→生成新UUID的结构参考→复核→再组织ImageGen输入；记录需求、实际增量、effective_rotations、关节、版本、哈希和输出。超出范围或依赖未实现接触能力时，说明缺口，不以参数加大掩盖问题。这里提供可调用调整接口，不提供自动质量打分、自学习、IK、接触／碰撞／平衡求解；不盲目自动重试或自动批准。

## 来源与能力边界

固定AI Library commit 22ba148db7e7714920b08fecd9b33aa564881915、MIT；继续强校验原engine.mjs与LICENSE，纯FK与上游预设不变。单手叉腰、回头、跳跃使用项目明确记录的rotation_overrides，不冒充上游原样功能。现有注册／审核／UUID／缓存仍是唯一流程，没有新动作数据库或编辑器。

交叠手、持剑攻击、双人抱摔、精确抓握、非人形动作迁移目前明确unsupported。当前模板没有手指、武器或多主体接触约束；Velkhana不能套用人形动作。可执行项亦只到coarse_fk：坐／蹲手部、脚底接触、回头朝向及单腿重心仍需复核。参考图片不是骨骼硬约束。

profile统一升1.1.0；使用新的v03模板刷新了标准中立参考绑定。旧v02模板、prepared包与实验收据保留历史内容，旧版本／哈希失效应重新准备，不覆盖历史记录。正式身份图未变，候选不自动成为标准身份锚点。

## 实际验证

16个动作＋基础／进阶／复杂3组微调均实际Node导出与Blender渲染，并保存UUID、参数快照、原始渲染和缓存收据；详见tests/results/action_catalog_v03/REPORT.md。未调用ImageGen，累计仍31次，不以本轮导出成功声明生成质量提升。
