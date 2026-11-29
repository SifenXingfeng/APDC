隔离墙地块修正：`isolation-wall-province --apply`按同轮柱子标记给具体地块添加1—10档原生静态修正；每级堑壕上限+4%、堑壕速度+3%、陆军攻击−2%、陆军防御+2%。升级换档、柱子消失清除，多来源不叠加；默认检查，`--prepare/--verify`准备／核对私有原生用例及实际地块记录。详见[地块战斗修正](../docs/isolation-wall/20261123-province-modifiers/README.md)。

隔离墙即时预览：`isolation-wall-preview --apply`让每周变化、陆海来源明细和增减箭头直接按原生隔离墙等级读取0—10级预计算结果，完工／升级／拆除无需等待日或周更新；只更新预览，不额外结算污染。默认检查，`--prepare/--verify`准备／核对私有原生用例。完整污染与隔离墙构建器保留此扩展；模型等级缓存与预览等级缓存分开。详见[完工即时生效](../docs/isolation-wall/20261123-live-preview/README.md)。

隔离墙接缝：`isolation-wall-joints --apply`将整条墙首尾与柱体统一取样，相邻段共用高度，Joined顶点程序取消逐段中心重复贴地；默认检查全部接缝、正反面、裁切及原资产保留。详见[连续接缝高度](../docs/isolation-wall/20261123-continuous-joints/README.md)。

# APDC 开发工具与统一入口

隔离墙绕湖：`isolation-wall-lakes --apply`按连续湖泊组的最高污染来源，把柱子与地块修正放到陆地岸边，连墙继续要求实际陆地接壤和岸线接续。默认检查拓扑、旧ID／位置、模型和修正一致性及玩法保护；`--prepare/--verify`准备／核对独立原生用例。湖泊只传递放置判定，不改真实污染与扩散。详见[湖泊岸线规则](../docs/isolation-wall/20261123-lake-shores/README.md)。

隔离墙模型尺寸：`isolation-wall-size --apply`将地图柱子和每块墙体长宽高各减半；墙体以两块缩小件组成一个原跨度实体，柱位、连线、地形接缝和显示实体数量不变。默认检查406个原生mesh、共享接缝及玩法文件保护；从原始导出缓存生成，不累乘已缩小成品。完整模型重建保留该比例。详见[模型减半](../docs/isolation-wall/20261123-half-size/README.md)。

隔离墙数字面朝向：`isolation-wall-facing --apply`按有效污染接触边界选择每条连接的正反面，默认检查；`--prepare/--verify`核验两侧污染交换后的翻面、相等值稳定性、旧方向缓存迁移及实际存档逐连接朝向。180度翻面同步反转坡度和尾段补偿，数字不镜像，原连线、接地和裁切保留；源blend／贴图保留，旧mesh校正为Clausewitz左手坐标并反转三角面顺序，修复数字反读，同时新增缺失的相反坡度mesh。详见[数字面朝高污染侧](../docs/isolation-wall/20261123-facing/README.md)。

隔离墙贴地：`isolation-wall-grounding --apply`修正脚本实体重复叠加海拔的问题，柱体和整段墙以引擎自动地面高度为基准；裁短尾段的落点移到可见部分中点，并补偿顶点横移和坡度，连线端点及原有边界筛选不变。默认检查全部原生放置参数，`--prepare/--verify`准备／核对隔离运行。原始模型和贴图不改，详见[贴地定位](../docs/isolation-wall/20261123-grounding/README.md)。

隔离墙边界接续：`isolation-wall-frontier --apply`按地块公共边界端点上的污染接触线筛选连接，默认检查；`--prepare/--verify`核验旧缓存迁移、真正三角闭环、跨州及陆海接续、污染变化后的连线消失／恢复。柱子位置、朝向、墙段平铺、裁切、资产ID与扩散数值保持不变。当前地图接续条件预计算进`topology.json`，完整拓扑构建也会生成；游戏只判断来源污染条件。详见[连续防线](../docs/isolation-wall/20261123-frontier-connections/README.md)。

隔离墙：`python -X utf8 tools/compile.py isolation-wall --apply`安装独立州建筑、接收端污染扩散减免及陆地／沿海模型；10级上限、每级3000、每级减免10%，先减免再判断0.01个百分点阈值。`isolation-wall --topology`重建当前地块中心、陆海接壤和直线瓦片拓扑；原生材质／mesh由`tools/isolation_wall_export.py`（后台Blender读取源blend）及`isolation_wall_geometry.native_assets`生成到暂存目录后安装。不得用预览柱距44平铺，实际墙体节距为36.2×0.12；原生yaw的正方向与建模软件不同，连接线使用`atan2(dz,dx)`，柱的源正面-Y导出为原生-Z，最终柱朝向使用`-atan2(dx,dz)+pi`。`isolation-wall-qa`核对全部直线端点、开局配置和生成幂等性，`--prepare <新私有目录>`准备原生用例，`--verify <私有目录>`核对实际存档、海陆同步扩散和全部柱体／墙段标记。工具本身不启动游戏。详见[隔离墙实装](../docs/isolation-wall/20261123/README.md)。

污染云运行系统：`pollution-clouds --build`使用已确认动画图集与当前州形状构建100个浓度档位的共享材质、面片及向外羽化遮罩，`--apply`安装，默认检查。州内及边界保持本档位浓度，州外8地图像素渐隐；0%不生成模型。实体不随存档保存，读档后首次日刷新用缓存原生命令自动恢复，不增加日污染或经济结算。维护与接口见[运行素材说明](assets/pollution_clouds/README.md)。

污染云造型与白底动画：`python -X utf8 tools/compile.py pollution-cloud-model --stage build`制作完整浓度的可编辑Blender体积云及静帧；`--stage still --frame 62`检查闪光帧，`--stage render`输出透明RGBA序列，`--stage encode`合成白底MP4，`--stage verify`核对视频。默认交付到桌面`APDC 污染云模型预览`，源文件位于`art_source/pollution_cloud/`；使用后台Blender和FFmpeg，不启动游戏。该源模型是造型与动画小样，游戏瓦片／粒子转换和污染度透明度联动仍须另行制作，不把预览渲染当作游戏实装。详见源目录README。

污染云可行性小样：`pollution-cloud-probe --prepare <全新私有目录>`只在隔离驱动中准备25%/100%透明度候选预设；`--profile <目录> --console <命令>`及`--capture <名称>`仅操作记录匹配的私有测试窗口，单条控制台命令限240字符；`--verify <目录>`只核对正式文件、用户设置和进程清理，不代表视觉效果通过。当前尚未确认自定义粒子和透明度切换，不能作为已实装功能调用。工具不安装正式污染云，也不自行启动游戏。见`docs/pollution/20261122-cloud-feasibility/README.md`。

地区决议：`python -X utf8 tools/compile.py state-decisions`默认只检查；`--apply`从`tools/assets/state_decisions/definitions.txt`和归档素材构建独立后台及侧滑列表。v2不激活原生决议，不在国家决议栏留下进行中项目；旧ID仅为旧存档迁移保留不可执行的定义。`state-decisions-qa --prepare <全新私有目录>`准备隔离的持续项目、即时决议、冷却、一次性、任务超时、主动完成、取消和提前结束测试；`--verify <目录>`读日志核对结果；入口本身不启动游戏。正式条目仍为地区开发，占用5座民工60天，到期减少1级基础设施、增加1个额外通用建筑位，零政治点且可重复。素材直接复用项目有效的原版决议素材，多帧和显示状态按原版区分；未选择普通条目没有进度条控件。制作接口、实测覆盖和引擎限制见[独立地区决议](../docs/state-decisions/20261122-independent/README.md)。

人口密度由已解锁的通用建筑位决定，每个建筑位提供 300K 人口上限。运行逻辑位于 `common/scripted_effects/APDC_population_density.txt`，开局及月度增长上限复用共享建筑的地区刷新，人口脚本继续通过 `APDC_population_apply_delta` 写入。美术原件存于 `tools/assets/population_density/`，用 `python -X utf8 tools/compile.py population-density` 校验，`--apply` 重建界面、美术、修正与本地化。

每月人口虹吸和外迁由密度修正提供，红区和黑区免除四档密度修正。绿区与黄区分别降低人口上限 5% 与 25%。月迁移复用既有地区刷新后的快照，在同一拥有国内按人口比例差分配。沿海地区从每个相邻战略海区逐层找最近的同国海岸，与陆地路线合并去重。海路复用污染系统的物理邻接数组，海区拓扑重建同步生成派发脚本。

人口密度维护入口为 `tools/compile.py population-density --apply`。自然维修按每 40K 人每周增加 0.01 个重建度百分点。消费品、民生周变化和财政采用 [50 亿人口平衡参数](../docs/economy/20261127-population-balance/README.md)。

权力平衡列表复用核查：`state-bop-probe --prepare <全新私有目录>`准备原生窗口与同名脚本窗口的对照；`--profile <私有目录> --click x y --capture <名称>`只操作经过PID及路径验证的私有测试窗口，不切换输入桌面、不移动用户鼠标。核查结果见[原生BoP列表绑定](../docs/state-decisions/20261122-bop-probe/README.md)。该探针本身不启动游戏，不替换正式运行文件。

人口接口核验：`python -X utf8 tools/compile.py population-qa --prepare <全新私有目录>` 准备零人口测试，`--verify <私有目录>` 读取结果；证据见 `docs/population/20261121-zero/`。`--prepare-weekly <全新私有目录>` / `--verify-weekly <目录>` 核验红区每周−10%、尾数、叠加、大人口、黑区清零及所有者／控制者人力保护；证据见 `docs/population/20261121-weekly/`。工具本身不启动游戏。正式人口接口直接维护 `common/scripted_effects/APDC_population.txt`，自定义州修正和同步token分别位于同名 `modifier_definitions`、`synchronized_dynamic_tokens` 文件；污染度构建不会覆盖这些手写接口。

新污染度系统：`python -X utf8 tools/compile.py pollution` 默认检查，`pollution --apply` 使用项目归档构建新开局分布、州历史、污染度计算、地区面板和地图模式。源文件与拓扑位于 `tools/assets/pollution/`；初始值和邻接随地图维护，不用旧污染度／安全度／重建度数据。当前背景524×889，原生48格建筑布局保留。剧情使用州作用域 `APDC_pollution_set_level`、`APDC_pollution_make_black`、`APDC_pollution_clear_black`，后续周来源直接维护独立原生 `APDC_pollution_sources.txt`。规则与证据见 [新污染度](../docs/pollution/20261121/README.md)。`pollution-qa --prepare/--verify/--audit-save` 仅准备或读取私有测试，不启动游戏。

地区面板图标使用 `state-icons` 校验，`state-icons --apply` 从归档重建无损 DDS 和界面绑定。`--import-art <地区图标目录>` 读取地区状态、州类别和特化三个子目录中的 64×64 PNG。自动选择图标和滤镜可分别用 `--auto-icon <PNG>` 和 `--auto-overlay <PNG>` 导入。

污染梯度调整使用 `pollution --recalculate-initial --apply`，复用已归档的州／战略海区距离和标注分类，不重新读取桌面或导入政治。地图拓扑变动须先重新核定拓扑。当前周扩散为差值2%；黄区端点37.5%／12.5%；外围三层7.5%、5%、2.5%，第四层及更远为白区；红区端点保留100%／42.5%。ZZZ隔离的AI策略按目标TAG降低陆上／登陆调兵并关闭攻击执行，不按固定州号挂载。

ZZZ隔离维护：`python -X utf8 tools/compile.py country-isolation --apply` 安装统一国家判断及各系统边界，默认不带参数为检查。隔离不修改州历史、地图或外交遮挡美术，保留直接脚本双向转移领土；规则、原生接口限制及私有测试记录见 `docs/country-isolation/20261121/`。议会、冷战、经济等统一生成入口结束后自动补回已安装的隔离判断。新增自定义玩法的参与国、目标及结算都使用 `APDC_country_is_active = yes`；地理转移效果不使用该判断拦截。

地区面板正式维护：`python -X utf8 tools/compile.py state-panel` 核对已安装的整图、6×8共享建筑位、48槽上限和控件布局。首次导入本轮完整PNG使用 `state-panel --apply --import-source "D:/Desktop/APDC 地区面板美术素材"`；以后 `state-panel --apply` 仅使用 `tools/assets/state_panel/` 归档原件，不读取桌面或逐帧目录。保留原生控件名称、原尺寸图标和原始透明度，按新背景平移资源及底部区域；不改变各州既有解锁槽数。

`state-panel --prepare-qa <全新目录>` 仅准备独立2060德国开局及首都州48槽检查。独立配置关闭边缘滚屏，便于后台画面复核；入口不启动游戏，不更改用户设置或存档。证据见 `docs/ui/20261121-state-panel-48/`。

编译、生成和检查统一从本目录的 `compile.py` 运行，不再为每个新编译器建立独立入口目录。系统子目录保留实现模块、配置、稳定ID和维护资料；它们由统一入口调度。新增编译任务登记在 `compile.py` 的 `TARGETS` 中。

`python -X utf8 tools/compile.py unit-texture-dedup` 检查现有单位网格与贴图。安装新的单位资源后可用 `--apply` 合并逐字节相同的 DDS，网格和贴图统一放在 `gfx/models/units/APDC_shared_textures`，原动画目录继续用于动画。脚本会备份改动前资源并验证各材质槽读到原来的 DDS 内容。编辑共享贴图时，需要单独改变某个单位的外观，应先为它建立专用 DDS 并修改该网格的材质引用。

`python -X utf8 tools/compile.py optimize-startup-assets --apply` 安装冷战饼图对称裁切、隔离墙共享坡度网格及加载大图压缩。默认仅在外部目录生成候选并核对。三处也分别保留在冷战界面、隔离墙和加载图的常规生成器中。

`python -X utf8 tools/compile.py building-icons` 核对建筑图条和工厂转换图标。用 `building-icons --source <PNG目录> --apply` 导入整套 46×46 RGBA 图标，或更新 `tools/assets/building_icons/` 中的对应原图后运行 `building-icons --apply`。私营工厂使用第 52、53 帧，强化电网和大容量电网使用第 56、57 帧。

工业建筑列表按原生建筑注册顺序排列。`shared-buildings --prioritize-specialized` 将特化类建筑排在 `common/buildings/00_buildings.txt` 的共享槽位建筑开头，紧接强化电网、大容量电网。常规生成入口沿用同一顺序。

城市街区源模型由 `python -X utf8 tools/compile.py city-block-models --render` 生成，共 7 类 25 个独立布局，输出为 Blender 模型及预览。`--output <目录>` 可隔离构建，`--region <地域预设>` 可在独立目录生成一套指定的屋顶、立面及气候构件组合。该入口仅制作源资产。 [城市街区制作记录](../art_source/city_blocks/README.md)

`city-sprawl` 用 GHSL 建成区与聚落格网更新 2060 开局的城区外观，按州类别与污染调整范围，分配自制街区、同步夜光并清除重叠树木。`--build --stage <目录>` 生成独立暂存件，`--build-streets --stage <目录>` 复用城区分配图重建建筑和铺装图集，`--apply --stage <目录>` 备份并安装，`--check` 核验地图成品和保护项。重建所需的数据和安装前的原始底图见 [2060 城区维护记录](../docs/map-maintenance/20261128-city-sprawl/README.md)。

候选人、全部冷战行动、合作组织规则及特殊法案直接维护原生文件，不运行编译器。制作说明与可复制模板见 [原生内容接口](native_content.md)。`native-content-check` 是可选只读检查，`native-content-qa` 只准备/核验私有测试，不会启动游戏。

在项目根目录执行：

```text
python -X utf8 tools/compile.py --list
python -X utf8 tools/compile.py native-content-check
python -X utf8 tools/compile.py parliament
python -X utf8 tools/compile.py parliament-check
python -X utf8 tools/compile.py parliament-ui-check
python -X utf8 tools/compile.py parliament-bills-check
python -X utf8 tools/compile.py cold-war
python -X utf8 tools/compile.py economy-backend
```

任务名后面的参数原样传给相应实现。议会支持 `--backup <目录>`、`--assets-only`、`--import-data`、`--game-dir <游戏安装目录>`。`economy` 等旧生成任务仍须先核查各自的输入和副作用，统一入口不会自动执行其他系统或启动游戏。

地区面板贴图导出：`python -X utf8 tools/compile.py state-panel-assets --output "D:/Desktop/APDC 地区面板美术素材"`。按当前启用模组、实际运行日志和有效覆盖关系导出背景、按钮、建筑槽、图标、动态地形／地区修正及国旗；保留原图条并附明确多帧图片的拆分帧，逐张核对原尺寸和 RGBA 像素。`--plan` 只读列出解析结果；`--no-flags` 可省略动态国旗。目标目录须全新或为空；不修改游戏文件，也不启动游戏。

增加 `--vanilla` 可只导出游戏本体与DLC的原版素材，排除全部模组覆盖；`--reference-manifest "D:/Desktop/APDC 地区面板美术素材/素材清单.json"` 可补齐上一份项目素材的原版对应，并生成对应表。项目新增、原版没有的素材单独标注，不使用模组图片冒充原版。

逐帧PNG重新合并：`python -X utf8 tools/compile.py state-panel-assets --merge-frames "D:/Desktop/APDC 地区面板美术素材/08_图条逐帧拆分/GFX_buildings_strip"`。按文件夹GFX名称和原清单定位对应PNG，检查连续帧号、帧数和统一尺寸，逐像素核对后替换导出图条并更新清单；旧图、清单和输入帧保存在项目外备份。仅处理桌面导出素材，不替换游戏DDS。

`python -X utf8 tools/compile.py strategic-regions --output <报告目录>` 根据当前地块位图、州列表及战略区域扫描连通性；报告区分同一陆块上的断开部分与天然岛屿。`--apply-plan <已复核计划>` 在输入哈希仍一致时只调整整州的战略区域归属，保存原字节备份；`--audit` 核对覆盖、连通与保护结果；`--prepare-qa <全新目录>` 只准备独立2060德国开局，`--audit-runtime <目录>` 核对实际存档与进程清理。所有入口均不启动游戏。详见 [战略区域飞地修正](../docs/map-maintenance/20261119-strategic-enclaves/README.md)。

`python -X utf8 tools/compile.py map-finish --backup "<改划前备份目录>"` 预检地块改划后的冷战地图、陆海污染、人口基数与开局重建度；加 `--apply` 暂存并安装变化。输入、分区确认和验收说明见 [地图维护入口](map_maintenance/README.md)。

`python -X utf8 tools/compile.py opening-population` 汇总并检查开局人口计划。加 `--apply` 写入州历史。与地块收尾、污染和重建度构建共用人口基数及 300 个月离线迁移结果。推演固定各黄区州人口。输入变化时按分区配额重新计算基数。单独使用 `opening-population-migration` 使用 `--isolate-yellow` 可从经验证的开局人口和人口上限复现推演。[25 年开局人口推演](../docs/map-maintenance/20261128-opening-migration-yellow-isolation/README.md)

新增特殊法案按[原生内容说明](parliament/special_bills.md)直接写游戏脚本，无须执行编译任务。`parliament-bills-check` 仅为可选的只读检查；`parliament-bills-qa` 只准备或核验隔离测试，不会启动游戏。

议会的全部自定义美术原件、经济体制图标和可选导入Word保存在 `tools/assets/parliament/`；重建只读这里的项目文件，不访问桌面。原件的SHA-256和导入凭据见该目录的 `manifest.json`。修改原始法案Word后，只有明确使用 `--import-data` 才会重新导入已有配置。

开发机运行议会编译需要Python、Pillow、lxml和游戏本体素材。议会可通过 `--game-dir` 或 `APDC_GAME_DIR` 指定本体安装目录。游戏运行只读已经生成到 `common/`、`events/`、`interface/`、`gfx/`、`history/`、`localisation/` 等目录的成品，不执行本目录的Python。

发布创意工坊时可以整体排除 `tools/`；应保留所有游戏运行成品。该约定不表示可以删除开发仓库中的工具、配置、稳定ID或地图权威基线。

政治参考资料与素材维护：`python -X utf8 tools/compile.py political-setup --plan`。`--import-sources` 仅归档本次明确提供的Word和美工原件，`--apply-art` 导入文档意识形态、图标与内嵌国旗；原件保存在 `tools/assets/political_setup/`，后续检查不依赖桌面。开局人员与企业表不参与导入。

只读核对：`python -X utf8 tools/compile.py political-setup-check`。私有后台诊断的准备及审计：`python -X utf8 tools/compile.py political-setup-qa prepare` / `audit`，此入口自身不启动游戏。`--apply-politics` 更新正常开局政治历史及组织，`--apply-display` 更新独立元首显示；本轮矛盾已按用户答复解决，缺专用头像按授权使用原生默认头像；完整记录见 `docs/country-setup/20261111/`。

实际存档只读验收：`python -X utf8 tools/compile.py political-save-check <存档路径> --output <报告路径>`。默认逐项严格比较开局数据。只有本轮已确认苏联既有国策在2060年2月4日改变波兰自治关系及政党比例的后期快照，才使用 `--allow-existing-gameplay`；该选项仍核对存档中的国策完成、关系与日期证据，并单独列出9项变化，不放宽其他国家或字段。

元首显示维护：`python -X utf8 tools/compile.py head-of-state-ui` 默认只读核对；`--apply` 维护政治／外交元首头像与姓名。用户已取消地图／书签选国的君主与委员会显示，全部旧覆盖及7个专用元数据条目已移除；不得重新添加。`--apply-adjustments` 维护本轮取消选国覆盖、恢复黑区原头像、清理81个子类介绍的by署名，以及经济图标尺寸设置。10种经济图标恢复旧版90×90显示尺寸，左上角为233,498。议会生成器保留当前缩放及左上原点。更正记录见 `docs/country-setup/20261111-ui-final-adjustments/`。

合作组织地图模式使用主席国的国家配色，优先读取有效修饰 tag 的颜色。修改国家或修饰 tag 的地图颜色后运行 `python -X utf8 tools/compile.py cooperation-map-palette --write`。省略 `--write` 可只读检查。

原生消费品占用研究使用 `python -X utf8 tools/compile.py economy-native-consumer-qa --profile <全新测试目录>`。此入口只准备隔离的原版引擎测试，不启动游戏，也不修改 APDC 的运行配置。测试分别记录修改后立即读取与次日读取的真实工厂可用数，覆盖取整边界、比例精度、乘法系数、其他项目占用及极端工厂数量。

正式消费品分配由 `economy-backend` 生成 `APDC_economy_native_allocation.txt` 和动态修正，统一入口为 `APDC_eco_sync_public_allocation`。通过原生消费品比例实际扣除，最终不增加国家项目占用；缓存刷新使用同一效果内1→0的临时项目占用。`python -X utf8 tools/compile.py economy-native-allocation-qa --profile <全新目录> --implementation <成品根目录>` 准备真实编译接口的隔离引擎检查，覆盖旧数值缓存、暂停往返、其他项目及原生乘法系数；不启动游戏。新增直接改变原生工厂的脚本在刷新经济前设置 `APDC_eco_native_allocation_dirty`。

`python -X utf8 tools/compile.py economy-law-tooltips` 只维护贸易法案税率、社会发展消费品产出及经济面板法案选项的花费悬浮行，不重新导入Word或修改法案数值。花费沿用原版文案／图标与现有150政治点，已选项隐藏；政治发展等级不加花费行。常规 `economy-ui` 同样保留此规则。

`python -X utf8 tools/compile.py native-law-art` 只读检查原版经济、贸易、征兵三组法案的新图标和选项范围。`--apply` 从 `tools/assets/native_laws/` 的已归档原图生成64×64无损DDS，19张使用原版相同相对路径和文件名直接覆盖；经贸受限原先借用孤立主义图标，单独新增其专用贴图和图片定义。没有新图标的法案从选择列表隐藏、禁止选取；保留其内部定义供旧脚本和旧存档引用。20项保留法案的效果、条件、花费与半年冷却保持原样；自给自足仅保留强化版。仅首次或明确更新原件时使用 `--import-sources <包含经济法案、贸易法案、征兵法案的目录>`，日常重建不读取桌面。详见 [本轮图标与选项记录](../docs/economy/20261120-native-law-icons/README.md)。

`python -X utf8 tools/compile.py native-laws` 只读检查原版三组法案规则；`--apply` 维护通用选项、门槛、意识形态分支、人口系数颜色、两项特殊贸易法案的效果、低战争支持度自动降级及20条总结词，不重新导入Word或重建整个经济系统。原件及总结词归档于 `tools/assets/native_laws/`。全面封锁接口为国家标记 `APDC_fully_blockaded`，对应触发器 `APDC_is_fully_blockaded`，默认未启用；剧情设置/移除此标记即可接入。供需判断使用实际 `APDC_eco_supply_m` 与 `APDC_eco_demand_m`。每日自动降级复用现有经济日循环。`native-laws-qa prepare <全新目录>` / `verify <目录> --output <报告目录>` 准备/核验隔离引擎测试，本身不启动游戏。规则初次实装见 [规则与验证](../docs/economy/20261120-native-law-rules/README.md)，15%/25%等号、意识形态位置与最新贸易效果以 [本轮修订](../docs/economy/20261120-native-trade-revision/README.md) 为准。

`python -X utf8 tools/compile.py resource-blockade` 只读检查原生资源禁购生命周期；`prepare <全新目录>` / `verify <目录>` 准备及核验隔离引擎测试，不启动游戏，也不生成正式剧情内容。全面封锁标记有效且持有经贸受限或自给自足时，`APDC_can_import_strategic_resources` 为否，由所有国家的原生禁运执行。每对关系记录来源：本功能新增为1，原有主动禁运为2。新增禁运仅移除本次原生 `embargoed_us` 惩罚；原有禁运及其扣分不动。封锁期间原生禁运外交动作隐藏，结束后只撤销来源1。新剧情可在目标国家作用域调用 `APDC_begin_full_blockade = yes` / `APDC_end_full_blockade = yes`，主动请求同步；直接设置/清除旧标记也受每日兜底检查。法案更换会请求同步，退出禁购法案同样释放本功能新增关系。源码为独立原生文件，不需编译器分发国家ID。见 [实装与验收](../docs/economy/20261120-resource-blockade/README.md)。

同一检查入口加 `--apdc` 使用主项目真实2060德国历史与加减按钮回调；只覆盖指定的经济运行文件，不修改地图或建筑等级上限。测试目录必须全新，`--implementation` 可指向待安装成品根目录；省略时使用主项目已安装文件。

地图悬浮窗：`python -X utf8 tools/compile.py map-tooltips` 检查，`--write` 维护合作组织与污染度地图的格式及通用成员行；`--prepare-qa <全新私有目录>` / `--verify-qa <目录>` 只准备或读取原生文本核验。合作组织按悬浮州的Controller读取当前成员视图，黄色组织名、逐行小国旗及黄色成员名；无组织为白色。污染度独立两行，数值两位小数白色、标签及状态黄色；长悬浮不追加旧介绍。512个通用成员槽按16个一组跳过空组，覆盖当前全部已注册国家，不按国家或组织ID扩展分支。污染度构建保留入口绑定。证据见 `docs/ui/20261121-map-tooltips/`。

战略海区面板贴图导出：`python -X utf8 tools/compile.py naval-region-assets --output "D:/Desktop/APDC 战略海区面板美术素材"` 按当前加载的原版／DLC／模组覆盖关系解析 `naval_strategic_region_view.gui`，导出背景、按钮、制海权条、统计图标、动态海面昼夜／天气／战斗图片及天气修正图条。保留原尺寸RGBA，逐像素验证，完整图条和拆帧分开，附PNG总览、CSV及来源哈希；不修改游戏素材、不启动游戏。默认输出新目录，已有目录自动另加时间后缀。

同一海区导出入口加 `--vanilla` 输出到桌面“原版 战略海区面板美术素材”，只读取游戏本体和当前启用DLC，不读取模组覆盖；已有APDC素材清单时附路径对应表及像素相同标记，独立保存 `vanilla-export.json`，不覆盖项目版导出记录。

海面仅内部扩散：`tools/compile.py sea-diffusion --apply` 从归档海区初值与标题栏构建运行脚本，陆对陆2%，海陆双向与海海1%，逐来源以0.01个百分点为阈值，低于阈值不扩散，等于时仍扩散，多源加总后封顶最高来源；111海区与全部州先预计算再统一写入，每周一次。没有海区污染显示、地图填色、独立面板、海军污染修正或海区领土／人口效果。435×62标题栏放在x=-1/y=-2，与433宽主背景的轴中心216.5对齐。`sea-diffusion-qa --check/--prepare <目录>/--verify <目录>` 核对保护、数值用例及实际存档的独立同步扩散模型。原有`pollution`构建保留联动和陆地实际海区来源文本。当前阈值规则与证据见 `docs/pollution/20261122-diffusion-threshold/README.md`；海区基础接入记录见 `docs/pollution/20261122-sea-diffusion/README.md`。

历史海区接口研究：`tools/compile.py sea-pollution --prepare-probe <全新私有目录>` 等命令只保留用于复现旧试验，不是正式安装入口；`--build-config` 单独重算已确认海区初值，不安装运行脚本。原面板／修正／天气路线均未做通，最新用户已取消其显示及海军效果要求，不再继续这些试验。

海区人工绑定探针已结束并恢复：A的普通文字表达式未解析，B只读到玩家GER，C父窗口不存在，原生海区名称的脚本表达式也未展开。正常项目没有残留探针或原始key。`--install-binding-probe` 仅为复现这些历史失败结果保留，不作正式界面构建；`--restore-binding-probe` 按清单校验哈希恢复。`--prepare-context-probe <全新私有目录>` 另行准备新版context_aware_text/bound_text接口试验，不安装到主项目；私有窗口未接受控制消息，该补充试验没有得到选中海区的有效结论。详细记录见上述制作状态文档。

海区原生修正栏测试：`sea-pollution --prepare-modifier-panel-probe <全新目录>` 对照固定海区／条件海区／运行地块修正。D/E的自定义海区固定名称在加载时均报invalid modifier，未证明原生列表可用。`--prepare-province-panel-probe <全新目录>` 准备F类地块显示试验：北海保留原版鲨鱼作为阳性对照，Initialize逐个明确寻址海面地块加入四个测试状态；英吉利海峡黄／红由Toggle切换。名称及图标使用原版 `_name`／`_icon` 接口，白／绿定义无效果。只准备独立目录，不改正常APDC数据，不自动启动。F人工显示测试未通过：按钮日志已执行，但用户未见四档图标或黄红切换。用户要求停止这条路线，保留工具及证据，不再安排探针；不能把存档存在修正等同于UI显示或实际战斗效果通过。


新重建度：`tools/compile.py reconstruction --apply`从`tools/assets/reconstruction/`归档生成616×889右侧栏、隐藏工厂／资源修正、上限和人口维修。首次或更新原件加`--import-art <素材目录> --background <PNG>`；`reconstruction-qa --check/--prepare <全新目录>/--verify <目录>`做保护、边界与真实周结算核对。黄／红开局分别为上限80%／60%，白绿满上限。`pollution`和`state-panel`均保留联动。原生脚本接口与独立周来源钩子见`docs/reconstruction/20261122/README.md`。


重建侧栏锚点检查：`tools/compile.py reconstruction-qa --layout-only`比较新增侧栏前后全部原有控件的展开坐标，检查父窗口加宽对右侧／居中锚定的影响，并核对重复适配和重新构建不会再移动控件。关闭／焦土按钮补偿92像素，仍停留在原主面板边缘。见`docs/reconstruction/20261122-anchor-fix/README.md`。


地形天气图标：`reconstruction-qa --layout-only`现同时读取原版共享位置参数与实际地形图尺寸，核对天气／气温／积雪／泥泞／不可通行图标相对地形图的位置；C++覆盖位置时不能按图标自身0,0判断。当前共享位置405,25，向左间距40，与原版相对图片375,25相同。检查记录见`docs/reconstruction/20261122-weather-fit/README.md`。


原版征兵／贸易／经济法案的ZZZ内部隔离条件放入`hidden_trigger`，避免因空国名显示“国家不是”；`country-isolation`重装和法案生成后的隔离收尾均保留这一规则。详情见`docs/economy/20261122-hidden-native-law-isolation/README.md`。


内部隔离条件显示：`tools/compile.py internal-conditions`检查全部相关法案、决议、特工行动、外交触发器、事件及脚本界面；`--apply`只隐藏内部隔离判断及其纯内部条件组，保持正常玩法条件。四个中央隔离接口自身也使用隐藏判断，防止其他间接入口裸露空国名。`country-isolation`重建自动执行同一收尾步骤。实施与验证见`docs/country-isolation/20261122-hidden-conditions/README.md`。


隔离墙外观模型：`tools/compile.py isolation-wall-model`按用户CG制作可编辑柱体、墙段及多视角渲染；源文件在`art_source/isolation_wall/`，默认交付桌面“APDC 隔离墙模型预览”。这是纯美术入口，不安装建筑、模型绑定或游戏脚本；不启动游戏。
# 隔离墙地块修正图标（2026-11-23）

`python -X utf8 tools/compile.py isolation-wall-province-icon`检查当前原生地块图标、各等级延迟悬浮效果、十语本地化和无损图像；`--apply`从归档PNG安装。入口只修改地块图标与其展示，不修改隔离墙建筑图标、柱子规则、模型或扩散。每级效果现为堑壕速度+3%、堑壕上限+2%、陆军防御+4%、陆军攻击−4%；所有等级均称“隔离墙”。完整州面板及地块修正生成器已保留接入。记录：`docs/isolation-wall/20261123-province-icon/`。



## 净化塔与旧医院退役（2026-11-23）

`python -X utf8 tools/compile.py purification-tower`检查当前安装，`--apply`从归档模型数据安装。新塔为5级独立建筑，6000/级，每级−0.5个百分点/周污染与+20%人口自然维修，开局0级。源blend保持原件，导出使用`purification_tower_export.py`；原医院专用工具已退役，不恢复旧医院或旧净化塔。`purification_tower_qa.py --prepare <新目录>`准备私有用例，`--verify <目录>`核对原生结果。记录见`docs/purification-tower/20261123-install/`。
