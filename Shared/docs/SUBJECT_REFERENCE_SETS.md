# 主体形态与服装参考组

主体资产仍位于 assets/characters/，不建立第二个库。角色身份、服装或冰甲形态、画风、姿势和背景分开；default_style 保持 null。default references 只选少量稳定身份图，其余收集图由 image_manifest.yaml 与 reference_sets 管理，不默认一次全部发送。

reference_sets 为映射，每组有 name、description、references（完整批准参考项）、visual_overrides。visual_overrides仅允许 clothing、accessories、form_description，禁止改写不可变身份、发型或ID。选择组不会修改原profile；原有不带参考组的角色保持兼容。不存在/缺图的组会报错，不静默换服装。

```powershell
.\.venv\Scripts\python.exe Shared/scripts/subject_assets.py velkhana --reference-set ice_armor --output Shared/tests/results/velkhana_ice_armor_export.json
.\.venv\Scripts\python.exe Shared/scripts/subject_assets.py makoto_yuki --reference-set p3r_school_uniform --output Shared/tests/results/makoto_school_export.json
```

导出包含有效身份描述、所选服装/形态和逐图相对路径、绝对路径、SHA256、来源。两条绘图路线读取同一导出。导出不是生成，也不把来源版权所有权理解成开放训练/分发授权。

ImageGen使用 `ImageGen/scripts/reference_inputs.py prepare --subject makoto_yuki --subject-set p3r_sees_combat --style anime_cel --structure standing_neutral --request "保持身份，采用所选战斗服" --allow-text-style --allow-candidates`。必须显式说明候选/文字画风实验；不能据此宣称正式画风图或新生图通过。Velkhana使用dragon结构，禁止把wyvern或人类骨架当它的四足独立双翼拓扑。

本批图片按用户本次“自主筛选并注册”的明确委托登记。approval记录delegated_selection_by_user_request，user_individual_visual_review=false：表示委托筛选登记，不表示用户逐图看过。copyrighted_reference_only不是开放许可；license_status:verified只说明所记录的来源/版权事实已核对，不授予训练、商业再利用或再分发权。没有明确委托的新任务仍遵守原逐图批准规则。
