# 19 Contracts

> 所属：[UI元素表](../UI元素表.md)

![Contracts 页总览](../ui-shots/103_Contracts.png)

入口：底部菜单 `(539,1816)` → Contracts `(800,1117)`（This Prestige 分组，Sell 右侧）。页面自上而下分为：顶栏（完成 contract 次数、已有 contract 点数、Auto Complete 开关、Reward 奖励、Respec）、当前 contract 需求与进度、可拖动升级列表、底部固定购买倍率栏。当前账号页面显示 `Contract 7521`、已有 contract 点数 `37177`、`Reward: 19`、Respec 刷新次数 `(4)`，当前 contract 为 `2.67tdc VR-Tin Bars`，进度 `1.99tdc/2.67tdc`。

| 序号 | 元素 | 外观 / 别名 | 类型 | 坐标 / 参数 | 状态 | 用途 · 来源 |
|---:|---|---|---|---|---|---|
| 1 | 左上菜单按钮 | 顶栏左侧红底三条横线按钮；菜单展开时变绿色 | 固定坐标 + 颜色 | 中心 `(94,158)`；按钮框约 `[68,128,52,60]` | ✅ 已验证 | 点击展开 / 收起 `Menu Options` 下拉框 |
| 2 | Menu Options 下拉面板 | 黑底黄边浮层，标题 `Menu Options`，内含两个勾选项 | 区域 | 框约 `[70,200,596,240]` | ✅ 已验证 | 显示筛选项；再次点击左上菜单按钮可收起 |
| 3 | Hide Maxed Contract Upgrades 复选框 | 橙色方框 + 白色 √；切换时出现 `Option ON/OFF: Hide Maxed Contract Upgrades` 提示 | 固定坐标 + 状态 | 勾选框中心 `(110,287)`，框约 `[82,256,54,60]`；右侧文字约 `[150,268,460,36]` | ✅ 已验证 | 勾选：隐藏已满级升级，只显示未满级项目和绿色 `All World X Upgrades Maxed!` 提示；取消勾选：显示绿色 `Maxed` 满级行 |
| 4 | Enable Bulk Contract Auto-Complete 复选框 | 第二个橙色方框 + 白色 √；文字 `Enable Bulk Contract Auto-Complete` | 固定坐标 + 状态 | 勾选框中心 `(110,373)`，框约 `[82,342,54,60]`；右侧文字约 `[150,354,480,36]` | ✅ 用户确认 · 必须保持勾选 | **任何时候都确保勾选，不要取消**；批量 contract 自动完成开关；本次全程保持勾选未切换 |
| 5 | Contract 完成次数 | 顶栏中部黑底白字 `Contract 7521`（数值随已完成 contract 次数变化） | OCR | 显示框约 `[400,128,276,42]`；OCR 区域约 `[412,132,252,34]`；中心 `(538,149)` | 📐 量取 · ✅ 用户确认 · ✅ 实测 | 读取已完成 contract 次数；当前示例 `7521` |
| 6 | 已拥有 contract 点数 | 顶栏右侧卷轴图标 + 黑底白字数字 `37177` | 图标 + OCR | 显示框约 `[716,128,230,42]`；卷轴图标中心约 `(758,149)`；数字 OCR 区域约 `[790,132,140,34]` | 📐 量取 · ✅ 用户确认 · ✅ 实测 | 读取当前可用 contract 点数；用于判断各行 Buy 按钮是否买得起 |
| 7 | Auto Complete 勾选框 | 左上黑底白字标签 `Auto Complete`，下方橙色方框 + 白色 √；当前为勾选状态 | 固定坐标 + 状态 | 标签框约 `[62,204,245,46]`；勾选框中心 `(178,278)`，框约 `[150,250,56,56]` | 📐 量取 · ✅ 用户确认 | 勾选后每次进入 Contracts 页，能完成的 contract 会自动完成；本次未切换 |
| 8 | Reward 奖励显示 | 顶栏黑色胶囊 `Reward: 19` + 卷轴图标 | OCR | 胶囊框约 `[378,216,316,54]`；文字 OCR 区域约 `[400,224,270,38]` | 📐 量取 · ✅ 用户确认 · ✅ 实测 | 显示当前 contract 完成奖励点数；当前 `19` |
| 9 | Respec 按钮 | 红色胶囊（卷轴图标 + 括号次数 `(4)`）+ 右侧黑底白字 `Respec` | 固定坐标 + 文本 | 整体框约 `[730,218,212,52]`；红色徽标中心约 `(780,247)`，`(4)` 位于徽标内；点击中心约 `(836,244)` | ⚠️ 重置型 · ✅ 用户确认 | 括号内 `(4)` 为刷新次数；点击后收回所有已分配点数并进入重新分配；本次未点按 |
| 10 | 当前 contract 需求资源 | 黑色需求条：左右各一个资源图标，中间白字 `2.67tdc VR-Tin Bars`（数量 + 资源名） | 区域 + OCR + 图标 | 需求条框约 `[126,302,830,88]`；文字 OCR 区域约 `[320,318,440,56]`；左右图标中心约 `(180,346)` / `(900,346)` | 📐 量取 · ✅ 用户确认 · ✅ 实测 | 显示当前 contract 需要的资源与数量 |
| 11 | 当前进度条 | 白边圆角条 + 绿色填充 + 居中文字 `1.99tdc/2.67tdc` | 区域 + OCR | 进度框约 `[302,410,476,46]`；文字 OCR 区域约 `[365,418,345,30]` | 📐 量取 · ✅ 用户确认 · ✅ 实测 | 显示 `已有/需要` 进度；可通过绿色填充比例与 OCR 文本双重判断 |
| 12 | 进度条左侧 `↑ 19` 跳转按钮 | 红底白字 `↑ 19`，点击跳转到当前 Contract 所需资源楼层；当前示例 `19` | 固定坐标 + OCR | 红框约 `[170,410,92,46]`；中心 `(216,433)` | 📐 量取 · ✅ 用户确认（未点按） | 点击跳转到当前需求资源所在楼层；`19` 对应当前所需资源楼层；本次未实际点按 |
| 13 | 跳过当前需求资源（钻石 5 + Skip） | 点击后跳过当前需求资源，换一种新的需求资源；左侧红底按钮：蓝钻石图标 + `5`；右侧黑底白字 `Skip` | 固定坐标 | 钻石按钮红区约 `[814,414,100,38]`，中心 `(864,433)`；Skip 中心约 `(979,433)`；整体区域约 `[806,406,230,54]` | 📐 量取 · ✅ 用户确认（未点按） | 消耗 5 钻石跳过当前需求资源并刷新为新的需求资源；不跳过整单 Contract；本次未实际点按 |
| 14 | 升级列表区域（可拖动） | 页面中部纵向升级列表，按 `World 1~4 Upgrades` 分组 | 拖动 / 区域 | 列表视口约 `[38,483,1004,1175]`；实测 `(540,1500)→(540,700)`、650 ms 上滑可浏览后续升级直到 World 4 底部；反向拖动可回顶部 | ✅ 已验证 | 上下拖动浏览升级；World 1~2 当前全部满级、隐藏时显示绿色 `All World X Upgrades Maxed!`；World 3 有未满级行；World 4 底部有未解锁占位 |
| 15 | 升级项目行（通用结构 + 图标） | 整行卡片：左侧升级图标 + 中间黑底效果说明 + 右侧两格数值 + 最右购买按钮；行背景随世界变化（World 3 绿、World 4 紫） | 区域 + 图标 | 单行卡片约 `[58, y_row-72, 962, 144]`，纵向行距约 180 px；示例 Golden 行中心 `y_row≈1218`；第 i 行中心 `y_row≈1218+180×i`（随滚动平移） | 📐 量取 · ✅ 用户确认 | 只登记这一种通用行结构；图标位于卡片左侧，中心约 `(106, y_row)`；World 4 底部为 `Obelisk Level 73 To Unlock` 占位 |
| 16 | 升级效果说明（OCR） | 黑底面板：第 1~2 行项目名 + 每级效果（如 `Golden Ore Chance +0.20%`、`Pickaxe & Bomb Omega Crit Chance +2%`）；下方 `当前加成 > 下一级加成`（当前为黄色、下一级为白色） | OCR | 区域约 `[190, y_row-60, 512, 116]`；示例 `+5% > +5.20%`；切换底部倍率后下一级预览按本次购买次数变化 | 📐 量取 · ✅ 用户确认 | 识别升级项目名称、基础效果与购买后的预览加成；当前值 / 下一级值 |
| 17 | 等级 / 等级上限 | 右侧上方黑底小框，白字 `25/29` 或 `20/29` | OCR | 框约 `[708, y_row-51, 124, 48]`；中心约 `(770, y_row-27)` | 📐 量取 · ✅ 用户确认 | 识别当前等级 / 等级上限；满级时行购买按钮变绿色 `Maxed` |
| 18 | 当前加成（右下小框） | 右侧下方黑底小框，白字如 `+5%`、`+40%` | OCR | 框约 `[708, y_row+5, 124, 48]`；中心约 `(770, y_row+29)` | 📐 量取 · ✅ 用户确认 | 显示当前加成；与第 16 项效果说明中的当前值对应 |
| 19 | 单行购买按钮 | 行最右侧红底按钮：卷轴图标 + 消耗点数（如 `29766`、`8633`）；亮红 = 点数足够，暗红 = 点数不足，绿色 `Maxed` = 已满级 | 固定坐标 + 颜色 + OCR | 按钮框约 `[858, y_row-47, 144, 94]`；中心 `(930, y_row)`（Golden 行约 `(930,1217)`）；随列表滚动 | ⚠️ 消耗型 · ✅ 用户确认 | 消耗 contract 点数购买当前升级；本次未点按避免消耗点数；已实测点数不足行（`39861`）按钮为暗红，可买行（`29766`、`8633`）为亮红 |
| 20 | Buy 1 倍率按钮 | 底栏最左红底白字 `Buy 1`；选中时变绿色 | 固定坐标 + 颜色 | 中心 `(240,1717)`；按钮框约 `[164,1680,152,74]` | ✅ 已验证 | 切换每次购买 1 级；进入页面默认选中；点击切换选中态 |
| 21 | Buy 5 倍率按钮 | 红底白字 `Buy 5`；选中时变绿色 | 固定坐标 + 颜色 | 中心 `(440,1717)`；按钮框约 `[364,1680,152,74]` | ✅ 已验证 | 切换每次购买 5 级；实测选中变绿；各行价格与 `当前 > 下一级` 预览同步按 5 级更新 |
| 22 | Buy 10 倍率按钮 | 红底白字 `Buy 10`；选中时变绿色 | 固定坐标 + 颜色 | 中心 `(640,1717)`；按钮框约 `[564,1680,152,74]` | ✅ 已验证 | 切换每次购买 10 级；实测选中变绿 |
| 23 | Buy Max 倍率按钮 | 红底白字 `Buy Max`（对应“全部”）；选中时变绿色 | 固定坐标 + 颜色 | 中心 `(840,1717)`；按钮框约 `[764,1680,152,74]` | ✅ 已验证 | 切换为一次买最大可行等级（全部）；实测选中变绿，最后已切回 `Buy 1` |
| 24 | 未解锁升级占位 | World 4 底部紫色卡片，内嵌黑底灰字 `Obelisk Level 73` / `To Unlock`，无购买按钮 | 区域 + OCR | 示例卡片约 `[52,1344,976,130]`（随列表滚动） | 📐 量取 · 未点按 | 显示该升级的解锁条件；无 Buy 按钮，不参与购买 |

**读数规则（2026-12-24 离线实测）**：顶栏 `[412,132,252,34]` 读 `Contract` + `7521`（取数字），`[790,132,140,34]` 读 `37177`，`[400,224,270,38]` 读 `Reward:` + `19`；当前进度 `[365,418,345,30]` 一次读出 `1.99tdc/2.67tdc`；当前需求条 `[320,318,440,56]` 被拆成 `2` / `67tdc` / `VR-` / `-Tin` / `Bars`，必须按 x 排序拼接去重得到 `2.67tdc VR-Tin Bars`。升级行内 `25/29`、`+5%`、购买按钮数字（纯整数或缩写）按全局 `已有/需要` 与后缀规则解析；行内文字尚未做离线 OCR 实测（列入[主表 6.2](../UI元素表.md)）；购买按钮只看颜色（亮红可买、暗红不足、绿色 `Maxed` 跳过）。

## 升级项目文字数据（Wiki 补全）

来源：[Contracts Wiki](https://shminer.miraheze.org/wiki/Contracts)（Wiki 页面标注最后更新 v2.2.23、归类 Out of Date；当前游戏 v2.2.64）。Contracts 整体在 Obelisk 12 解锁；Contract upgrades 会随 Prestige 重置。Wiki 表中的 `Max Level` 是基础等级上限，实机上限还受 Stats 的 `Contract Upgrade Cap Increase` 加成（本账号当前比基础高 14：基础上限 1→15、3→17、5→19、10→24，例如基础 15 → 实机 `25/29` 或 `20/29`，基础 5 → 实机 `10/19`）。World 1 表无 `OB Min` 列；World 2 前四项 Wiki 原表为 `N/A`，下表统一记为 `—`。

**实机滚动核对（2026-12-24，关闭 `Hide Maxed Contract Upgrades` 后从顶滚到底）：** 33 个已解锁项全部出现并与 Wiki 一致；World 1 10 项、World 2 10 项全部满级；World 3 4 项满级 / 2 项未满（`Golden Ore Chance` 25/29、`Pickaxe & Bomb Omega Crit Chance` 20/29）；World 4 已解锁 7 项（`Rune Craft Multi` 满级 19/19、+9.50%，其余 6 项未满）。仅两处名称显示差异：`Exp Gain`（Wiki 作 `EXP Gain`）、`Upgrade Bar Costs`（Wiki 作 `Upgrade Bar Cost`）；World 2 的 `Pickaxe and Bomb Ultra Crit Chance` 实机确认使用 `and`。

**待解锁（等待解锁后再核对）：** `All Portal Multi`（+0.40%/级，基础上限 5，OB Min 73），当前被 `Obelisk Level 73 To Unlock` 占位遮挡，其余行均已实机核对。

**World 1 Contract Upgrades**

| 序号 | 升级项目（OCR 名称） | 每级加成 | 基础上限（Wiki） | OB Min |
|---:|---|---|---:|---:|
| 1 | Pickaxe Damage Per Contract Complete | +1% per Contract | 1 | — |
| 2 | Triple Craft Chance | +1% | 5 | — |
| 3 | Pickaxe Super Crit Chance | +2% | 5 | — |
| 4 | Bomb Recharge Rate | +3% | 5 | — |
| 5 | Exp Gain（Wiki：EXP Gain） | +10% | 5 | — |
| 6 | Pickaxe Crit Damage | +8% | 5 | — |
| 7 | Pickaxe Damage | +15% | 3 | — |
| 8 | Upgrade Bar Costs（Wiki：Upgrade Bar Cost） | -5% | 3 | — |
| 9 | Prestige Point Gain | +10% | 3 | — |
| 10 | 10x Craft Chance | +1% | 1 | — |

**World 2 Contract Upgrades**

| 序号 | 升级项目（OCR 名称） | 每级加成 | 基础上限（Wiki） | OB Min |
|---:|---|---|---:|---:|
| 1 | Bomb Damage Per Contract Complete | +1% Per Contract | 1 | — |
| 2 | Ore Sell Price | +15% | 10 | — |
| 3 | Vein Income Multiplier | +4% | 5 | — |
| 4 | Pickaxe and Bomb Ultra Crit Chance | +1% | 5 | — |
| 5 | Golden Floor Multiplier | +3% | 5 | 20 |
| 6 | Golden Vein Chance | +1% | 5 | 20 |
| 7 | Super Star Spawn Rate | +3% | 5 | 23 |
| 8 | Base Game Speed | +1% | 10 | 23 |
| 9 | Rainbow Floor Multi | +2% | 10 | 28 |
| 10 | Super Star Supernova Chance | +0.15% | 10 | 28 |

**World 3 Contract Upgrades**

| 序号 | 升级项目（OCR 名称） | 每级加成 | 基础上限（Wiki） | OB Min |
|---:|---|---|---:|---:|
| 1 | Rainbow Floor Chance | +0.30% | 10 | 42 |
| 2 | Golden Ore Chance | +0.20% | 15 | 42 |
| 3 | Pickaxe & Bomb Omega Crit Chance | +2% | 15 | 42 |
| 4 | Pickaxe & Bomb Damage | 1.08x | 5 | 45 |
| 5 | Star Supergiant Chance | +0.20% | 5 | 50 |
| 6 | Super Star Supergiant Chance | +0.10% | 5 | 52 |

**World 4 Contract Upgrades**

| 序号 | 升级项目（OCR 名称） | 每级加成 | 基础上限（Wiki） | OB Min |
|---:|---|---|---:|---:|
| 1 | Rainbow Vein Multiplier | +1% | 5 | 62 |
| 2 | Prismatic Floor Multi | +0.50% | 5 | 64 |
| 3 | All Star Multiplier | +0.65% | 5 | 65 |
| 4 | Lootfrog Triple Spawn Chance | +0.10% | 5 | 66 |
| 5 | Golden Void Portal Chance | +0.10% | 5 | 67 |
| 6 | All Radiant Multis | +1% | 5 | 70 |
| 7 | Rune Craft Multi | +0.50% | 5 | 71 |
| 8 | All Portal Multi | +0.40% | 5 | 73 |

> 补充：关闭 `Hide Maxed Contract Upgrades` 后，实机在 `All Radiant Multis` 之后可见 `Rune Craft Multi`（19/19 Maxed、+9.50%），再到 `Obelisk Level 73 To Unlock` 占位；只有 `All Portal Multi`（OB Min 73）待解锁。

**菜单勾选项**

![Contracts 菜单展开](../ui-shots/104_Contracts_菜单展开.png)

点击左上菜单按钮 `(94,158)` 展开 `Menu Options`（展开时按钮变绿）：

- 第 1 项 `Hide Maxed Contract Upgrades` 中心 `(110,287)`：勾选时隐藏满级升级（World 1~2 显示绿色 `All World X Upgrades Maxed!`）；取消勾选后显示绿色 `Maxed` 满级行，并出现 `Option OFF` 提示；再次勾选恢复隐藏并提示 `Option ON`。
- 第 2 项 `Enable Bulk Contract Auto-Complete` 中心 `(110,373)`：**必须始终保持勾选**；本页采集期间始终为白色 √，未执行取消操作。

**取消隐藏（查看满级项目）**

![Contracts 关闭隐藏满级](../ui-shots/105_Contracts_关闭隐藏满级.png)

取消第 1 项后，`World 1 Upgrades` 下显示满级项目行（如 `Pickaxe Damage Per Contract Complete +1%`、`Triple Craft Chance +1%` 等），行购买按钮为绿色 `Maxed`；菜单第 2 项仍保持勾选。再次勾选第 1 项后恢复隐藏满级项。

**升级列表底部与占位**

![Contracts 底部](../ui-shots/106_Contracts_底部.png)

向上拖动列表到 World 4 底部后，最后一项下方为紫色占位卡片 `Obelisk Level 73 / To Unlock`，没有购买按钮。World 4 的 `All Radiant Multis` 行按钮颜色为暗红（`39861` > 当前点数 `37177`，点数不足），其余可买行如 `21591`、`7157`、`8499`、`36539` 为亮红；已满级行购买按钮为绿色 `Maxed`。

关闭隐藏满级后的底部见 `112_Contracts_底部_关闭隐藏满级.png`：可见 `Rune Craft Multi`（19/19、+9.50%，绿色 `Maxed`）与下方 `Obelisk Level 73 / To Unlock` 占位。

![Contracts 底部 关闭隐藏满级 复核](../ui-shots/112_Contracts_底部_关闭隐藏满级.png)

**底部购买倍率**

![Contracts 购买倍率](../ui-shots/107_Contracts_购买倍率.png)

底部 4 个按钮为倍率切换，不直接购买：`Buy 1 (240,1717)`、`Buy 5 (440,1717)`、`Buy 10 (640,1717)`、`Buy Max (840,1717)`。点击任意一个后该按钮变绿、其余变红；实测逐个切换均成功，最后恢复为 `Buy 1`。切换倍率后，单行购买按钮价格与右侧 `当前 > 下一级` 预览会按选中次数更新（例如 World 4 `All Star Multiplier`：`Buy 1` 时价格 `7157`、预览 `+6.50% > +7.15%`；`Buy 5` 时价格 `64723`、预览 `+6.50% > +9.75%`）。
