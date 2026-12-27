# IOM-BOT（Idle Obelisk Miner 自动挂机助手）

Windows 桌面挂机工具：自动操作手游 *Idle Obelisk Miner*（BlueStacks 模拟器）。截屏、点击、滑动全部走 `adb`，不占用电脑键鼠，模拟器最小化或放后台也能跑。

- 当前版本：**v1.01**（IOM-BOT；与旧版助手 v1.31 不互通）。
- 技术栈：Python 3.14 + PySide6（浅樱粉侧栏）+ OpenCV 模板匹配 + RapidOCRLite + curl_cffi（Codes 抓取 Wiki）+ QSystemTrayIcon；PyInstaller 目录版（`--onedir`）打包为 `IOM-BOT.exe`。

![方案 B · 运行日志页](docs/preview.png)

## 功能摘要

| 分支 | 脚本 | 说明 |
|---|---|---|
| 挂机 | Construct | 自动建造雕像（读共享 Game JSON 进度与 Wiki 成本表；够则自动进 Statues 建造并复核进度 `+1`，缺矿联动刷矿与 BoP 自动 `Craft All`，W4 缺星联动观星刷星，支持同模式批量预刷与未来合约切换预留；⚙ 配置目标阶段/数量/耗时上限/批量座数） |
| 挂机 | Stargazing | 自动观星（读共享 Game JSON 星级/技能树与 Wiki 成本/Set A~E 楼层表；⚙ 五页签：刷星星含空档按住屏幕中心 +25% 效率、无技能 01/31 分重跟、`Ctrl+F` 避减速层、`Ctrl+S` Wish 锁层、边刷边升 / 无人机与 Auto-Bomb / 普通升级含可选缺矿脉联动 / 超新星升级 / 黑洞自动识别 3 项随机材料并联动刷矿刷星与 Feed） |
| 挂机 | AutoFarm | 自动刷矿 / 矿脉（集成 V3.4.6 离线计算器；⚙ 三页签：刷矿队列含实时预览与合约切换预留 / 4 套无人机预设 / 完成后默认归位；每轮右上角矿车读库存） |
| 挂机 | Card | 抽卡牌（OCR 提示框文字；无参数） |
| 挂机 | Store | 商店免费礼包领取（绿色填充达标自动点 Freebie Claim） |
| 挂机 | Lootbug | 清理 Lootbug（⚙ 漂移阈值，按 Lootbug 计数） |
| 挂机 | Founder&Lootfrog | 固定网格点击（无参数） |
| 挂机 | Bomb | 按队列投弹（⚙ 队列编辑 13 种可重复 + 发完关闭面板） |
| 挂机 | Drone | 无人机（⚙ 升级 / 买油 / 燃料三开关） |
| 间隔 | Obelisk | 方尖碑长按（⚙ 长按时长 / 固定冷却；仅间隔，不参与挂机） |
| 间隔 | Event | 活动礼包拾取（⚙ 拾取模式 + gift 沉寂时间 1–1440 分钟） |
| 间隔 | Arcanist | 奥术师资源切换（无参数） |
| 间隔 | Codes | Wiki 兑换码自动兑换（⚙ 检查间隔 1–24 小时，默认 6；首次全量试兑 Wiki Reward Codes，之后每轮抓新码进游戏输入；状态存 `logs\codes-state.json`） |

- 循环：只保留 **无限循环 + 执行间隔**（间隔分钟/秒在脚本配置页「执行间隔 ⚙」改）；取消重复次数/持续时长。
- 界面：无边框主窗 + 三页导航（运行日志 / 脚本配置 / 设置）+ 当前日志/历史日志 + 底部状态条 + 右栏卡片；无任何全局快捷键。
- 日志：着色分类（card / gift / 异常 / 轮次 / 退页 / card 未识别）、脚本筛选、三 chip（card / gift / 异常）、精简、搜索（`|` 多词）、清空当前视图、清除历史视图、自动滚动、历史日志增量合并、15 分钟统计、最新提示框缩略图。
- 自愈：掉线重连 / 模拟器重启、画面冻结强杀重开、进程退出拉起（详见 `docs/技术说明.md`）。
- 配置：`config.json`（schema `version: 2`）；损坏时告警并用默认临时运行，首次保存前备份原件到 `logs\config-backup\`。

## 目录结构

```
<项目根目录>\
  IOM-BOT.exe、_internal\        打包产物（不入库，PyInstaller 生成）
  LICENSE、config.json
  README.md、使用说明.md、AGENTS.md
  iom_bs\                        源码包（__main__、config、contracts、logbus、device、vision、ocr、card_text、codes、game_json、best_floor、statues、stargazing、app）
    assets\                      app.ico（窗口/托盘图标）、chevron_down.svg（下拉框箭头）
    engine\                      scheduler（Engine 调度线程）、state、recovery、recognizers\、scripts\
    ui\                          theme、main_window、tray、log_model、pages\、widgets\
  data\                          外置计算器与 Wiki 基线数据（best_floor_data.json、statue_costs.json、stargazing_data.json，不打包进 EXE）
  models\rapidocr\               OCR 外置模型（不打包进 EXE）
  templates\                     模板与子目录（digits / essence / event / LootbugCounterDigits）
  tools\pack_entry.py            打包入口（PyInstaller 用；源码运行用 python -m iom_bs）
  tools\旧残留盘点.py             只读残留盘点
  docs\                          技术说明、使用说明不在 docs（在根目录）；docs 下为 UI元素表（主表+分表）、截图与界面参考
  logs\                          运行期生成（run-YYYYMMDD.log、card-shots、config-backup、freeze-dump、crash.log、codes-state.json、game-stats.json、autofarm-state.json、construct-state.json、statue-wiki-cache.json、stargazing-state.json、stargazing-wiki-cache.json）
```

## 运行与打包

- 直接运行：双击 `IOM-BOT.exe`（目录版，首次启动会加载 `_internal\`）。
- 源码运行：`py -3.14 -m iom_bs`（在项目根目录下）。
- 重新打包：见 `docs\技术说明.md`「11. 重新打包」；产物复制到根目录，`config.json`、`templates\`、`models\`、`logs\` 保持原位。

## 文档索引

- `使用说明.md`：用户向（运行前提、界面与选项、脚本效果、常见问题）。
- `docs\技术说明.md`：维护向（结构、契约、配置、日志、界面、调度、识别器、自愈、打包、维护约定）。
- `AGENTS.md`：给 AI 的任务说明书（工作流、权限、完成标准）。
- `docs\UI元素表.md`：界面元素设计期参考主表；分表见 `docs\UI元素表\`（00~22 共 23 个分表）；运行时不读取，以 `config.json` + 源码常量 + `templates\` 为准。
- `docs\screenshots\`：三页真实界面截图（运行日志页 / 脚本配置页 / 设置页）。

## 版本历史

- **v1.01**（2026-12-25）：新增 Codes 自动兑换脚本（第 10 个脚本、间隔脚本第 4 个）：默认每 6 小时（⚙ 1–24 小时可调，重启按状态文件续期）读取 Wiki Codes 页 Reward Codes，首次启用全量试兑且只兑 Reward Codes 表；状态存 `logs\codes-state.json`，失败分支强制截图、日志以 `Codes ` 开头。依赖新增 `curl_cffi`，界面新增 Codes 脚本行与间隔参数窗（模板就绪 10/10），同步文档与三页截图。同日同版本重打包：已兑随机梗句归类（`Yes, you enter codes here`、`Nice try ;)`、`-1,000 runecrafting xp`）补入 `already`，首轮 3 条已兑码状态修正为 `already`；UI 元素表同步 Arcanist Altars `Drift` 解锁与 `Unlock Echo Altar` 解锁区。同日同版本重打包：修复历史日志脚本筛选（历史条目按行首前缀重建归属，引擎 `_item_tag` 与历史解析共用 `logbus.item_from_text`），并移除脚本筛选的「通用」选项。同日同版本重打包：日志页改按视图宽度自动换行并悬挂缩进（续行对齐时间戳右侧正文），视图由 `QPlainTextEdit` 换为 `QTextEdit`，修正时间戳正则恢复时间戳淡灰与行首脚本名粗体着色。
- **v1.00**（2026-12-25）：IOM-BOT 全量重构落地（M0–M6）：PySide6 方案 B 界面、分层架构（contracts / infra / engine / ui）、调度与 9 脚本流程迁移、本地 git 发版、文档重写。同日 UI 视觉补强（同版本重打包）：副标题、彩色 chip、日志行号与脚本名粗体、状态胶囊/统计胶囊、侧栏图标与脚本徽标、卡片轻阴影，重出三页截图。同日根目录轻瘦身（同版本重打包）：打包入口移至 `tools\pack_entry.py`、图标移至 `iom_bs\assets\app.ico`、清理 `.ruff_cache\`。同日筛选框等下拉框箭头改版（同版本重打包）：去掉系统下拉方框，改用 `iom_bs\assets\chevron_down.svg` 细线圆角箭头。同日底部按钮对齐旧版（同版本重打包）：运行/暂停/正在停止时隐藏灰色「开始」，底部固定为主按钮（开始/暂停/继续）+ 停止两个按钮。同日 Bomb 参数窗改回旧版双栏操作（同版本重打包）：左栏 13 种炸弹点一下加入，右栏拖动排序 + 逐条删除，底部保留「共 N 发 / 清空列表 / 取消 / 保存」。同日 Bomb 拖动柄改为 `⠿`（与脚本配置页同款，同版本重打包）。同日脚本配置页拖动排序增加占位提示（同版本重打包）：虚线占位框 + 鼠标旁胶囊 + 底部实时位次提示。同日模板核对口径修正（同版本重打包）：`Store`、`Lootbug` 列入无需入口模板，模板就绪由 7/9 改为 9/9。同日侧栏与底部布局改版（同版本重打包）：侧栏改浅樱粉并通到窗口底部，底部状态条右移到主内容区下方；移除侧栏左下 ADB 卡片（ADB 连接与模板信息统一在脚本配置页右栏查看）。