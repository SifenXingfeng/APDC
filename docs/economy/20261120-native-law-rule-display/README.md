# 贸易法案规则显示与政党条件排序

后续更正：用户确认本轮 `on_add` 说明仍出现在条件区。该位置方案已撤销，当前实现以 [设定规则区更正](../20261120-native-trade-rule-section/README.md) 为准。以下记录只保留文字解析和后台回归的历史证据，不作为原显示位置正确的证明。

用户反馈所有贸易法案出现空标题“触发事件”，两项禁购法案漏显示红叉规则，并指定政党条件顺序。

## 修改

- `APDC_resource_blockade_request_sync` 内的后台事件改放入 `hidden_effect`。法案同步回调保留，后台执行方式不变，事件调用不再作为法案效果展示。
- 经贸受限与强化版自给自足的 `on_add` 各添加原生 `custom_effect_tooltip` 规则行，键为 `APDC_NATIVE_RULE_NO_RESOURCE_IMPORT`，内容直接为 `£trigger_no 能购买战略资源`。中文和英文回退文件均包含完整本地化，不通过动态拼键或别名输出。
- 自定义规则文字补齐显示；实际禁购仍由 `APDC_can_import_strategic_resources` 判定，并由已实装的原生禁运生命周期执行。显示文字不参与逻辑判断。
- 战时经济、封闭经济的两个分支、广泛征兵、按要求服兵役，共五组条件的直接执政党条目依次为先锋社会主义、威权主义、独裁制、法西斯主义、原教旨主义。其他OR/AND条件与嵌套DLC分支保留。
- `tools/economy/native_laws.py` 同步维护两项规则文字与五组排序，检查器防止重建回退。资源禁购检查器增加同步事件隐藏检查及本地化原生解析验证，支持 `--output` 将新任务的报告分开保存。

## 验证与边界

`preservation.json` 比较修改前后全部经济、贸易、征兵法案的结构：仅允许上述政党排列与两项说明文字变化，效果、实际条件集合、费用与冷却保持原样。备份见 `backup.json`。

统一检查入口仍为 `tools/compile.py native-laws` 和 `resource-blockade`。本轮隔离运行使用 `D:/APDC_ResourceRuleDisplayQA_20261120`；实际结果见 `runtime-validation.json` 与 `engine-checks.log`。本轮核对原生本地化解析及禁运后台回归，不将其等同于实际鼠标悬停画面验收。
