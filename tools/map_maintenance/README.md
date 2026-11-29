# 地图维护基线

本目录保存移植后地图收尾需要的固定数据，不参与游戏直接加载。

2026-11-19战略区域飞地检查已完成：科拉半岛、下瓦尔托夫斯克及南乌拉尔断开部分共35地块改隶，六个区域恢复陆地连通；州界与全部政治／经济数据保留。最新检查点在原地图档案后追加完整战略区域覆盖档案，恢复时须应用 `latest_checkpoint.json` 中的 `map_checkpoint_overlay_archives`。统一扫描／计划／验收入口为 `tools/compile.py strategic-regions`；见 [本轮证据](../../docs/map-maintenance/20261119-strategic-enclaves/README.md)。

地块改隶或增删州后，先完成州历史、政治基线、战略区及其他地理引用，再用统一入口预检冷战和地区机制的派生数据。

```powershell
python -X utf8 tools/compile.py map-finish --backup "<本轮改划前备份目录>"
python -X utf8 tools/compile.py map-finish --backup "<本轮改划前备份目录>" --apply
```

备份目录的 `project-before.zip` 须含改划前州历史、污染与重建度基线、陆海污染上限脚本、地图输入和现行冷战几何、脚本及遮罩。默认只读，列出州来源、混合分区、陆海改动、开局人口与重建度结果。已确认的混合分区可用 `--overrides <确认文件.json>` 提供，例如 `{"bands":{"1647":"yellow"}}`。改变地块 ID 时先建立与固定来源的映射，再处理相关州的数据。

州界变动时先将现实人口格网与最新州界重新叠加，更新 `tools/assets/reconstruction/real_population_source.json` 指向的州人口表及校验值。最终污染度确定后按分区配额计算开局人口基数。州界、污染度和分配基数一致时采用黄区隔离的 300 个月迁移结果。已核定的微型国及孤岛人口校正随真实地理身份维护。[25 年开局人口推演](../../docs/map-maintenance/20261128-opening-migration-yellow-isolation/README.md)

应用时隔离构建冷战几何，同步州历史中的污染块、全球开局人口、陆海默认上限、扩散与归还邻接及人口迁移海路。重建度由原运行脚本按最终污染度初始化。本轮备份目录保存 `geography-finish.json` 及受影响文件的写入前档案。清单另列需要补做的污染云和隔离墙几何；模型处理和 2060 开局验收仍按 [项目地图维护规则](../../AGENTS.md#地块调整后的污染度与重建度适配) 完成。

- `original_economy` 保留原 GF 地图的 1133 州人口、资源和地块基准，现用于按地块数比例复算资源。
- `original_economy_provenance.json`：来源文件指纹与版本凭据。
- `imported_definition.csv`、`imported_provinces.bmp`：导入时的地块身份与图形基准；修改地块 ID 或形状时先建立来源关系。
- `imported_apdc_states`、`current_state_files.json`：移植完成的 APDC 州历史与正式文件名，包含主项目身份及保留的州级元数据。
- `initial_territories.json`：最新权威 APDC 初始所有者、控制者、核心、宣称。
- `tag_mapping.json`：已确认的 GF 身份到 APDC 身份映射；SUD 是按州拆分，不是单一 tag 字符串替换。
- `modern_victory_points.json`：现代城市宿主、分数和十语名称；保留用户明确指定的麦地那落点。
- `imported_allocation*.json`：导入数值的分配凭据。内部 GF 绝对路径是来源记录，不是当前 APDC 文件路径；当前路径以 `current_state_files.json` 为准。

后续修改需同步当前基准；保留本轮固定原经济基准的原貌。完整执行规则见项目根 `AGENTS.md`。
