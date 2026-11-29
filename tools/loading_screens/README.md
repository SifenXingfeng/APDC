# 编号加载图导入

当前输入为 `D:/Desktop/加载图定图/1.png` 至 `62.png`，按文件名中的整数排序。

第14张专用于主菜单，路径为 `gfx/loadingscreens/apdc_mainmenu_14.dds`。游戏会将默认主菜单纹理追加进背景列表，因此该图不再显式写入 `common/frontend/backgrounds/base_backgrounds.txt`，也不另存一份普通加载图。

其余图片依次覆盖当前27个原版/DLC大图路径；原版路径用完后，29—62号图片使用34个 `load_apdc_<编号>` 新路径。显式背景表61项，连同引擎加入的主菜单图应为62项。

`import_images.py` 先备份当前运行文件、输入、日志及用户设置，再在外部备份目录生成并检查素材，最后替换项目内文件。旧图片中仍需覆盖的路径写入新图，原始字节保存在备份中。

全不透明且通过色差检查的加载大图使用 BC1 DDS，其余大图和主菜单使用 BGRA32。所有大图保留原尺寸，逐张检查 Alpha、全图误差和暗部误差。每张另配 192×144 缩略图，保持比例并在需要时留透明边。当前 62 张源图均为 1920×1440。

默认只生成备份和待导入文件：

```powershell
python tools/loading_screens/import_images.py
```

确认本次来源和现场后，执行替换：

```powershell
python tools/loading_screens/import_images.py --apply
```

不要把旧任务的输入目录或备份当作当前授权。程序每轮核对本机原版/DLC大图清单；原版新增路径时先更新映射，再重新导入。

输出映射、哈希及本次验收见 [本轮记录](../../docs/ui/20261109-loading-images/README.md)。背景图任务只核验加载与主菜单，不扩大为地图或战局测试。
