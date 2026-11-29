# 将禁购说明移入设定规则区

用户指出上一轮的 `on_add/custom_effect_tooltip` 仍显示在法案条件部分。上一轮只验证了文字解析与禁运逻辑，没有验证完整悬浮窗位置，因此不能以其后台回归结果证明位置正确。

## 当前实现

仅对经贸受限、强化版自给自足：

- 删除 `on_add` 中可见的禁购说明。
- 在 `modifier` 的末尾增加一个完整的 `custom_modifier_tooltip` 区块：空一行、白色“设定规则：”、红叉“能进入国际市场”、红叉“能购买战略资源”。原有法案效果与真正的选择条件保留。
- 为避免原生市场规则另生成第二个规则区块，将实际的 `can_access_market = no` 放在隐藏类别的 `APDC_native_trade_market_rule` 中。这仍是引擎原生规则，不是文本替代。隐藏类别不增加可选法案或可见民族精神。
- 两项法案添加时同步启用隐藏规则；移除时若另一项仍存在则保留，否则立即移除。通过只检查另一项法案，兼容引擎先增新法案或先移除旧法案的回调次序。
- 原有启动/每日同步补齐旧存档的隐藏规则并清除过期载体。战略资源禁购判定、禁运来源记录与解除逻辑未改。

维护来源为 `tools/economy/native_laws.py` 和独立原生 `common/ideas/APDC_native_trade_rules.txt`、`common/scripted_effects/APDC_resource_blockade.txt`。生成器及检查器要求两处规则说明位于效果区末尾，禁止回到条件区。

## 验证

`native-laws` 检查两项规则区和五组政党排序。`resource-blockade` 增加10项原生市场权限回归，合计57项，覆盖两项法案、立即切换/移除、旧存档状态补齐、退出后恢复原有权限，以及此前全部禁运生命周期。

本轮隔离目录 `D:/APDC_TradeRuleSectionQA_20261120`。实际结果见 `runtime-validation.json`；引擎解析出的完整规则文本见 `resolved-rules-section.txt`，不包含未解析key。备份与保护检查见 `backup.json`、`preservation.json`。本轮没有进行实际鼠标悬停画面验收；位置由说明所在的 `modifier` 效果区与显式区块标题确定，不再依赖 `on_add` 的排版顺序。

后续文案补回：国际市场一行原样恢复原版“（傀儡国与宗主国之间总是互有市场准入）”，傀儡国和宗主国保留原版黄色。仅修改文字及对应维护检查，不改变规则逻辑；此前运行记录保留当时文本，不覆盖为新文案的运行证据。
