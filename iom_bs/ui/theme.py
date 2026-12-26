# -*- coding: utf-8 -*-
"""方案 B「樱粉侧栏」主题 token 与 QSS 生成。

所有颜色、圆角、字号、间距集中在 Theme 里；页面与控件不写死颜色，换主题只改本文件。
"""

from __future__ import annotations

from dataclasses import dataclass

from ..config import ASSETS_DIR


@dataclass(frozen=True)
class Theme:
    # ---- 主区 / 卡片
    bg: str = "#FFF6F4"                 # 主区奶白背景
    bg_soft: str = "#FFF0EE"
    card: str = "#FFFFFF"
    card_border: str = "#F5E3E8"
    divider: str = "#F1DFE5"
    # ---- 侧栏（浅樱粉渐变）
    sidebar_top: str = "#FFE9EF"
    sidebar_bottom: str = "#FFD1DF"
    sidebar_text: str = "#7C4A5C"
    sidebar_hover: str = "rgba(240,99,154,0.12)"
    sidebar_active_bg: str = "#FFFFFF"
    sidebar_active_text: str = "#E24C86"
    # ---- 主色
    primary: str = "#F0639A"
    primary_hover: str = "#E6508A"
    primary_pressed: str = "#D8467E"
    primary_soft: str = "#FFE4EE"
    primary_text: str = "#FFFFFF"
    # ---- 文本
    text: str = "#2E2A33"
    text_dim: str = "#8B8592"
    text_faint: str = "#B5AFBC"
    # ---- 状态色
    ok: str = "#34B77B"
    ok_soft: str = "#E3F7EC"
    warn: str = "#E39B2D"
    warn_soft: str = "#FFF2DC"
    error: str = "#E0506A"
    error_soft: str = "#FFE3E9"
    idle: str = "#9B95A2"
    idle_soft: str = "#F0EDF1"
    # ---- 输入 / 次级控件
    input_bg: str = "#FFFAFB"
    input_border: str = "#F0DCE3"
    grey: str = "#F3EEF1"
    grey_hover: str = "#EAE2E7"
    # ---- 过滤 chip 彩色浅底（key: card / gift / warn）
    chip_card_bg: str = "#EFE7FB"
    chip_card_fg: str = "#7A52C7"
    chip_card_on: str = "#8C5BE0"
    chip_gift_bg: str = "#E3F7EC"
    chip_gift_fg: str = "#1F9D63"
    chip_gift_on: str = "#22A56C"
    chip_warn_bg: str = "#FFE3E9"
    chip_warn_fg: str = "#D6336C"
    chip_warn_on: str = "#E0506A"
    # ---- 日志着色
    log_normal: str = "#3A3540"
    log_card: str = "#8C5BE0"
    log_hot: str = "#D6336C"
    log_gift: str = "#D6336C"
    log_warn: str = "#C77700"
    log_unread: str = "#E07B00"
    log_round: str = "#2F6FDB"
    log_back: str = "#8B8592"
    log_ok: str = "#1F9D63"
    log_bg: str = "#FFFFFF"
    # ---- 圆角 / 字号 / 间距 / 尺寸
    radius: int = 16
    radius_sm: int = 10
    radius_xs: int = 8
    side_w: int = 196
    title_h: int = 58
    bottom_h: int = 78
    font_family: str = "Microsoft YaHei UI"
    mono_family: str = "Consolas"
    fs_title: int = 19
    fs_nav: int = 13
    fs_body: int = 13
    fs_sub: int = 12
    fs_small: int = 11


THEME = Theme()


def build_qss(t: Theme = THEME) -> str:
    """生成全局 QSS（对象名选择器见各控件实现）。"""
    assets = ASSETS_DIR.replace("\\", "/")
    return f"""
    * {{
        font-family: "{t.font_family}";
        font-size: {t.fs_body}px;
        color: {t.text};
    }}
    QWidget#WindowRoot {{
        background: {t.bg};
        border-radius: {t.radius}px;
        border: 1px solid {t.card_border};
    }}
    QWidget#TitleBar {{ background: transparent; }}
    QLabel#AppTitle {{ font-size: {t.fs_title}px; font-weight: 700; color: {t.text}; }}
    QLabel#VersionBadge {{
        background: {t.primary}; color: {t.primary_text};
        border-radius: 9px; padding: 2px 8px;
        font-size: {t.fs_small}px; font-weight: 700;
    }}
    QLabel#StatePill {{
        border-radius: 13px; padding: 4px 12px;
        font-size: {t.fs_body}px; font-weight: 600;
    }}
    QPushButton#TitleBtn {{
        border: none; background: transparent; border-radius: 8px;
        font-size: 15px; color: {t.text_dim}; min-width: 32px; min-height: 28px;
    }}
    QPushButton#TitleBtn:hover {{ background: {t.grey}; color: {t.text}; }}
    QPushButton#TitleClose:hover {{ background: {t.error_soft}; color: {t.error}; }}

    QWidget#Sidebar {{
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                    stop:0 {t.sidebar_top}, stop:1 {t.sidebar_bottom});
        border-top-left-radius: {t.radius}px;
        border-bottom-left-radius: {t.radius}px;
        border-right: 1px solid #F6D3DF;
    }}
    QLabel#SideHeading {{
        color: #B0768C; font-size: {t.fs_small}px;
        font-weight: 600; padding: 2px 6px 0px 6px;
    }}
    QPushButton#NavBtn {{
        border: 1px solid transparent; border-radius: 19px; text-align: left;
        padding: 0px 10px; color: {t.sidebar_text};
        font-size: {t.fs_nav}px; font-weight: 600; background: transparent;
        min-height: 38px;
    }}
    QPushButton#NavBtn:hover {{ background: {t.sidebar_hover}; }}
    QPushButton#NavBtn:checked {{
        background: {t.sidebar_active_bg}; color: {t.sidebar_active_text};
        border-color: #F8CEDC;
    }}
    QPushButton#SideSubBtn {{
        border: 1px solid transparent; border-radius: 12px; text-align: left;
        padding: 7px 14px; color: {t.sidebar_text};
        background: rgba(240,99,154,0.10); font-size: {t.fs_body}px;
    }}
    QPushButton#SideSubBtn:hover {{ background: rgba(240,99,154,0.18); }}
    QPushButton#SideSubBtn:checked {{
        background: {t.sidebar_active_bg}; color: {t.sidebar_active_text};
        border-color: #F8CEDC;
    }}

    QWidget#Card {{
        background: {t.card}; border: 1px solid {t.card_border};
        border-radius: {t.radius}px;
    }}
    QWidget#ToolCard {{
        background: {t.card}; border: 1px solid {t.card_border};
        border-radius: 14px;
    }}
    QFrame#BottomCard {{
        background: {t.card}; border: 1px solid {t.card_border};
        border-radius: {t.radius}px;
    }}
    QLabel#CardTitle {{ font-size: 14px; font-weight: 700; color: {t.text}; }}
    QLabel#PageTitle {{ font-size: 19px; font-weight: 700; color: {t.text}; }}
    QLabel#PageSub {{ font-size: {t.fs_sub}px; color: {t.text_dim}; }}
    QLabel#Dim {{ color: {t.text_dim}; }}
    QLabel#Faint {{ color: {t.text_faint}; font-size: {t.fs_small}px; }}

    QWidget#BottomBar {{ background: transparent; }}
    QLabel#StateCapsule {{
        border-radius: 14px; padding: 5px 14px;
        font-size: {t.fs_body}px; font-weight: 600;
    }}
    QLabel#StatPill {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                                    stop:0 #F58AB4, stop:1 #E8629A);
        color: #FFFFFF;
        border-radius: 14px; padding: 5px 14px; font-size: {t.fs_body}px; font-weight: 600;
    }}
    QPushButton#PrimaryBtn {{
        background: {t.primary}; color: {t.primary_text};
        border: none; border-radius: 13px; padding: 11px 26px;
        font-size: 14px; font-weight: 700;
    }}
    QPushButton#PrimaryBtn:hover {{ background: {t.primary_hover}; }}
    QPushButton#PrimaryBtn:pressed {{ background: {t.primary_pressed}; }}
    QPushButton#PrimaryBtn:disabled {{ background: {t.grey}; color: {t.text_faint}; }}
    QPushButton#GhostBtn {{
        background: {t.card}; color: {t.text};
        border: 1px solid {t.input_border}; border-radius: 13px; padding: 11px 22px;
        font-size: 14px; font-weight: 600;
    }}
    QPushButton#GhostBtn:hover {{ background: {t.bg_soft}; }}
    QPushButton#GhostBtn:disabled {{ color: {t.text_faint}; background: {t.grey}; }}
    QPushButton#DangerBtn {{
        background: {t.card}; color: {t.error};
        border: 1px solid {t.error}; border-radius: 13px; padding: 11px 22px;
        font-size: 14px; font-weight: 700;
    }}
    QPushButton#DangerBtn:hover {{ background: {t.error_soft}; }}
    QPushButton#DangerBtn:disabled {{ color: {t.text_faint}; border-color: {t.input_border}; background: {t.grey}; }}

    QPushButton#ToolBtn {{
        border: 1px solid transparent; border-radius: 12px; padding: 5px 12px;
        background: transparent; color: {t.text_dim}; font-size: {t.fs_body}px;
    }}
    QPushButton#ToolBtn:hover {{ background: {t.bg_soft}; color: {t.text}; }}
    QPushButton#ToolBtn:checked {{ background: {t.primary_soft}; color: {t.primary_pressed}; font-weight: 600; }}
    QPushButton#SoftBtn {{
        background: {t.primary_soft}; color: {t.primary_pressed};
        border: none; border-radius: 12px; padding: 8px 12px;
        font-size: {t.fs_body}px; font-weight: 600;
    }}
    QPushButton#SoftBtn:hover {{ background: #FFD5E6; }}
    QPushButton#SoftBtn:disabled {{ background: {t.grey}; color: {t.text_faint}; }}
    QPushButton#ChipBtn {{
        border: 1px solid transparent; border-radius: 13px; padding: 4px 14px;
        font-size: {t.fs_body}px; font-weight: 600; background: {t.grey}; color: {t.text_dim};
    }}
    QPushButton#ChipBtn:checked {{ background: {t.primary}; color: {t.primary_text}; font-weight: 600; }}
    QPushButton#ChipBtn[kind="card"] {{ background: {t.chip_card_bg}; color: {t.chip_card_fg}; }}
    QPushButton#ChipBtn[kind="gift"] {{ background: {t.chip_gift_bg}; color: {t.chip_gift_fg}; }}
    QPushButton#ChipBtn[kind="warn"] {{ background: {t.chip_warn_bg}; color: {t.chip_warn_fg}; }}
    QPushButton#ChipBtn[kind="card"]:checked {{ background: {t.chip_card_on}; color: #FFFFFF; }}
    QPushButton#ChipBtn[kind="gift"]:checked {{ background: {t.chip_gift_on}; color: #FFFFFF; }}
    QPushButton#ChipBtn[kind="warn"]:checked {{ background: {t.chip_warn_on}; color: #FFFFFF; }}

    QTextEdit#LogView {{
        background: {t.log_bg}; border: none;
        border-radius: {t.radius_sm}px; padding: 4px;
        font-family: "{t.mono_family}", "{t.font_family}";
        font-size: 13px;
        selection-background-color: {t.primary_soft};
    }}
    QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
        background: {t.input_bg}; border: 1px solid {t.input_border};
        border-radius: {t.radius_sm}px; padding: 5px 9px; min-height: 20px;
        selection-background-color: {t.primary_soft};
    }}
    QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{
        border-color: {t.primary};
    }}
    QComboBox {{
        padding-right: 30px;
    }}
    QComboBox::drop-down {{
        subcontrol-origin: padding; subcontrol-position: center right;
        width: 28px; border: none; background: transparent;
    }}
    QComboBox::down-arrow {{
        image: url("{assets}/chevron_down.svg");
        width: 11px; height: 11px;
    }}
    QSpinBox::up-button, QDoubleSpinBox::up-button {{
        subcontrol-origin: border; subcontrol-position: top right;
        width: 18px; border: none; background: transparent;
    }}
    QSpinBox::down-button, QDoubleSpinBox::down-button {{
        subcontrol-origin: border; subcontrol-position: bottom right;
        width: 18px; border: none; background: transparent;
    }}
    QComboBox QAbstractItemView {{
        background: {t.card}; border: 1px solid {t.card_border};
        selection-background-color: {t.primary_soft}; selection-color: {t.primary_pressed};
        outline: 0;
    }}
    QScrollArea {{ background: transparent; border: none; }}
    QScrollArea > QWidget > QWidget {{ background: transparent; }}
    QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px; }}
    QScrollBar::handle:vertical {{ background: #E9D5DD; border-radius: 4px; min-height: 24px; }}
    QScrollBar::handle:vertical:hover {{ background: #DAB9C6; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
    QScrollBar:horizontal {{ background: transparent; height: 8px; margin: 2px; }}
    QScrollBar::handle:horizontal {{ background: #E9D5DD; border-radius: 4px; min-width: 24px; }}
    QMenu {{
        background: {t.card}; border: 1px solid {t.card_border};
        border-radius: 10px; padding: 4px;
    }}
    QMenu::item {{ padding: 6px 18px; border-radius: 6px; }}
    QMenu::item:selected {{ background: {t.primary_soft}; color: {t.primary_pressed}; }}
    QToolTip {{
        background: {t.text}; color: #FFFFFF; border: none; padding: 4px 8px;
    }}
    """


# 日志着色标签 -> 颜色（QTextCharFormat 用）
TAG_COLORS = {
    "card": THEME.log_card,
    "hot": THEME.log_hot,
    "gift": THEME.log_gift,
    "unread": THEME.log_unread,
    "warn": THEME.log_warn,
    "round": THEME.log_round,
    "back": THEME.log_back,
    None: THEME.log_normal,
}