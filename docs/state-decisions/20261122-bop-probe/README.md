# 原版权力平衡决议列表复用核查

本次只核查路径，不替换正式地区决议。隔离目录为`D:/APDC_StateBOPProbe_20261122_A`，2060德国普通开局，主项目及测试驱动同时加载。

## 结论

可以复用权力平衡的原生专属决议分类：普通条目、进行中条目、限时紧急任务均在原版权力平衡窗口显示，国家决议页不重复展示它们。

不能仅通过现有脚本GUI挂载方式，把完整的原生列表直接复制到地区侧栏。原生列表的运行绑定没有随GUI模板复制，实际得到空的列表容器。保留地区侧栏和按所选州切换的原要求时，不能将这一原生控件移植路径当作已成功方案。

这个结果不等于引擎中不存在任何未知实现方式；结论限定于本机1.20的正常模组配置／已公开脚本接口，以及下述实测路径。没有修改或注入引擎，也没有开展无限制的二进制接口探索。

## 实测

1. 原生BoP通过`decision_category = QA_bop_category`绑定决议组。原生按钮打开的窗口显示普通可执行决议、300天持续项目、300天紧急任务，点击普通条目实际写入`QA_BOP NATIVE_CLICK`。
2. 使用未改名的完整`powerbalanceview`原版GUI模板，在`player_context`脚本GUI下创建第二个窗口；所有原生子控件名称也保持原样。对照窗口只显示模板占位标题及空容器，原生窗口同时有四行真实内容。见[native-and-cloned-bop.png](native-and-cloned-bop.png)。
3. 将同一完整模板挂在`selected_state_context`下，父窗口为地区面板中的测试钩子。实际选择勃兰登堡后，地区面板正常显示；模板窗口仍为空列表。见[selected-state-clone.png](selected-state-clone.png)。
4. 国家变量从州65切换为64时，原生BoP正确从`STATE 65 DECISION`切换为`STATE 64 DECISION`。这说明按州筛选内容本身可实现，未解决的是将原生列表控制器接到地区窗口。见[native-filter-state-64.png](native-filter-state-64.png)。
5. 进行中的持续项目和紧急任务确实没有出现在国家决议页。见[national-decisions-bop-exclusion.png](national-decisions-bop-exclusion.png)。
6. 原生BoP窗口随政治页切走而关闭，复制的脚本窗口则保留。官方随游戏文档未提供用于在地区入口直接打开原生BoP窗口或给另一个自定义列表绑定该控制器的脚本效果。

## 验证方法与边界

测试工具为`tools/compile.py state-bop-probe`。私有测试窗口运行在单独桌面，不切换输入桌面、不移动用户鼠标、不向用户桌面注入键鼠。专用点击助手只调整记录匹配的私有窗口位置，向该窗口发送消息，并恢复其位置；用实际回调日志和画面变化确认动作生效。

最初直接发送鼠标消息没有触发回调，这些消息不算点击证据。之后以私有窗口坐标适配方式成功触发`QA_BOP SWITCH`、原生BoP打开、`QA_BOP NATIVE_CLICK`、作用域切换及真实地图州选择，相关操作和截图才作为证据。不会把“消息发送成功”当成界面操作已完成。

原版来源为游戏本体`common/bop/ITA.txt`、`interface/powerbalanceview.gui`、`interface/countrydecisionview.gui`、`common/scripted_guis/_documentation.md`及`documentation/effects_documentation.md`。网上检索未取得更强的直接实现证据，结论依据本机原版文件和运行结果。

所有测试定义仅位于隔离驱动中；`runtime-protection.json`保存23份正式地区决议运行文件的前后保护哈希。开发入口登记修改前字节已按上次完成检查点哈希核验，保存在主项目同级`.codex_backups/APDC/20261122-2203-state-bop-probe`。完整结果、用户文件保护与进程退出记录见`result.json`。
