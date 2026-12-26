# 09 Cards

> 所属：[UI元素表](../UI元素表.md)

![Cards 默认页](../ui-shots/154_Cards_默认页.png)

入口：主界面底部菜单 (539,1816) → Cards (200,657)。页面顶部固定菜单 / Card Odds / 信息按钮与深红详情面板，下方为 Cards / Infernals 两个底部页签；Cards 页签是 9 列卡牌网格，Infernals 页签为只读加成汇总。基准截图版本 v2.2.66（1080×1920）。

![Cards Menu Options 弹窗](../ui-shots/155_Cards_MenuOptions.png)

## Cards 主页面

| 序号 | 元素 | 外观 / 别名 | 类型 | 坐标 / 参数 | 状态 | 用途 · 来源 |
|---:|---|---|---|---|---|---|
| 1 | Cards 主页面 / 页面判定 | 顶部左侧菜单按钮、右侧 `Card Odds` 与绿色 `i` 按钮 + 深红详情面板 + 底部 `Cards` / `Infernals` 页签；页面底色 RGB (107,81,82)；未选中卡时详情面板为空、网格直接从面板下方露出 | 区域 + 颜色 + OCR | 顶部按钮见第 5~7 项；详情面板 `[52,216,980,264]`（见第 8 项）；底部页签见第 3~4 项 | ✅ 实测 | 判定当前在 Cards 主页面；与 Infernals 只读页按主体内容区分 |
| 2 | 底部导航 · 关闭 X 按钮 | 红底白 X 方块；常态红 RGB (165,28,41) | 固定坐标 + 颜色 | 中心 (660,1812)；红色填充区 `[618,1776,84,74]` | ✅ 已验证 | 关闭 Cards 回到主界面 |
| 3 | 底部页签 · Cards | 卡牌图标 + 文字 `Cards`；图标框 `[344,1640,72,72]`，文字区 `[300,1716,160,40]` | 固定坐标 | 点图标 (380,1676)；文字中心 (380,1736) | ✅ 已验证 | 切换到 Cards 卡牌网格页签 |
| 4 | 底部页签 · Infernals | 橙色火焰卡牌图标 + 文字 `Infernals`；图标框 `[664,1638,74,74]`，文字区 `[620,1716,160,40]` | 固定坐标 | 点图标 (700,1676)；文字中心 (700,1736) | ✅ 已验证 | 切换到 Infernals 只读加成汇总页签（见第 26~27 项） |
| 5 | 左上 Menu Options 按钮 | 三横线菜单图标；常态红底白图标，弹窗打开态变绿底 | 固定坐标 + 颜色 | `[64,128,64,64]`，中心 (96,160) | ✅ 已验证（开关） | 点击打开 Menu Options 弹窗，再次点击收起（打开态按钮变绿、关闭回红底；见第 21~23 项） |
| 6 | 右上 Card Odds 按钮 | 红底按钮，卡牌图标 + 白字 `Card Odds`；常态红 RGB (165,28,41) | 固定坐标 + OCR | `[706,128,232,64]`，中心 (822,160) | ✅ 已验证 | 打开 Card Odds 掉率弹窗（见第 24~25 项） |
| 7 | 右上信息 `i` 按钮 | 红框内绿色方块 + 白色 `i`；绿底 RGB (0,162,0) | 固定坐标 + 颜色 | 红框 `[944,128,64,64]`，中心 (976,160) | ✅ 已验证 | 静态说明入口，按[通用规则](00-通用规则.md)忽略（脚本不点、不读） |
| 8 | 顶部详情面板 | 深红填充区域，深色描边；未选中卡时整块为空；选中后显示卡名、缩略图与两段品质加成 | 区域 + 颜色 | 外框 `[52,216,980,264]`；内部填充 `[56,220,972,256]`，底色 RGB (156,44,66)，描边 RGB (8,20,24)；面板下方分隔线约 y192~195 | ✅ 实测（空 / 选中） | 显示当前选中卡；也用于确认点击命中的目标卡 |
| 9 | 详情 · 卡牌标题（OCR） | 黑底标签内彩色文字，格式 `<品阶> <卡名> Card`；品阶前缀为 `Gilded` / `Polychrome` / `Infernal`，颜色随品阶变化（金 / 紫 / 橙） | 区域 + OCR | OCR 区域 `[70,236,970,54]`；示例输出 `Gilded Tier 4 Epic Arch Card`、`Polychrome Tier 4 Rare Arch Card`、`Infernal Tier 4 Dirt Arch Card`、`Infernal Arabian Vein Card`、`Polychrome Rainbow Void Portal Misc Card` | ✅ 实测 | 确认选中的卡名与当前品阶；OCR 偶发首字符重复（如 `Sub-Solar S Squid`、`R Rainbow`），需按卡名清单做模糊匹配 |
| 10 | 详情 · 品质加成块（只读） | 两段上下排列的黑底文本块，每段两行：标题 + 百分比 / 倍率加成；示例 `Gilded Bonus:` / `-20% Health, +20% Exp/Loot`、`Polychrome Bonus` / `-50% Health, +50% Exp/Loot`、`Infernal Bonus` / `Gleaming Floor Multi +21.64%` | 区域 + OCR（只读） | 第一块约 `[195,292,800,78]`；第二块约 `[195,376,820,84]` | ✅ 实测（只读，不逐项登记数值） | 说明当前与下一品质效果；脚本定位不需要解析加成数值 |
| 11 | 详情 · 选中卡缩略图 | 详情面板左侧的卡牌缩略图，外观与选中卡一致 | 区域（只读） | 外框约 `[72,316,96,128]` | 📐 量取 | 视觉参考；不点击 |
| 12 | 进度区 · Shard 标签与掉率（OCR） | 两行文字：第一行 `Poly Shard`（Gilded）或 `Infernal Shard`（Polychrome）；第二行 `1 in <掉率>`，示例 `1 in 35000`、`1 in 250q`、`1 in 75000` | 区域 + OCR（只读） | 区域 `[86,508,214,78]`；`Poly Shard` 文字约 x138 起，`Infernal Shard` 约 x86 起 | ✅ 实测 | 仅用于确认当前卡的升阶进度类型；合成触发以第 13 项进度数字为准 |
| 13 | 进度区 · 进度条与 `x/10` 读数 | 横向进度条，中央显示 `x/10`；实测可见 `0/10`、`1/10`、`3/10`、`5/10`、`9/10` | 区域 + OCR | 进度条外框 `[300,518,520,64]`；读数裁剪区 `[340,516,380,68]`，放大 3× 检测模式识别，正则取 `(\d{1,2})/10` | 📐 量取 · ✅ OCR 实测（0/1/3/5/9）；`10/10` 未采集 | 读取 Gilded / Polychrome 卡的 Shard 进度；判断是否达到 `10/10` |
| 14 | 进度区 · Combine 按钮 | 进度条右侧紫底白字按钮 `Combine`，仅 Gilded 卡进度行出现；未满态紫底 RGB (82,52,123)，实测 3/10、5/10 均为该外观 | 固定坐标 + 颜色 + OCR | `[850,512,160,72]`，中心 (930,548) | ⚠️ 未点按；`10/10` 启用态未验证 | 未来用于 Gilded → Polychrome 合成；自动点击前须先实机验证 `10/10` 时的按钮外观与结果 |
| 15 | 进度区 · Ignite 按钮 | 进度条右侧棕底白字按钮 `Ignite`，仅 Polychrome 卡进度行出现；未满态棕底 RGB (107,52,24)，实测 0/10 为该外观 | 固定坐标 + 颜色 + OCR | `[850,512,160,72]`，中心 (930,548) | ⚠️ 未点按；`10/10` 启用态未验证 | 未来用于 Polychrome → Infernal 合成；自动点击前须先实机验证 `10/10` 时的按钮外观与结果 |
| 16 | 卡牌网格 · 滚动区 | 9 列卡牌纵向滚动列表，向下依次是 15 个分类；顶部详情面板固定，网格内容在其下方滚动 | 区域 + 滚动 | 可视网格约 x96..984、y588..1616（底部被页签栏遮挡）；右侧空白边距 x≈1000..1070 可滑动（取 x≈1035）；手指上滑（1500→600）查看后面分类，手指下滑（600→1500）回到前面分类 | ✅ 滚动实测 | 浏览分类与定位目标卡；进入页面时初始位置不保证在顶部，定位前先回滚到顶 |
| 17 | 卡牌网格 · 单卡槽位 | 9 列固定网格；单卡外框 88×128，卡间距：列步进 100、行步进 150 | 固定槽位公式 | 第 c 列（1~9）左缘 x=96+100×(c−1)，中心 x=140+100×(c−1)；设分类标题条顶边为 y_s，第 r 行（1 起）卡顶 y=y_s+118+150×(r−1)、行中心 y=y_s+182+150×(r−1) | 📐 量取（多帧核对） | 按分类内序号推算槽位中心并点击；槽位被裁切时先滚动并重新定位标题条 |
| 18 | 卡牌网格 · 分类标题条 | 贴左边缘的横向标题条，填充 RGB (107,81,82)、顶部 2 px 浅灰边 RGB (148,125,123)，白字分类名；随内容整体滚动 | 区域 + 颜色 + OCR | 尺寸 `[0,y,320,52]`（y 动态）；示例：Veins 标题条顶 y=1062、Archaeology 标题条顶 y=1090；标题文字 OCR 约 x49..270 | ✅ 实测（OCR 可读 Archaeology / Veins / Pets / Ores） | 作为滚动锚点判断当前分类与首行位置；不点击 |
| 19 | 卡牌网格 · 卡牌状态外观 | `Infernal`：橙红底/框、无星标、无进度区；`Gilded`：金/米黄框 + 白色星标，进度区为 `Poly Shard` + `Combine`；`Polychrome`：青紫粉彩虹框 + 白色星标，进度区为 `Infernal Shard` + `Ignite`；`未拥有`：灰暗卡面 + 问号剪影，无彩色边框，点击无响应 | 颜色 / 外观 + 槽位 | 分布在 88×128 槽位内；状态由卡牌边框配色、右上进度区与详情标题共同确认 | ✅ 实测（四种状态均见截图；未拥有灰卡点击无响应） | 判断卡牌当前品质；未拥有灰卡不可选中，脚本跳过 |
| 20 | 卡牌网格 · 选中高亮框 | 选中卡外亮黄色描边，包围 88×128 卡槽并外扩 4 px，约 96×136；颜色阈值 R>190、G>170、B<120 | 颜色 · 像素判定 | 示例：Veins 第 3 行第 1 列选中框 `[92,1476,96,136]`；Archaeology 第 2 行第 7 列选中框 `[692,1354,96,136]` | ✅ 实测 | 确认点击后选中了目标卡槽；配合详情标题做二次校验 |

![Polychrome 选中详情](../ui-shots/158_Cards_选中详情_Polychrome.png)

![Gilded 选中详情](../ui-shots/159_Cards_选中详情_Gilded.png)

![Gilded 3/10 进度](../ui-shots/160_Cards_进度_Gilded3of10.png)

![Infernal 选中详情](../ui-shots/161_Cards_选中详情_Infernal.png)

![未拥有灰卡点击无反应](../ui-shots/167_Cards_灰卡点击无反应.png)

## Menu Options 弹窗

由左上 `Menu Options (96,160)` 打开，面板覆盖在详情面板左上方；再次点击左上按钮可收起。两个复选框均已实测开启 / 关闭并恢复未勾选，脚本不要改变这两个开关。

| 序号 | 元素 | 外观 / 别名 | 类型 | 坐标 / 参数 | 状态 | 用途 · 来源 |
|---:|---|---|---|---|---|---|
| 21 | Menu Options 弹窗面板 | 黑底面板（填充 RGB (8,4,0)），左上黄色标题 `Menu Options` | 区域 + 颜色 + OCR | 外框约 `[68,200,404,236]`；标题 OCR `[86,216,177,33]` | ✅ 已验证（打开 / 点击菜单按钮关闭） | 显示卡牌列表过滤选项；打开态左上菜单按钮变绿，关闭回红底 |
| 22 | Hide Unowned Cards 复选框 | 52×52 金色边框方框 + 白字 `Hide Unowned Cards`；未勾选为深色空框，勾选后显示白勾；开启时出现绿色提示 `Option ON: Hide Unowned Cards`，关闭提示 `Option OFF: Hide Unowned Cards` | 固定坐标 + OCR + 颜色 | 方框 `[88,270,52,52]`，中心 (114,296)；标签 OCR `[152,276,258,31]` | ✅ 实测（开启 / 关闭并恢复未勾选） | 控制是否隐藏未拥有卡；开启后未拥有灰卡从网格移除、后续分类整体上移（实测 Pets 灰卡消失、Drones/Pets 之后内容上移），原槽位公式失效；脚本不得改动 |
| 23 | Hide Maxed Cards 复选框 | 52×52 金色边框方框 + 白字 `Hide Maxed Cards`；未勾选为深色空框，勾选后显示白勾；开启时出现绿色提示 `Option ON: Hide Maxed Cards`，关闭提示 `Option OFF: Hide Maxed Cards` | 固定坐标 + OCR + 颜色 | 方框 `[88,346,52,52]`，中心 (114,372)；标签 OCR `[153,353,228,30]` | ✅ 实测（开启 / 关闭并恢复未勾选） | 控制是否隐藏满级卡；实测隐藏 Infernal 橙卡，Gilded / Polychrome / 未拥有灰卡保留；开启后网格大幅缩短、原槽位公式失效；脚本不得改动 |

![Hide Unowned Cards 开启](../ui-shots/165_Cards_HideUnowned开启.png)

![Hide Maxed Cards 开启](../ui-shots/166_Cards_HideMaxed开启.png)

## Card Odds 弹窗

![Cards Card Odds 弹窗](../ui-shots/156_Cards_CardOdds.png)

由右上 `Card Odds (822,160)` 打开，只读掉率参考，不参与卡牌定位与合成；14 个分类图标页签已逐项点击核对，**没有 Pets 页签**。

![Card Odds 14 分类页签核对](../ui-shots/168_CardOdds_14分类页签核对.png)

| 序号 | 元素 | 外观 / 别名 | 类型 | 坐标 / 参数 | 状态 | 用途 · 来源 |
|---:|---|---|---|---|---|---|
| 24 | Card Odds 弹窗面板 | 棕红底面板，浅灰边框，标题 `Card Odds`；上部 14 个分类图标页签（第 1 行 10 个 + 第 2 行 4 个，无 Pets），下方只读掉率表：表头 `Cards / Card / Poly / Infernal`，行 World 1~4 等；切换页签只改变标题、说明行与表格内容 | 区域 + OCR | 外框 `[66,198,950,1568]`；填充 RGB (123,69,74)，边框 RGB (148,125,123)；标题 OCR `[380,230,321,72]`；页签坐标见下表 | ✅ 实测（14 个页签逐个点击） | 查看各卡掉率；脚本不依赖页签切换，登记坐标与顺序备查 |
| 25 | Card Odds 弹窗 · 关闭 X | 右上角红底白 X | 固定坐标 + 颜色 | 红色填充区 `[934,222,56,50]`，中心 (962,246) | ✅ 已验证（关闭返回） | 关闭 Card Odds 回到 Cards 主页面 |

**Card Odds 14 个分类页签（逐项点击实测，2026-12-26）**

| 顺序 | 页签 | 图标中心 | 页面标题 | 说明行（实测原文） |
|---:|---|---|---|---|
| 1 | Ores | (143,370) | Ore Cards | 1 roll per Ore gained |
| 2 | Bars | (231,369) | Bar Cards | 1 roll per Bar gained |
| 3 | Bombs | (319,369) | Bomb Cards | 1 roll per Bomb fired |
| 4 | Misc | (407,369) | Misc Cards | Each Misc Card rolls on its own action |
| 5 | Drones | (495,369) | Drone Cards | 1 roll per second a Drone is active with Fuel |
| 6 | Veins | (583,369) | Vein Cards | 1 roll per Vein gained |
| 7 | Stars | (671,369) | Star Cards | 1 roll per Star caught |
| 8 | Archaeology | (759,369) | Arch Cards | 1 roll per Block destroyed |
| 9 | Fish | (847,369) | Fish Cards | 1 roll per Fish caught |
| 10 | Legendary Fish | (935,369) | Legendary Fish Cards | 1 roll per Legendary Fish caught |
| 11 | Essences | (407,457) | Essence Cards | 1 roll per Essence gained |
| 12 | Runes | (495,457) | Rune Cards | 1 roll per Rune gained |
| 13 | Spells | (583,457) | Spell Cards | 1 roll per Spell cast |
| 14 | Orbs | (671,457) | Orb Cards | 1 roll per Orb gained |

> 页签按 10+4 两行排列，当前选中项有黄色外框；第 1 个 Ores 选中时外框略大，其余按钮约 80×80。所有页签均只切换只读掉率表，未改动任何设置。

## Infernals 页签

![Cards Infernals 页签](../ui-shots/162_Cards_Infernals页签.png)

只读汇总页，无合成按钮；脚本不在这里做卡牌定位。已实机滚动到底，当前账号只显示有 Infernal 卡的 10 个分类，数值随账号变化。

| 序号 | 元素 | 外观 / 别名 | 类型 | 坐标 / 参数 | 状态 | 用途 · 来源 |
|---:|---|---|---|---|---|---|
| 26 | Infernals 主面板 / 页签判定 | 顶部深色标题框：`Infernal Card Bonuses` + `Total Infernal Cards: 314`；下方为深色分类汇总卡片列表；页面底色 RGB (107,81,82) | 区域 + 颜色 + OCR | 顶部框 `[130,202,820,116]`，填充 RGB (8,20,24)；标题 OCR `[180,199,723,74]`，总数 OCR `[312,280,457,36]` | ✅ 实测 | 判定当前在 Infernals 页签；底部 `Cards (380,1676)` 可切回卡牌网格 |
| 27 | Infernals · 分类汇总卡片（滚动只读） | 深色圆角卡片，按当前账号具有 Infernal 卡的分类生成；每张卡片列出分类名、`Infernal <分类> Cards Owned: N`、每张地狱卡加成、全部地狱卡加成、其他来源加成、`Multiplier` 总倍率；当前账号滚到底共 10 个分类：`Ore → Bar → Misc → Drone → Pet → Vein → Star → Arch → Fish → Legn Fish`；`Bomb / Essences / Runes / Spells / Orbs` 因 0 张 Infernal 卡不显示；Legendary Fish 下方为空白，已无法继续下滑 | 区域 + OCR（只读） | 卡片 x=130、宽 820、高 436，纵向步进 500；本帧顶部 Ore Cards `[130,630,820,436]`、Bar Cards `[130,1130,820,436]` | ✅ 实测（已滚到底，当前 10 个分类；数值不固化） | 只读查看地狱卡总加成；脚本不操作、不逐项登记动态数值 |

![Infernals 底部（Legendary Fish 下方为空白）](../ui-shots/169_Cards_Infernals底部.png)

## 卡牌分类顺序与槽位

![Cards 网格与未拥有状态](../ui-shots/163_Cards_网格与未拥有状态.png)

![Cards Ores 顶部](../ui-shots/164_Cards_Ores顶部.png)

分类页签顺序按实机自上而下滚动核对（共 15 类）。2026-12-26 逐类核对类内顺序：全量卡牌 419 张；当前账号实机网格可见 415 张（Ores 至 Orbs 全覆盖；其中 Misc 已解锁 47/51 张，未解锁卡不显示占位）。前 4 类（Archaeology、Veins、Fish、Essences）此前已核对，本次补齐其余 11 类。已拥有彩色卡按图标模板逐张匹配并抽查详情标题；未拥有灰卡是统一 `?` 占位、不可点击，只能确认槽位数量与剩余卡名，不能独立验证灰卡个体顺序。

**占位与槽位规则**：除 Misc 外的 14 个分类，未拥有卡也保留灰卡占位，每张卡在分类内位置固定，可按固定 9 列槽位公式计算；Misc 卡解锁一张显示一张、未解锁不占位，槽位随账号解锁数量动态变化，不能按固定序号定位。分类标题条为 OCR / 颜色锚点。

| 顺序 | 分类（标题文字） | 卡数 | 行数 |
|---:|---|---:|---:|
| 1 | Ores | 86 | 10 |
| 2 | Bars | 86 | 10 |
| 3 | Bombs | 13 | 2 |
| 4 | Misc | 51（当前可见 47） | 6 |
| 5 | Drones | 11 | 2 |
| 6 | Pets | 16 | 2 |
| 7 | Veins | 21 | 3 |
| 8 | Stars | 23 | 3 |
| 9 | Archaeology | 28 | 4 |
| 10 | Fish | 44 | 5 |
| 11 | Legendary Fish | 11 | 2 |
| 12 | Essences | 5 | 1 |
| 13 | Runes | 5 | 1 |
| 14 | Spells | 13 | 2 |
| 15 | Orbs | 6 | 1 |
| 合计 | 15 类 | 419（当前可见 415） | 54 |

**类内顺序实测（2026-12-26，v2.2.66）**

- 与文末《卡牌名称清单》顺序一致：Ores（1-78、82 彩色卡命中，79-81、83-86 灰卡占位）、Bars（1-78 彩色卡命中，79-86 灰卡占位）、Drones（1-10 彩色卡命中，第 11 槽灰卡）、Pets（1-15 彩色卡命中，第 16 槽灰卡）、Stars（1-19 彩色卡命中，第 20-23 槽灰卡）、Legendary Fish（1-11 全部命中）、Runes（1-3 彩色卡命中，第 4-5 槽灰卡）、Spells（第 1、2、4 槽彩色卡命中，其余 10 槽灰卡）、Orbs（1-3 彩色卡命中，第 4-6 槽灰卡）。
- **Bombs（13 张全部拥有）**：第 1 行 9 张；第 2 行顺序为 `Battery Bomb → D20 Bomb → Founder Bomb → Veinmorpher Bomb`（4 张均点击详情标题复核）。
- **Misc（全量 51 张；当前账号已解锁 47 张，未解锁 4 张不显示占位）**：Misc 每解锁一张才出现一张，当前账号网格只显示 47 张；未解锁的 `Galactic Void Portal`、`Rainbow Ore`、`Massive Lootfrog`、`Mana` 不在网格中，插入位置无法从当前账号确认。当前可见顺序如下（R1→R6，每行 1→9 列；`Pet Pet` 位于 `Buns` 与 `Fishing Rod` 之间）：
  - R1：Super Star / Novagiant Combo / Miner Name / Lootbug / Golden Lootbug / Prestige / Freebie / Stonks / Super Stonks
  - R2：Ultra Stonks / Contract / Void Portal / Golden Void Portal / Rainbow Void Portal / World 1 / World 2 / World 3 / World 4
  - R3：Golden Ore / Sushi / Arch Ability / Golden Vein / Rainbow Vein / Gleaming Vein / Fuel / Blue Cow / Alex
  - R4：FrozenAra / Celio's Hat / Vydn / Lute / Julk / Tellacon / Buns / Pet Pet / Fishing Rod
  - R5：Tap Tap / Code / Yummy Pizza / Lootfrog / Golden Lootfrog / Big Lootfrog / Floor 73 / Relic / Bone
  - R6：Store / Cookie Clicker
  - 图标逐张匹配，抽点 World 1、Pet Pet、Fishing Rod、Floor 73、Cookie Clicker 的详情标题复核。

![Bombs 第2行与 Misc 实机网格（拼接）](../ui-shots/171_Cards_类内顺序实测_Misc与Bombs.png)

![详情标题复核：Bombs 第2行与 Misc 抽查卡](../ui-shots/172_Cards_详情标题复核.png)

**Essences 类内核对（2026-12-26 实测）**：共 5 张，按槽位顺序为 Soft Essence（Gilded，`9/10`）、Dense Essence（Gilded，`1/10`）、Jagged Essence（Gilded，`1/10`）、Necrotic Essence（未拥有灰卡）、Unknown Essence（未拥有灰卡）。前 3 张已点击详情标题核对，后 2 张灰卡不可点选；`Unknown Essence` 在游戏内存在，本地缺图标不影响「Essences 第 5 槽」槽位定位。

![Cards Essences 分类](../ui-shots/170_Cards_Essences分类.png)

**槽位换算（仅适用于除 Misc 外的固定槽位分类）**：分类内第 i 张卡（1 起）→ `row=(i−1)//9`、`col=(i−1)%9`；卡牌左上角 `x=96+100×col`、`y=y_s+118+150×row`；点击中心 `x=140+100×col`、`y=y_s+182+150×row`（y_s 为当前帧分类标题条顶边）。标题条高 52，首行卡顶约在标题条顶 +118；只有当目标卡完整落在可视网格 y≈588..1616 内时才可点击，否则先滚动再用当前帧重新定位 y_s。

**Misc 例外**：Misc 仅显示当前账号已解锁的卡，槽位随解锁数量动态变化；定位 Misc 卡不能套固定序号，需滚动扫描当前可见卡，用图标模板或点击详情标题 OCR 匹配目标。

## 10/10 待合成卡定位口径（规划）

> 触发前提：脚本日志出现标红的 `10/10` 卡牌记录，说明该卡已达到当前品质的合成进度。本轮实机未遇到仍为 `10/10` 的卡（2026-12-26 复测时 Soft Essence 为 `9/10`，是当前最接近 `10/10` 的观察对象），以下为定位所需控件与流程口径，不含脚本实现。

1. 从日志记录取得卡名与当前品阶（Gilded / Polychrome），定位槽位：除 Misc 外的 14 类按本表实测类内顺序套固定槽位公式（Bombs 末两张按 Founder → Veinmorpher 修正）；Misc 按当前可见卡扫描匹配（解锁一张出现一张，槽位不固定）。以文末《卡牌名称清单》做卡名归一化匹配；Misc 当前可见顺序与未解锁 4 张分别见文末清单。卡名中的分类后缀（如 `Arch`、`Fish`、`Misc`、`Bar`、`Pet` 等）与标题里的 `Card` 尾词按本表清单归一化匹配。
2. 进入 Cards 主页面，必要时点 `Cards (380,1676)` 切回网格；若 Menu Options / Card Odds 等弹窗仍打开，先关闭回网格；静态说明弹窗按[通用规则](00-通用规则.md)忽略。
3. 在右侧空白边距 x≈1035 处向下滑（手指 600→1500）回滚到顶部，OCR 确认看到 `Ores` 标题条；大幅滑动会跨多分类，接近目标分类时改为小步滑动并逐帧确认标题条。
4. 使用分类标题条 OCR / 颜色锚定当前分类与 y_s；确认目标卡所在行完整落在可视网格内：非 Misc 分类按槽位公式计算中心坐标，Misc 先通过当前可见卡的图标 / 详情标题确认目标槽位后再点击（同点短滑，不用瞬时 tap）。
5. 点击后确认两个信号再继续：目标槽位出现约 96×136 亮黄选中框 + 详情面板标题 OCR 与目标卡名 / 品阶一致；读取进度 `x/10`（裁剪 `[340,516,380,68]` 放大 3×，正则取 `(\d{1,2})/10`），并确认进度行出现 `Combine`（Gilded）或 `Ignite`（Polychrome）。
6. 进度读到 `10/10` 后再考虑点击右侧按钮 (930,548)。**当前未采集到 `10/10` 启用态**：自动点击上线前必须先遇到一次实机 `10/10` 卡，截图确认按钮配色、可点性、点击后的品阶变化（Gilded→Polychrome 或 Polychrome→Infernal）与进度复位，再固化启用态判定与防连点逻辑。当前优先观察 Soft Essence（`9/10`，Essences 第 1 槽）下一次掉落触发 `10/10` 时补采。
7. 全程不要勾选 Menu Options 里的 `Hide Unowned Cards` / `Hide Maxed Cards`，否则网格会隐藏卡牌、固定槽位公式失效；也不要在 Card Odds 弹窗里点分类页签或改动任何设置。

**图标模板定位备注**：本地图鉴图标为 32×32（Archaeology 为 48×48，`Essences/Unknown Essence` 缺图标）；`Unknown Essence` 当前为游戏内未拥有灰卡（Essences 第 5 槽），槽位定位不依赖图标。实测实机图标会被当前品阶压暗染色，直接用原色图标做模板匹配在 Archaeology 上正确位置命中仅约 0.87~0.91，易与背景误匹配。优先使用「分类标题条 + 9 列槽位公式 + 详情标题 OCR 复核」（固定槽位分类），Misc 用图标辅助扫描当前可见槽位并以详情标题 OCR 确认；图标模板只作辅助，需加遮罩并设置更高区分阈值。

## 读数与判定规则（本页）

| 区域 | 裁剪 / 方式 | 实测输出 | 说明 |
|---|---|---|---|
| 详情卡名标题 | `[70,236,970,54]`，2× 检测模式 | `Gilded Tier 4 Epic Arch Card`、`Polychrome Tier 4 Rare Arch Card`、`Infernal Tier 4 Dirt Arch Card`、`Infernal Arabian Vein Card`、`Polychrome Rainbow Void Portal Misc Card`、`Gilded Soft Essence Card`、`Gilded Dense Essence Card`、`Gilded Jagged Essence Card` | OCR 偶发首字符重复（`Sub-Solar S Squid`、`R Rainbow`）；解析时去掉品阶前缀与尾词 `Card` 后按卡名清单模糊匹配 |
| 进度数字 | `[340,516,380,68]`，3× 检测模式 | `0/10`、`1/10`、`5/10`、`9/10`；3/10 帧返回 `1 3/10 11`（含噪字但仍含 `3/10`） | 用正则 `(\d{1,2})/10` 提取；单行 `rec` 会出现 `1110/10]1!`、`一5/10` 等噪声，不用 `rec` 直接读；`10/10` 未采集 |
| Shard 标签与掉率 | `[86,508,214,78]`，2× 检测模式 | `Poly Shard` / `1 in 35000`、`Poly Shard` / `1 in 250q`、`Infernal Shard` / `1 in 75000`、`Poly Shard` / `1 in 5000` | 两行文字上下紧邻，OCR 框可能轻微重叠；只取第一行识别 Shard 类型即可 |
| 分类标题条 | `[0,y,320,52]`，2× 检测模式；或按填充 RGB (107,81,82) + 顶边 RGB (148,125,123) 定位 | `Archaeology`、`Pets`、`Veins`、`Ores` | 标题条随滚动移动，y 动态变化；先用颜色/横向条定位再裁 OCR，不能写死 y |
| 选中亮黄框 | 全网格区域颜色阈值 R>190、G>170、B<120 | 选中框约 96×136，围绕 88×128 卡槽外扩 4 px | 用于确认点击选中槽位；详情标题才是卡名最终校验 |

**颜色参数（本页实测）**：页面底色 RGB (107,81,82)；详情面板底 RGB (156,44,66)，描边 RGB (8,20,24)；顶部按钮常态红 RGB (165,28,41)；信息按钮绿底 RGB (0,162,0)；Menu Options 面板填充 RGB (8,4,0)；Card Odds 弹窗填充 RGB (123,69,74)，边框 RGB (148,125,123)；Infernals 深色面板 RGB (8,20,24)；未满 `Combine` 紫底 RGB (82,52,123)；未满 `Ignite` 棕底 RGB (107,52,24)；分类标题条填充 RGB (107,81,82)、顶边 RGB (148,125,123)。

## 风险与边界

- **未验证 `10/10` 启用态**：实机当前未找到仍处于 `10/10` 待合成的卡；`Combine` / `Ignite` 只采集到未满状态（0/10、1/10、3/10、5/10、9/10），`10/10` 时按钮配色、是否可点及点击后的卡牌变化未验证；自动合成脚本上线前必须补采。当前 Soft Essence 为 `9/10`，优先观察它下一次掉落触发 `10/10`。
- **未拥有灰卡不可点选（已实测）**：先选中已拥有卡后再点击未拥有灰卡，选中黄框与详情面板均不切换、无弹窗（见 `167_Cards_灰卡点击无反应.png`）；脚本遇到未拥有灰卡直接跳过。
- **Menu Options 复选框已实测并恢复**：`Hide Unowned Cards` 开启会移除未拥有灰卡并让后续分类上移；`Hide Maxed Cards` 开启会隐藏 Infernal 满级卡，仅保留 Gilded / Polychrome / 未拥有灰卡；两者都会使原槽位公式失效。测试结束时两个复选框均已恢复未勾选，脚本不得改动。
- **Card Odds 只读**：14 个分类图标页签已逐个点击验证，无 Pets 页签；掉率数字随版本 / 游戏数据变化，不逐项固化；脚本不依赖此弹窗。
- **Infernals 只读且按账号过滤**：已滚到底；当前账号仅显示有 Infernal 卡的 10 个分类（Ore / Bar / Misc / Drone / Pet / Vein / Star / Arch / Fish / Legn Fish），0 张 Infernal 卡的 Bomb / Essences / Runes / Spells / Orbs 不显示；分类与加成都随账号变化，不写入固定清单。
- **初始滚动位置**：进入 Cards 页时首屏不一定在 Ores 顶部（本帧默认页停在中段，无分类标题条露出）；定位任何卡前必须先回滚并确认顶部标题条。
- **卡牌顺序与占位规则（2026-12-26 实测）**：分类顺序已核对 15 类；全量 419 张，当前账号实机可见 415 张。除 Misc 外 14 类未拥有卡保留灰卡占位、类内位置固定；本次实测 11 类中 9 类与文末清单顺序一致，**Bombs** 第 2 行后两张为 Founder → Veinmorpher（游戏标题为单数 `Founder Bomb`）。**Misc** 解锁一张显示一张，未解锁的 `Galactic Void Portal`、`Rainbow Ore`、`Massive Lootfrog`、`Mana` 4 张不占位；当前账号可见 47 张，`Pet Pet` 位于 `Buns` 与 `Fishing Rod` 之间；Misc 槽位随账号解锁数动态变化，定位需扫描当前可见卡，不能用固定序号公式。灰卡为统一 `?` 占位不可点击，固定槽位分类的具体卡名可按顺序推断；游戏更新后需复核。
- **图标模板限制与 Unknown Essence**：原色图标模板在实机压暗染色后区分度不足，不作为唯一识别依据；`Unknown Essence` 在游戏内存在但当前为未拥有灰卡（Essences 第 5 槽），槽位定位不依赖本地缺失的图标。
- **本轮未点按 `Combine` / `Ignite` 合成按钮**：Menu Options 两个复选框曾开启验证并已恢复未勾选；Menu Options 菜单 / Card Odds / Infernals 均已关闭或切回，Card Odds 14 个分类页签已逐个点击（只读切换）；游戏已回主界面并恢复脚本运行。

## 实机采集记录

- 2026-12-26，v2.2.66，1080×1920，暂停挂机后实截；入口：主界面菜单 (539,1816) → Cards (200,657)。
- 页面状态：Cards 默认页（154，初始停在中段网格、详情面板为空）、Ores 顶部（164）、Menu Options 弹窗（155，复选框未勾选）、Card Odds（156，经右侧红 X (962,246) 关闭）、Infernals 页签（162，顶部 Ore / Bar 汇总）、含 Pets / Veins 与未拥有灰卡的网格（163）。
- 选中详情：Polychrome Tier 4 Rare Arch（158，Infernal Shard 0/10 + Ignite）、Gilded Tier 4 Epic Arch（159，Poly Shard 5/10 + Combine）、Gilded Enchanted Vein（160，Poly Shard 3/10 + Combine）、Infernal Tier 4 Dirt Arch（161，无进度区）；在 Veins / Archaeology 核查了 9 列槽位、分类标题条、选中黄框与多状态外观。
- 10/10 核查：点开多个历史候选卡，均已是 Polychrome / Infernal 或进度已消耗（如 0/10、3/10、5/10），未在本轮实机找到仍为 10/10 的卡，因此未点击 Combine / Ignite。
- 结束操作：点底部 X (660,1812) 回主界面，执行 `IOM-BOT.exe --ctl resume`，`status` 返回 `running`。
- 2026-12-26 二次实测（第 6/7/8 项，v2.2.66，暂停挂机后实截）：Pets / Drones 区开启 `Hide Unowned Cards`（165）与 `Hide Maxed Cards`（166），两者均改变网格排列并出现 `Option ON/OFF` 提示，测试后恢复两个复选框未勾选；再次点击左上菜单按钮 `(96,160)` 成功收起 Menu Options。
- 灰卡测试：先点选已拥有 `Infernal Mateyum Bar Card`（Bars 第 4 行第 1 列，黄框 + 详情更新），再点同排第 7 列未拥有灰卡 `(740,1099)`，黄框和详情保持不变（167）。
- Card Odds 14 个分类页签逐个点击（168）：Ores、Bars、Bombs、Misc、Drones、Veins、Stars、Archaeology、Fish、Legendary Fish、Essences、Runes、Spells、Orbs，均只读切换标题 / 说明 / 掉率表，没有 Pets 页签；点击右上 X `(962,246)` 关闭。
- Infernals 滚到底（169）：当前账号共 10 张分类卡片（Ore / Bar / Misc / Drone / Pet / Vein / Star / Arch / Fish / Legn Fish），各 `Infernal ... Cards Owned` 合计 314；Legendary Fish 下方为空白，无更低分类卡片。
- Essences 分类（170）：5 张卡依次为 Soft Essence（Gilded 9/10）、Dense Essence（Gilded 1/10）、Jagged Essence（Gilded 1/10）、Necrotic Essence（未拥有灰卡）、Unknown Essence（未拥有灰卡）；点击前 3 张经详情标题确认，后 2 张灰卡不可点选。
- 类内顺序实测（171、172）：从 Ores 顶部向下滚动 17 次抓取 18 帧，覆盖 15 分类全部卡片；对 Bombs 第 2 行 4 张与 Misc World 1 / Pet Pet / Fishing Rod / Floor 73 / Cookie Clicker 点击详情标题复核；核对 Bombs 第 2 行顺序与 Misc 当前账号已解锁 47/51 张（未解锁 4 张不显示占位），`Pet Pet` 位于 `Buns` 与 `Fishing Rod` 之间；其余 9 类已拥有卡顺序核对一致。测试期间未勾选 Menu Options、未点 Combine / Ignite。
- 结束操作：点底部 X (660,1812) 回主界面，执行 `IOM-BOT.exe --ctl resume`，`status` 返回 `running`。

## 卡牌名称清单（OCR 归一化用）

卡名与图标来源：Idle Obelisk Miner Wiki / Xaika1/obelisk-tracker（CC BY-NC-SA 4.0），2026-12-22 拉取；图标已收入仓库 `docs/ui-templates/cards/`（418 个，缺 `Unknown Essence` 图标）。Bombs 用实测顺序；Misc 按当前账号可见顺序（47 张）列出，另列未解锁 4 张。

每行按游戏 9 列从左到右（1→9 列）排列；除 Misc 外的固定槽位分类可直接按“行/列 → 槽位公式”定位。

**Ores（86 张）**

- R1：Tin Ore / Copper Ore / Mithril Ore / Adamant Ore / Runite Ore / Citrine Ore / Amethyst Ore / Topaz Ore / Obsidian Ore
- R2：Demonite Ore / VR-Tin Ore / VR-Amethyst Ore / VR-Demonite Ore / VR-ERROR Ore / Lunarium Ore / Earth-C-137 Ore / Meteorite Ore / Singularity Ore
- R3：Halium Ore / Blasphemite Ore / Angelite Ore / Elysium Ore / Enemite Ore / Beepboopium Ore / Radion-73 Ore / Cranium Ore / Lapis Ore
- R4：Quartz Ore / Glacialite Ore / Twinklestone Ore / Sandcasium Ore / Clamite Ore / Thunderstone Ore / Crabrock Ore / Hailstone Ore / Frostbite Ore
- R5：Icebloom Ore / Pinguinus Ore / Macawrock Ore / Cocore Ore / Rafflenium Ore / Carnivorian Ore / Infernite Ore / Blood-Onyx Ore / Cyrogem Ore
- R6：Pinnaclite Ore / Omeletite Ore / Resinite Ore / Impactium Ore / Tricerastone Ore / Duelysium Ore / Arcusite Ore / Phalanxite Ore / Guardium Ore
- R7：Cognite Ore / Telophite Ore / Steamstone Ore / Equinine Ore / Dynamite Ore / Genevium Ore / Manhattite Ore / Rationium Ore / Vaporium Ore
- R8：Palmite Ore / Ransomite Ore / MVPD-1988 Ore / Chronite Ore / Hattium Ore / Pishalvite Ore / Teatimium Ore / Rumium Ore / Anchorium Ore
- R9：Mateyum Ore / Hookite Ore / Carpetite Ore / Djinnium Ore / Sinbadium Ore / Turbanite Ore / Carriagum Ore / Crystal-Rose Ore / Frogstone Ore
- R10：Slipperite Ore / Jellystone Ore / Lollipopite Ore / Mintium Ore / Neopolium Ore

**Bars（86 张）**

- R1：Tin Bar / Copper Bar / Mithril Bar / Adamant Bar / Runite Bar / Citrine Bar / Amethyst Bar / Topaz Bar / Obsidian Bar
- R2：Demonite Bar / VR-Tin Bar / VR-Amethyst Bar / VR-Demonite Bar / VR-ERROR Bar / Lunarium Bar / Earth-C-137 Bar / Meteorite Bar / Singularity Bar
- R3：Halium Bar / Blasphemite Bar / Angelite Bar / Elysium Bar / Enemite Bar / Beepboopium Bar / Radion-73 Bar / Cranium Bar / Lapis Bar
- R4：Quartz Bar / Glacialite Bar / Twinklestone Bar / Sandcasium Bar / Clamite Bar / Thunderstone Bar / Crabrock Bar / Hailstone Bar / Frostbite Bar
- R5：Icebloom Bar / Pinguinus Bar / Macawrock Bar / Cocore Bar / Rafflenium Bar / Carnivorian Bar / Infernite Bar / Blood-Onyx Bar / Cyrogem Bar
- R6：Pinnaclite Bar / Omeletite Bar / Resinite Bar / Impactium Bar / Tricerastone Bar / Duelysium Bar / Arcusite Bar / Phalanxite Bar / Guardium Bar
- R7：Cognite Bar / Telophite Bar / Steamstone Bar / Equinine Bar / Dynamite Bar / Genevium Bar / Manhattite Bar / Rationium Bar / Vaporium Bar
- R8：Palmite Bar / Ransomite Bar / MVPD-1988 Bar / Chronite Bar / Hattium Bar / Pishalvite Bar / Teatimium Bar / Rumium Bar / Anchorium Bar
- R9：Mateyum Bar / Hookite Bar / Carpetite Bar / Djinnium Bar / Sinbadium Bar / Turbanite Bar / Carriagum Bar / Crystal-Rose Bar / Frogstone Bar
- R10：Slipperite Bar / Jellystone Bar / Lollipopite Bar / Mintium Bar / Neopolium Bar

**Bombs（13 张）**

- R1：Basic Bomb / Chain Bomb / Bomb of Plenty / Exp Bomb / MEGABOMB / Infinity Bomb / Transmuter Bomb / Gem Bomb / Cherry Bomb
- R2：Battery Bomb / D20 Bomb / Founder Bomb / Veinmorpher Bomb

**Misc（全量 51 张；当前账号可见 47 张，动态槽位）**

- R1：Super Star / Novagiant Combo / Miner Name / Lootbug / Golden Lootbug / Prestige / Freebie / Stonks / Super Stonks
- R2：Ultra Stonks / Contract / Void Portal / Golden Void Portal / Rainbow Void Portal / World 1 / World 2 / World 3 / World 4
- R3：Golden Ore / Sushi / Arch Ability / Golden Vein / Rainbow Vein / Gleaming Vein / Fuel / Blue Cow / Alex
- R4：FrozenAra / Celio's Hat / Vydn / Lute / Julk / Tellacon / Buns / Pet Pet / Fishing Rod
- R5：Tap Tap / Code / Yummy Pizza / Lootfrog / Golden Lootfrog / Big Lootfrog / Floor 73 / Relic / Bone
- R6：Store / Cookie Clicker
- 未解锁 4 张（当前不显示占位，位置未知）：Galactic Void Portal / Rainbow Ore / Massive Lootfrog / Mana

**Drones（11 张）**

- R1：Bear Drone / Chain Drone / Midas Drone / Frogger Drone / Veinseeker Drone / Starburst Drone / Elixir Drone / Void Drone / Angler Drone
- R2：Prism Drone / Minotaur Drone

**Pets（16 张）**

- R1：Crab / Dwarf / Duck / Rabbit / Penguin / Axolotl / Whale / Totem / Happy-Bot
- R2：Leprechaun / Starfish / Dino / Mr Nibbles / Nagini / Butterfly / Rhino

**Veins（21 张）**

- R1：Stone Vein / Magma Vein / Virtual Vein / Space Vein / Cloud Vein / Atomic Vein / Deepsea Vein / Beach Vein / Valley Vein
- R2：Jungle Vein / Volcano Vein / Jurassic Vein / Roman Vein / Industrial Vein / Warfront Vein / Neon Vein / Wonderland Vein / Pirate Vein
- R3：Arabian Vein / Enchanted Vein / Candyland Vein

**Stars（23 张）**

- R1：Aries / Taurus / Gemini / Cancer / Leo / Virgo / Libra / Scorpio / Sagittarius
- R2：Capricorn / Aquarius / Pisces / Ophiuchus / Orion / Hercules / Draco / Cetus / Phoenix
- R3：Eridanus / Lynx / Vulpecula / Corvus / Hydra

**Archaeology（28 张）**

- R1：Tier 1 Dirt / Tier 2 Dirt / Tier 3 Dirt / Tier 4 Dirt / Tier 1 Common / Tier 2 Common / Tier 3 Common / Tier 4 Common / Tier 1 Rare
- R2：Tier 2 Rare / Tier 3 Rare / Tier 4 Rare / Tier 1 Epic / Tier 2 Epic / Tier 3 Epic / Tier 4 Epic / Tier 1 Legendary / Tier 2 Legendary
- R3：Tier 3 Legendary / Tier 4 Legendary / Tier 1 Mythic / Tier 2 Mythic / Tier 3 Mythic / Tier 4 Mythic / Tier 1 Divine / Tier 2 Divine / Tier 3 Divine
- R4：Tier 4 Divine

**Fish（44 张）**

- R1：Guppy / Bass / Catfish / Golden Trout / Sandscale Carp / Armored Roller / Spiny Puffer / Scarabshoe Crab / Snow-bellied Swarmer
- R2：Frostshell Crab / Frostdrip Spearfish / Auroreel / Coralstar / Anchorfin Stingray / Pearlescent Tetra / Gem Whale / Ionizing Eel / Gammangler Fish
- R3：Elephant's Blob / Wastefish / Hadal Crusher / Live Sea Mine / Ventilator Remora / Wreckshell Pilferer / Stonescale Carp / Sturgem / Conductive Eel
- R4：Arapaim-al / Molten Archerfish / Lava Snail / Obsidian-Tooth Barracuda / Basalturtle / Sunglazed Flying Fish / Cloudcutter Manta / Shocksailfish / Lunar Sunfish
- R5：Lanternfish Comet / UFO / Sub-Solar Squid / Planetary Jellyfish / Heliocentric Clam / Gamma Rayburst Shrimp / Galaxia Whale / Dark Matter Blackdragon

**Legendary Fish（11 张）**

- R1：Rainbow Trout / Dune's Eelworm / Glacial Shellstealer / Megalodon / Radioactive Slug / Cthulhu / Glimmering Geoduck / Laviathan / Storm Serpent
- R2：Melting Gibbous / Blackened Basker

**Essences（5 张）**

- R1：Soft Essence / Dense Essence / Jagged Essence / Necrotic Essence / Unknown Essence

**Runes（5 张）**

- R1：Ash Rune / Brine Rune / Chasm Rune / Drift Rune / Echo Rune

**Spells（13 张）**

- R1：Runic Surge / Rainbow Rift / Manaflow / Radiancy / Prismism / Veinboyant / Diggy Diggy Hole / Blue Giant / Draconic Hoard
- R2：Rainbow Road / Party Fever / Bomb's Blessing / Bug Magnet

**Orbs（6 张）**

- R1：White Orb / Green Orb / Purple Orb / Orange Orb / Red Orb / Yellow Orb