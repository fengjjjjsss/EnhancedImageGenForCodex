# 简单需求也走完整工作流

用户只给主体或“同框”，Agent负责构思缺省部分，不反复追问非关键创作细节。先检查身份、形态、已注册画风与动作、骨架兼容；保留用户原话，把补充设计单独记录。不要从“未提姿势”推导为“无需结构”。

可执行示例：`tasks/examples/mizuki_mizutsune_composition.yaml`。Agent自行填写design：叙事意图、视觉主次、前中后景、环境、光照、色彩、画风及理由、叙事、留白、自行假设、未实现部分；实例填写身份组、位置关系、XYZ位移、尺度、朝向、真实动作ID与可选有界tuning。明确需求优先，不强行套用示例溪谷。

```powershell
.venv/Scripts/python.exe Shared/scripts/subject_rigs.py list
.venv/Scripts/python.exe ImageGen/scripts/reference_inputs.py list-actions
.venv/Scripts/python.exe ImageGen/scripts/reference_inputs.py prepare-composition --plan ImageGen/tasks/examples/mizuki_mizutsune_composition.yaml --blender "C:/Program Files/Blender Foundation/Blender 4.5/blender.exe" --allow-candidates
.venv/Scripts/python.exe ImageGen/scripts/reference_inputs.py validate ImageGen/outputs/drafts/<UUID>/reference_bundle.json
```

这不是自然语言解析器：Agent依据需求写brief，工具校验和执行；没有新建注册、审核、生成系统。prepare-composition复用已有主体解析、三职责提示模板、schema3场景bundle、UUID记录与校验。可选style_id读取当前画风配置和符合条件的参考；只有文字配置时如实记录，不冒充三图质量验收。

初次新组合把通用中性骨架放入场景，CPU Blender输出scene.png、snapshot.json、neutral_scene.blend及收据。所有图片仍为候选；`ImageGen/outputs/composition_cache/<hash>/daily_preset.yaml`是可重用模板。相同计划命中缓存无需Blender；后续镜头、整体位置、人形动作变化可用既有prepare-daily --preset该文件 --adjustments参数，不再构建几何体。缺少Blender且未缓存时明确失败，不自动省略结构。参数、源码、主体profile、动作或模板漂移需重新prepare，历史记录保留。

人形动作实际执行固定MIT AI Library FK；12个主体共享粗略MB01比例，不是12个角色模型。5个非人形主体按四足零翼或独立双翼选择项目自制节点粗模，颈身尾连通、四个足端明确。没有下载第三方模型。非人形注册动作、局部关节微调、蒙皮、物种比例、精细鳍膜／尾弯、接触、物理和注视求解尚未实现，指定此类骨架动作直接拒绝；可以作为清楚标明的文字意图，但不能报成三维执行。旧 `prepare-composition` 的自动构图仍不使用手指；独立共享精细骨架库已提供十指、五趾、可选附肢和 FK/IK 摆姿，需按 [Hero 共享精细骨架库](../../docs/HERO_RIG_LIBRARY.md) 先实例化，再声明本次实际使用了该实例。道具、精确接触和自动场景接入仍不支持。

查看结构图，检查身份分离、尾翼完整、视线方向、前后层次、主次、遮挡、镜头与画框余量。snapshot含世界节点与投影bounds/inside_frame；这些是几何证据，不是审美分数或ImageGen保证。复用收据注明哪个实例运行AI Library、哪个使用自制拓扑、哪张图实际传入。LayoutGPT本次只参考“布局先行”方法，不运行其模型/API；Poseforge未参与此次新入口时不得称其被调用。

生成前逐张查看本地身份、画风、结构图，validate当前bundle，真实传tool_arguments给内置ImageGen；归档真实结果及失败，候选人工审核。工具入口无法拦截Agent绕过脚本直接调用ImageGen，依靠项目Skill与可审计记录落实，不能宣称已强制所有Agent遵从。用户明确文字基线或无结构编辑才可省略结构；其他阻塞要清楚说明。

研究见[构图审美项目审查](../../docs/COMPOSITION_OSS_RESEARCH.md)，主体能力见[骨架绑定](../../docs/SUBJECT_RIG_BINDINGS.md)。评分器未安装，未证明审美质量稳定提升。
