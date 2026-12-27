# -*- coding: utf-8 -*-
"""识别层门面：把各脚本识别器组合成统一入口 Recognizer。"""
from __future__ import annotations

from .arcanist import ArcanistRecognizer
from .base import RecognizerBase
from .bomb import BombRecognizer
from .card import CardRecognizer
from .codes import CodesRecognizer
from .drone import DroneRecognizer
from .event import EventRecognizer
from .farm import FarmRecognizer
from .lootbug import LootbugRecognizer
from .obelisk import ObeliskRecognizer
from .stargazing import StargazingRecognizer
from .store import StoreRecognizer

__all__ = ["Recognizer", "RecognizerBase"]


class Recognizer(
    LootbugRecognizer,
    CardRecognizer,
    DroneRecognizer,
    ArcanistRecognizer,
    StoreRecognizer,
    EventRecognizer,
    ObeliskRecognizer,
    BombRecognizer,
    CodesRecognizer,
    FarmRecognizer,
    StargazingRecognizer,
):
    """挂机引擎使用的识别器总入口（各脚本识别器能力合并）。"""