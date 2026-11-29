# 2060 开局政治资料与美术更新

已按2026年11月11日用户指定的两份Word、三个美工目录及后续答复完成。文档内的编辑说明只作为资料；“开局人员与企业”表没有导入。没有擅自增加人物介绍、特质或经济效果。

## 制作结果

- 意识形态重建为9个主类、81个子类，名称、归属和介绍采用意识形态文档；9张主类及81张子类图标整体替换。主类既有颜色、规则和玩法修正值保留。
- 168国开局名称、政府、执政者、党派及党首、支持率、联盟、总理／副总理、经济体制和组织归属更新。明确修正过的矛盾字段以用户答复为准，见 `tools/assets/political_setup/corrections.json`，无待确认项。
- 168面国旗均通过Word关系表直接提取内嵌原始媒体，保存原始字节及哈希，再转换为游戏三种尺寸；没有截图取旗。ATU现有修饰身份也同步开局名称和旗帜。
- 5个合作组织更新名称、图标和66项成员关系。文档没有指定主席，技术锚点不作为主席。开局军事阵营仅德干团结协定，成员为WIS、KOL、MYS、KER、RAS、HYD，使用原版通用阵营图标；未来剧情可用的旧模板保留。
- 10种经济体制图标全部更换，包含市场社会主义，并同步议会面板和开发素材。没有从意识形态Word导入经济玩法。
- 7个君主立宪国家和瑞士采用独立显示身份：实际领导人及国家意识形态仍跟随总理／实际执政者，显示身份不招募、不替代实际领导人。马来西亚按文档九名君主顺序每五年轮值。威廉五世使用现成准确素材，其他15个显示身份按用户授权使用原生默认头像。
- 政治及外交界面头像的悬浮绑定原生 `COUNTRY_SELECTION_CHARACTER_DESC` 和 `country_leader_desc`，姓名来自该角色实际名称键，特质／描述由原生格式器取得，没有自拟悬浮介绍。
- EZO全部现有领土和核心转给OJP并注销EZO；DEN全部领土和核心并入NOR并注销DEN。OJP为旧日本保留地，5个所有州、6个核心州；北欧为20个所有州、39个核心州。13个州文件仅改变国家关系，地块、边界、人口、资源、建筑、胜利点和交通未改；当前关系及冷战身份引用已同步。
- 原有企业、军事／顾问／科学家角色及其非领导人字段保留。新内阁候选直接采用独立原生内容，能匹配的旧候选及回调复用，没有重建旧中央JSON。

## 验收证据

- `static-validation.json`：6316项检查通过，解析279个相关脚本，对照2177个受保护原始文件，确认无待确认字段及越界修改。`native-content-validation.json` 通过。
- 实际GER 2060普通开局在私有桌面、独立用户目录运行，使用APDC与只读诊断／素材预览附加包；沿用用户的DLC禁用清单（为空），不改普通启动器配置与存档。日志记录59天推进，保留的实际自动存档日期为2060.3.1.1。
- `actual-save-validation.json`：4851项检查通过，逐国核对168国、逐州核对1646州关系，核对5个合作组织和唯一六国军事阵营。冻结存档SHA-256为 `04ae13b4f0869aedd160ad10e33887efd3204e76ddd1199e42b0183ed4cd8720`。
- 同一最终游戏版本的2060.2.1.1自动存档曾通过4851项严格开局核对，未保留该轮转存档原件，见 `opening-save-validation-observation.json`。后续3月快照中，苏联既有国策 `aftermath_of_northern_lights_event` 已于2月4日将波兰设为共产主义卫星国，政党比例随既有玩法变为60%／其余各5%。仅这9个字段按存档中的完成国策、自治关系及日期证据单独记录；没有改写该国策或强制重放开局政治数据。
- `runtime-diagnostic.json` 确认用户设置、继续游戏信息及正常自动存档哈希保持原样；相关新错误扫描为空。原有模型重复及DDS mip警告未借本次任务改写无关美术，也不宣称整个错误日志为零。
- `visual-verification.json` 与 `native-render-preview.png` 记录私有渲染预览：检查9个主类图标、8个当前显示头像，静态核对16个姓名键及32处原生悬浮绑定。未发送鼠标／键盘、未切换用户桌面；预览不是原生政治窗口，未做实际鼠标悬浮验收，不把加载成功当作悬浮视觉确认。
- 本次测试进程及辅助进程均已结束，见 `silent-stop.json`。本轮验收完成后未继续启动游戏。

## 备份与维护

原始Word、美工及直接提取的旗帜在 `tools/assets/political_setup/`。本轮修改前原始字节、逐文件前后哈希、全部输入副本和冻结实际存档位于：

`D:/C-Drive-Migration-20260929/Permanent/Users/ASUS/Documents/Paradox Interactive/Hearts of Iron IV/mod/.codex_backups/APDC/20261111-country-ideology-refresh`

`file-manifest.json` 记录原始文件与变动；`inputs-manifest.json` 校验299个归档输入。`states-checkpoint.zip`、`countries-checkpoint.zip`、`runtime-checkpoint.zip` 保存本轮结果；最新指针为 `tools/map_maintenance/baseline/latest_checkpoint.json`。旧地图／铁路检查点继续作为未改变的地图图形和交通凭据，旧经济来源与导入快照保持原貌。

统一入口（默认计划和验收均只读）：

```text
python -X utf8 tools/compile.py political-setup --plan
python -X utf8 tools/compile.py political-setup-check
python -X utf8 tools/compile.py political-save-check <存档路径> --output <报告路径>
python -X utf8 tools/compile.py political-setup-qa audit --profile <独立测试目录>
```

本轮冻结3月存档的复核需加 `--allow-existing-gameplay`，仅允许上述已有国策造成的波兰变化，其他项目仍逐项严格核对。后续常规新增候选人与合作组织继续遵守 `tools/native_content.md`，不为单项原生内容重跑本轮全量导入。
