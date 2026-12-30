# -*- coding: utf-8 -*-
"""引擎调度：双分支调度、执行间隔、空档、无限循环、暂停/停止与命令消费。

从 v1 worker.py 的 Engine 迁移而来；脚本流程拆到 engine/scripts/*，识别拆到
engine/recognizers/*，自愈拆到 engine/recovery.py，状态字段拆到 engine/state.py。
"""
from __future__ import annotations

import copy
import math
import queue
import threading
import time
import traceback
from functools import partial

from ..codes import format_clock, load_codes_state
from ..config import (
    ARCANIST_ITEM, CARD_SHOT_DIR, CODES_INTERVAL_MAX_HOURS, CODES_ITEM,
    CODES_STATE_PATH, EVENT_ITEM, ITEM_NAMES, normalize_script_partition,
)
from ..contracts import (
    CommandKind, DeviceOptions, EngineCallbacks, EngineCommand, RunSnapshot,
    TemplateStatus,
)
from ..device import DEFAULT_EMULATOR, Device
from ..logbus import item_from_text
from ..vision import (
    EVENT_EXIT_POS, NO_TEMPLATE_ITEMS, OB_EXIT_POS, OB_RETURN_POS, Viewport,
    build_geometry, load_digit_templates, load_essence_icons,
    load_event_templates, load_templates, match_one, prepare_templates,
)
from .recognizers import Recognizer
from .recovery import Recovery
from .scripts import (
    ArcanistScriptMixin, AutoFarmScriptMixin, BombScriptMixin, CardScriptMixin,
    CodesScriptMixin, ConstructScriptMixin, DroneScriptMixin, EventScriptMixin,
    FounderLootfrogScriptMixin, GameActionsMixin, LootbugScriptMixin,
    ObeliskScriptMixin, SequenceScriptMixin, StargazingScriptMixin, StoreScriptMixin,
)
from .scripts.event import (
    EVENT_GIFT_CHECK_INTERVAL, GapReason, event_mode, gift_rest_minutes,
)
from .state import MainRoundState, RunState

# 每次进入间隔只执行一遍的间隔脚本（下一次间隔重新允许执行）
GAP_ONCE_ITEMS = {ARCANIST_ITEM}


def pop_first_matching_entry(container: dict, path_keys: tuple[str, ...], entry: dict) -> bool:
    """在嵌套字典的指定列表键中按值移除第一条匹配项，返回是否成功移除。"""
    if not isinstance(container, dict) or not path_keys:
        return False
    cur = container
    for key in path_keys[:-1]:
        if not isinstance(cur, dict):
            return False
        cur = cur.get(key)
    if not isinstance(cur, dict):
        return False
    lst = cur.get(path_keys[-1])
    if not isinstance(lst, list):
        return False
    for idx, elem in enumerate(lst):
        if elem == entry:
            lst.pop(idx)
            return True
    return False


def build_runtime_config(cfg) -> dict:
    """把 Config 转成 Engine 运行期配置（items 为合并用户选项后的基准几何）。"""
    data = cfg.to_dict()
    scripts = data.get("scripts") or {}
    return {
        "engine": data.get("engine") or {},
        "game_json": data.get("game_json") or {},
        "loop": data.get("loop") or {},
        "order": list(scripts.get("main_order") or []),
        "gap_order": list(scripts.get("gap_order") or []),
        "items": build_geometry(cfg)["items"],
    }


def template_status() -> TemplateStatus:
    """界面显示用的模板统计：ready 统计已找到模板或无需模板的脚本数。"""
    templates, missing = load_templates()
    ready = sum(1 for name in ITEM_NAMES
                if name in NO_TEMPLATE_ITEMS or name in templates)
    return TemplateStatus(ready=ready, total=len(ITEM_NAMES),
                          missing=tuple(missing))


class Engine(
    EventScriptMixin,
    ArcanistScriptMixin,
    CodesScriptMixin,
    ConstructScriptMixin,
    StargazingScriptMixin,
    AutoFarmScriptMixin,
    GameActionsMixin,
    BombScriptMixin,
    FounderLootfrogScriptMixin,
    CardScriptMixin,
    StoreScriptMixin,
    LootbugScriptMixin,
    DroneScriptMixin,
    ObeliskScriptMixin,
    SequenceScriptMixin,
    threading.Thread,
):
    """识别引擎线程。on_log(text, item) / on_hit(name, total) 在后台线程里调用，
    界面层先塞队列再回主线程刷新。"""

    def __init__(self, config, callbacks: EngineCallbacks, *, one_shot: str = ""):
        super().__init__(daemon=True)
        # 只持有运行期配置副本，界面修改后经 apply_config() 整体推送
        self._cfg = copy.deepcopy(dict(config))
        self._one_shot = str(one_shot or "").strip().lower()
        self._lock = threading.Lock()
        # 锁顺序约定：_lock 只做配置/顺序快照；状态字段由 RunState 自己的锁保护；
        # 两者不嵌套持有，先短持释放一个锁，再获取另一个。
        self._stop_flag = threading.Event()
        self._resume_flag = threading.Event()
        self._resume_flag.set()
        self._callbacks = callbacks
        self._done_fired = False
        self._force_game_json_sync = False
        self._json_sync_notified = False
        self._last_abort_msg = ""
        self._last_game_json_error = ""
        self._last_game_json_summary = ""
        self._pause_started_at = None
        self._pause_total = 0.0
        self._early_claimed = False
        self._fill_state = {}
        self._press = 0.12
        self._viewport = Viewport()
        self._device = None
        self._recovery = None
        self._recognizer = Recognizer(self, self._viewport)
        self._commands = queue.Queue()
        self.hits = {name: 0 for name in ITEM_NAMES}
        # 子项执行顺序：界面拖动后写入 config/order 与 gap_order
        self._order, self._gap_order = normalize_script_partition(
            config.get("order") or [], config.get("gap_order") or [])
        # Obelisk 统一固定冷却到期时间；主流程不检查，间隔调度检查
        self._obelisk_ready_at = 0.0
        # Codes 到点检查闸门时间；启动时从状态文件 next_check_at 恢复，重启不重置
        self._codes_ready_at = 0.0
        # 游戏 JSON 轮前导出闸门时间；启动时从 logs\game-stats.json 恢复，重启续期
        self._game_json_ready_at = 0.0
        # 本轮楼层/无人机/炸弹控制权归属（按 main_order 拖动顺序先到先得："" / Construct / Stargazing / AutoFarm）
        self._farm_owner_this_round = ""
        # 观星空档辅助态（按住屏幕中心 + 无 Ctrl+F 时 01/31 分自动重跟）
        self._stargazing_hold_center_active = False
        self._stargazing_active_star = ""
        self._stargazing_needs_rotation_follow = False
        self._stargazing_last_followed_slot = ""
        # gift 模式拾取成功后的沉寂截止时间；每次开始运行（新 Engine）清零
        self._gift_ready_at = 0.0
        self._cur_name = None
        self._cur_since = 0.0
        self._step_fail = ""
        self._wait_log_at = 0.0
        self._templates = {}
        self._prepared_templates = {}
        self._prepared_event_templates = {}
        # 游戏被从外部拉回（闪退/模拟器崩溃/被别的 App 占位）时置位：
        # 主循环看到它就把本轮作废，从队列头（第一个勾选的脚本）重来
        self._round_invalid = False
        engine_cfg = config.get("engine") or {}
        self._state = RunState(shot_dir=CARD_SHOT_DIR,
                               adb_serial=str(engine_cfg.get("adb_serial") or ""))

    # ---------- 外部控制 ----------
    def _state_update(self, **kwargs):
        """只改小字段，锁内不做任何慢操作。"""
        self._state.update(**kwargs)

    def _set_current(self, name, branch=None):
        """同步当前脚本内部字段与快照字段，空值时分支一并清空。"""
        name = name or ""
        branch = branch if name else ""
        self._cur_name = name or None
        self._state_update(current_name=name, current_branch=branch or "")

    def _note_gift(self):
        self._state.note_gift()

    def snapshot(self) -> RunSnapshot:
        """给界面用的只读快照，只返回标量/小字符串，不阻塞识别线程。"""
        with self._lock:
            profile = self._enabled_profile()
            main_order = list(self._order)
            gap_order = list(self._gap_order)
        return self._state.snapshot(profile=profile, main_order=main_order,
                                    gap_order=gap_order,
                                    gap_remaining=self._gap_remaining)

    def apply_config(self, config):
        """界面保存配置后推给引擎：锁内整体替换运行期配置副本，并重算执行顺序。"""
        cfg = copy.deepcopy(dict(config))
        order, gap_order = normalize_script_partition(
            cfg.get("order") or [], cfg.get("gap_order") or [])
        with self._lock:
            self._cfg = cfg
            self._order = order
            self._gap_order = gap_order

    # ---------- 命令队列（EnginePort）：界面只投递，引擎在检查点消费 ----------
    def submit(self, command: EngineCommand):
        self._commands.put(command)

    def _consume_commands(self):
        while True:
            try:
                cmd = self._commands.get_nowait()
            except queue.Empty:
                return
            self._handle_command(cmd)

    def _handle_command(self, cmd):
        kind = cmd.kind
        if kind == CommandKind.PAUSE:
            self.pause()
        elif kind == CommandKind.RESUME:
            self.resume()
        elif kind == CommandKind.STOP:
            self.stop()
        elif kind == CommandKind.REORDER:
            self._apply_reorder(cmd.payload)
        elif kind == CommandKind.TOGGLE:
            self._apply_toggle(cmd.payload)
        elif kind == CommandKind.UPDATE_CONFIG:
            self.apply_config(cmd.payload)
        elif kind == CommandKind.SYNC_GAME_JSON:
            self._force_game_json_sync = True
            self._game_json_ready_at = 0.0
            self._log("游戏JSON 收到手动导出请求，将在当前步骤结束后立即执行")
        # START 由控制器新建引擎线程；运行中收到的 START 忽略

    def _apply_reorder(self, payload):
        """同分支重排：payload=(branch, 名称列表)，branch 为 main / gap。"""
        try:
            branch, names = payload
        except (TypeError, ValueError):
            return
        names = [str(n) for n in (names or [])]
        with self._lock:
            if branch == "main":
                self._order, _ = normalize_script_partition(names, self._gap_order)
            elif branch == "gap":
                _, self._gap_order = normalize_script_partition(self._order, names)
            self._cfg["order"] = list(self._order)
            self._cfg["gap_order"] = list(self._gap_order)

    def _apply_toggle(self, payload):
        """运行中开关某个脚本：payload=(name, enabled)。"""
        try:
            name, enabled = payload
        except (TypeError, ValueError):
            return
        with self._lock:
            items = self._cfg.setdefault("items", {})
            item = items.setdefault(name, {})
            if isinstance(item, dict):
                item["enabled"] = bool(enabled)

    def _item_tag(self, text):
        """判断一行日志属于哪个子项：行首带项名优先，其次看当前在跑的项。"""
        return item_from_text(text) or self._cur_name or ""

    def _log(self, text):
        """日志走这里，并带上归属项；回调异常不打断引擎。"""
        try:
            self._callbacks.on_log(text, self._item_tag(text))
        except Exception:
            pass

    def _hit(self, name, total):
        """命中计数回调；回调异常不打断引擎。"""
        try:
            self._callbacks.on_hit(name, total)
        except Exception:
            pass

    def _fire_done(self):
        """终止回调统一出口：引擎内最多触发一次，回调异常不打断收尾。"""
        if self._done_fired:
            return
        self._done_fired = True
        cb = self._callbacks.on_done
        if cb is not None:
            try:
                cb()
            except Exception:
                pass

    def _notify_json_synced(self, ok: bool, message: str = ""):
        """通知界面最新一次游戏 JSON 导出结果（单次导出模式最多回调一次）。"""
        if self._one_shot == "game_json":
            if self._json_sync_notified:
                return
            self._json_sync_notified = True
        cb = self._callbacks.on_json_synced
        if cb is not None:
            try:
                cb(bool(ok), str(message or ""))
            except Exception:
                pass

    def _run_forced_game_json_sync(self) -> bool:
        """在主界面安全检查点执行一次即时游戏 JSON 导出，并回传结果。"""
        self._force_game_json_sync = False
        self._set_current("游戏JSON", "main")
        self._state_update(step_index=1, step_total=1, step_label="导出存档 JSON")
        try:
            _, interval_min = self._game_json_cfg()
            ok = self._sync_game_json(interval_min)
        finally:
            self._set_current(None, None)
            self._state_update(step_index=0, step_total=0, step_label="")
        if not ok:
            self._notify_json_synced(False, self._last_game_json_error or "导出失败")
        return ok

    def _note_pause_start(self):
        if not self._resume_flag.is_set() and self._pause_started_at is not None:
            return
        if self._pause_started_at is None:
            self._pause_started_at = time.monotonic()

    def _note_resume(self):
        if self._pause_started_at is not None:
            self._pause_total += max(0.0, time.monotonic() - self._pause_started_at)
            self._pause_started_at = None

    def _paused_total_seconds(self):
        total = self._pause_total
        if self._pause_started_at is not None:
            total += max(0.0, time.monotonic() - self._pause_started_at)
        return total

    def pause(self):
        self._note_pause_start()
        self._resume_flag.clear()

    def resume(self):
        self._note_resume()
        self._resume_flag.set()

    @property
    def paused(self):
        return not self._resume_flag.is_set()

    def stop(self):
        self._note_resume()
        self._stop_flag.set()
        self._resume_flag.set()

    # ---------- DeviceIO / RecognitionIO 适配：下层只经契约回调宿主 ----------
    def log(self, text):
        self._log(text)

    def is_stopped(self):
        return self._stop_flag.is_set()

    def emulator_path(self):
        with self._lock:
            engine_cfg = dict(self._cfg.get("engine") or {})
        return engine_cfg.get("emulator_path") or DEFAULT_EMULATOR

    def template_for_match(self, name):
        return self._template_for_match(name)

    def recover_to_main(self, *, tries=4, quiet=False, note_frozen=True):
        return self._back_to_main(tries=tries, quiet=quiet,
                                  note_frozen=note_frozen)

    def update_state(self, **fields):
        self._state_update(**fields)

    def request_restart_round(self):
        self._round_invalid = True

    def round_invalid(self):
        return bool(self._round_invalid)

    def on_fatal(self):
        self._stop_flag.set()
        self._fire_done()

    def refresh_geometry(self, *, log_change=False):
        self._sync_device_geometry(log_change=log_change)

    def sleep(self, seconds, *, freeze_on_pause=False, alive_every=0):
        return self._sleep(seconds, freeze_on_pause=freeze_on_pause,
                           alive_every=alive_every)

    def wait_resume(self):
        self._wait_resume()

    def grab_checked(self, retry_wait=0.0):
        return self._recovery.grab_checked(retry_wait)

    def click(self, x, y, press_ms=None):
        return self._click(x, y, press_ms=press_ms)

    def record_hits(self, name, count):
        self._record_hits(name, count)

    def wait_buy_checked(self, timeout, start=None):
        return self._wait_buy_checked(timeout, start)

    # ---------- 暂停/睡眠与设备便捷转发 ----------
    def _wait_resume(self):
        """暂停时挂在这里，继续或停止后返回。"""
        while self.paused and not self._stop_flag.is_set():
            self._consume_commands()
            time.sleep(0.1)

    def _sleep(self, seconds, freeze_on_pause=False, alive_every=0):
        """可被停止打断的睡眠。

        freeze_on_pause=True 用于「执行间隔」这类长等待：暂停期间把结束时间
        一起往后挪，恢复后接着走剩下的，暂停不算进间隔里。
        alive_every > 0 时每隔这么多秒巡检一次游戏是否还在前台（空档期用），
        掉出去就拉回来，拉不回来直接结束这次等待。
        """
        end = time.monotonic() + seconds
        next_alive = time.monotonic() + alive_every if alive_every > 0 else 0.0
        paused_at = None
        while True:
            self._consume_commands()
            if self._stop_flag.is_set():
                return False
            now = time.monotonic()
            # 恢复后把整段暂停时长补回结束时间，暂停期间不消耗剩余间隔
            if paused_at is not None and not self.paused:
                delta = max(0.0, now - paused_at)
                end += delta
                if alive_every > 0:
                    next_alive += delta
                paused_at = None
            if freeze_on_pause and self.paused:
                if paused_at is None:
                    paused_at = now
                time.sleep(0.1)
                continue
            left = end - now
            if left <= 0:
                return True
            if alive_every > 0 and not self.paused and now >= next_alive:
                next_alive = now + alive_every
                if not self._recovery.watch_game_alive():
                    return False
            time.sleep(min(0.05, left))

    def _grab_checked(self, retry_wait=0.0):
        return self._recovery.grab_checked(retry_wait)

    def _click(self, x, y, press_ms=None):
        return self._device.click(x, y, press_ms=press_ms)

    def _disable_item(self, name):
        """关掉某个子项的勾选，并通知界面同步（胜利后自动关用）。"""
        with self._lock:
            item = (self._cfg.get("items") or {}).get(name)
            if isinstance(item, dict):
                item["enabled"] = False
        if self._callbacks.on_item_off is not None:
            try:
                self._callbacks.on_item_off(name)
            except Exception:
                pass

    def _pop_queue_entry(self, name: str, path_keys: tuple[str, ...], entry: dict) -> bool:
        """从某脚本队列中移除已完成条目，并同步通知主线程更新 config.json。"""
        keys = tuple(str(k) for k in path_keys)
        snap = copy.deepcopy(entry)
        with self._lock:
            item = (self._cfg.get("items") or {}).get(name)
            removed = pop_first_matching_entry(item, keys, snap)
        if removed and self._callbacks.on_queue_pop is not None:
            try:
                self._callbacks.on_queue_pop(name, keys, snap)
            except Exception:
                pass
        return removed

    def _gap_seconds_now(self):
        """当前配置下的执行间隔（秒），每轮结束前重读，运行中改也能生效。"""
        with self._lock:
            loop_cfg = dict(self._cfg.get("loop") or {})
        return (max(0, int(loop_cfg.get("gap_minutes", 0) or 0)) * 60
                + max(0, int(loop_cfg.get("gap_seconds", 0) or 0)))

    def _resolve_order(self):
        with self._lock:
            return list(self._order)

    def _items_cfg(self, names):
        """读取当前 item 的运行期几何副本，规范配置始终保持基准坐标。"""
        with self._lock:
            snapshot = {
                "items": {
                    name: (self._cfg.get("items", {}) or {}).get(name, {}) or {}
                    for name in names
                }
            }
            return self._viewport.config_geometry(snapshot)["items"]

    def _item_cfg(self, name):
        return self._items_cfg([name]).get(name, {})

    def _enabled_profile(self):
        """读取各脚本开关快照；调用方需持有 self._lock。"""
        items = self._cfg.get("items") or {}
        return {n: bool((items.get(n) or {}).get("enabled", True))
                for n in ITEM_NAMES}

    def _template_for_match(self, name):
        """匹配优先用本轮缓存；未准备或磁盘直读时仍兼容原始模板。"""
        prepared = (getattr(self, "_prepared_templates", None) or {}).get(name)
        if prepared is not None:
            return prepared
        return (self._templates or {}).get(name)

    def _sync_device_geometry(self, engine_cfg=None, log_change=False):
        """按当前设备尺寸更新派生坐标和模板比例，不写回共享配置。"""
        if engine_cfg is None:
            with self._lock:
                engine_cfg = dict(self._cfg.get("engine") or {})
        try:
            dev_w, dev_h = int(self._device.device_size[0]), int(self._device.device_size[1])
        except (TypeError, ValueError, IndexError):
            return
        if dev_w <= 0 or dev_h <= 0:
            # ADB 临时断开时 prepare() 可能查不到 wm size；保留上一次有效几何，
            # 绝不能把倍率置 0 后去 resize 模板。
            return
        old = (self._viewport.dev_w, self._viewport.dev_h)
        base = engine_cfg.get("device_base") or [1080, 1920]
        try:
            bx, by = float(base[0]), float(base[1])
            if bx <= 0 or by <= 0:
                raise ValueError
        except (TypeError, ValueError, IndexError):
            bx, by = 1080.0, 1920.0
        ky = dev_h / by
        try:
            configured = list(engine_cfg.get("scales") or [1.0])
        except TypeError:
            configured = [1.0]
        raw_scales = []
        for value in configured:
            try:
                scale = float(value)
            except (TypeError, ValueError):
                continue
            if math.isfinite(scale) and scale > 0:
                raw_scales.append(scale)
        if not raw_scales:
            raw_scales = [1.0]
        scales = tuple(scale * ky for scale in raw_scales)
        resized = (old != (dev_w, dev_h)
                   or abs(dev_w / bx - 1) > 0.01 or abs(ky - 1) > 0.01)
        changed = self._viewport.update((dev_w, dev_h), (bx, by), scales)
        if log_change and changed and resized:
            self._log("实际分辨率 %dx%d 与基准 %dx%d 不同，运行期坐标和模板按 %.2f/%.2f 缩放"
                      % (self._viewport.dev_w, self._viewport.dev_h,
                         int(bx), int(by), self._viewport.kx, self._viewport.ky))
        for template in (getattr(self, "_prepared_templates", None) or {}).values():
            template.prepare(self._viewport.scales)

    def _scale_point(self, pt):
        """把基准分辨率坐标点换算成当前设备像素。"""
        return self._viewport.point(pt)

    def _scale_box(self, box):
        """把基准分辨率 [x,y,w,h] 或 [x1,y1,x2,y2] 框换算成当前设备像素。"""
        return self._viewport.box(box)

    def _item_valid_for_queue(self, name, templates):
        # 这里只判断动作和触发条件是否存在，不需要复制整段 sequence 几何。
        with self._lock:
            item = dict(self._cfg.get("items", {}).get(name, {}) or {})
        action = str(item.get("action", "")).lower()
        if action in ("grid_click", "bomb_grid", "event_farm",
                      "clear_card_popups", "essence_balance", "codes_redeem",
                      "lootbug_collect", "auto_farm", "construct_statue",
                      "stargazing"):
            return True
        return (templates.get(item.get("trigger") or name) is not None
                or bool(item.get("trigger_pos")))

    def _enabled_gap_names(self):
        with self._lock:
            profile = self._enabled_profile()
            gap_order = list(self._gap_order)
        return [n for n in gap_order if profile.get(n)]

    def _queue(self, profile, templates, done):
        """按顺序排出主列表里「还能跑、还没跑完」的子项。"""
        out = []
        for name in self._resolve_order():
            if name in done or not profile.get(name):
                continue
            if not self._item_valid_for_queue(name, templates):
                continue
            out.append(name)
        return out

    # ---------- 屏幕状态识别（转发到识别器门面） ----------
    def _page_state(self):
        return self._recognizer.page_state()

    def _page_state_of(self, frame):
        return self._recognizer.page_state_of(frame)

    def _in_event_page(self):
        return self._recognizer.in_event_page()

    def _is_ob_exit(self, frame):
        return self._recognizer.is_ob_exit(frame)

    def _find_buy_checked(self, frame):
        return self._recognizer.find_buy_checked(frame)

    def _wait_buy_checked(self, timeout, start=None):
        """连续截图等购买面板出现，最多等 timeout 秒；出现返回 True。

        面板是渐入动画，一次截图容易扑空，这里按 0.25 秒间隔反复确认。
        start 传入时用于把已经等过的时间算进总预算，避免重复等待。
        """
        if start is None:
            start = time.monotonic()
        deadline = start + max(0.0, timeout)
        while True:
            if self._stop_flag.is_set():
                return False
            shot = self._grab_checked(0.2)
            if shot is not None and self._find_buy_checked(shot) is not None:
                return True
            if time.monotonic() >= deadline:
                return False
            if not self._sleep(0.25):
                return False

    def _click_buy_checked(self, frame=None):
        """画面上有 Lootbug 购买面板就点一次 Buy Checked，让它自己关掉。返回 True 表示点了。"""
        if frame is None:
            frame = self._grab_checked(0.3)
        pos = self._find_buy_checked(frame)
        if pos is None:
            return False
        self._click(pos[0], pos[1])
        self._log("发现 Lootbug 购买面板挡着主界面，点 Buy Checked (%d, %d)" % pos)
        return True

    def _back_to_main(self, tries=4, quiet=False, note_frozen=True):
        """退回主界面并确认真到了：主界面直接过，其余画面点底部返回按钮，每点一次都复检。

        只认界面上的返回按钮，不再按系统返回键；必须看到主界面的底部栏才算成功，
        点够次数还不退就如实写日志，不假装成功。

        页面过渡（Obelisk 结算、活动页切换）常常要点两次、等一会儿才落定，所以整趟
        最多走 rounds 轮：每轮重新截图判断，该走 Exit→Return 的走一遍，再复检。
        """
        self._wait_resume()
        rounds = 3
        for r in range(1, rounds + 1):
            if self._stop_flag.is_set() or self._round_invalid:
                return False
            self._consume_commands()
            # 退页途中游戏可能崩掉或被顶到后台，这时底部返回键会点到别的 App 上，
            # 越点越乱，先把游戏拉回前台再继续
            if not self._device.game_foreground():
                self._log("退页途中游戏不在前台，先拉回游戏")
                self._recovery.guard_foreground("退回主界面")
                if self._round_invalid:
                    return False
                if not self._device.game_foreground():
                    self._log("退页途中游戏拉不回来，先放弃")
                    return False
            frame = self._grab_checked(0.6)
            if frame is None:
                self._log("截不到图，没法确认是不是在主界面")
                return False
            # 面板挡着时先点掉它，不然底部红叉冒充菜单按钮，页面会被误判成主界面，
            # 越退越乱；点完重新截图再判
            if self._click_buy_checked(frame):
                if not self._sleep(0.8):
                    return False
                continue
            state = self._page_state_of(frame)
            if state == "main":
                if r == 1:
                    if not quiet:
                        self._log("已经在主界面，不用退")
                elif not quiet:
                    self._log("已回到主界面（第 %d 轮确认）" % r)
                return True
            # Obelisk 战斗页：底部没有返回按钮，点了也没用，只能走 Exit → Return To Mines
            if state == "other" and self._is_ob_exit(frame):
                if not quiet:
                    self._log("当前在 Obelisk 战斗页，战斗锁着界面，只能点 Exit 退")
                self._click(*self._scale_point(OB_EXIT_POS))
                if not self._sleep(0.3):
                    return False
                # Exit 出来是结算页，点 Return To Mines 回矿场
                self._click(*self._scale_point(OB_RETURN_POS))
                if not self._sleep(0.5):
                    return False
                after = self._page_state()
                if after == "main":
                    self._log("已从 Obelisk 战斗页退回主界面（Exit → Return To Mines）")
                    return True
                if not quiet:
                    self._log("从 Obelisk 战斗页退出来了，但还没到主界面（当前 %s），再来一轮"
                              % (self._STATE_CN.get(after, after) if after else "取不到画面"))
                continue
            # 活动页多点几次；其它页面也留两次机会，过渡动画没走完时多点一次就过去了
            back_tries = tries if state == "event" else 2
            before_fp = self._device.fingerprint(frame)
            for i in range(1, back_tries + 1):
                if self._stop_flag.is_set():
                    return False
                if before_fp is None:
                    before_fp = self._device.fingerprint(self._grab_checked(0.2))
                try:
                    self._device.tap_raw(*self._scale_point(EVENT_EXIT_POS))
                except Exception:
                    break
                if not self._sleep(1.1):
                    return False
                after_frame = self._grab_checked(0.6)
                if after_frame is None:
                    before_fp = None
                    continue
                frame = after_frame
                if self._page_state_of(frame) == "main":
                    self._recovery.reset_freeze()
                    if not quiet:
                        self._log("已回到主界面（点返回按钮 %d 次，画面已确认）" % i)
                    return True
                # 点了返回该换页面；画面一动不动说明游戏可能已经卡死
                after_fp = self._device.fingerprint(frame)
                if note_frozen:
                    self._recovery.note_frozen(before_fp, after_fp, "点返回按钮")
                before_fp = after_fp
        self._log("没能退回主界面（最后看到的是 %s）"
                  % (self._page_state() or "取不到画面"))
        return False

    _STATE_CN = {"main": "主界面", "event": "活动页", "other": "其它页面"}

    def _ensure_main(self, name="", frame=None):
        """每个挂机脚本开始前先站稳主界面：不在就点返回按钮退回来，退不回来返回 False。

        传入当前帧时先用它判一次，已在主界面就直接复用，省掉重复截图；
        不是主界面仍走原来的等待复判和退页逻辑。
        """
        label = name or ""
        state = (self._page_state_of(frame) if frame is not None
                 else self._page_state())
        where = ""
        for attempt in range(2):
            if state == "main":
                return True
            if state is None:
                self._log("%s 开始前截不到图，这一项先跳过" % label)
                return False
            where = self._STATE_CN.get(state, state)
            # 上一项刚点完，面板/页面可能还在收尾（Lootbug 买完正在关面板），
            # 先等一拍复判，别把切换中的画面当成"跑到别的页面了"就急着退页
            if attempt == 0 and self._sleep(0.7):
                state = self._page_state()
                continue
            break
        # 游戏可能被挤到后台（闪退到桌面、被别的 App 顶掉）：这时候在别人的
        # 界面上点返回键毫无意义，得先把游戏拉回前台再说
        fg, pkg, _ = self._device.focus_state()
        if fg != "game":
            self._log("%s 开始前游戏不在前台（%s），先拉回游戏"
                      % (label, pkg or "取不到前台信息"))
            self._recovery.guard_foreground(label)
            if not self._device.game_foreground():
                self._log("%s 开始前拉不回游戏，这一项先跳过" % label)
                return False
            # 拉回来就说明被外部打扰过：本项不在这儿接着跑，
            # 交给主循环把这轮作废、从第一个勾选的脚本重新来
            self._log("%s 开始前游戏已被拉回，本轮重新开始" % label)
            return False
        self._log("%s 开始前不在主界面（当前 %s），先退回主界面" % (label, where))
        if self._back_to_main(quiet=True):
            return not self._round_invalid
        if self._round_invalid:
            return False
        self._log("%s 开始前没能退回主界面，这一项先跳过" % label)
        return False

    # ---------- 间隔（空档）调度 ----------
    def _gap_remaining(self, deadline, pause_base):
        paused = self._paused_total_seconds() - pause_base
        return deadline - (time.monotonic() - paused)

    def _begin_gap(self, seconds, **state_fields):
        """用引擎自己的单调时钟建立空档快照，并返回调度所需时间基准。"""
        deadline = time.monotonic() + seconds
        pause_base = self._paused_total_seconds()
        self._state_update(gap_total=float(seconds),
                           gap_deadline_monotonic=deadline,
                           gap_pause_base=pause_base, **state_fields)
        return deadline, pause_base

    def _clear_gap(self, **state_fields):
        self._state_update(gap_total=0.0, gap_deadline_monotonic=0.0,
                           gap_pause_base=0.0, **state_fields)

    def _gap_wait(self, seconds):
        end = time.monotonic() + max(0.0, float(seconds))
        while not self._stop_flag.is_set():
            self._consume_commands()
            if self._round_invalid:
                return False
            left = end - time.monotonic()
            if left <= 0:
                return True
            time.sleep(min(0.1, left))
        return False

    def _gap_idle_wait(self, deadline, pause_base, alive_every=30,
                       wake_when_scripts=False):
        next_alive = time.monotonic() + alive_every if alive_every > 0 else 0.0
        while not self._stop_flag.is_set():
            self._consume_commands()
            if self._round_invalid:
                return False
            if self.paused:
                time.sleep(0.1)
                continue
            if self._force_game_json_sync:
                return True
            if wake_when_scripts and self._enabled_gap_names():
                return True
            remain = self._gap_remaining(deadline, pause_base)
            if remain <= 0:
                return True
            if alive_every > 0 and time.monotonic() >= next_alive:
                next_alive = time.monotonic() + alive_every
                if not self._recovery.watch_game_alive():
                    return False
            if self._stargazing_gap_tick(remain):
                continue
            time.sleep(min(0.2, remain))
        return False

    def _due_gap_candidates(self, templates, last_run, next_check,
                            once_done=None):
        """按当前分支配置返回已到期的普通间隔脚本及本次配置快照。"""
        with self._lock:
            profile = self._enabled_profile()
            gap_order = list(self._gap_order)
        items_snapshot = self._items_cfg(gap_order)
        active = [n for n in gap_order if profile.get(n)]
        now = time.monotonic()
        candidates = []
        for n in active:
            if n == EVENT_ITEM:
                continue
            if once_done and n in once_done:
                continue
            if not self._item_valid_for_queue(n, templates):
                continue
            if now < next_check.get(n, 0.0):
                continue
            item_n = items_snapshot.get(n, {})
            try:
                cd = float(item_n.get("cooldown", 0.0) or 0.0)
            except (TypeError, ValueError):
                cd = 0.0
            if cd > 0 and now - last_run.get(n, 0.0) < cd:
                continue
            if n == "Obelisk" and now < self._obelisk_ready_at:
                continue
            if n == CODES_ITEM and now < self._codes_ready_at:
                continue
            candidates.append(n)
        return candidates, profile

    def _execute_gap_candidate(self, name, frame, templates, last_run,
                               next_check, profile):
        """执行一个普通间隔候选，并按结果安排下次检查时间。"""
        self._set_current(name, "gap")
        self._cur_since = self._wait_log_at = time.monotonic()
        res = self._execute_item_once(
            name, frame, templates, last_run, set(), profile=profile, in_gap=True)
        self._set_current(None, None)
        self._state_update(step_index=0, step_total=0, step_label="")
        status = res.get("status")
        item_n = self._item_cfg(name)
        if status == "ran":
            if name == "Obelisk":
                # Obelisk 只看统一固定冷却时间戳
                next_check[name] = 0.0
            else:
                next_check[name] = (time.monotonic()
                                    + self._item_check_interval(name, item_n))
        elif status in ("not_ready", "skipped"):
            next_check[name] = (time.monotonic()
                                + self._item_check_interval(name, item_n))
        else:
            next_check[name] = time.monotonic() + 5.0
        return status

    def _gap_stop_reason(self):
        return (GapReason.RESTART if self._round_invalid
                else GapReason.STOPPED)

    def _gap_event_active(self):
        return EVENT_ITEM in self._enabled_gap_names()

    def _gap_other_ready(self, deadline, pause_base, templates, last_run,
                         next_check, once_done=None):
        if self._force_game_json_sync:
            return True
        if self._gap_remaining(deadline, pause_base) <= 3.0:
            return False
        cands, _ = self._due_gap_candidates(
            templates, last_run, next_check, once_done)
        return bool(cands)

    def _gap_short_wait(self, deadline, pause_base):
        """没有 Event 时短切片等待其他脚本冷却或下一次检查（空闲时响应观星 01/31 重跟与长按中心）。"""
        self._set_current(None, None)
        if self._force_game_json_sync:
            return not self._stop_flag.is_set() and not self._round_invalid
        remain = self._gap_remaining(deadline, pause_base)
        if remain > 3.0 and self._stargazing_gap_tick(remain):
            return not self._stop_flag.is_set() and not self._round_invalid
        return self._gap_wait(min(0.5, max(0.05, remain)))

    def _finish_gap_cycle(self, event_ran, event_total):
        self._set_current(None, None)
        if event_ran and not self._round_invalid:
            self._log("空档结束，本次活动共拾取 %d 个" % event_total)
        if not self._stop_flag.is_set() and not self._round_invalid:
            self._back_to_main(quiet=True)
        return not self._stop_flag.is_set()

    def _run_gap_cycle(self, seconds, templates, last_run, deadline, pause_base,
                       announce=True):
        """执行间隔调度：其他间隔脚本优先，Event 持续填补空档。"""
        start_names = self._enabled_gap_names()
        self._state_update(phase=("gap_scripts" if start_names else "gap_wait"))
        self._set_current(None, None)
        if start_names and announce:
            self._log("执行间隔 %d 秒，间隔脚本循环：%s"
                      % (int(seconds), " → ".join(start_names)))
        next_check = {}
        once_done = set()
        event_total = 0
        event_ran = False
        event_enter = True
        event_miss = 0
        gift_next_at = 0.0
        other_ready = partial(self._gap_other_ready, deadline, pause_base,
                              templates, last_run, next_check, once_done)
        idle_logged = False

        while not self._stop_flag.is_set():
            self._consume_commands()
            if self._round_invalid:
                break
            if self.paused:
                time.sleep(0.1)
                continue
            remain = self._gap_remaining(deadline, pause_base)
            if remain <= 0:
                break

            if self._force_game_json_sync:
                self._run_forced_game_json_sync()
                event_enter = True
                event_miss = 0
                if self._stop_flag.is_set() or self._round_invalid:
                    break
                continue

            enabled = self._enabled_gap_names()
            if not enabled:
                # 开关全被关闭：静默等待，但监听间隔脚本重新启用
                self._state_update(phase="gap_wait")
                self._set_current(None, None)
                if not idle_logged:
                    self._log("当前没有启用的间隔脚本，空档静默等待中")
                    idle_logged = True
                if not self._gap_idle_wait(deadline, pause_base, alive_every=30,
                                           wake_when_scripts=True):
                    break
                if self._stop_flag.is_set() or self._round_invalid:
                    break
                names = self._enabled_gap_names()
                if names:
                    self._state_update(phase="gap_scripts")
                    self._log("间隔脚本已启用，继续间隔脚本循环：%s"
                              % " → ".join(names))
                    idle_logged = False
                    event_enter = True
                    event_miss = 0
                    continue
                continue
            idle_logged = False
            if remain <= 3.0:
                if not self._gap_wait(min(0.5, remain)):
                    break
                continue

            candidates, profile = self._due_gap_candidates(
                templates, last_run, next_check, once_done)
            if candidates:
                frame = self._grab_checked(1.0)
                if frame is None:
                    if not self._gap_wait(0.5):
                        break
                    continue
                name = candidates[0]
                status = self._execute_gap_candidate(
                    name, frame, templates, last_run, next_check, profile)
                if status == "ran":
                    if name in GAP_ONCE_ITEMS:
                        once_done.add(name)
                    # 切去过别的脚本，下次回 Event 重新进活动页
                    event_enter = True
                    event_miss = 0
                if self._stop_flag.is_set() or self._round_invalid:
                    break
                continue

            if EVENT_ITEM in enabled:
                event_item = self._item_cfg(EVENT_ITEM)
                if event_mode(event_item) == "gift_only":
                    # 拾取成功后按设置的沉寂时间休息；未拾取则本次间隔内每 5 分钟复查
                    now = time.monotonic()
                    if now < self._gift_ready_at or now < gift_next_at:
                        if not self._gap_short_wait(deadline, pause_base):
                            break
                        continue
                    checked, got = self._run_event_gift_check(event_item)
                    if checked:
                        event_ran = True
                        event_total += got
                        if got:
                            rest_secs = gift_rest_minutes(event_item) * 60.0
                            self.hits[EVENT_ITEM] += got
                            self._hit(EVENT_ITEM, self.hits[EVENT_ITEM])
                            self._gift_ready_at = time.monotonic() + rest_secs
                            ready_at = time.strftime(
                                "%H:%M",
                                time.localtime(time.time() + rest_secs))
                            self._log("Event gift 已拾取，沉寂 %d 分钟（%s 后再检查）"
                                      % (int(rest_secs // 60), ready_at))
                        else:
                            gift_next_at = (time.monotonic()
                                            + EVENT_GIFT_CHECK_INTERVAL)
                            self._log("Event gift 检查完成，未拾取到 gift，%d 分钟后再次检查"
                                      % int(EVENT_GIFT_CHECK_INTERVAL // 60))
                    elif not self._gap_wait(3.0):
                        break
                    continue
                reason, event_enter, event_miss, got, ran = self._run_event_filler(
                    event_item, deadline, pause_base, event_enter, event_miss,
                    other_ready, self._gap_event_active)
                event_total += got
                if ran:
                    event_ran = True
                if reason == GapReason.OTHER_READY:
                    if not self._back_to_main(quiet=True):
                        if self._stop_flag.is_set() or self._round_invalid:
                            break
                    event_enter = True
                    event_miss = 0
                    continue
                if reason == GapReason.INACTIVE:
                    continue
                break

            # 没启用 Event：短切片等待其他脚本冷却或下一次检查
            if not self._gap_short_wait(deadline, pause_base):
                break

        return self._finish_gap_cycle(event_ran, event_total)

    # ---------- 启动准备 ----------
    def _restore_codes_gate(self):
        """启动时按状态文件恢复 Codes 下次检查闸门（重启不重置间隔）。"""
        self._codes_ready_at = 0.0
        state, ok = load_codes_state(CODES_STATE_PATH)
        if not ok:
            return
        remain = float(state.get("next_check_at") or 0.0) - time.time()
        remain = min(remain, CODES_INTERVAL_MAX_HOURS * 3600.0)
        if remain > 0:
            self._codes_ready_at = time.monotonic() + remain
            self._log("Codes 距离下次检查还有 %.0f 分钟（%s）"
                      % (remain / 60.0, format_clock(state["next_check_at"])))

    def _prepare_run(self):
        """启动前准备：加载模板、连接 ADB、校准分辨率并拉起游戏；失败返回 None。"""
        if self._one_shot == "game_json":
            self._log("游戏JSON 手动导出任务启动，正在连接模拟器…")
        else:
            self._log("识别引擎已启动（ADB 模式）")
            self._restore_gift_rest()
            self._restore_codes_gate()
            self._restore_game_json_gate()
        templates, missing = load_templates()
        self._templates = templates
        self._prepared_templates = prepare_templates(templates)
        self._prepared_event_templates = prepare_templates(load_event_templates())
        if missing:
            self._log("缺少模板：" + "、".join(missing)
                      + "（把同名 png 放进 templates 文件夹即可）")
        if not templates:
            self._log("templates 里没有任何模板，引擎空转中")

        for name in ITEM_NAMES:
            item = self._item_cfg(name)
            if str(item.get("action", "")).lower() != "sequence":
                continue
            for step in item.get("sequence") or []:
                tpl_name = step.get("template")
                if tpl_name and tpl_name not in templates:
                    self._log("%s 流程缺少模板 %s.png" % (name, tpl_name))
                    break

        engine_cfg = self._cfg.get("engine", {})
        self._press = max(0.02, float(engine_cfg.get("press_ms", 120)) / 1000.0)
        card_shot = bool(engine_cfg.get("card_shot", True))
        shot_dir = CARD_SHOT_DIR
        self._state_update(shot_dir=shot_dir)
        try:
            keep_days = max(1, int(engine_cfg.get("card_shot_keep_days", 7)))
        except Exception:
            keep_days = 7
        self._last_detect = None
        digits = load_digit_templates()
        essence_icons = load_essence_icons()
        if not essence_icons:
            self._log("templates\\essence 里没有 Essence 图标模板，"
                      "Arcanist 无法判定当前采集种类")
        # 运行期配置一次下发；apply_config 只改配置副本，不重读模板、不重调这里
        self._recognizer.configure(card_shot=card_shot, shot_dir=shot_dir,
                                   keep_days=keep_days, templates=templates,
                                   digits=digits, essence_icons=essence_icons)

        self._device = Device(
            DeviceOptions(adb_path=engine_cfg.get("adb_path") or "",
                          adb_serial=engine_cfg.get("adb_serial") or "",
                          press_seconds=self._press),
            self, self._viewport)
        self._recovery = Recovery(self._device, self, self._viewport)
        adb_ok = self._device.prepare_adb()
        self._state_update(adb_serial=str(self._device.serial
                                          or engine_cfg.get("adb_serial") or ""))
        if not adb_ok:
            self._abort("找不到 ADB：%s，请检查路径后重开" % self._device.adb_path)
            return None
        if not self._device.connect_adb():
            self._abort("ADB 连接失败（%s），确认模拟器已启动再试" % self._device.serial)
            return None

        self._sync_device_geometry(engine_cfg, log_change=True)
        self._log("ADB 已连接 %s，设备分辨率 %dx%d"
                  % (self._device.serial, self._viewport.dev_w,
                     self._viewport.dev_h))

        probe = self._device.raw_screenshot()
        if probe is None:
            self._log("启动时截屏失败，重连一次 ADB 再试")
            try:
                self._device.connect_adb()
            except Exception:
                pass
            probe = self._device.raw_screenshot()
        if probe is None:
            self._abort("ADB 截屏失败，检查模拟器 adb 端口后重开")
            return None
        self._log("截屏正常，画面 %dx%d" % (probe.shape[1], probe.shape[0]))

        # 模拟器重启/游戏被杀时会停在桌面，这一步负责把游戏拉起来
        if not self._recovery.ensure_game(wait=90, force_if_stuck=True,
                                          wait_offline=False):
            self._abort("游戏没打开，先停下；手动开一下游戏再点开始")
            return None
        self._sync_device_geometry(engine_cfg, log_change=True)
        # 启动时把游戏拉起来是正常流程，不算"中途被拉回"，别让第一轮开头误报重来
        self._round_invalid = False
        return engine_cfg, templates

    # ---------- 线程主体 ----------
    def _begin_main_round(self, state):
        """一轮真正开始：重置轮起点，并清掉上一轮和空档的冻结计数。"""
        state.round_started = time.monotonic()
        self._recovery.reset_freeze()
        self._farm_owner_this_round = ""
        self._stargazing_hold_center_active = False
        self._stargazing_needs_rotation_follow = False
        self._cur_name = None
        self._clear_gap(phase="main", last_error="",
                        rounds_completed=state.rounds,
                        round_display=state.rounds + 1,
                        round_pending=False,
                        current_name="", current_branch="",
                        step_index=0, step_total=0, step_label="",
                        round_done=0, round_total=0)

    def _end_main_round(self, state, reason):
        """收尾一轮并执行间隔；返回 False 表示该停了。当前版本固定无限循环。"""
        # 每一轮入口都无条件清零冻结计数，不让上一轮的残留带进下一轮
        self._recovery.reset_freeze()
        state.rounds += 1
        self._state_update(rounds_completed=state.rounds)
        self._log("第 %d 轮结束（%s）" % (state.rounds, reason))
        # 每轮现读：执行间隔运行中修改也会生效；间隔脚本按当前分支配置动态调度
        gap_secs = self._gap_seconds_now()
        if gap_secs > 0:
            gap_has = bool(self._enabled_gap_names())
            self._set_current(None, None)
            deadline, pause_base = self._begin_gap(
                gap_secs, phase=("gap_scripts" if gap_has else "gap_wait"),
                rounds_completed=state.rounds, round_display=state.rounds + 1,
                round_pending=True, step_index=0, step_total=0,
                step_label="")
            if gap_has:
                return self._run_gap_cycle(
                    gap_secs, state.templates, state.last_run, deadline, pause_base)
            self._log("执行间隔 %d 秒，之后开始第 %d 轮"
                      % (gap_secs, state.rounds + 1))
            # 空档里每 30 秒看一眼游戏还在不在，同时监听开关唤醒
            while not self._stop_flag.is_set():
                self._consume_commands()
                if self._round_invalid:
                    return True
                if self._gap_remaining(deadline, pause_base) <= 0:
                    return True
                if self._force_game_json_sync:
                    self._run_forced_game_json_sync()
                    if self._stop_flag.is_set():
                        return False
                    if self._round_invalid:
                        return True
                    continue
                names = self._enabled_gap_names()
                if names:
                    self._log("间隔脚本已启用，开始间隔脚本循环：%s"
                              % " → ".join(names))
                    self._state_update(phase="gap_scripts")
                    return self._run_gap_cycle(
                        gap_secs, state.templates, state.last_run,
                        deadline, pause_base, announce=False)
                if not self._gap_idle_wait(deadline, pause_base, alive_every=30,
                                           wake_when_scripts=True):
                    return not self._stop_flag.is_set()
                continue
            return False
        self._state_update(rounds_completed=state.rounds,
                           round_display=state.rounds + 1,
                           round_pending=False)
        return True

    def _main_iteration_frame(self, state):
        """处理暂停、拉回和轮超时；返回（是否继续，本轮画面）。"""
        self._consume_commands()
        if self.paused:
            time.sleep(0.08)
            return True, None

        self._sync_device_geometry(state.engine_cfg, log_change=True)

        # 游戏被从外面拉回过：本轮作废，回到队列头重新来
        if self._round_invalid:
            self._round_invalid = False
            state.done.clear()
            self._set_current(None, None)
            self._begin_main_round(state)
            state.last_main_check = 0.0
            self._log("检测到游戏被拉回，本轮重新开始（从第一个勾选的脚本起）")
            return True, None

        # 每轮开头确认真的在主界面：上一轮空档跑活动脚本后若没退出来，
        # Store / Lootbug 这些固定坐标会点到活动页的别处
        if state.round_started > state.last_main_check:
            state.last_main_check = state.round_started
            if self._in_event_page():
                self._log("还停在活动页，先退回主界面再开始这一轮")
                self._back_to_main(quiet=True)
            # 轮前共享数据底座：仅在到期（或 AutoFarm 启用但尚无缓存）时抓取游戏 JSON，未到期零开销
            self._maybe_sync_game_json_before_round()
            if self._stop_flag.is_set():
                return False, None

        if (state.round_timeout > 0
                and time.monotonic() - state.round_started > state.round_timeout):
            if not self._end_main_round(state, "本轮有子项一直没触发"):
                self._fire_done()
                return False, None
            state.done.clear()
            self._set_current(None, None)
            self._begin_main_round(state)
            return True, None

        frame = self._grab_checked(1.0)
        if frame is None and self._stop_flag.is_set():
            return False, None
        return True, frame

    def _advance_main_item(self, state, frame):
        """推进当前主队列子项；返回 False 表示主循环应停止。"""
        if self._force_game_json_sync:
            self._run_forced_game_json_sync()
            if self._stop_flag.is_set():
                return False
            if self._round_invalid:
                return True
        now = time.monotonic()
        with self._lock:
            profile = self._enabled_profile()

        # 串行：一整轮只推进队列里的第一个子项，它跑完才轮到下一个
        queue = self._queue(profile, state.templates, state.done)
        current = queue[0] if queue else None
        self._state_update(round_done=len(state.done),
                           round_total=len(state.done) + len(queue))
        item_timeout = float(state.engine_cfg.get("item_timeout", 30))

        if current is None:
            if not self._end_main_round(state, "队列走完"):
                self._fire_done()
                return False
            state.done.clear()
            self._set_current(None, None)
            self._begin_main_round(state)
            return True

        if self._cur_name != current:
            self._set_current(current, "main")
            self._cur_since = now
            self._wait_log_at = now
        elif item_timeout > 0 and now - self._cur_since > item_timeout:
            self._log("%s 超过 %.0f 秒没搞定，跳过它先跑下一个"
                      % (current, item_timeout))
            state.done.add(current)
            self._set_current(None, None)
            return True
        elif now - self._wait_log_at >= 5.0:
            # 卡在同一个子项时别一声不吭，每 5 秒报一次
            self._log("在等 %s：画面里还没匹配到（已等 %.0f 秒）"
                      % (current, now - self._cur_since))
            self._wait_log_at = now

        self._execute_item_once(current, frame, state.templates, state.last_run,
                                state.done, profile=profile, in_gap=False)

        # stop_after 之类的动作已经自己叫停，别再走一遍收尾
        if self._stop_flag.is_set():
            return False
        if not self._sleep(state.interval):
            return False
        return True

    def _run_main_iteration(self, state):
        proceed, frame = self._main_iteration_frame(state)
        if not proceed:
            return False
        if frame is None:
            return True
        return self._advance_main_item(state, frame)

    def _handle_run_error(self, exc):
        err = " ".join(("%s: %s" % (type(exc).__name__, exc)).split())[:160]
        self._last_abort_msg = err or "未知异常"
        self._cur_name = None
        self._clear_gap(phase="error", last_error=err or "未知异常",
                        round_display=None, round_pending=False,
                        current_name="", current_branch="",
                        step_index=0, step_total=0, step_label="",
                        round_done=0, round_total=0)
        self._log("引擎异常，已退出：\n" + traceback.format_exc())
        self._fire_done()

    def run(self):
        self._state.reset_for_run()
        self._cur_name = None
        prepared = self._prepare_run()
        if prepared is None:
            if self._one_shot == "game_json":
                self._notify_json_synced(False, self._last_abort_msg or "连接模拟器失败")
                self._fire_done()
            return
        if self._one_shot == "game_json":
            try:
                self._run_forced_game_json_sync()
            except Exception as exc:
                self._handle_run_error(exc)
            finally:
                self._consume_commands()
                self._finish()
                self._fire_done()
            return
        engine_cfg, templates = prepared
        interval = max(0.05, float(engine_cfg.get("interval_ms", 400)) / 1000.0)
        last_run = {name: 0.0 for name in ITEM_NAMES}

        round_timeout = float(engine_cfg.get("run_once_timeout", 120))
        started_at = time.monotonic()
        round_state = MainRoundState(
            templates=templates, last_run=last_run,
            round_started=started_at, engine_cfg=engine_cfg, interval=interval,
            round_timeout=round_timeout, done=set())

        try:
            self._begin_main_round(round_state)
            while not self._stop_flag.is_set():
                if not self._run_main_iteration(round_state):
                    break
        except Exception as exc:
            self._handle_run_error(exc)
        finally:
            self._consume_commands()
            self._finish()

    def _item_check_interval(self, name, item=None):
        if item is None:
            item = self._item_cfg(name)
        try:
            cooldown = float(item.get("cooldown", 0.0) or 0.0)
        except (TypeError, ValueError):
            cooldown = 0.0
        return cooldown if cooldown > 0 else 5.0

    def _record_hits(self, name, count):
        if count:
            self.hits[name] += count
            self._hit(name, self.hits[name])

    def _maybe_stop_after(self, name, item, done_text):
        if not item.get("stop_after", False):
            return
        self._log("%s %s" % (name, done_text))
        self._fire_done()
        self._stop_flag.set()

    def _finish_action(self, name, done):
        """统一收尾：标记完成并刷新 Obelisk 冷却时间戳。"""
        done.add(name)
        self._mark_obelisk_ran(name)
        return {"status": "ran", "attempted": True}

    def _action_preconditions(self, name, templates, last_run, profile):
        """返回动作上下文和提前结束结果，避免路由入口堆叠重复判断。"""
        if self._stop_flag.is_set():
            return None, {"status": "aborted", "attempted": False}
        if profile is not None and not profile.get(name):
            return None, {"status": "not_ready", "attempted": False}

        item = self._item_cfg(name)
        action = str(item.get("action", "")).lower()
        trigger = templates.get(item.get("trigger") or name)
        trigger_pos = item.get("trigger_pos")
        if (action not in ("grid_click", "bomb_grid", "event_farm",
                           "clear_card_popups", "essence_balance",
                           "codes_redeem", "lootbug_collect", "auto_farm",
                           "construct_statue", "stargazing")
                and trigger is None and not trigger_pos):
            return None, {"status": "not_ready", "attempted": False}

        now = time.monotonic()
        threshold = float(item.get("threshold", 0.85))
        try:
            cooldown = max(0.0, float(item.get("cooldown", 0.0) or 0.0))
        except (TypeError, ValueError):
            cooldown = 0.0
        if cooldown > 0 and now - last_run.get(name, 0.0) < cooldown:
            return None, {"status": "not_ready", "attempted": False}
        return (item, action, trigger, trigger_pos, threshold), None

    def _run_fixed_action(self, name, item, action, templates, last_run, done,
                          frame=None):
        """直接按 action 执行的特殊脚本（各脚本流程在 engine/scripts/*）。"""
        if action == "clear_card_popups":
            return self._run_card_action(name, item, last_run, done)
        if action == "bomb_grid":
            return self._run_bomb_action(name, item, templates, last_run, done,
                                        frame=frame)
        if action == "event_farm":
            return self._run_event_action(name, item, last_run, done)
        if action == "grid_click":
            return self._run_grid_action(name, item, last_run, done)
        if action == "essence_balance":
            return self._run_arcanist_action(name, item, last_run, done)
        if action == "codes_redeem":
            return self._run_codes_action(name, item, last_run, done)
        if action == "lootbug_collect":
            return self._run_lootbug_action(name, item, last_run, done,
                                            frame=frame)
        if action == "auto_farm":
            return self._run_autofarm_action(name, item, last_run, done)
        if action == "construct_statue":
            return self._run_construct_action(name, item, last_run, done,
                                              frame=frame)
        if action == "stargazing":
            return self._run_stargazing_action(name, item, last_run, done)
        return None

    def _locate_action_target(self, name, item, frame, trigger_pos, threshold):
        if trigger_pos:
            # 皮肤随机、位置固定：直接在固定点跑流程
            return (1.0, (int(trigger_pos[0]), int(trigger_pos[1])))
        if name == "Drone":
            return self._recognizer.drone_coal_full_hit(
                frame, region=item.get("region"), threshold=threshold)
        return match_one(frame, self._template_for_match(item.get("trigger") or name),
                         threshold, self._viewport.scales, item.get("region"))

    def _execute_item_once(self, name, frame, templates, last_run, done,
                           profile=None, in_gap=False):
        """执行某一项一趟，返回结构化状态供主流程和间隔调度复用。"""
        context, early_result = self._action_preconditions(
            name, templates, last_run, profile)
        if early_result is not None:
            return early_result
        item, action, trigger, trigger_pos, threshold = context

        # 每个挂机脚本开始前先确认站在主界面，不在就点返回按钮退回来
        if action != "event_farm" and not self._ensure_main(name, frame=frame):
            done.add(name)
            return {"status": "aborted", "attempted": False}

        fill_result = self._check_ready_fill(name, item, frame, done, in_gap)
        if fill_result is not None:
            return fill_result

        fixed_result = self._run_fixed_action(
            name, item, action, templates, last_run, done, frame=frame)
        if fixed_result is not None:
            return fixed_result

        hit = self._locate_action_target(
            name, item, frame, trigger_pos, threshold)
        if hit is None:
            if item.get("miss_ends"):
                # 这项只在有目标时才有意义，没找到就本轮跳过，
                # 不必占着超时一直重试
                if name == "Drone":
                    # 那个图标只在煤满时才冒出来，没见到说明还没满，不是出错
                    self._log("Drone 煤没满，本轮跳过")
                else:
                    self._log("未识别到 %s，本轮跳过" % name)
                done.add(name)
                return {"status": "skipped", "attempted": False}
            return {"status": "not_ready", "attempted": False}

        last_run[name] = time.monotonic()
        if action != "sequence":
            return {"status": "not_ready", "attempted": False}
        return self._run_sequence_action(name, item, templates, frame, hit, done)

    def _finish(self):
        if self._one_shot == "game_json":
            if not self._json_sync_notified:
                self._notify_json_synced(
                    False,
                    self._last_abort_msg or self._last_game_json_error or "导出已中止",
                )
        elif self._force_game_json_sync:
            self._force_game_json_sync = False
            self._notify_json_synced(False, "引擎已停止，取消导出")
        self._state.finish()
        self._cur_name = None
        if self._one_shot == "game_json":
            self._log("游戏JSON 手动导出任务结束")
        else:
            self._log("识别引擎已停止")

    def _abort(self, message):
        """启动阶段就失败：说清原因，并把界面状态收回「已停止」。"""
        err = " ".join(str(message or "启动失败").split())[:160]
        self._last_abort_msg = err
        self._cur_name = None
        self._clear_gap(phase="error", last_error=err, round_display=None,
                        round_pending=False, current_name="",
                        current_branch="", step_index=0, step_total=0,
                        step_label="", round_done=0, round_total=0)
        self._log(message)
        self._fire_done()