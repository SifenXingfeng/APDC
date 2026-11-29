# 2026-11-23 移除旧净化塔

用户明确要求删除旧净化塔，稍后另做新版本。此次仅移除旧建筑身份及其依赖；不制作或预设新净化塔。

删除四个专属定义／绑定文件：

- `common/buildings/GFCC_area_buildings.txt`
- `common/technologies/GFCC_tech.txt`
- `gfx/entities/GFCC_area_building.gfx`
- `gfx/entities/GFCC_area_building.asset`

移除`map/buildings.txt`中1652条`GFCC_area_Pollution_spawn`记录，保留其余105372条记录的字节与顺序。这些是显示模型坐标，开局本来没有实际净化塔建筑，未编辑任何州历史。科研统计后台只删除对`GFCC_area_Pollution_B1_tech`的一条研究计数分支，其余经济计算不改。删除四个净化塔专用本地化键及一条无用的旧蓝区说明（提及旧净化塔），保留该本地化文件其他条目及UTF-8 BOM。

原版地面战设施使用的共用mesh／贴图保留，不因旧净化塔曾借用它们而删除。建筑图条共用帧也不重排，以免影响其他建筑。新污染度、重建度、污染云、医疗中心以及国家、领土、人口资源均不修改。

维护同步：`tools/pollution.py`将四个文件纳入旧内容退役清单，防止未来来源更新误带回；地图旧检查器不再强求净化塔生成点；性能修复脚本移除旧净化塔条件的专用修补。AGENTS中的有效生成点要求同步取消旧净化塔，新增明确退役说明。历史报告、固定来源及备份保留当时事实，不进行全库历史文本改写。

静态证据：`static-validation.json`确认游戏运行目录无旧建筑／科技／生成点引用，科研后台可解析，本地化BOM保留，其他模型行逐字节不变，5386个受保护文件哈希未变。删除清单及全部移除坐标见`removals.json`／`removed-spawn-records.json`；现场原件及哈希备份路径见`backup-path.txt`。

恢复覆盖包`map-models-checkpoint.zip`只含当前`map/buildings.txt`；`runtime-cleanup-checkpoint.zip`只含更新后的科研统计／本地化及四个删除路径清单。恢复时在历史基包和既有覆盖包之后应用这次覆盖，并执行删除清单，不得从旧归档重新装回净化塔。最新地图检查点只追加本次覆盖与退役信息，不重置政治关系、州索引或历史人口数据。

一次GER 2060正常新开局已完成并取得2060.2.1.1自动存档；存档没有旧净化塔建筑／技术标识，新污染度及重建度均已初始化。相关建筑、科技和模型引用错误为零，完整日志保留原有无关问题，不将此次检查描述为整个项目零错误。详见`save-validation.json`及`runtime-validation.json`。自有游戏及辅助进程均已退出，用户设置、DLC启用、继续游戏信息和自动存档六项哈希未变。此次为删除内容验证，没有新增UI或模型视觉验收要求。
