# 隔离墙地块战斗修正

用户授权仅给当前展示柱子的地块添加原生地块修正。所属州每一级隔离墙提供堑壕上限+4%、堑壕速度+3%、陆军攻击−2%、陆军防御+2%，10级分别为+40%、+30%、−20%、+20%。

## 接入方式

`common/modifiers/APDC_isolation_wall_province.txt`定义10档静态修正。`common/scripted_effects/APDC_isolation_wall_province.txt`直接读取同轮模型刷新产生的`APDC_wall_p<地块ID>`标记，没有复制污染判定。包含陆地接壤、沿海接壤与未连接墙段的独立柱子。

原生`add_province_modifier`／`remove_province_modifier`从州作用域精确指定`province=<地块ID>`执行，实际修正存储在地块上，不给州或国家添加动态修正。每地块只保留一个`APDC_wall_position_1—10`，按所属州原生建筑等级换档。移除时仅列举这10个ID，长城等其他修正保留。多来源、多接触边界不重复叠加。

模型刷新末尾追加一次`APDC_wall_province_modifiers_refresh`。独立缓存`APDC_wall_province_level_<地块ID>`确保升级时即使柱子来源掩码不变也会替换修正；柱子消失或墙归零会清除。沿用现有模型刷新时机，包括正常日检查、污染周更新及脚本污染API，不新增周结算。旧存档首次日检查用`APDC_wall_province_modifiers_ready_v1`完成一次正常模型／地块同步，不初始化开局污染、人口、归属或经济。

## 维护入口

- `python -X utf8 tools/compile.py isolation-wall-province --apply`：安装及检查。
- `python -X utf8 tools/compile.py isolation-wall-province`：静态检查、当前拓扑容量、生成幂等与保护哈希。
- `--prepare <新私有目录>`／`--verify <私有目录>`：准备／核对原生测试；工具本身不启动游戏。

完整墙／模型生成器保留挂接。旧即时周预览检查仅认可这一条明确的模型刷新钩子，不能用任意哈希变化绕过保护；本轮兼容结果另存`preview-compatibility.json`，不覆盖此前验证报告。

## 验证与备份

备份位置见`backup-path.txt`；最终文件及哈希见`final-manifest.json`。静态结果见`static-validation.json`，最终实际战局结果以`runtime-validation.json`为准。运行使用独立用户目录及隐藏GER 2060普通开局，保护用户设置与存档，不做电脑控制或占用屏幕。

原生用例覆盖1—10级建筑变化、相同掩码下换档、重复刷新、多来源、柱子消失、拆墙、沿海来源、污染相等时移除及旧缓存迁移。实际存档逐地块核对原生`weather.provinces.*.custom_modifiers`、柱子标记及独立等级缓存，排除整州／国家误挂或重复档位；同时复算自然陆海周结算并保留其他地块修正。

本轮最终通过19项原生断言。自动存档日期2060.2.1.1，4次自然周结算与独立陆海模型吻合；全部13794个候选地块核对通过，284个实际柱子地块各有且仅有一个匹配等级的原生修正，包含42个沿海柱子及2个独立柱子。其余地块没有隔离墙修正，州／国家未误挂。模型柱体、连线和数字朝向的存档标记同样通过；2066个受保护文件哈希未变，包含全部州历史、模型素材、拓扑、着色器与既有污染机制。用户设置及自动存档哈希未变，已停止本轮隐藏测试进程。

完整日志、实际DLC、驱动事件、启动参数及用户文件保护记录见`native-a/`，自动存档副本位于本轮外部备份的`runtime-evidence/`。原有ROM外交接口、部分纹理mipmap及数字开头动态token诊断仍保留在日志中，隔离墙相关错误为0。本轮确认原生地块修正记录及数值定义，没有进行战斗界面截图或视觉对照。
