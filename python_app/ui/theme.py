"""Centralized minimalist deep-dark theme tokens, QPalette, and QSS stylesheets."""

import ctypes
import os
import sys

BG_CANVAS = "#09090B"
BG_SIDEBAR = "#0E0E12"
BG_CARD = "#131318"
BG_ELEVATED = "#1A1A21"
BG_HOVER = "#23232C"
BORDER_SUBTLE = "#22222B"
BORDER_HOVER = "#353542"
TEXT_PRIMARY = "#F4F4F6"
TEXT_SECONDARY = "#9494A3"
TEXT_MUTED = "#5A5A66"
ACCENT = "#00E5FF"
ACCENT_SOFT = "rgba(0, 229, 255, 0.12)"
DANGER = "#F87171"

FONT_FAMILY = "Nohemi"
FONT_STACK = "'Nohemi', 'Segoe UI Variable', 'Segoe UI', sans-serif"

_FONTS_LOADED = False


def load_app_fonts() -> str:
    """Load bundled Nohemi TTF weights into Qt and set the default app font."""
    global _FONTS_LOADED
    from PySide6.QtGui import QFontDatabase, QFont
    from PySide6.QtWidgets import QApplication

    if not _FONTS_LOADED:
        if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
            base_dir = sys._MEIPASS
        else:
            base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

        fonts_dir = os.path.join(base_dir, "assets", "fonts")
        weight_files = (
            "Nohemi-Regular.ttf",
            "Nohemi-Medium.ttf",
            "Nohemi-SemiBold.ttf",
            "Nohemi-Bold.ttf",
            "Nohemi-ExtraBold.ttf",
        )
        loaded_families = []
        for fname in weight_files:
            fpath = os.path.join(fonts_dir, fname)
            if os.path.exists(fpath):
                fid = QFontDatabase.addApplicationFont(fpath)
                if fid != -1:
                    loaded_families.extend(QFontDatabase.applicationFontFamilies(fid))

        _FONTS_LOADED = True
        if FONT_FAMILY not in loaded_families and not loaded_families:
            return "Segoe UI Variable"

    app = QApplication.instance()
    if app is not None:
        app.setFont(QFont(FONT_FAMILY, 10))
    return FONT_FAMILY


def build_dark_palette():
    """Return a neutral deep-dark QPalette so Fusion dialogs never render light."""
    from PySide6.QtGui import QPalette, QColor

    pal = QPalette()
    bg_win = QColor(BG_CANVAS)
    bg_base = QColor(BG_CARD)
    bg_alt = QColor(BG_SIDEBAR)
    bg_btn = QColor(BG_ELEVATED)
    fg_main = QColor(TEXT_PRIMARY)
    fg_muted = QColor(TEXT_SECONDARY)
    fg_dis = QColor(TEXT_MUTED)
    accent = QColor(ACCENT)
    dark_text = QColor("#09090B")

    for group in (QPalette.Active, QPalette.Inactive):
        pal.setColor(group, QPalette.Window, bg_win)
        pal.setColor(group, QPalette.WindowText, fg_main)
        pal.setColor(group, QPalette.Base, bg_base)
        pal.setColor(group, QPalette.AlternateBase, bg_alt)
        pal.setColor(group, QPalette.ToolTipBase, QColor("#18181F"))
        pal.setColor(group, QPalette.ToolTipText, fg_main)
        pal.setColor(group, QPalette.PlaceholderText, fg_dis)
        pal.setColor(group, QPalette.Text, fg_main)
        pal.setColor(group, QPalette.Button, bg_btn)
        pal.setColor(group, QPalette.ButtonText, fg_main)
        pal.setColor(group, QPalette.BrightText, QColor("#FFFFFF"))
        pal.setColor(group, QPalette.Link, accent)
        pal.setColor(group, QPalette.Highlight, accent)
        pal.setColor(group, QPalette.HighlightedText, dark_text)
        pal.setColor(group, QPalette.Light, QColor("#282832"))
        pal.setColor(group, QPalette.Midlight, QColor("#202028"))
        pal.setColor(group, QPalette.Mid, QColor("#1A1A21"))
        pal.setColor(group, QPalette.Dark, QColor("#0D0D11"))
        pal.setColor(group, QPalette.Shadow, QColor("#050507"))

    pal.setColor(QPalette.Disabled, QPalette.Window, bg_win)
    pal.setColor(QPalette.Disabled, QPalette.WindowText, fg_dis)
    pal.setColor(QPalette.Disabled, QPalette.Base, bg_alt)
    pal.setColor(QPalette.Disabled, QPalette.Text, fg_dis)
    pal.setColor(QPalette.Disabled, QPalette.Button, bg_card_disabled := QColor("#121217"))
    pal.setColor(QPalette.Disabled, QPalette.ButtonText, fg_dis)
    pal.setColor(QPalette.Disabled, QPalette.Highlight, bg_card_disabled)
    pal.setColor(QPalette.Disabled, QPalette.HighlightedText, fg_muted)
    return pal


def apply_app_theme(app) -> None:
    """Install the bundled Nohemi font and deep-dark Fusion palette app-wide."""
    load_app_fonts()
    if app is not None:
        app.setPalette(build_dark_palette())


def enable_dark_titlebar(widget) -> None:
    """Ask Windows DWM for dark chrome and GPU-rounded native window corners."""
    if sys.platform != "win32" or widget is None:
        return
    try:
        hwnd = int(widget.winId())
        dwmapi = ctypes.windll.dwmapi
        dark = ctypes.c_int(1)
        # DWMWA_USE_IMMERSIVE_DARK_MODE (20) + pre-20H1 fallback (19)
        for attr in (20, 19):
            dwmapi.DwmSetWindowAttribute(
                hwnd, attr, ctypes.byref(dark), ctypes.sizeof(dark)
            )
        # DWMWA_WINDOW_CORNER_PREFERENCE = 33, DWMWCP_ROUND = 2
        corner_pref = ctypes.c_int(2)
        dwmapi.DwmSetWindowAttribute(
            hwnd, 33, ctypes.byref(corner_pref), ctypes.sizeof(corner_pref)
        )
    except Exception:
        pass


def lock_fixed_dialog(dialog, width: int = None, height: int = None, window_mode: bool = False) -> None:
    """Lock a dialog to a fixed size without disabling its native close (X) button."""
    if dialog is None:
        return
    from PySide6.QtCore import Qt

    base = (
        Qt.Window | Qt.WindowMinimizeButtonHint
        if window_mode
        else Qt.Dialog
    )
    dialog.setWindowFlags(
        base
        | Qt.WindowTitleHint
        | Qt.WindowSystemMenuHint
        | Qt.WindowCloseButtonHint
        | Qt.MSWindowsFixedSizeDialogHint
    )
    if width is not None and height is not None:
        dialog.setFixedSize(int(width), int(height))
    enable_dark_titlebar(dialog)


APP_STYLESHEET = """
QWidget {
    font-family: 'Nohemi', 'Segoe UI Variable', 'Segoe UI', sans-serif;
    color: #F4F4F6;
}
QMainWindow {
    background-color: transparent;
}
QDialog, QMessageBox, QColorDialog, QInputDialog, QProgressDialog {
    background-color: #09090B;
    color: #F4F4F6;
}
QToolTip {
    background-color: #18181F;
    color: #F4F4F6;
    border: 1px solid #2A2A35;
    border-radius: 6px;
    padding: 6px 10px;
    font-size: 11px;
}
QLabel {
    color: #F4F4F6;
    font-family: 'Nohemi', 'Segoe UI Variable', 'Segoe UI', sans-serif;
    font-size: 13px;
    background: transparent;
    border: none;
}
QLabel.SectionEyebrow {
    color: #6E6E7D;
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 1.2px;
}
QListWidget#ModeList {
    background-color: transparent;
    color: #B4B4C0;
    border: none;
    padding: 2px 0px;
    font-family: 'Nohemi', 'Segoe UI Variable', 'Segoe UI', sans-serif;
    font-size: 13px;
    outline: none;
}
QListWidget#ModeList::item {
    padding: 8px 12px;
    border-radius: 8px;
    margin: 1px 0px;
    border-left: 2px solid transparent;
}
QListWidget#ModeList::item:hover {
    background-color: #18181E;
    color: #F4F4F6;
}
QListWidget#ModeList::item:selected {
    background-color: #152229;
    color: #00E5FF;
    font-weight: 600;
    border-left: 2px solid #00E5FF;
}
QPushButton {
    background-color: #1A1A21;
    color: #E4E4E9;
    border: 1px solid #282833;
    border-radius: 8px;
    padding: 6px 14px;
    font-family: 'Nohemi', 'Segoe UI Variable', 'Segoe UI', sans-serif;
    font-size: 12px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #23232C;
    border-color: #383846;
    color: #FFFFFF;
}
QPushButton:pressed {
    background-color: #141419;
}
QPushButton:disabled {
    background-color: #111116;
    color: #52525E;
    border-color: #1D1D25;
}
QLineEdit, QPlainTextEdit, QTextEdit, QTextBrowser {
    background-color: #131318;
    color: #F4F4F6;
    border: 1px solid #262631;
    border-radius: 8px;
    padding: 6px 10px;
    selection-background-color: #00E5FF;
    selection-color: #09090B;
}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus {
    border-color: #00E5FF;
}
QSpinBox {
    background-color: #16161C;
    color: #F4F4F6;
    border: 1px solid #262631;
    border-radius: 8px;
    padding: 4px 10px;
    font-size: 12px;
    font-weight: 600;
}
QSpinBox:focus {
    border-color: #00E5FF;
}
QSpinBox::up-button, QSpinBox::down-button {
    width: 18px;
    background: #1D1D25;
    border: none;
}
QSpinBox::up-button {
    border-top-right-radius: 7px;
}
QSpinBox::down-button {
    border-bottom-right-radius: 7px;
}
QSpinBox::up-button:hover, QSpinBox::down-button:hover {
    background: #282834;
}
QScrollBar:vertical {
    background: transparent;
    width: 6px;
    margin: 2px 0;
}
QScrollBar::handle:vertical {
    background: #2A2A34;
    border-radius: 3px;
    min-height: 24px;
}
QScrollBar::handle:vertical:hover {
    background: #40404F;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: transparent;
    height: 0px;
}
QScrollBar:horizontal {
    background: transparent;
    height: 6px;
    margin: 0 2px;
}
QScrollBar::handle:horizontal {
    background: #2A2A34;
    border-radius: 3px;
    min-width: 24px;
}
QScrollBar::handle:horizontal:hover {
    background: #40404F;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {
    background: transparent;
    width: 0px;
}
"""

SETTINGS_TABS_QSS = """
QTabWidget::pane {
    border: 1px solid #22222B;
    background: #0E0E12;
    border-radius: 12px;
    margin-top: -1px;
}
QTabBar::tab {
    background: transparent;
    color: #848494;
    padding: 9px 18px;
    border-bottom: 2px solid transparent;
    font-family: 'Nohemi', 'Segoe UI Variable', 'Segoe UI', sans-serif;
    font-size: 13px;
    font-weight: 600;
    margin-right: 6px;
}
QTabBar::tab:selected {
    color: #00E5FF;
    border-bottom: 2px solid #00E5FF;
}
QTabBar::tab:hover:!selected {
    color: #F4F4F6;
}
"""

COMBO_QSS = """
QComboBox {
    background-color: #18181F;
    color: #E4E4E9;
    border: 1px solid #282833;
    border-radius: 8px;
    padding: 5px 10px;
    font-family: 'Nohemi', 'Segoe UI Variable', 'Segoe UI', sans-serif;
    font-size: 12px;
    font-weight: 600;
}
QComboBox:hover {
    background-color: #1F1F28;
    border-color: #383846;
}
QComboBox::drop-down {
    border: none;
    width: 22px;
    background: transparent;
}
QComboBox QAbstractItemView {
    background-color: #16161C;
    color: #E4E4E9;
    border: 1px solid #2C2C38;
    border-radius: 8px;
    selection-background-color: #182930;
    selection-color: #00E5FF;
    outline: none;
    padding: 4px;
}
"""

MENU_QSS = """
QMenu {
    background-color: #16161C;
    color: #E4E4E9;
    border: 1px solid #2C2C38;
    border-radius: 10px;
    padding: 5px;
    font-size: 12px;
}
QMenu::item {
    padding: 7px 14px;
    border-radius: 6px;
}
QMenu::item:selected {
    background-color: #182930;
    color: #00E5FF;
}
QMenu::separator {
    height: 1px;
    background: #24242E;
    margin: 4px 8px;
}
"""

PILL_BUTTON_QSS = """
QPushButton {
    background-color: #18181F;
    color: #9494A3;
    border: 1px solid #262631;
    border-radius: 8px;
    padding: 4px 11px;
    font-size: 11px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #21212A;
    color: #F4F4F6;
    border-color: #363645;
}
QPushButton:checked {
    background-color: #13252C;
    color: #00E5FF;
    border: 1px solid #008FA3;
}
"""

GHOST_BUTTON_QSS = """
QPushButton {
    background: transparent;
    color: #8C8C9B;
    border: 1px solid transparent;
    border-radius: 7px;
    padding: 4px 10px;
    font-size: 12px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #1A1A21;
    color: #F4F4F6;
}
QPushButton:checked {
    background-color: #13252C;
    color: #00E5FF;
}
"""

ACCENT_BUTTON_QSS = """
QPushButton {
    background-color: #122930;
    color: #00E5FF;
    border: 1px solid #007A8C;
    border-radius: 8px;
    padding: 6px 14px;
    font-size: 12px;
    font-weight: 700;
}
QPushButton:hover {
    background-color: #00E5FF;
    color: #09090B;
    border-color: #00E5FF;
}
QPushButton:disabled {
    background-color: #141419;
    color: #52525E;
    border-color: #22222B;
}
"""

DANGER_BUTTON_QSS = """
QPushButton {
    background-color: #221417;
    color: #F87171;
    border: 1px solid #59262E;
    border-radius: 8px;
    padding: 6px 14px;
    font-size: 12px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #E5484D;
    color: #FFFFFF;
    border-color: #E5484D;
}
QPushButton:disabled {
    background-color: #141419;
    color: #52525E;
    border-color: #22222B;
}
"""
