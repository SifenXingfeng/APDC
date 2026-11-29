# 污染云可行性检查，未实装

用户本轮只要求确定：墨绿色漂浮烟云、内部零星闪光，以及按州污染度降低透明度是否可做。没有授权正式安装污染云。本次只增加开发探针和证据，正式运行文件未改。

## 当前结论与证据边界

- 引擎自带云、雷暴闪光和半透明粒子，素材结构可定义RGB、alpha、运动、寿命和闪光。原生文件提供了造型基础。
- 已用普通医院实体在真实战局验证`create_entity`的州定位和模型显示。该结果只证明模型接口，不证明自定义粒子事件正常工作。
- 没有在当前版本原生效果文档中发现运行时实体alpha/opacity/color设置接口。现有接口可改动画、移动、位置、旋转、缩放。这不等于证明所有未公开接口都不存在，但不能承诺把州变量直接传给透明度。
- 预定义透明度档位再按污染度替换实体是一条候选路线。25%/100%小样的受控显示及切换尚未验证成功，不能写成“分档透明度已可用”。这不表示发现了时好时坏的故障；0%清除、粒子残留、重启及闪光都没有完成可靠的独立对照。
- 原尺寸复核确认：`mesh-carrier.png`中柏林上方及周围有明显的大片半透明云雾，不能将这张截图描述为“没有云”或凭此判断云雾无法显示。尚未辨清的是云雾来源，未排除原生天气；`no-native-control.png`虽无同样覆盖，但游戏日期已相隔多天，不能当作严格控制天气的删除对照。因此“观察到云雾显示”成立，“自定义云及透明度联动已验证”仍不成立。
- 真正连续、无重启的透明度插值尚未找到确认方案；本轮不承诺其工作量低或保证最终能够实现。大量州同时显示的性能未测试。

## 原生依据

以下路径相对于当前游戏安装目录`D:/SteamLibrary/steamapps/common/Hearts of Iron IV`：

- `documentation/effects_documentation.md:3047`：`create_entity`可指定州、地块、坐标、实体ID、缩放和可见触发器。
- 同文档`destroy_entity`及`set_entity_*`：实体销毁和动画/几何设置；未发现透明度设置器。
- `gfx/entities/weather_entities.asset`：`lightning_storm_clouds_entity`及小型雷暴云实体，用状态事件挂载粒子。
- `gfx/entities/particles.gfx:593`：云粒子包装。
- `gfx/particles/environment/lightning_storm_clouds.asset`：cloud与flash两个子系统，前者使用`ParticleAlphaBlend`，后者使用`ParticleAdditive`；alpha有寿命曲线，属于素材内动画而非州变量绑定。
- `gfx/particles/environment/lightning_storm.asset`：闪光的随机发射、开始时间及寿命结构。

## 隔离测试及局限

A配置：`D:/APDC_PollutionCloudProbe_20261122_A`，PID 41732。B配置：`D:/APDC_PollutionCloudProbe_20261122_B`，PID 41704。均运行APDC的GER 2060普通开局，独立用户目录及私有桌面，不切换用户输入桌面，不注入全局键鼠。所有可用DLC启用。测试窗口的定向消息、私有窗口坐标平移和PrintWindow截图没有接管前台。

A最初将两个粒子定义放在同一新文件，使用无mesh实体；后来在私有驱动尝试origo载体。B按原生目录和命名模式将粒子拆为独立文件，恢复原生alpha随机项及keep_particle/state_time结构；随后只在B驱动热编辑尝试origo_mesh和attack动画。热重载行为本身未独立验证。工具当前`prepare`输出的是B的初始结构，并非已通过的正式制作模板。

A有两条诊断控制台命令超过原生输入行长度，可能被截断；其尾部日志和后续效果不能作为执行成功证据。工具现拒绝超过240字符或含换行的输入。短命令独立发送。

`runtime-validation-A.json`与`runtime-validation-B.json`仅证明37个正式文件的哈希保护、用户设置/继续信息/自动存档保护、探针相关解析错误检查及本次PID/辅助进程清理，不证明视觉效果成立。Steam的Running标志在测试开始前已经为true，不能把本次清理记录解释为修复了该既有状态。

复查入口为`tools/compile.py pollution-cloud-probe`。没有安装正式粒子、运行事件、州模型或污染度联动；不因后续读取本记录而自动实装。
