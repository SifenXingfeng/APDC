# 完整浓度污染云造型与动画

本轮按用户要求制作100%“实体状态”（完整浓度）的墨绿色漂浮烟云，内部零星雷暴闪光，白底展示。保留自然烟雾的半透明薄边与空隙，不把“完整浓度”误作一块完全不透光的硬表面。

## 源文件与交付

- `APDC_pollution_cloud_full.blend`：Blender 4.2可编辑、自包含的体积云源模型；11个云体，其中7个主要云团及4个薄雾边缘，程序噪声、缓慢漂移、内部闪光、镜头及灯光均含在文件内，无外链贴图。
- 固定斜俯视镜头；动画12秒，24fps，288帧，1600×900。主云团动作及噪声域按12秒周期闭合；2.58、7.21、10.42秒附近有三组短促内部闪光，第二次闪动位于各主闪后3帧。
- `preview_0031.png`及`preview_0062.png`为透明底检查图；桌面对应静帧已合成纯白底。
- 白底H.264 MP4、可编辑`.blend`和白底静帧交付到`D:/Desktop/APDC 污染云模型预览/`。
- `frames/`是可重新生成的透明RGBA渲染缓存；视频完成并验收后可移到项目外保存，不是游戏运行内容。

## 重建

统一入口`tools/compile.py pollution-cloud-model`：

```powershell
python -X utf8 tools/compile.py pollution-cloud-model --stage build --blender 'D:/APDC_ArtTools/blender-4.2.23-windows-x64/blender.exe'
python -X utf8 tools/compile.py pollution-cloud-model --stage still --frame 62
python -X utf8 tools/compile.py pollution-cloud-model --stage render
python -X utf8 tools/compile.py pollution-cloud-model --stage encode
python -X utf8 tools/compile.py pollution-cloud-model --stage verify
```

Blender在后台运行，无屏幕录制、前台应用操作或游戏启动。最终使用EEVEE体积渲染、体积阴影、32抗锯齿采样，透明序列在编码时合成纯白背景；不会生成黑色底板。未闪光时闪电线隐藏，避免零强度自发光表面显示成黑线。

## 游戏接入边界

本轮交付的是实际可编辑、带动画的Blender体积特效源及其渲染视频，不是已实装的HOI4粒子或州实体。Blender体积着色不能直接当作原生`.mesh`体积材质使用；后续走二维瓦片路线时，需要烘焙贴图/动画并完成引擎内材质和挂载验证。现阶段没有安装任何运行事件、建筑、实体、粒子或污染度联动，也不借白底视频声称动态透明度接口已通过测试。
