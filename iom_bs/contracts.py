# -*- coding: utf-8 -*-
"""跨模块契约：DTO、事件、命令与宿主端口 Protocol。

只放类型定义，不放业务逻辑、不导入任何项目模块；任何跨层新增字段、方法
或事件先改这里再改实现，实现类不得私自扩展跨模块可调用面。

依赖方向（单向）：ui → engine → infra（device / vision / ocr / card_text / logbus）→ contracts；
config 是全层可用的只读配置对象。
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Protocol

# 类型口径
Frame = Any                     # OpenCV BGR numpy.ndarray


# ---------------------------------------------------------------- DTO


@dataclass(frozen=True, slots=True)
class EngineCallbacks:
    """界面注入引擎的回调，只允许做非阻塞入队。"""
    on_log: Callable[[str, str], None]                # (text, item)
    on_hit: Callable[[str, int], None]                # (name, total)
    on_done: Callable[[], None] | None = None
    on_item_off: Callable[[str], None] | None = None  # (name)
    on_json_synced: Callable[[bool, str], None] | None = None  # (ok, message)
    on_queue_pop: Callable[[str, tuple[str, ...], dict], None] | None = None  # (item, path_keys, entry)


@dataclass(frozen=True, slots=True)
class TemplateStatus:
    """界面显示的模板统计。"""
    ready: int          # 就绪数（无模板子项算就绪）
    total: int          # 已注册脚本总数
    missing: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class RunSnapshot:
    """给界面用的只读快照，全部为标量，构造后只读。"""
    phase: str                    # stopped / preparing / main / gap_scripts / gap_wait / error
    last_error: str
    rounds_completed: int
    round_display: int | None
    round_pending: bool
    current_name: str
    current_branch: str
    step_index: int
    step_total: int
    step_label: str
    round_done: int
    round_total: int
    obelisk_ready_at: float       # time.monotonic() 时间戳
    gap_total: float              # 秒
    gap_remaining: float          # 秒
    gift_total: int
    shot_dir: str
    adb_serial: str
    obelisk_main_enabled: bool
    obelisk_gap_enabled: bool


@dataclass(frozen=True, slots=True)
class DeviceOptions:
    """设备控制器启动期一次性参数。"""
    adb_path: str
    adb_serial: str
    press_seconds: float


# ---------------------------------------------------------------- 事件


@dataclass(frozen=True, slots=True)
class LogEntry:
    """一条已归属、已分类着色的日志事件（logbus 产出，界面消费）。"""
    stamp: str          # HH:MM:SS
    text: str           # 正文（不含时间戳前缀）
    item: str           # 归属脚本；无所属为 ""
    tag: str | None     # 着色标签：card / hot / gift / unread / warn / round / back / None
    category: str       # 统计分类：ok / warn / normal
    line: str           # 含时间戳的完整行（写文件/历史日志同形）


# ---------------------------------------------------------------- 命令


class CommandKind(StrEnum):
    """界面/控制器 → 引擎 的命令种类（方案 §4 契约命令表）。"""
    START = "start"
    PAUSE = "pause"
    RESUME = "resume"
    STOP = "stop"
    REORDER = "reorder"
    TOGGLE = "toggle"
    UPDATE_CONFIG = "update_config"
    SYNC_GAME_JSON = "sync_game_json"


@dataclass(frozen=True, slots=True)
class EngineCommand:
    """一条跨层命令；payload 内容随 kind：
    START/PAUSE/RESUME/STOP 无 payload；REORDER=(branch, 名称列表)；
    TOGGLE=(name, enabled)；UPDATE_CONFIG=配置对象。
    """
    kind: CommandKind
    payload: Any = None


# ---------------------------------------------------------------- 宿主端口


class DeviceIO(Protocol):
    """device / recovery 需要宿主（Engine）提供的全部能力。"""

    def log(self, text: str) -> None: ...

    def sleep(self, seconds: float, *, freeze_on_pause: bool = False,
              alive_every: int = 0) -> bool: ...

    @property
    def paused(self) -> bool: ...

    def is_stopped(self) -> bool: ...

    def wait_resume(self) -> None: ...

    def emulator_path(self) -> str: ...       # 返回候选路径，不判 isfile

    def template_for_match(self, name: str): ...

    def recover_to_main(self, *, tries: int = 4, quiet: bool = False,
                        note_frozen: bool = True) -> bool: ...

    def update_state(self, **fields) -> None: ...

    def request_restart_round(self) -> None: ...

    def round_invalid(self) -> bool: ...

    def on_fatal(self) -> None: ...

    def refresh_geometry(self, *, log_change: bool = False) -> None: ...


class RecognitionIO(Protocol):
    """识别任务需要宿主（Engine）提供的全部能力。"""

    def grab_checked(self, retry_wait: float = 0.0) -> Frame | None: ...

    def click(self, x: int, y: int, press_ms: int | None = None) -> bool: ...

    def sleep(self, seconds: float) -> bool: ...

    def is_stopped(self) -> bool: ...

    @property
    def paused(self) -> bool: ...

    def log(self, text: str) -> None: ...

    def template_for_match(self, name: str): ...

    def record_hits(self, name: str, count: int) -> None: ...

    def wait_buy_checked(self, timeout: float, start: float | None = None) -> bool: ...


class ViewportPort(Protocol):
    """由 vision.Viewport 结构实现（vision 不导入本文件）。"""

    @property
    def ky(self) -> float: ...

    def update(self, device_size: tuple[int, int], base_size: tuple[int, int],
               scales) -> bool: ...

    def point(self, pt) -> list[int]: ...

    def box(self, box) -> list[int]: ...

    def frame_scale(self, frame_shape) -> tuple[float, float]: ...

    def xyxy(self, box, frame_shape) -> tuple[int, int, int, int]: ...

    def config_geometry(self, cfg): ...


class EnginePort(Protocol):
    """界面/控制器看到的引擎可调用面。"""

    def submit(self, command: EngineCommand) -> None: ...

    def snapshot(self) -> RunSnapshot: ...

    def is_alive(self) -> bool: ...