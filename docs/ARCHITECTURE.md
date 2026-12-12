# 双路线架构

ImageGen → Shared ← ComfyUI。两生成路线之间没有调用边。Shared 只提供数据/校验/确定性处理。详见 [迁移报告](MIGRATION_REPORT.md)、[共享资源映射](../Shared/RESOURCE_MAP.json)。旧实验与报告保留为历史证据，不是当前流程入口。
