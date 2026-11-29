# 战略资源禁购与原有禁运保护

后续显示更正：后台同步事件已隐藏，原版法案五组政党条件已按用户新顺序排列。两项禁用规则现合并在效果区末尾的“设定规则”区块，原生市场规则通过隐藏载体保持实际作用，移除了先前放在条件区的说明。当前实现与运行证据以 [设定规则区更正](../20261120-native-trade-rule-section/README.md) 为准。

2026-11-20用户明确授权后实装。此前仅讨论/隔离探测的方案不作为已实现证据。

## 生效与解除

- 国家标记 `APDC_fully_blockaded` 有效，且贸易法案为 `uncontrolled_exports` 或 `autarkic_economy_improved` 时，`APDC_can_import_strategic_resources` 返回否。
- 所有其他现存国家对其建立真正的原生禁运，原版资源贸易因此受到引擎拦截。不会对自己建立关系。
- 每个禁运发起国保存目标数组 `APDC_resource_blockade_targets` 和按目标索引的 `APDC_resource_blockade_origin@TAG`：1表示本功能新增，2表示原先已经存在。
- 只对来源1新建禁运时移除本次 `embargoed_us` 原生扣分。来源2的完整既有禁运不重发、不处理扣分，也不添加正面好感进行抵消。若其他脚本绕过外交限制、强行删除来源2关系，修复时恢复一份标准原生禁运扣分，避免重复修复叠加；其他关系修正不处理。
- 原生外交有效性钩子 `is_diplomatic_action_valid_embargo` 限制对禁购目标的手动禁运动作（包括解除）；同时保留独立解除别名钩子。非禁购目标、发起国自身的入口预检保持正常。
- 全面封锁标记结束，或不再持有这两项法案时，来源1解除、来源2保留，随后清除本功能的记录。单个目标解除不影响其他仍被封锁的目标。
- 无新增原生外交关系类型，底层仍显示、识别为原版禁运。未新增外交按钮、额外地图或界面。

## 剧情接入

目标国家作用域：

```text
APDC_begin_full_blockade = yes
APDC_end_full_blockade = yes
```

旧接口直接设置或清除 `APDC_fully_blockaded` 继续兼容。新接口主动排队同步；法案 `on_add` 同样排队同步，等待最终法案状态确定，避免两项禁购法案互换时误释放。

同步通过目标事件建立ROOT，再通知发起国事件，保证 `send_embargo`/`break_embargo` 使用发起国ROOT。一般请求经过两次各1游戏小时事件完成。每日一次全局兜底同步负责旧存档、新出现的国家、直接标记变更和其他脚本误撤关系；没有禁购目标时不执行国家两两扫描。日常不重新发送已存在的禁运，不重复追加记录或重新修改好感。

`APDC_resource_blockade_ensure_from` 仅供发起国事件调用，ROOT为发起国，FROM为目标。释放函数同样必须在发起国ROOT下运行。不能从任意ROOT仅切换到发起国作用域后直接调用原生 `break_embargo`。

## 维护与验收

正式源码为独立 `common/scripted_effects`、`common/scripted_triggers`、`common/on_actions` 及 `events` 文件。`native-laws --apply` 保留法案同步回调和已接入的权限判定；不重建本套原生事件。

统一入口：`tools/compile.py resource-blockade`；`prepare`/`verify` 管理隔离测试。本轮备份与原始哈希见 `backup.json`，静态结果见 `static-validation.json`。实际运行结果另存 `runtime-validation.json`，未提供真实鼠标画面验收时不得称已完成视觉验收。

最终隔离GER 2060开局推进至1月12日，47项原生引擎检查通过，详见 `runtime-validation.json`、`engine-checks.log`。覆盖全体其他现存国家禁运、原版钢进口8→0→8、强制再下单仍无进口、新增关系不扣分、原有关系及扣分保留、脚本强制破坏后的修复、两目标同时跟踪与分别/同时解除、两项禁购法案互换、退出法案与清除封锁标记、重复进入退出及外交钩子的目标/发起国上下文。普通原有禁运的目标好感保持−60，新增中立禁运保持原本−10。

前两次诊断分别定位启动作用域/脚本动作内部豁免，以及强制破坏原有关系后修复的扣分重复处理；记录保留在 `first-run-diagnostics.json`、`second-run-diagnostics.json`。最终版本没有本功能相关解析或作用域错误。用户设置、启动器与存档哈希保持不变；私有测试进程和辅助进程均清理，未占用前台。没有做鼠标或画面验收。
