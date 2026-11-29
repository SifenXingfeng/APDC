# 2026-11-20 原版三组法案图标与选项整理

本页记录图标替换阶段。之后的通用选项解锁、法案门槛、系数及总结词以[原版法案规则更新](../20261120-native-law-rules/README.md)为准；强化版自给自足等选项已按该次后续要求解除特殊国家可见限制。

按用户提供的三个文件夹替换20张法案图标：经济7项、贸易6项、征兵7项。自给自足图标只绑定 `autarkic_economy_improved`，普通版退出选择列表。

原件已归档到 `tools/assets/native_laws/`，来源路径和SHA-256见该目录的 `manifest.json`。运行素材位于 `gfx/interface/ideas/`，64×64、无压缩、保留透明度；20张DDS回读RGBA与PNG逐像素相同。

修正后的实现直接使用原版相同相对路径、同名DDS覆盖19张图标。“经贸受限”原先借用经济法案“孤立主义”的图片，另建 `idea_uncontrolled_exports.dds` 和 `GFX_idea_uncontrolled_exports`，避免两者相互串图。强化版自给自足继续使用原有 `autarkic_economy` 图片绑定，其同名原图已覆盖。

第一版仅新增20个自定义图片引用，未覆盖原路径贴图。用户在14:22启动后的截图仍显示旧图，证明第一版未完成列表换图。第二版已清理第一版的20张无效路径输出及自定义引用；常规18项法案恢复原有图片绑定，经贸受限采用专用绑定，强化版自给自足恢复原有绑定。第二版没有关闭、操控或重启用户正在运行的游戏。

## 从列表移除的13项

| 分组 | 法案内部标识 |
|---|---|
| 经济 | `totaler_krieg_economy`、`national_defense_state`、`new_economic_policy`、`new_economic_policy_2`、`capital_investment_model`、`JAP_war_communism_idea`、`SPR_collectivized_society` |
| 贸易 | `autarkic_economy`、`special_economic_zones` |
| 征兵 | `ETH_chitet_law`、`ETH_chitet_law_peace_time`、`SWI_citizen_militia_1`、`SWI_citizen_militia_2` |

这些法案设置 `visible = { always = no }` 和 `allowed = { always = no }`，不再作为可选项出现。内部定义保留，以兼容既有脚本及旧存档引用；没有删除效果或生命周期回调。当前国家历史没有引用这13项，因此不需要替换开局法案。

保留的20项效果、条件、花费、半年冷却及回调原样保留。相对任务前的法案脚本，只有经贸受限需要改为独立图片绑定。本轮没有解锁原来受限制或隐藏的法案；强化版自给自足的原有可见条件也未扩大。

## 维护与核验

统一入口：

```text
python -X utf8 tools/compile.py native-law-art
python -X utf8 tools/compile.py native-law-art --apply
```

第一条只读检查；第二条根据项目内原件重建。`--import-sources <文件夹>` 仅供明确更新原件时使用，日常重建不依赖桌面。

- [validation.json](validation.json)：20张图标、原生sprite的实际贴图路径及13项隐藏/禁用检查通过。
- [resolved-textures.json](resolved-textures.json)：从原版sprite定义和当前启用的APDC目录联接逐项解析实际贴图，19项原路径覆盖、1项独立贸易图片，全部与PNG像素一致；后加载Toolpack未覆盖这些路径。
- [preservation.json](preservation.json)：对备份的33个法案进行结构比较，除授权的图片/选择范围字段外，其余内容不变；三份文件中的其他idea分组不变，记录最终运行文件SHA-256。
- [backup.json](backup.json)：修改前原始字节备份、SHA-256与备份位置；备份同时保存本轮输入和修改前Git状态。没有回退已有806项已跟踪修改。
- [fix-backup.json](fix-backup.json)：第二版修正前脚本、第一版报告、日志和用户截图的备份位置；同一目录还保存被覆盖的既有贴图，以及被清理的第一版输出。

本轮完成静态语法、绑定、原件及像素检查，未启动游戏，不将这些证据描述为实际游戏画面验收。
