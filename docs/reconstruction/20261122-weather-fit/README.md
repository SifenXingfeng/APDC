# 地形大图右下侧的原生天气图标

用户要求先核实原版，再修复当前图标落到整个面板右下方的问题。

原版`interface/countrystateview.gui`中，`province_info_window`内的地形图片位于0,0。泥泞、积雪、天气、气温与不可通行图标前的原生注释明确指出，它们的位置由文件上方的`countrystateview_weathericons_position`和`countrystateview_weathericons_offset`控制，图标自身0,0会被原生界面代码覆盖。原版共享起点375,25，间距−40,0；地形图为413×70，表现为图片右下侧向左排列。

APDC的地形图片在同一容器内右移30居中，所以共享起点应为405,25。此前污染度适配把province_info_window整体下移86后，又将共享起点下移86至405,111，导致图标重复下移并落到底部建筑区域。

修复仅移除`pollution.adapt_state_panel`对共享起点的额外纵向平移：运行GUI的共享y从111恢复25。x=405和向左间距−40不变，五类图标都继续使用原生显示、顺序与悬浮效果。关闭／焦土的右侧锚点补偿以及新增重建栏保持。

`tools/compile.py reconstruction-qa --layout-only`已读取原版共享参数和实际地形图尺寸，并将原生覆盖纳入控件位置计算；全部56个原有控件中仅这五种图标按预期上移86，其他坐标与原生属性一致。重新构建产物和当前GUI相同，锚点适配幂等；不能再用旧版仅比较GUI局部坐标的方法作证。

本轮只修改一个运行位置参数，不启动游戏、不修改素材、人口或系统结算。验证证据见`layout-validation.json`，备份和保护哈希见`checkpoint.json`；没有新增游戏画面目视验收的声明。
