# 17 Upgrades

> 所属：[UI元素表](../UI元素表.md)

![Upgrades 页总览](../ui-shots/93_Upgrades.png)

入口：底部菜单 `(539,1816)` → Upgrades `(400,1117)`（This Prestige 分组）。页面中部为可上下拖动的升级项目列表，按 `All Worlds Upgrade`、`World 1~4 Upgrades` 分组；右侧为每行购买按钮列，右下角固定 `Buy All` 按钮。当前账号 World 1~3 已全部满级，World 4 还有未满级项目，底部有 `Unlock At Level 395 / 400` 占位。

| 序号 | 元素 | 外观 / 别名 | 类型 | 坐标 / 参数 | 状态 | 用途 · 来源 |
|---:|---|---|---|---|---|---|
| 1 | 左上菜单按钮 | 顶栏左侧红底三条横线按钮 | 固定坐标 | 中心 `(88,154)`；按钮框约 `[62,118,52,72]` | ✅ 已验证 | 点击展开 / 收起 `Menu Options` 下拉框 |
| 2 | Menu Options 下拉面板 | 黑底橙边浮层，标题 `Menu Options`，内含 `Hide Maxed Upgrades` 勾选项 | 区域 | 框约 `[66,194,404,160]` | ✅ 已验证 | 显示筛选选项；再次点击左上菜单按钮可收起 |
| 3 | Hide Maxed Upgrades 复选框 | 橙色边框方形复选框；勾选时为白色 √（隐藏满级），取消后为空白（显示满级）；切换时出现 `Option ON/OFF: Hide Maxed Upgrades` 提示 | 固定坐标 + 状态 | 勾选框中心 `(112,287)`，框约 `[88,263,48,48]`；右侧文字约 `[150,268,300,40]` | ✅ 已验证 | 勾选：隐藏已满级升级项目，只显示未满级项目和绿色 `All World X Upgrades Maxed!` 提示；取消勾选：显示绿色 `Maxed` 满级行 |
| 4 | 升级列表区域（可拖动） | 页面中部纵向升级列表，含 All Worlds Upgrade 与 World 1~4 分组 | 拖动 / 区域 | 区域约 `[58,210,955,1445]`；实测在列表内 `(540,1450)→(540,750)`、550 ms 可滚动约 3~4 行 | ✅ 已验证 | 上下拖动浏览升级；滚动到 World 4 底部可见 `Unlock At Level 395` / `Unlock At Level 400` 占位 |
| 5 | 升级项目行（通用结构） | 每行卡片：左侧图标 + 黑底名称条（项目名 + `当前值 > 下一级`）+ 下方资源图标与 `已有/需要` 数量；右侧为购买按钮区 | 区域 + OCR + 图标 | 单行卡片约 `[78, y_row, 922, 145]`，纵向行距约 186~190 px（2026-12-24 按截图 93 复核）；列表滚动时整体平移 | 📐 量取 · ✅ 用户确认 | 读取项目名、当前 / 下一级数值与资源需求；只登记这一种通用行结构 |
| 6 | 右侧购买区域（Buy / Maxed） | 每行最右侧竖列购买区：亮红 Buy = 资源满足可购买；暗红 Buy = 资源不足；绿色 Maxed = 已满级；不单独登记每个按钮 | 颜色·像素判定 + 坐标（随列表滚动） | 检测区约 `[818,270,162,1340]`（x=818~980, y=270~1610，避开底部 Buy All）；按钮约 160×98 px，行距约 186~190 px | 📐 量取 · ✅ 用户确认 | 滑动扫描右侧区域，亮红时点击对应购买按钮；绿色 Maxed 跳过 |
| 7 | Buy All 按钮 | 右下角固定红底白字 `Buy All`；第 1 次点击变橙色（待第二次确认），第 2 次点击执行 | 固定坐标 + 颜色 | 中心 `(888,1710)`；按钮框约 `[818,1680,142,66]` | ⚠️ 消耗型 · ✅ 用户确认 | 每次触发（点击两次）为所有当前可购买的升级项目各购买 25 级；需要买全时多次触发直到上方没有亮起的可购买按钮；实测第一次点击变橙、无弹窗、未点按第二次；关闭重开 Upgrades 可复位红色 |

**读数规则**：每行名称条为 `项目名` + `当前值 > 下一级`；右侧两格分别为 `当前等级/上限`（如 `168/171`、`25/29`）与当前加成（如 `+5%`、`+40%`）；购买按钮数字为价格（纯整数或缩写后缀）；均按全局 `已有/需要`、百分比与后缀规则解析。列表行内文字（名称 / 等级 / 加成 / 价格）尚未做离线 OCR 实测（列入[主表 6.2](../UI元素表.md)）；购买区只看颜色（亮红可买、暗红不足、绿色 `Maxed` 跳过）。

## 升级项目文字数据（Wiki 补全）

来源：[Upgrades Wiki](https://shminer.miraheze.org/wiki/Upgrades)（Wiki 页面标注最后更新 v2.2.23、归类 Out of Date；当前游戏 v2.2.64）。以下按 Wiki 页面顺序登记名称、每级加成、等级上限与解锁等级，未解锁项目一并列出，供 OCR / 文本匹配使用。Wiki 表头脚注说明 `Max level` 已包含 75 / 160 级 `Increase Upgrade Caps` 的上限提升；实机等级上限以游戏内显示为准。

**实机滚动核对（2026-12-24，关闭 `Hide Maxed Upgrades` 后从顶滚到底）：** 已解锁 91 项（All Worlds 1 + World 1 32 + World 2 20 + World 3 20 + World 4 18）的每级加成均与 Wiki 一致；All Worlds `Upgrade Pickaxe` 168/171 未满，World 1~3 全部满级，World 4 前 12 项满级、13~18 项未满。名称差异与 Wiki 映射见各表括注。

**待解锁（暂按 Wiki 记录，等待解锁后再核对）：** Level 395 `Ultra Stonks Chance`（+0.03%/级，上限 50）、Level 400 `All Void Portal Multis`（+0.1%/级，上限 50）；当前实机为 `Unlock At Level 395` / `Unlock At Level 400` 占位，对应 [17-Upgrades](17-Upgrades.md) 截图 97。

**All Worlds Upgrade（全世界通用）**

| 序号 | 升级项目（OCR 名称） | 每级加成 | 等级上限（Wiki） | 解锁条件 |
|---:|---|---|---:|---|
| 1 | Upgrade Pickaxe | +? damage（基础伤害随等级提升） | 171 | Level 1 |

**World 1 Upgrades**

| 序号 | 升级项目（OCR 名称） | 每级加成 | 等级上限（Wiki） | 解锁条件 |
|---:|---|---|---:|---|
| 1 | Pickaxe Radius | +8% | 16 | Level 4 |
| 2 | Pickaxe Crit Chance | +2% | 16 | Level 8 |
| 3 | Double Craft Chance | +2% | 16 | Level 12 |
| 4 | Triple Rock Chance | +1% | 16 | Level 16 |
| 5 | Bomb Damage | +20% | 16 | Level 20 |
| 6 | Ore Sell Price | +10% | 16 | Level 24 |
| 7 | Pickaxe Crit Damage | +5% | 11 | Level 28 |
| 8 | Pickaxe Damage | +10% | 16 | Level 32 |
| 9 | Free Bomb Chance | +1% | 16 | Level 36 |
| 10 | Upgrade Gold Prices | -5% | 16 | Level 40 |
| 11 | Pickaxe Crit Chance | +2% | 16 | Level 44 |
| 12 | Pickaxe Damage | +15% | 16 | Level 48 |
| 13 | Pickaxe Attack Speed | +2% | 16 | Level 52 |
| 14 | Pickaxe Crit Damage | +6% | 11 | Level 56 |
| 15 | Bomb Recharge Rate | +1% | 16 | Level 60 |
| 16 | Pickaxe Damage | +20% | 16 | Level 62 |
| 17 | Bomb Damage | +40% | 16 | Level 65 |
| 18 | Bomb Crit Damage | +8% | 16 | Level 68 |
| 19 | Pickaxe Super Crit Chance | +1% | 16 | Level 70 |
| 20 | Pickaxe Attack Speed | +2% | 16 | Level 72 |
| 21 | Increase Upgrade Caps | +1 cap | 3 | Level 75 |
| 22 | Pickaxe Damage | +28% | 16 | Level 78 |
| 23 | Bomb Crit Damage | +12% | 16 | Level 80 |
| 24 | Pickaxe Super Crit Damage | +10% | 11 | Level 82 |
| 25 | Pickaxe Crit Chance | +2% | 16 | Level 85 |
| 26 | Pickaxe Damage | +35% | 21 | Level 88 |
| 27 | Obelisk Armor | -2% | 16 | Level 90 |
| 28 | Pickaxe Ultra Crit Chance | +1% | 16 | Level 92 |
| 29 | Meter Fill Rate | +2x | 16 | Level 95 |
| 30 | Bomb Ultra Crit Chance | +1% | 16 | Level 98 |
| 31 | Triple Craft Chance | +1% | 16 | Level 100 |
| 32 | P.Dmg Per Card Owned（Wiki：Pickaxe Damage Per Card Owned） | +1% | 16 | Level 102 |

**World 2 Upgrades**

| 序号 | 升级项目（OCR 名称） | 每级加成 | 等级上限（Wiki） | 解锁条件 |
|---:|---|---|---:|---|
| 1 | Bomb Damage | +25% | 50 | Level 105 |
| 2 | Pickaxe Super Crit Chance | +1% | 21 | Level 110 |
| 3 | Golden Vein Chance | +0.50% | 16 | Level 115 |
| 4 | P.Dmg Per Statue Owned（Wiki：Pickaxe Damage Per Statue Owned） | +5% | 100 | Level 120 |
| 5 | Experience Gain | +15% | 100 | Level 125 |
| 6 | Pickaxe Ultra Crit Chance | +1% | 16 | Level 130 |
| 7 | Bar Output Multiplier | +1% | 16 | Level 135 |
| 8 | P.Omega Crit Chance（Wiki：Omega Crit Chance） | +1% | 16 | Level 140 |
| 9 | Bomb Ultra Crit Chance | +1% | 21 | Level 145 |
| 10 | Lootbug Loot Multi | +1% | 21 | Level 150 |
| 11 | P.Dmg Per Statue Owned（Wiki：Pickaxe Damage Per Statue Owned） | +8% | 100 | Level 155 |
| 12 | Increase Upgrade Caps | +1 cap | 3 | Level 160 |
| 13 | Pickaxe Damage | +0.02x | 50 | Level 165 |
| 14 | Bomb Damage | +0.02x | 50 | Level 170 |
| 15 | Triple Contract Ch.（Wiki：Triple Contract Chance） | +0.50% | 20 | Level 175 |
| 16 | 10x Super Star Ch.（Wiki：10x Super Star Chance） | +0.10% | 20 | Level 180 |
| 17 | Fuel Save Chance | +0.15% | 50 | Level 185 |
| 18 | P.Dmg Per Poly Card（Wiki：Pickaxe Damage Per Poly Card） | +2% | 50 | Level 190 |
| 19 | Rainbow Vein Chance | +0.25% | 30 | Level 195 |
| 20 | Rainbow Floor Multi | +0.50% | 40 | Level 200 |

**World 3 Upgrades**

| 序号 | 升级项目（OCR 名称） | 每级加成 | 等级上限（Wiki） | 解锁条件 |
|---:|---|---|---:|---|
| 1 | Pickaxe Damage | +0.04x | 50 | Level 205 |
| 2 | Bomb Damage | +0.04x | 50 | Level 210 |
| 3 | Golden Floor Multi | +1% | 30 | Level 215 |
| 4 | Pet Level Chance | +0.12% | 50 | Level 220 |
| 5 | 10x Craft Chance | +0.10% | 50 | Level 225 |
| 6 | Bomb Omega Crit Chance | +1% | 50 | Level 230 |
| 7 | Golden Vein Multi | +1% | 50 | Level 235 |
| 8 | Galactic Rainbow Ch.（Wiki：Galactic Rainbow Chance） | +0.10% | 50 | Level 240 |
| 9 | Pick & Bomb Damage（Wiki：Pickaxe & Bomb Damage） | +0.06x | 50 | Level 245 |
| 10 | Golden Ore Multi | +2% | 50 | Level 250 |
| 11 | Star Supergiant Ch.（Wiki：Star Supergiant Chance） | +0.10% | 50 | Level 255 |
| 12 | Base Game Speed | +0.10% | 50 | Level 260 |
| 13 | Fishing Drone Base Power | +0.10 | 50 | Level 265 |
| 14 | Fuel Duration | +0.15% | 50 | Level 270 |
| 15 | Super Star Supergiant Multi | +0.20% | 50 | Level 275 |
| 16 | Rainbow Vein Multi | +2% | 50 | Level 280 |
| 17 | Pet Skin Level Up Chance | +0.10% | 50 | Level 285 |
| 18 | Polychrome Ore Card Multi | +0.05x | 50 | Level 290 |
| 19 | 100x Craft Chance | +0.03% | 50 | Level 295 |
| 20 | Freebie Timer | -1s | 50 | Level 300 |

**World 4 Upgrades**

| 序号 | 升级项目（OCR 名称） | 每级加成 | 等级上限（Wiki） | 解锁条件 |
|---:|---|---|---:|---|
| 1 | Pickaxe Damage | +0.1x | 50 | Level 305 |
| 2 | Bomb Damage | +0.1x | 50 | Level 310 |
| 3 | Galactic Rainbow Chance | +0.15% | 50 | Level 315 |
| 4 | Vein Income Multiplier | +0.45% | 50 | Level 320 |
| 5 | Star Supergiant Multi | +0.30% | 50 | Level 325 |
| 6 | Rainbow Portal Multi | +0.50% | 50 | Level 330 |
| 7 | Lootfrog Loot Multi | +0.40% | 50 | Level 335 |
| 8 | Super Stonks Chance | +0.02% | 50 | Level 340 |
| 9 | Pickaxe & Bomb Damage | +0.08x | 50 | Level 345 |
| 10 | Golden Void Portal Chance | +0.10% | 50 | Level 350 |
| 11 | Prismatic Floor Chance | +0.10% | 50 | Level 355 |
| 12 | Prismatic Floor Multi | +0.50% | 50 | Level 360 |
| 13 | Pickaxe & Bomb Damage | +0.1x | 50 | Level 365 |
| 14 | Big Frog Chance | +0.02% | 50 | Level 370 |
| 15 | Rainbow Floor Multi | +0.15% | 50 | Level 375 |
| 16 | Void Portal Chance | +0.1% | 50 | Level 380 |
| 17 | Star Radiant Chance | +0.08% | 50 | Level 385 |
| 18 | Galactic Floor Multi | +0.2% | 50 | Level 390 |
| 19 | Ultra Stonks Chance | +0.03% | 50 | Level 395 |
| 20 | All Void Portal Multis | +0.1% | 50 | Level 400 |

> `Upgrade Pickaxe` 的基础伤害按 Wiki 公式 `(Level+1)×(Level+2)/2` 计算；各升级项目购买消耗 bars / gold，Prestige 后清空。

**菜单筛选展开状态**

![Upgrades 菜单展开](../ui-shots/94_Upgrades_菜单展开.png)

点击左上菜单按钮 `(88,154)` 展开 `Menu Options`；当前为勾选状态（白色 √），隐藏满级升级项目。点击复选框 `(112,287)` 可切换，并出现 `Option ON/OFF: Hide Maxed Upgrades` 提示。

**取消勾选（显示满级项目）**

![Upgrades 取消隐藏满级](../ui-shots/95_Upgrades_关闭隐藏满级.png)

取消 `Hide Maxed Upgrades` 后，满级项目重新显示为绿色 `Maxed` 行（如 `Pickaxe Radius - +128%`、`Pickaxe Crit Chance - +32%` 等）；再次勾选恢复隐藏。

**底部内容**

![Upgrades 底部](../ui-shots/97_Upgrades_底部.png)

列表拖到 World 4 最下方后，末尾为 `Unlock At Level 395`、`Unlock At Level 400` 两个未解锁占位，没有 Buy 按钮；`Buy All` 固定在右下角，不随列表滚动。2026-12-24 关闭 `Hide Maxed Upgrades` 后复核的底部截图见 `113_Upgrades_底部_395_400.png`（同时可见上方未满级行的红底 Buy 与满级行的绿色 `Maxed`）。

![Upgrades 底部 395 400 复核](../ui-shots/113_Upgrades_底部_395_400.png)

**Buy All 第一次点击（已确认流程，未点按第二次）**

![Buy All 第一次点击后](../ui-shots/96_Upgrades_BuyAll待确认.png)

第一次点击 `Buy All` 后按钮由红色变为橙色（等待第二次确认），无弹窗、未直接购买；流程已由用户确认，本次未点按第二次。关闭并重新打开 Upgrades 后复位为红色。
