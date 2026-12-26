# 05 Store

> 所属：[UI元素表](../UI元素表.md)

![商店](../ui-shots/03_商店.png)

入口：主界面点 Store 图标 (907,1811)，或底部菜单 Store (200,477)。商店列表可上下拖动，顶栏与底栏固定；截图为商店 Resource Packs 区域（1080×1190）。按需求商店页只保留 Claim 按钮供脚本使用，其余按钮不再登记；参考模板仅保留 `docs\ui-templates\store\09_Freebie_Claim.png`，运行模板为 `templates\FreebieClaim.png`（由参考模板复制）。

| 序号 | 元素 | 外观 / 别名 | 类型 | 坐标 / 参数 | 状态 | 用途 · 来源 |
|---:|---|---|---|---|---|---|
| 1 | Freebie Claim 绿色按钮 | 锚点行右侧绿色 `Claim` | 模板（滚动区） | `store/09_Freebie_Claim.png` 156×112（运行模板 `templates\FreebieClaim.png`）；中心 (896,269) | ✅ 代码在用 | 领取 Freebie；Store 第 2 步直接匹配模板并点击中心（阈值 0.88，支持滚动查找）；`config.items.Store.sequence[1]` |
