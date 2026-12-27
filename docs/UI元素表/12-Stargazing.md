# 12 Stargazing

> 所属：[UI元素表](../UI元素表.md)

![Stargazing 子页面按钮](../ui-shots/49_Stargazing.png)

入口：底部菜单 (539,1816) → Stargazing (800,657)。底部四个子页面按钮为固定坐标。

| 序号 | 元素 | 外观 / 别名 | 类型 | 坐标 / 参数 | 状态 | 用途 · 来源 |
|---:|---|---|---|---|---|---|
| 1 | Stars 子页面按钮 | 黄色星星图标 + 文字 `Stars` | 固定坐标 | (240,1673) | ✅ 已验证 | 切换到 Stars 子页 |
| 2 | Upgrades 子页面按钮 | 红色升级图标 + 文字 `Upgrades` | 固定坐标 | (440,1673) | ✅ 已验证 | 切换到 Upgrades 子页 |
| 3 | Super Stars 子页面按钮 | 蓝色发光星星图标 + 文字 `Super Stars` | 固定坐标 | (640,1673) | ✅ 已验证 | 切换到 Super Stars 子页 |
| 4 | Black Hole 子页面按钮 | 黑洞图标 + 文字 `Black Hole` | 固定坐标 | (840,1673) | ✅ 已验证 | 切换到 Black Hole 子页 |

## Stars 子页

![Stargazing Stars 子页](../ui-shots/50_Stargazing_Stars.png)

页面可滚动下滑，每颗星星是一张蓝色卡片（Aries、Taurus、Gemini…）。每张卡片左上角有上箭头按钮、左下角跟随按钮、右侧购买按钮；以下坐标以截图中的 Aries 卡片为例，滚动时整张卡片一起移动。

| 序号 | 元素 | 外观 / 别名 | 类型 | 坐标 / 参数 | 状态 | 用途 · 来源 |
|---:|---|---|---|---|---|---|
| 1 | Wish 按钮 | 左上角红色望远镜 + 星星图标，下方标注 `Wish` | 固定坐标 | (124,313)（图标框 [78,274,92,78]） | ✅ 已验证 | 打开 / 关闭 Wish 弹窗 |
| 2 | 星星卡片 · 左上角上箭头按钮 | 红底白色上箭头（Aries 示例：x=142~186, y=674~712） | 固定坐标（随卡片滚动） | (164,693) | ✅ 用户确认 | 点击后跳转到该星星当前刷新页面 |
| 3 | 星星卡片 · 左下角跟随按钮 | 红底小图标（Aries 示例：x=142~186, y=882~920） | 固定坐标（随卡片滚动） | (164,901) | ✅ 用户确认 | 跟随该星星；星星切换楼层时自动跟随 |
| 4 | 星星卡片 · 右侧购买按钮 | 卡片右侧大按钮；绿色 `Maxed` 表示已购买至当前上限，红色按钮条件满足时亮起表示可购买（本帧 Aries 为绿色 Maxed） | 颜色·像素判定 + 固定坐标（随卡片滚动） | 示例按钮 [734,888,172,94]，中心 (820,935) | 📐 量取 · ✅ 用户确认 | 判断已满级 / 可购买并点击购买 |

**星星固定顺序（共 23 颗）**

![Stars 星星总览](../ui-shots/55_Stars总览.png)

前 20 颗为当前已拥有，已按游戏 Stars 页逐屏核对实际顺序与卡片右上角图标；21–23 当前未解锁，名称顺序按解包 `strings.txt` 排在 Lynx 之后，图标已收入仓库 `docs/ui-templates/cards/`（Wiki 来源；21–23 另存 `ui-shots/star-icons/`），待解锁后再用实机截图复核。21–23 解锁前不会出现在 Stars 列表和 Wish 弹窗中。

| 序号 | 星星名称 | 当前状态 | 图标文件 |
|---:|---|---|---|
| 1 | Aries | 已拥有 | `ui-shots/star-icons/01_Aries.png` |
| 2 | Taurus | 已拥有 | `ui-shots/star-icons/02_Taurus.png` |
| 3 | Gemini | 已拥有 | `ui-shots/star-icons/03_Gemini.png` |
| 4 | Cancer | 已拥有 | `ui-shots/star-icons/04_Cancer.png` |
| 5 | Leo | 已拥有 | `ui-shots/star-icons/05_Leo.png` |
| 6 | Virgo | 已拥有 | `ui-shots/star-icons/06_Virgo.png` |
| 7 | Libra | 已拥有 | `ui-shots/star-icons/07_Libra.png` |
| 8 | Scorpio | 已拥有 | `ui-shots/star-icons/08_Scorpio.png` |
| 9 | Sagittarius | 已拥有 | `ui-shots/star-icons/09_Sagittarius.png` |
| 10 | Capricorn | 已拥有 | `ui-shots/star-icons/10_Capricorn.png` |
| 11 | Aquarius | 已拥有 | `ui-shots/star-icons/11_Aquarius.png` |
| 12 | Pisces | 已拥有 | `ui-shots/star-icons/12_Pisces.png` |
| 13 | Ophiuchus | 已拥有 | `ui-shots/star-icons/13_Ophiuchus.png` |
| 14 | Orion | 已拥有 | `ui-shots/star-icons/14_Orion.png` |
| 15 | Hercules | 已拥有 | `ui-shots/star-icons/15_Hercules.png` |
| 16 | Draco | 已拥有 | `ui-shots/star-icons/16_Draco.png` |
| 17 | Cetus | 已拥有 | `ui-shots/star-icons/17_Cetus.png` |
| 18 | Phoenix | 已拥有 | `ui-shots/star-icons/18_Phoenix.png` |
| 19 | Eridanus | 已拥有 | `ui-shots/star-icons/19_Eridanus.png` |
| 20 | Lynx | 已拥有 | `ui-shots/star-icons/20_Lynx.png` |
| 21 | Vulpecula | 未解锁（Wiki/解包图标） | `ui-shots/star-icons/21_Vulpecula.png` |
| 22 | Corvus | 未解锁（Wiki/解包图标） | `ui-shots/star-icons/22_Corvus.png` |
| 23 | Hydra | 未解锁（Wiki/解包图标） | `ui-shots/star-icons/23_Hydra.png` |

**定位 / 跟踪方法**：在 Stars 页按上表固定顺序向下滚动，用卡片上方黄字名称 OCR 定位 `y_title` 后，相对偏移为：上箭头 `(164, y_title+112)`、左下跟随 `(164, y_title+320)`、右侧升级/Maxed 按钮 `(820, y_title+354)`；首卡 `Aries` 的 `Sighting: Floor N` 区 `(220,645,410,745)` 可零滚动反推本轮 Set A~E 全部 23 颗星楼层。

## Wish 弹窗

![Stargazing Wish 弹窗](../ui-shots/51_Stargazing_Wish.png)

点击 Stars 页左上角 Wish 按钮打开。弹窗顶部显示 `Current Floor: <数字>`；下方 A~E 五列为星星楼层切换按钮，每一行是一个星星在这五列的对应楼层。所有数值等于当前楼层的格子下方都会出现蓝色下划线（本帧 Current Floor 59，Scorpio 的 B 列与 Sagittarius 的 A 列各出现一处）。

| 序号 | 元素 | 外观 / 别名 | 类型 | 坐标 / 参数 | 状态 | 用途 · 来源 |
|---:|---|---|---|---|---|---|
| 5 | Wish 弹窗 · A 按钮 | 红色方按钮 `A` | 固定坐标 | (478,507)（按钮框 x=446~510, y=478~536） | 📐 量取 | 切换到 A 列星星楼层 |
| 6 | Wish 弹窗 · B 按钮 | 红色方按钮 `B` | 固定坐标 | (578,507)（按钮框 x=546~610, y=478~536） | 📐 量取 | 切换到 B 列星星楼层 |
| 7 | Wish 弹窗 · C 按钮 | 红色方按钮 `C` | 固定坐标 | (678,507)（按钮框 x=646~710, y=478~536） | 📐 量取 | 切换到 C 列星星楼层 |
| 8 | Wish 弹窗 · D 按钮 | 红色方按钮 `D` | 固定坐标 | (778,507)（按钮框 x=746~810, y=478~536） | 📐 量取 | 切换到 D 列星星楼层 |
| 9 | Wish 弹窗 · E 按钮 | 红色方按钮 `E` | 固定坐标 | (878,507)（按钮框 x=846~910, y=478~536） | 📐 量取 | 切换到 E 列星星楼层 |
| 10 | 当前楼层蓝色下划线 | 楼层数字下方的亮蓝色短横线；本帧 Scorpio/B 列 `59`（x=562~594, y=912~916）与 Sagittarius/A 列 `59`（x=462~494, y=956~960）各一处 | 颜色·像素判定 | 检测所有等于 `Current Floor` 的楼层格下方蓝线 | 📐 量取 · ✅ 用户确认 | 读取当前所在楼层对应的列 / 状态，不用于点击 |

## Upgrades 子页

![Stargazing Upgrades 子页](../ui-shots/52_Stargazing_Upgrades.png)

页面可滚动下滑。每个可升级项为一张卡片，卡片右侧为购买按钮：资源不足时呈暗红，亮起时表示可购买（截图 52 两枚均为暗红未亮起）。

| 序号 | 元素 | 外观 / 别名 | 类型 | 坐标 / 参数 | 状态 | 用途 · 来源 |
|---:|---|---|---|---|---|---|
| 1 | 升级卡片右侧购买按钮 | 卡片右侧竖向大按钮，显示所需材料及持有 / 需求值；亮起时可购买 | 颜色·像素判定 + 固定坐标（随列表滚动） | 示例按钮 [734,584,172,146]，中心 (820,657)；x=734~906，y 随滚动变化 | 📐 量取 · ✅ 用户确认 | 亮起时点击购买对应升级 |
| 2 | 未解锁占位卡（滚到底 3 张） | 全宽暗色卡片，中间黑底灰字 `Telescope Level 21/22/23 To Unlock`，无购买按钮 | OCR + 颜色跳过 | 随列表滚动；卡片右侧购买按钮列无亮红 / 绿块即跳过，不要按普通升级卡点击 | ✅ 实测（2026-12-24） | 识别并跳过锁定占位；文字仅用于确认锁定状态 |

**滚到底实测（2026-12-24）**：当前账号顶部 2 张可升级卡（`Upgrade Telescope` 20/23、`Star Radiant Multi` 0/25）之后，依次为 3 张锁定占位卡 `Telescope Level 21 To Unlock`、`Telescope Level 22 To Unlock`、`Telescope Level 23 To Unlock`；第 3 张之后到底，无其他卡片或按钮。购买区扫描只需按右侧按钮颜色判定，锁定占位卡无按钮自然跳过。

![Stargazing Upgrades 底部锁定占位](../ui-shots/108_Stargazing_Upgrades_底部.png)

## Super Stars 子页

![Stargazing Super Stars 子页](../ui-shots/53_Stargazing_SuperStars.png)

页面可滚动下滑。每项右侧为购买按钮，亮起时表示可购买；首项 `Galactic Portal Multi`（5/20，+10% > +12%）花费 1.90b（右上持有 2.35b），按钮已亮红。

| 序号 | 元素 | 外观 / 别名 | 类型 | 坐标 / 参数 | 状态 | 用途 · 来源 |
|---:|---|---|---|---|---|---|
| 1 | Super Stars 右侧购买按钮 | 卡片右侧横向红按钮，亮红表示可购买；当前首张示例显示星币图标 + `1.90b` | 颜色·像素判定 + 固定坐标（随列表滚动） | 示例按钮 [790,480,172,94]，中心 (876,527)；x=790~962，y 随滚动变化 | 📐 量取 · ✅ 用户确认 | 亮起时点击购买对应升级 |
| 2 | 未解锁占位卡（2 张） | 全宽暗色卡片，带锁图标与灰字 `Level 21 Telescope to Unlock`，无购买按钮 | OCR + 颜色跳过 | 随列表滚动；右侧按钮列无亮红 / 绿块即跳过 | ✅ 实测（2026-12-24） | 识别并跳过锁定占位 |

**滚到底实测（2026-12-24）**：当前账号仅 1 张可购买卡 `Galactic Portal Multi`，下方为 2 张锁定占位卡，文字均为 `Level 21 Telescope to Unlock`；滑过第 2 张锁卡即到底，无其他内容。

## Black Hole 子页

![Stargazing Black Hole 子页](../ui-shots/54_Stargazing_BlackHole.png)

下方为 `The Black Hole Craves...` 面板：左侧为三个条件列，右侧为 `Feed` 购买按钮。

| 序号 | 元素 | 外观 / 别名 | 类型 | 坐标 / 参数 | 状态 | 用途 · 来源 |
|---:|---|---|---|---|---|---|
| 1 | 左侧条件区 | `The Black Hole Craves...` 标题 + 3 列材料条件与进度条（槽 1 随机矿脉、槽 2 随机前期星、槽 3 随机后期星） | Alpha 掩码图标匹配（`templates\blackhole\` 2.0×）+ 亮度归一化 OCR | 图标框 `(75,1410,200,1515)` / `(245,1410,370,1515)` / `(415,1410,540,1515)`；数值框 `(68,1515,206,1602)` / `(238,1515,376,1602)` / `(408,1515,546,1602)` | ✅ 离线实测（54 号截图 0.9999/1.0000/1.0000 命中 `Valley Vein` / `Scorpio` / `Hercules`） | 读取 3 项随机材料名称与 `持有/需求` 数值 |
| 2 | 右侧 Feed 按钮 | 右侧黑洞背景内的深灰按钮，文字 `Feed`；当前帧条件未全部集满，按钮呈暗灰 | 固定坐标 / 模板 | 中心 (860,1505)；按钮框 [780,1457,161,96]（x=780~941, y=1457~1553） | 📐 量取 · ✅ 用户确认 | 作为购买按钮使用，点击 Feed 投入材料 |
