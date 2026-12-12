# 读取共享主体与形态/服装组

先用 Shared/scripts/subject_assets.py 解析所选ID/参考组；有效profile包含稳定身份及独立服装/形态，references含真实图片绝对路径。按需选择图，不把全套不同服装/形态一起注入。

1. Velkhana为四条步行腿＋独立双翼，长颈长尾；不能用人类18关节OpenPose或将前肢替换成翅膀的wyvern骨架。已有IPAdapter可以接收真实图像，但本轮不声称已验证Velkhana质量，也不开发新的龙骨架ControlNet。
2. Makoto Yuki使用指定reference_set的服装图，身份蓝发/刘海/脸不随服装改变。人格面具、武器、耳机、特效和来源背景均非默认身份约束。
3. 用既有 comfyui_client.py upload 上传所选真实图片，使用返回的load_image_name替换既有API图LoadImage，再通过原run执行。导出或提示词内的文件路径不等于上传。
4. 不使用庄方宜专属LoRA生成这两名新主体，不自动套用旧角色触发词；是否需要其它既有模型/参数由具体后续任务单独决定。没有新增模型下载、训练或节点改动。

本轮只验证共享资产可解析与输入准备，不调用ImageGen或ComfyUI生图，也不把共享导出测试当本地生成质量验收。入口与参数保持原客户端不变。
