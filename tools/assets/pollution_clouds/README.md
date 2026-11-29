# 污染云运行素材与构建

用户已确认`art_source/pollution_cloud/`白底动画为100%完整浓度，要求1%一档接入陆地州，并将州界羽化改为向外淡出。`approved_atlas.dds`归档这版288帧RGBA动画，24fps、12秒、16×18帧布局、4096×2592、DXT5；普通地图重建不改变已确认图集。

`surfaces.json`为当前州表面的中心、离地高度、遮罩尺寸和分离区域数；`runtime.json`记录运行约定。`staged/`为可重新生成的运行缓存，不作为第二个可加载模组，也不提交整份重复文件。

```powershell
python -X utf8 tools/compile.py pollution-clouds --build
python -X utf8 tools/compile.py pollution-clouds --apply
python -X utf8 tools/compile.py pollution-clouds
```

开发构建需要NumPy、Pillow、SciPy，以及外部`io_pdx_mesh/pdx_data.py`读写库；当前开发工具位于`D:/APDC_ArtTools/`。这些工具不随玩家运行，普通玩家只需模组本身，无Python、Blender或引擎扩展依赖。已归档图集可独立于临时渲染帧缓存重建运行文件。外部mesh工具来源为https://github.com/ross-g/io_pdx_mesh，本项目不捆绑第三方插件源码。

州形状来自当前`history/states`和`map/provinces.bmp`，不是旧地图快照。遮罩内部始终为1，州外8个地图像素内平滑减到0；相邻州共享世界坐标动画纹理并在羽化带重叠。海区不创建云实体，陆地边缘烟雾可在近岸自然淡出，不读取海上污染数组。

每州一个实体、一个小网格及一个遮罩；离散岛屿可在同一网格中分为多个面片。所有州共享同一动画图集。镜头缩放不改变地理覆盖范围。

2026-11-23用户继续要求消除长边之间的空隙：图集帧只采样纵向24至107行，去掉长边外侧的透明留白，卡片世界尺寸相应从90×60收紧为90×35，放置间距为45×17.5；可见云体不被拉伸，已经紧密的短边方向间距45保持原样。相邻四块云边缘重叠，污染透明度档位及州界向外渐隐不变。此前45×30版本见`docs/pollution/20261123-cloud-spacing/`，现行验证见`docs/pollution/20261123-cloud-lightning-and-trim/`。

用户后续要求在十倍基础上再延长一倍，现为最初间隔的二十倍，原12秒内3次的时间轴映射为240秒内3次，每次闪电自身时长不变，烟云仍按原12秒循环飘动。`pollution-cloud-model --stage quiet`从已确认blend只补导出24张去闪电帧，不保存或改写原blend；缩小后的补帧归档为`quiet_frames/`。运行图集4096×2880的前18行是288帧去闪电烟云，末2行紧凑保存24帧原闪电包络，保持每帧256×144清晰度并遵守引擎4096尺寸上限。材质在新的事件时间上提取闪电亮度差；不是将整段云动画放慢二十倍。`approved_atlas.dds`依旧是原始参考，不得用双组运行图集覆盖它。

0%删除实体；正值按最近整数百分比量化，低于1%的正值使用1%档，最高100%。不修改实际污染度。整数档位转换为0.01—1.00的实体统一scale，由专用顶点着色器逆向抵消几何缩放，仅把该值用于像素透明度。扩大cull_radius覆盖最低档位，防止低浓度云在镜头边缘被过早剔除。

引擎通过`pdxmesh.shader`登记mesh材质，新建独立shader文件不能完成此登记。运行文件保留原版有效pdxmesh的全部定义，仅追加`APDC_POLLUTION_CLOUD_BEGIN/END`标记段；不修改既有地形、海水、边界、地图文字或光照。构建重新合并当前有效文件，不用旧副本覆盖后来合法修改。

`APDC_pollution_refresh_status`调用独立`APDC_pollution_cloud_refresh`。等级变化时以固定ID替换实体，0时销毁；材质使用世界时间，所以替换不重启动画。原版1.20的`set_entity_scale`实测拒绝文档中的scale参数，正式后台不使用此接口。`create_entity`的scale则支持直接读取当前州的数值变量；各州生成预编译原生spawn效果，日恢复不动态解析整段创建脚本。

新开局在on_startup建立模型。显示实体不写入存档，而且on_startup不在读档时触发，所以on_daily_GER用缓存实体命令恢复画面，读档后首次日刷新补回。此过程不重算污染、扩散、经济、人口或重建度；污染仍沿用现有周结算和剧情API即时刷新。旧存档缺少cloud schema时在该次日刷新补索引。后续改变州形状、坐标、悬浮高度或后台缓存格式，需重建并更新schema。

固定实体ID保留区间为7100000＋州ID。不要改为每次自动分配ID，以免更新与恢复时堆叠实体。剧情继续使用现有污染API，不直接写缓存alpha或drawn_level。`pollution`构建保留云刷新钩子。
