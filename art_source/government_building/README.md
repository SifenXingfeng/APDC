# 政府大楼

[可编辑 Blender 源文件](APDC_government_building.blend)按确认的正面参考建模。正面朝 Blender −Y，地面为 Z=0。楼体、屋顶旗帜和渲染场景各有可编辑集合。按预定的游戏坐标轴转换，建筑连同旗杆和旗帜在整个动画周期内的最大尺寸为 **5.90 × 3.408 × 3.742**，顺序为宽、高、深。 [模型校验](model-validation.json)

旗帜使用 24 FPS、3 秒的骨骼动画。播放范围为第 1 至 72 帧，第 73 帧与第 1 帧闭合。旗杆侧的布边在整个周期内固定。 [旗帜预览](renders/flag-loop.webp)

实装接线使用 `Flag.Cloth` 的 `CountryFlagUV`。材质 `Flag | Country Flag Diffuse` 内名为 `APDC_Country_Flag` 的图像节点接收国旗贴图，UV 比例与 APDC 原始旗帜的 82∶52 一致。当前预览用纯红占位图。实装时以 `gfx/flags` 为素材来源，按建筑所在州的拥有国分配对应贴图。旗面与骨骼共用，各国贴图可以单独更新。

重建脚本为 `tools/government_building_model.py`，使用 Blender 4.2 LTS 后台运行。 [正视图](renders/government-building.png) · [斜视图](renders/government-building-angle.png)
