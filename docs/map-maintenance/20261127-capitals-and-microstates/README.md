# 2060 开局首都与欧洲四国

本轮核对了 172 个开局拥有领土的 tag，调整了 35 个既有国家的首都，并新增 4 个国家。完整名单、选址依据和新旧胜利点分数见 [capital-plan.json](capital-plan.json)。

| 国家 | Tag | 开局首都 | 州 ID | 地块 ID | 胜利点 |
| --- | --- | --- | ---: | ---: | ---: |
| 安道尔公国 | AND | 安道尔城 | 1655 | 14477 | 1 |
| 摩纳哥公国 | MCO | 摩纳哥 | 1661 | 14476 | 1 |
| 圣马力诺共和国 | SMR | 圣马力诺 | 1660 | 14475 | 1 |
| 梵蒂冈城国 | VAT | 梵蒂冈城 | 1659 | 14478 | 1 |
| 意大利 | ITA | 罗马 | 2 | 9904 | 20 |
| 低地联盟 | LLU | 布鲁塞尔 | 977 | 516 | 15 |
| 北欧联合王国 | NOR | 哥本哈根 | 37 | 6287 | 15 |
| 德国 | GER | 美因河畔法兰克福 | 1651 | 589 | 25 |
| 上帝旅 | GDB | 维多利亚城 | 479 | 2083 | 25 |
| 中国 | PRC | 西安 | 728 | 7418 | 50 |
| 美国 | USA | 华盛顿哥伦比亚 | 1165 | 3957 | 20 |

意大利旧罗马（14478）改名为梵蒂冈城，蒂沃利（9904）改名为罗马。罗马从 1 分升至 20 分，梵蒂冈城从 20 分降至 1 分。摩纳哥与圣马力诺各新增一个 1 分胜利点，新增标记居中并避开河流。全图共 5,449 个胜利点、20,294 分。新首都低于旧首都时互换分档。朱巴与同州的尼穆莱同为 5 分，因此分别改为 6 分与 4 分，使朱巴在首都州内单独居首。

四国在各自州开局拥有、控制并取得核心。西班牙和意大利在这些州原先有效的核心继续保留。四国同步注册十语国家名、三档国旗、地图颜色和随机人物姓名库。初始政治沿用本项目已有的通用开局结构，安道尔、摩纳哥和圣马力诺为保守主义，梵蒂冈为原教旨主义。国旗按各国资料制作。[安道尔政府](https://www.govern.ad/ca/identitat-institucional) · [摩纳哥宪法](https://journaldemonaco.gouv.mc/Journaux/2002/Journal-7542/Constitution-du-17-decembre-1962-revisee-par-la-loi-n-1.249-du-2-avril-2002) · [圣马力诺政府](https://www.gov.sm/pub1/GovSM/dam/jcr%3A4c83a7bd-1304-4d7f-b023-5320f04987c3/Consolidato%20Dichiarazione%20diritti%20cittadini%20e%20princi%20fondamentali%20ordinamento.pdf) · [梵蒂冈城国政府](https://www.vaticanstate.va/en/state-and-government/general-informations/flag.html)。

## 首都选址口径

- 现实国家按现实首都和用户指定城市定位。玻利维亚选宪法首都苏克雷，南非选行政首都比勒陀利亚。斯里兰卡沿同地块展示斯里贾亚瓦德纳普拉科特。[联合国人口年鉴](https://unstats.un.org/unsd/demographic-social/products/dyb/dyb_2024/) · [玻利维亚宪法](https://www.senapi.gob.bo/normativas/constitucion-politica-del-estado/constitucion-politica-del-estado-plurinacional-de-bolivia) · [南非政府](https://www.gov.za/provinces) · [斯里兰卡外交部](https://www.mfa.gov.lk/national-profile-and-geography)。
- 用户指定日本、喀麦隆和撒哈拉民主共和国在现有领土中选择最大首都。日本为布埃纳文图拉（3 分，唯一胜利点），喀麦隆为杜阿拉（20 分，境内最高）。撒哈拉民主共和国境内没有胜利点，首都设在唯一自有州里奥德奥罗（699）。三个首都州的现有 ID 已符合要求。
- 普拉亚、班珠尔、科纳克里、斯里贾亚瓦德纳普拉科特、姆巴巴内分别与一个既有胜利点共用地块，沿用其地块与得分并使用首都名称。地图配准与命中结果见 [capital-projection.json](capital-projection.json)。
- 非现实国家选境内最高分胜利点，同分时优先考虑既有首都及与国家设定的关系。ATU 和 FLA 境内暂无胜利点，沿用原首都州。ZZZ 继续作为无人区占位。

## 验证与检查点

GER 2060 后台开局推进至 2060.2.1.1。实际自动存档核对了 1701 个州的拥有者、控制者、核心与宣称，171 个开局首都州和 5449 个胜利点。39 个调整或新增的首都通过游戏内首都州判定检查。胜利点名称和冷战颜色通过文件、图片和脚本检查。测试使用独立用户目录，玩家设置及存档哈希一致。首轮发现四个新国家缺少随机人物姓名库，共记录 9 次姓名生成失败。补齐后，针对性后台开局复查中 39 个首都断言均通过，姓名生成错误为 0。[姓名库复验证据](name-generation-recheck.zip)。

[静态检查](static.json) · [开局存档检查](runtime.json) · [冷战地图适配](cold-war-palette.json) · [运行证据](runtime-evidence.zip)。
