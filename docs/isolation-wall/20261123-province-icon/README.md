# 隔离墙地块图标与效果更新

用户提供的`D:/Desktop/隔离墙1.png`按37×47原始RGBA像素归档为`tools/assets/isolation_wall/province_icon.png`，无损转DDS；建筑列表图标保持原件。

`interface/countrystateview.gui`的原生`custom_icon_container`为`APDC_wall_position_1—10`分别注册`<静态修正ID>_icon`，沿用原生所选地块的可见性及图标排布，不通过州级UI扩大显示范围。仍直接复用有柱子的地块修正，不给无柱地块、湖泊或整个州额外挂修正。

各等级原生名称均为“隔离墙”，即时`pdx_tooltip`为黄色标题；`pdx_tooltip_delayed`显示对应档位的合计数值。效果标签使用原版本地化宏，增益绿色，攻击惩罚红色，不展示内部ID或等级名称。

每级效果：堑壕速度+3%，堑壕上限+2%，陆军防御+4%，陆军攻击−4%。10级分别为+30%、+20%、+40%、−40%。同一地块仍仅一个匹配档位，多污染来源不叠加。

`tools/isolation_wall_province.py`维护实际效果；`isolation-wall-province-icon`维护PNG→DDS、原生控件和十语悬浮文本。完整州面板生成器保留控件，完整地块修正生成器保留展示。旧保护检查只接受本轮写入清单中前后哈希均匹配的合法修改。

静态检查及保护文件结果见`static-validation.json`，运行证据见`runtime-validation.json`。UI位置及悬浮时序未作前台画面验收，后台编译和本地化日志不能替代视觉确认。备份路径见`backup-path.txt`；最终文件见`final-manifest.json`。
