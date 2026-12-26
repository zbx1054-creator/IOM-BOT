# 16 Craft

> 所属：[UI元素表](../UI元素表.md)

![Craft 页总览](../ui-shots/85_Craft.png)

入口：底部菜单 `(539,1816)` → Craft `(200,1117)`（铁砧图标，2026-12-24 实测可正常进入）。主界面左下 Craft 快捷按钮 `(120,1813)` 也可打开，但属于用户自定义快捷按钮，脚本默认不依赖，仅作当前账号备注。顶部 4 个 Quick Jump 按钮可直接跳到对应 World 的 Bars 顶部；4 个世界在同一个连续滚动列表里，也可以直接上下拖动跨世界浏览。共 4 个世界、86 条 ore（World1 26、World2 20、World3 20、World4 20）；所有 ore 行结构通用，只需识别一种展开行结构，再按下方名称 / 图标对照表定位目标 ore。

| 序号 | 元素 | 外观 / 别名 | 类型 | 坐标 / 参数 | 状态 | 用途 · 来源 |
|---:|---|---|---|---|---|---|
| 1 | Quick Jump World 1 按钮 | 顶栏 Quick Jump 右侧第 1 个图标按钮：银色锭图标 | 固定坐标 | 中心 `(449,164)`；按钮框约 `[405,126,88,76]` | ✅ 已验证 | 点击跳转到 World 1 Bars 顶部 |
| 2 | Quick Jump World 2 按钮 | 第 2 个图标按钮：青绿色锭图标 | 固定坐标 | 中心 `(551,164)`；按钮框约 `[507,126,88,76]` | ✅ 已验证 | 点击跳转到 World 2 Bars 顶部 |
| 3 | Quick Jump World 3 按钮 | 第 3 个图标按钮：黄褐色锭图标 | 固定坐标 | 中心 `(652,164)`；按钮框约 `[608,126,88,76]` | ✅ 已验证 | 点击跳转到 World 3 Bars 顶部 |
| 4 | Quick Jump World 4 按钮 | 第 4 个图标按钮：紫色锭图标 | 固定坐标 | 中心 `(755,164)`；按钮框约 `[711,126,88,76]` | ✅ 已验证 | 点击跳转到 World 4 Bars 顶部 |
| 5 | ore 列表区域（可拖动） | 纵向排列的 ore 卡片列表，4 个世界连续 | 拖动 / 区域 | 区域约 `[30,265,1020,1395]`；实测在列表内 `(540,1450)→(540,700)`、550 ms 可滚动约 4~5 行 | ✅ 已验证 | 上下拖动浏览列表；World 1 底部可直接拖到 World 2 Bars，依次到 World 4 |
| 6 | 单条 ore 名称 | 行上方黑底白字居中名称条，宽度随名称变化、高约 40 px | OCR | 通用 OCR 区域 `[400, y_title-24, 280, 48]`；首行 Tin 标题中心 `y≈316`，展开态行步进约 200 px（第 i 行 `y_title≈316+200×i`，随滚动平移） | ✅ 已验证 | 识别当前行 ore 名称；与图标的对应见下方对照表 |
| 7 | 单条左侧眼睛（收起当前 ore） | 行左侧紫色眼睛图标；展开态偏暗，收起当前 ore 后变亮 | 固定坐标 + 颜色 | 中心 `(88, y_title+84)`；按钮框约 `[56, y_title+52, 64, 64]`；Tin 行实测点击 `(88,400)` | ✅ 已验证 | 点击后仅收起当前 ore 为细栏（行步进约 78 px），再点恢复展开；收起行不参与 Craft All |
| 8 | 矿石→锭转换区（通用行结构） | 行中部黑底面板：左原矿图标 + 右箭头 + 右 Bar 图标；下方分别显示所需原矿数和产出 Bar 数 | 区域 + 图标 / OCR | 区域约 `[350, y_title+28, 420, 120]`；原矿图标中心约 `(430, y_title+62)`，Bar 图标中心约 `(656, y_title+62)`，图标约 70×62 px | 📐 量取 · ✅ 用户确认 | 只登记这一种通用行结构；具体 ore / Bar 图标与名称对应见对照表 |
| 9 | 单条 Craft 按钮 | 行右侧红底白字 `Craft` 按钮，约 146×102 px | 固定坐标 + 颜色 | 中心 `(850, y_title+84)`；按钮框约 `[778, y_title+32, 146, 102]`；Tin 行中心约 `(850,400)` | 📐 量取 · ✅ 用户确认 | 制作当前行 ore；未单独点击以免消耗资源 |
| 10 | 1x 倍率按钮 | 底栏最左红底白字 `1x`；选中时变绿色 | 固定坐标 + 颜色 | 中心 `(87,1723)`；按钮框约 `[38,1680,94,76]` | ✅ 已验证 | 切换 Craft 倍率为 1x |
| 11 | 5x 倍率按钮 | 红底白字 `5x`；选中时变绿色 | 固定坐标 + 颜色 | 中心 `(190,1723)`；按钮框约 `[142,1680,96,76]` | ✅ 已验证 | 切换 Craft 倍率为 5x |
| 12 | 50x 倍率按钮 | 红底白字 `50x`；选中时变绿色 | 固定坐标 + 颜色 | 中心 `(294,1723)`；按钮框约 `[246,1680,96,76]` | ✅ 已验证 | 切换 Craft 倍率为 50x |
| 13 | 500x 倍率按钮 | 红底白字 `500x`；选中时变绿色 | 固定坐标 + 颜色 | 中心 `(399,1723)`；按钮框约 `[350,1680,96,76]` | ✅ 已验证 | 切换 Craft 倍率为 500x |
| 14 | Max 倍率按钮 | 红底白字 `Max`；选中时变绿色 | 固定坐标 + 颜色 | 中心 `(504,1723)`；按钮框约 `[458,1680,92,76]` | ✅ 已验证 | 切换 Craft 倍率为 Max |
| 15 | Craft All 按钮 | 底栏右侧红底白字 `Craft All`；第 1 次点击变橙色（待第二次确认），第 2 次点击执行 | 固定坐标 + 颜色 | 中心 `(770,1723)`；按钮框约 `[664,1680,210,76]` | ⚠️ 消耗型 · ✅ 用户确认 | 一次将所有未收起 ore craft 为 Bar；需点击两次；无确认弹窗；第一次点击变橙已实测且等待 3 秒仍为橙色，关闭重开 Craft 可复位红色；本次未点按第二次 |
| 16 | 全部收起 / 展开眼睛按钮 | 底栏最右紫色眼睛按钮；亮起 = 全部展开，暗淡 = 全部收起 | 固定坐标 + 颜色 | 中心 `(982,1723)`；按钮框约 `[940,1680,86,76]` | ✅ 已验证 | 一键收起 / 展开全部 ore；全部收起时所有行变细栏、右眼变暗，再点一次全部展开、右眼变亮 |
| 17 | 行右侧跳转对应楼层箭头 | 每条 ore 行最右侧上方为 1 个锭图标方块（中心约 `(980, y_title+84)`）；其下方红色向上箭头为跳转对应楼层按钮 | 固定坐标 | 中心约 `(980, y_title+145)`，随列表滚动 | ✅ 用户确认（未单独点击实测） | 点击跳转到该 ore 所在的对应楼层 |

**单条收起状态**

![单条收起](../ui-shots/90_Craft_单条收起.png)

点击 Tin 行左侧眼睛 `(88,400)` 后，该行由展开卡片收成一条细栏：仍显示 ore 名称，名称两侧保留原矿与 Bar 小图标，左侧眼睛变亮；其余行整体上移。

**全部收起状态**

![全部收起](../ui-shots/91_Craft_全部收起.png)

点击右下角全部眼睛 `(982,1723)` 后，所有行收成细栏，行步进约 78 px，左侧各眼睛变亮，右下角全部眼睛变暗；再点一次恢复全部展开、右下角眼睛变亮。

**Craft All 第一次点击（已确认流程，未点按第二次）**

![Craft All 第一次点击后](../ui-shots/92_Craft_CraftAll待确认.png)

第一次点击 `Craft All` 后按钮由红色变为橙色（等待第二次确认），无弹窗；等待 3 秒仍保持橙色。流程已由用户确认，第二次点击才会真正执行 craft，本次未点按第二次；关闭 Craft 再重新打开可复位为红色。

## Ore 名称与图标对照（4 个世界，共 86 项）

图标全部从游戏内实际截图逐行裁剪：每项左侧为原矿（raw ore）图标、右侧为对应 Bar 图标；编号与下方名称表一致，独立素材保存在 `docs/ui-templates/ores/`（`NN_名称_raw.png` / `NN_名称_bar.png`）。World 4 实际界面到 `Neopolium`（第 86 项）结束；解包 `strings.txt` 末尾的 `NameNotSet` 未出现在 UI 中。

**World 1（26 项）**

![World 1 Ore 图标](../ui-shots/86_Craft_Ore图标_World1.png)

| 编号 | Ore 名称 | 编号 | Ore 名称 |
|---:|---|---:|---|
| 01 | Tin | 14 | VR-ERROR |
| 02 | Copper | 15 | Lunarium |
| 03 | Mithril | 16 | Earth-C-137 |
| 04 | Adamant | 17 | Meteorite |
| 05 | Runite | 18 | Singularity |
| 06 | Citrine | 19 | Halium |
| 07 | Amethyst | 20 | Blasphemite |
| 08 | Topaz | 21 | Angelite |
| 09 | Obsidian | 22 | Elysium |
| 10 | Demonite | 23 | Enemite |
| 11 | VR-Tin | 24 | Beepboopium |
| 12 | VR-Amethyst | 25 | Radion-73 |
| 13 | VR-Demonite | 26 | Cranium |

**World 2（20 项）**

![World 2 Ore 图标](../ui-shots/87_Craft_Ore图标_World2.png)

| 编号 | Ore 名称 | 编号 | Ore 名称 |
|---:|---|---:|---|
| 27 | Lapis | 37 | Icebloom |
| 28 | Quartz | 38 | Pinguinus |
| 29 | Glacialite | 39 | Macawrock |
| 30 | Twinklestone | 40 | Cocore |
| 31 | Sandcasium | 41 | Rafflenium |
| 32 | Clamite | 42 | Carnivorian |
| 33 | Thunderstone | 43 | Infernite |
| 34 | Crabrock | 44 | Blood-Onyx |
| 35 | Hailstone | 45 | Cyrogem |
| 36 | Frostbite | 46 | Pinnaclite |

**World 3（20 项）**

![World 3 Ore 图标](../ui-shots/88_Craft_Ore图标_World3.png)

| 编号 | Ore 名称 | 编号 | Ore 名称 |
|---:|---|---:|---|
| 47 | Omeletite | 57 | Steamstone |
| 48 | Resinite | 58 | Equinine |
| 49 | Impactium | 59 | Dynamite |
| 50 | Tricerastone | 60 | Genevium |
| 51 | Duelysium | 61 | Manhattite |
| 52 | Arcusite | 62 | Rationium |
| 53 | Phalanxite | 63 | Vaporium |
| 54 | Guardium | 64 | Palmite |
| 55 | Cognite | 65 | Ransomite |
| 56 | Telophite | 66 | MVPD-1988 |

**World 4（20 项）**

![World 4 Ore 图标](../ui-shots/89_Craft_Ore图标_World4.png)

| 编号 | Ore 名称 | 编号 | Ore 名称 |
|---:|---|---:|---|
| 67 | Chronite | 77 | Sinbadium |
| 68 | Hattium | 78 | Turbanite |
| 69 | Pishalvite | 79 | Carriagum |
| 70 | Teatimium | 80 | Crystal-Rose |
| 71 | Rumium | 81 | Frogstone |
| 72 | Anchorium | 82 | Slipperite |
| 73 | Mateyum | 83 | Jellystone |
| 74 | Hookite | 84 | Lollipopite |
| 75 | Carpetite | 85 | Mintium |
| 76 | Djinnium | 86 | Neopolium |
