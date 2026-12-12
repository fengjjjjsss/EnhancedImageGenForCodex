# 动作能力分级与生产微调

2026-12-09：沿用`assets/poses/registry.yaml`作为唯一动作注册入口。当前21条注册包含16个可执行静态FK候选与5个明确不可执行项。分类是构图与关节配置复杂度，不是质量等级；candidate只说明有可计算参数，不等于动作细节、精确接触或ImageGen成图已经验收。

所有动作profile保持`status: pending`、正式`references`为空。没有因为增加配置而批准任何参考。上轮5个动作的真实渲染与接触缺陷继续作为历史证据；本轮扩展的真实执行／渲染范围以新的实验报告为准，不由本表推断通过。

## 基础动作

| 注册ID | 配置来源 | 当前能力与需微调部分 |
|---|---|---|
| standing_neutral | Rest pose | 自然站立大构型；脚底精确接触未求解 |
| standing_3q | Rest pose | 与站立同骨架；45°是独立镜头要求，不能旋转骨盆冒充，也不能仅运行同骨架就宣布45°镜头通过 |
| hand_on_hip | Hands on hips＋项目左臂覆盖 | 右手叉腰大构型，左臂放下；掌面接触未验证 |
| sitting_neutral | Chair sit | 带中性支撑凳的坐姿；手部和臀部精确接触未求解 |
| wave_hello | Wave hello | 右臂挥手单帧；无手指与掌面方向控制 |
| point_side | Point to the side | 右臂侧向指示大方向；无单独食指和指尖命中 |

## 进阶动作

| 注册ID | 配置来源 | 当前能力与需微调部分 |
|---|---|---|
| arms_crossed | Arms crossed | 抱胸大构型；双臂层叠、手与上臂接触未验证 |
| walking | Walk, contact | 单帧左前右后步态；脚跟／脚尖接触和连续步态未求解 |
| running | Run, passing＋0.15米离地 | 腾空跑姿；无速度、路径或落地时序 |
| crouching | Deep squat | 髋膝屈曲；手臂偏前伸、膝脚接触需复核 |
| looking_back | Look over shoulder＋root归零 | 骨盆不整体转身的胸颈扭转；脊椎扭转合理性需复核 |
| kneeling_one_knee | One knee down | 单膝下降、另一腿前支撑；跪膝与脚部接触未求解 |
| forward_lunge | Lunge | 左前右后的训练弓步；膝脚对齐、接触和重心需复核 |

## 复杂动作

| 注册ID | 配置来源 | 当前能力与需微调部分 |
|---|---|---|
| jumping | Star jump＋项目关节覆盖＋0.22米离地 | 收窄腿距、双膝轻弯的垂直腾空粗姿势；无起落、碰撞或动力学 |
| straight_punch | Straight punch | 右手直拳定格，无真人目标；拳指、轨迹与接触未实现 |
| arabesque_balance | Arabesque | 单腿支撑、另一腿后举的大构型；不保证质心落在支撑面内 |

单腿平衡等复杂动作的“可执行”指FK能计算并驱动预制部件，不代表姿势具有物理可行性。不能据其名称宣称平衡成立。

## 暂不可实现

| 注册ID | 不能完成的核心条件 | 当前处置 |
|---|---|---|
| hands_clasped | 小腹前左掌覆右手的精确掌面／手指接触 | unsupported；不改用抱胸、合十替代 |
| sword_attack | 右手握训练剑、剑身方向与防穿插 | unsupported；当前模板无剑与握持绑定，不用空手出拳或旧双手剑结构冒充 |
| pair_throw | 双人抱持、承重、碰撞与连续摔投过程 | unsupported；单人体静态FK不能实现完整交互 |
| precision_grip | 手指与物件表面精确抓握 | unsupported；没有手指、抓握点或接触约束 |
| creature_retarget | 四足独立双翼等不同拓扑的动作迁移 | unsupported；固定人形适配器不能通用重定向 |

这些profile同样保留需求和失败原因；其`execution.status: unsupported`、`adapter: null`，微调幅度为零。增加参数不能绕过能力缺口。

## 给每个动作预留的微调空间

每个可执行profile的`execution`包含原始上游预设、项目`rotation_overrides`（需要时）、`root_lift`、`fidelity: coarse_fk`、`limitations`与`tuning_policy`。默认关节微调幅度为每轴30度，跳跃缩小为20度；根部离地量微调幅度为0.3米。这里是工程幅度上限，不是解剖学安全范围、关节极限或平衡保证。最终可接受范围由执行器与生产任务共同检查，不因配置允许就认为合理。

生产调整应相对已版本化的基础动作计算，并记录请求增量、实际采用值及来源；不能以“最近一次结果”不断累加。位置、整体朝向、整体尺度和相机沿用现有场景调整，与关节动作分开。若动作需要保持接地／腾空、接触点或叙事方向，应单独检查这些结果。

实际接口见ImageGen/docs/REGISTERED_ACTIONS.md。list-actions列出16个可微调节点；当前渲染器不能显示head／手端haL/haR／趾端toL/toR的独立旋转，因此这些增量明确拒绝，不能把接受数据当作显示生效。跑步基准离地量（不含场景平移）至少0.1米、跳跃至少0.15米，其他至少0米。原21关节拓扑和骨长仍保留，未提供任意骨长修改或末端朝向解算。

Agent可以根据明确生产要求提出范围内微调；参数导出成功不能替代视觉复核。当前不提供自动动作质量评分、自动人体接触／IK解算或自动批准。用户批准结果成为参考时仍走既有候选审核，不用最新生成图覆盖身份锚点。

## 来源与版本

执行候选继续复用AI Library固定commit`22ba148db7e7714920b08fecd9b33aa564881915`的单人体预设与纯FK，MIT；源码与许可证沿用`ImageGen/tests/experiments/humanoid_export/vendor/`，不下载新模型、插件或依赖。手叉腰、回头、跳跃覆盖角度为项目自行定义的粗构型，不能描述为上游原样实现。

本次profile统一为1.1.0以记录分级、能力边界和微调策略；历史调用保留旧版本、旧哈希。已生成任务不得回写为新版本；旧未执行准备包及依赖旧profile字节的模板绑定应重新准备。新版profile使用明确的字节保留属性，避免检出换行转换破坏哈希溯源。
