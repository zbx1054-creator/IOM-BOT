# 21 Obelisk

> 所属：[UI元素表](../UI元素表.md)

![Obelisk](../ui-shots/07_Obelisk.png)

入口：主界面点 (1012,527) 进入；结算后点 Return To Mines 回矿场。

| 序号 | 元素 | 外观 / 别名 | 类型 | 坐标 / 参数 | 状态 | 用途 · 来源 |
|---:|---|---|---|---|---|---|
| 1 | 底栏 Fight | 底栏第 1 个 | 固定坐标 | (300,1673) | 📐 量取 | 切子页 |
| 2 | 底栏 Rewards | 底栏第 2 个 | 固定坐标 | (540,1673) | 📐 量取 | 切子页 |
| 3 | 底栏 Unlocks | 底栏第 3 个 | 固定坐标 | (780,1673) | 📐 量取 | 切子页 |
| 4 | Obelisk 入口 / 战斗页 Exit | 右上石柱塔图标；战斗中变红底白叉 Exit | 固定坐标 | (1012,527) | ✅ 代码在用 | 进入 Obelisk / 战斗中退出；`Obelisk.sequence[0]`、`[2]`、`vision.OB_EXIT_POS` |
| 5 | 战斗页判定 | 右上红底白叉 Exit | 颜色·像素判定 | 判定框 (976,490,1048,564)；红色占比 ≥ 0.30 | ✅ 代码在用 | 判断是否在战斗中；`vision.OB_EXIT_BOX` |
| 6 | Attack 亮红检测区 | Attack 按钮的亮红 | 颜色·像素判定 | 区域 [380,1210,320,140]；最小亮红面积 6000 | ✅ 代码在用 | 亮红就长按 Attack；`Obelisk.sequence[1].attack_region` |
| 7 | Attack / Return To Mines | 中间大按钮 | 固定坐标 | (540,1277) | ✅ 代码在用 | 长按 Attack / 结算后 Return To Mines；`vision.OB_RETURN_POS` |
| 8 | Claim Victory 按钮 | 橙色 Claim Victory | 模板 | `ClaimVictory.png` 288×102；搜索区 [300,1300,780,1620]；阈值 0.85 | ✅ 代码在用 | 结算领奖；`Obelisk.sequence[1]` |

通用底栏（菜单、返回、商店）见[主表第 1 节](../UI元素表.md)，不在 Obelisk 页重复登记。

长按时长 `press_seconds` 默认 66.0 s；`fixed_cooldown_seconds` 默认 35.0 s（仅间隔调度生效；实际值以 `config.json` 为准）。
