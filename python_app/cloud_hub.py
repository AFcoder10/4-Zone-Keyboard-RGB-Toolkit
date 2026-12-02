import json
import urllib.request
import urllib.error
import base64
from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QLabel,
    QWidget,
    QComboBox,
    QMessageBox,
    QTabWidget,
    QGridLayout,
    QScrollArea,
    QLineEdit,
    QTextEdit,
    QSizePolicy,
)
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QFontMetrics

from ui.theme import (
    APP_STYLESHEET,
    SETTINGS_TABS_QSS,
    COMBO_QSS,
    ACCENT_BUTTON_QSS,
    DANGER_BUTTON_QSS,
    lock_fixed_dialog,
)
from ui.widgets import SurfaceCard
from core.config import HARDWARE_MODES, SOFTWARE_MODES

BUILTIN_PRESET_MODES = (
    set(HARDWARE_MODES)
    | set(SOFTWARE_MODES)
    | {"Wave (Left)", "Wave (Right)", "Smooth Wave (Left)", "Smooth Wave (Right)"}
)


def _is_builtin_preset(preset_settings: dict) -> bool:
    """Return True only when a preset targets one of the app's built-in given effects."""
    if not isinstance(preset_settings, dict):
        return False
    mode = str(preset_settings.get("mode", "")).strip()
    return mode in BUILTIN_PRESET_MODES


def generate_obfuscated_url(url: str) -> str:
    """
    Utility helper to convert an official plaintext URL into a secure XOR + Base64 obfuscated string.
    Usage in terminal:
        python -c "from python_app.cloud_hub import generate_obfuscated_url; print(generate_obfuscated_url('https://your-firebase-url.firebaseio.com/marketplace.json'))"
    """
    xored = bytes(ord(c) ^ 0x5A for c in url)
    return base64.b64encode(xored).decode("utf-8")


def _decode_default_endpoint() -> str:
    """
    Reconstructs the default community marketplace database link in transient memory.
    Note: This XOR + Base64 approach is NOT true encryption and is trivially reversible.
    It is used here merely to prevent the plaintext URL from being scraped by automated GitHub bots
    or easily read via strings.exe. This endpoint is considered a public community database.
    """
    obfuscated = "Mi4uKilgdXUgNTQ/KD04LjU1NjEzLnc+Pzw7LzYudyguPjh0OykzO3cpNS8uMj87KS5rdDwzKD84Oyk/PjsuOzg7KT90OyoqdTc7KDE/Lio2Ozk/dDApNTQ="
    if not obfuscated:
        return ""
    try:
        decoded_bytes = base64.b64decode(obfuscated.encode("utf-8"))
        return "".join(chr(b ^ 0x5A) for b in decoded_bytes)
    except Exception:
        return ""


def get_firebase_url():
    return _decode_default_endpoint()


def _extract_preview_zones(item_data: dict):
    """Extract up to 4 RGB zone triples for visual card swatches when available."""
    if not isinstance(item_data, dict):
        return None
    if "custom_effect_data" in item_data:
        frames = item_data.get("custom_effect_data", {}).get("frames", [])
        if frames and isinstance(frames[0], dict):
            zones = frames[0].get("zones")
            if isinstance(zones, list) and len(zones) >= 4:
                return zones[:4]
    settings = item_data.get("settings", {})
    if isinstance(settings, dict):
        for key in ("colors", "zone_colors"):
            zc = settings.get(key)
            if isinstance(zc, list) and len(zc) >= 4:
                return zc[:4]
        cc = settings.get("custom_colors")
        if isinstance(cc, list) and len(cc) >= 12:
            return [cc[i * 3 : i * 3 + 3] for i in range(4)]
        gc = settings.get("global_color")
        if isinstance(gc, list) and len(gc) >= 3:
            return [gc[:3] for _ in range(4)]
    return None


def _format_item_meta(item_data: dict) -> str:
    """Build concise metadata badge text (mode name or custom frame/loop summary)."""
    if not isinstance(item_data, dict):
        return "Preset"
    if "custom_effect_data" in item_data:
        c_data = item_data.get("custom_effect_data", {})
        frames = c_data.get("frames", []) if isinstance(c_data, dict) else []
        n = len(frames) if isinstance(frames, list) else 0
        if n == 0:
            return "Custom FX"
        total_ms = sum(
            max(50, int(round(float(f.get("hold_ms", 600) or 600))))
            for f in frames
            if isinstance(f, dict)
        )
        noun = "frame" if n == 1 else "frames"
        return f"{n} {noun} · {total_ms / 1000.0:.1f}s"
    settings = item_data.get("settings", {})
    if isinstance(settings, dict):
        mode = str(settings.get("mode", "")).strip()
        if mode:
            return mode
    return "Preset"


def _preview_item_on_hardware(parent_app, item_data: dict):
    """Apply a marketplace preset or custom effect temporarily to live hardware."""
    if not parent_app or not isinstance(item_data, dict):
        return
    if "custom_effect_data" in item_data:
        c_data = item_data.get("custom_effect_data", {})
        if hasattr(parent_app, "kb") and parent_app.kb:
            try:
                parent_app.kb.set_effect("static")
            except Exception:
                pass
        if hasattr(parent_app, "effect_manager") and parent_app.effect_manager:
            parent_app.effect_manager.set_effect("Custom Sequence")
            parent_app.effect_manager.update_config("frames", c_data.get("frames", []))
            parent_app.effect_manager.update_config(
                "speed", c_data.get("default_speed", c_data.get("speed", 50))
            )
            parent_app.effect_manager.update_config(
                "brightness", c_data.get("default_brightness", c_data.get("brightness", 100))
            )
    else:
        settings = item_data.get("settings", {})
        temp_key = "_Preview_Cloud_Preset_"
        parent_app.presets[temp_key] = settings
        parent_app.apply_preset_logic(temp_key)
        if temp_key in parent_app.presets:
            del parent_app.presets[temp_key]


def _restore_app_mode(parent_app, previous_mode):
    """Restore the active mode saved before marketplace hardware previewing."""
    if parent_app and previous_mode and hasattr(parent_app, "mode_list"):
        items = parent_app.mode_list.findItems(previous_mode, Qt.MatchExactly)
        if items:
            parent_app.mode_list.setCurrentItem(items[0])
            if hasattr(parent_app, "apply_effect"):
                parent_app.apply_effect()


def _install_item_to_library(parent_app, item_data: dict):
    """Save a marketplace preset or custom effect into the user's local library."""
    import copy

    title = item_data.get("preset_name", "Downloaded Creation")
    if "custom_effect_data" in item_data:
        c_data = item_data.get("custom_effect_data")
        if not (c_data and isinstance(c_data, dict)):
            return False, title, "Custom Effect"
        payload = copy.deepcopy(c_data)
        from core.custom_effects_io import save_custom_effect

        save_custom_effect(payload, overwrite=False)
        if parent_app and hasattr(parent_app, "reload_custom_effects"):
            parent_app.reload_custom_effects()
        return True, payload.get("name", title), "Custom Effect"

    if parent_app and hasattr(parent_app, "presets"):
        final_name = title
        counter = 1
        while final_name in parent_app.presets:
            final_name = f"{title} ({counter})"
            counter += 1
        parent_app.presets[final_name] = copy.deepcopy(item_data.get("settings", {}))
        parent_app.update_preset_combos()
        idx = parent_app.preset_combo.findText(final_name)
        if idx >= 0:
            parent_app.preset_combo.setCurrentIndex(idx)
            parent_app.apply_preset_from_ui(idx)
        if hasattr(parent_app, "save_settings"):
            parent_app.save_settings()
        return True, final_name, "Preset"

    return False, title, "Preset"


class _ZoneColorStrip(QWidget):
    """Antialiased 4-pill preview strip showing item zone palette."""

    def __init__(self, zones=None, parent=None):
        super().__init__(parent)
        self._zones = (zones or [[36, 36, 46] for _ in range(4)])[:4]
        self.setFixedHeight(9)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        gap = 5.0
        w = max(12.0, (self.width() - 3.0 * gap) / 4.0)
        h = float(self.height())
        for i in range(4):
            rgb = self._zones[i] if i < len(self._zones) else [40, 40, 50]
            col = QColor(
                max(0, min(255, int(rgb[0]))),
                max(0, min(255, int(rgb[1]))),
                max(0, min(255, int(rgb[2]))),
            )
            painter.setPen(QPen(QColor(255, 255, 255, 35), 0.8))
            painter.setBrush(col)
            painter.drawRoundedRect(i * (w + gap), 0.5, w, h - 1.0, 4.0, 4.0)


class FetchCloudWorker(QThread):
    data_fetched = Signal(dict)
    error = Signal(str)

    def run(self):
        firebase_url = get_firebase_url()
        if not firebase_url:
            self.error.emit("Firebase endpoint configuration is missing or invalid.")
            return

        import time

        for attempt in range(3):
            try:
                req = urllib.request.Request(
                    firebase_url, headers={"User-Agent": "Mozilla/5.0"}
                )
                with urllib.request.urlopen(req, timeout=10) as response:
                    data = json.loads(response.read().decode("utf-8", errors="ignore"))
                    if not data:
                        data = {}
                    self.data_fetched.emit(data)
                return
            except Exception as e:
                if attempt == 2:
                    self.error.emit(str(e))
                    return
                else:
                    time.sleep(1)


class UploadCloudWorker(QThread):
    upload_success = Signal()
    error = Signal(str)

    def __init__(self, data_payload):
        super().__init__()
        self.data_payload = data_payload

    def run(self):
        firebase_url = get_firebase_url()
        if not firebase_url:
            self.error.emit("Firebase endpoint configuration is missing or invalid.")
            return

        import time
        import re

        preset_name = self.data_payload.get("preset_name", "Unknown")
        author = self.data_payload.get("author", "Unknown")
        safe_key = re.sub(r"[^a-zA-Z0-9]", "_", f"{preset_name}_{author}")
        payload = json.dumps({safe_key: self.data_payload}).encode("utf-8")
        for attempt in range(3):
            try:
                req = urllib.request.Request(
                    firebase_url,
                    data=payload,
                    headers={
                        "Content-Type": "application/json",
                        "User-Agent": "Mozilla/5.0",
                    },
                    method="PATCH",
                )
                with urllib.request.urlopen(req, timeout=10) as response:
                    response.read()
                self.upload_success.emit()
                return
            except Exception as e:
                if attempt == 2:
                    self.error.emit(str(e))
                    return
                else:
                    time.sleep(1)


class MarketplaceItemCard(SurfaceCard):
    """Spacious antialiased card for Presets and Custom Effects inside the marketplace grid."""

    def __init__(
        self,
        item_key,
        item_data,
        on_click_callback,
        on_download_callback=None,
        is_installed=False,
        parent=None,
    ):
        super().__init__(
            parent,
            radius=11.0,
            bg_color="#131318",
            border_color="#22222B",
            hover_bg_color="#181820",
            hover_border_color="#00A3BA",
            hover_enabled=True,
        )
        self.item_key = item_key
        self.item_data = item_data
        self.on_click_callback = on_click_callback
        self.on_download_callback = on_download_callback
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFixedHeight(116)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 11)
        layout.setSpacing(6)

        title = str(item_data.get("preset_name", "Untitled Creation")).strip() or "Untitled Creation"
        author = str(item_data.get("author", "Community Member")).strip() or "Community Member"
        desc = " ".join(str(item_data.get("description", "")).split())
        is_custom = "custom_effect_data" in item_data
        meta_text = _format_item_meta(item_data)

        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.setSpacing(6)

        self.lbl_title = QLabel()
        self.lbl_title.setStyleSheet(
            "font-weight: 700; font-size: 14px; color: #F4F4F6; border: none; background: transparent;"
        )
        fm_title = QFontMetrics(self.lbl_title.font())
        self.lbl_title.setText(fm_title.elidedText(title, Qt.ElideRight, 195))
        if title != self.lbl_title.text():
            self.lbl_title.setToolTip(title)
        top_row.addWidget(self.lbl_title, stretch=1)

        if is_installed:
            saved_badge = QLabel("Saved")
            saved_badge.setStyleSheet(
                "color: #34D399; background-color: #102820; border: 1px solid #1E5442; "
                "border-radius: 5px; padding: 1px 6px; font-size: 10px; font-weight: 700;"
            )
            top_row.addWidget(saved_badge)

        badge = QLabel(meta_text)
        badge.setStyleSheet(
            "color: #00E5FF; background-color: #12252C; border: 1px solid #1C4E59; "
            "border-radius: 5px; padding: 1px 7px; font-size: 10px; font-weight: 700;"
            if is_custom
            else "color: #B4B4C2; background-color: #1A1A22; border: 1px solid #2A2A36; "
            "border-radius: 5px; padding: 1px 7px; font-size: 10px; font-weight: 600;"
        )
        top_row.addWidget(badge)
        layout.addLayout(top_row)

        if is_custom:
            sub_text = f"by {author}" + (f"  ·  {desc}" if desc else "")
            self.lbl_sub = QLabel()
            self.lbl_sub.setStyleSheet(
                "font-size: 11px; color: #9494A3; border: none; background: transparent;"
            )
            fm_sub = QFontMetrics(self.lbl_sub.font())
            self.lbl_sub.setText(fm_sub.elidedText(sub_text, Qt.ElideRight, 345))
            if desc:
                self.lbl_sub.setToolTip(f"by {author}\n{desc}")
            layout.addWidget(self.lbl_sub)

            zones = _extract_preview_zones(item_data)
            layout.addWidget(_ZoneColorStrip(zones))
        else:
            lbl_author = QLabel(f"by {author}")
            lbl_author.setStyleSheet(
                "font-size: 11px; color: #9494A3; border: none; background: transparent;"
            )
            layout.addWidget(lbl_author)

            desc_text = desc or "Open preset to view colors & preview."
            lbl_desc = QLabel()
            lbl_desc.setStyleSheet(
                "font-size: 11px; color: #6E6E7D; border: none; background: transparent;"
            )
            fm_desc = QFontMetrics(lbl_desc.font())
            lbl_desc.setText(fm_desc.elidedText(desc_text, Qt.ElideRight, 345))
            if desc:
                lbl_desc.setToolTip(desc)
            layout.addWidget(lbl_desc)

        footer = QHBoxLayout()
        footer.setContentsMargins(0, 2, 0, 0)
        footer.setSpacing(6)

        kind_lbl = QLabel("Custom Sequence" if is_custom else "RGB Preset · Click to preview")
        kind_lbl.setStyleSheet(
            "font-size: 10px; font-weight: 600; color: #6E6E7D; border: none; background: transparent;"
        )
        footer.addWidget(kind_lbl)
        footer.addStretch()

        self.btn_download = QPushButton("Get Again" if is_installed else "Get")
        self.btn_download.setCursor(Qt.PointingHandCursor)
        self.btn_download.setFixedHeight(23)
        self.btn_download.setToolTip("Download directly to your local library")
        self.btn_download.clicked.connect(self._on_download_clicked)
        footer.addWidget(self.btn_download)

        layout.addLayout(footer)
        self._style_download_btn(is_installed)

    def _on_download_clicked(self):
        if self.on_download_callback:
            self.on_download_callback(self.item_key, self.item_data)

    def _style_download_btn(self, is_installed: bool):
        if is_installed:
            self.btn_download.setText("Get Again")
            self.btn_download.setStyleSheet(
                "QPushButton { background: #16161C; color: #9494A3; border: 1px solid #282833; "
                "border-radius: 6px; padding: 0 9px; font-size: 11px; font-weight: 600; }"
                "QPushButton:hover { color: #F4F4F6; border-color: #3A3A4A; }"
            )
        else:
            self.btn_download.setText("Get")
            self.btn_download.setStyleSheet(
                "QPushButton { background: #12252C; color: #00E5FF; border: 1px solid #1C4E59; "
                "border-radius: 6px; padding: 0 11px; font-size: 11px; font-weight: 700; }"
                "QPushButton:hover { background: #18343E; border-color: #00E5FF; }"
            )

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.on_click_callback:
            self.on_click_callback(self.item_key, self.item_data)
        super().mousePressEvent(event)


class EffectDetailDialog(QDialog):
    """Full detail screen for marketplace items with live hardware previewing and studio editing."""

    def __init__(self, item_key, item_data, parent_app=None, marketplace_dialog=None):
        super().__init__(marketplace_dialog or parent_app)
        self.item_key = item_key
        self.item_data = item_data
        self.parent_app = parent_app
        self.marketplace_dialog = marketplace_dialog
        self.is_previewing = False

        title = item_data.get("preset_name", "Untitled")
        self.setWindowTitle(f"Effect Details — {title}")
        lock_fixed_dialog(self, 560, 400)
        self.setStyleSheet(
            APP_STYLESHEET
            + "\nQDialog { background-color: #09090B; color: #F4F4F6; }\n"
        )

        self.previous_mode = None
        if (
            self.parent_app
            and hasattr(self.parent_app, "mode_list")
            and self.parent_app.mode_list.currentItem()
        ):
            self.previous_mode = self.parent_app.mode_list.currentItem().text()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)

        card = SurfaceCard(radius=12.0)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(18, 16, 18, 16)
        card_layout.setSpacing(12)

        is_custom = "custom_effect_data" in item_data
        hdr_row = QHBoxLayout()
        lbl_title = QLabel(title)
        lbl_title.setStyleSheet("font-size: 19px; font-weight: 700; color: #F4F4F6;")
        hdr_row.addWidget(lbl_title, stretch=1)

        type_badge = QLabel("Custom Effect" if is_custom else "Preset")
        type_badge.setFixedHeight(22)
        type_badge.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        type_badge.setStyleSheet(
            "color: #00E5FF; background-color: #12252C; border: 1px solid #1C4E59; "
            "border-radius: 6px; padding: 0px 9px; font-size: 11px; font-weight: 700;"
        )
        hdr_row.addWidget(type_badge, alignment=Qt.AlignVCenter)
        card_layout.addLayout(hdr_row)

        author = item_data.get("author", "Community Member")
        lbl_author = QLabel(f"Created by {author}")
        lbl_author.setStyleSheet("font-size: 12px; color: #9494A3; font-weight: 500;")
        card_layout.addWidget(lbl_author)

        zones = _extract_preview_zones(item_data)
        if zones:
            card_layout.addWidget(_ZoneColorStrip(zones))

        eyebrow = QLabel("DESCRIPTION")
        eyebrow.setStyleSheet(
            "color: #6E6E7D; font-size: 10px; font-weight: 700; letter-spacing: 1.2px; margin-top: 4px;"
        )
        card_layout.addWidget(eyebrow)

        desc_box = QTextEdit()
        desc = item_data.get("description", "No description provided by author.")
        desc_box.setPlainText(desc)
        desc_box.setReadOnly(True)
        desc_box.setMaximumHeight(110)
        desc_box.setStyleSheet(
            "background-color: #16161C; color: #D4D4DC; border: 1px solid #24242E; border-radius: 9px; padding: 10px; font-size: 13px;"
        )
        card_layout.addWidget(desc_box)

        layout.addWidget(card, stretch=1)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        self.btn_preview = QPushButton("Preview Effect")
        self.btn_preview.setCursor(Qt.PointingHandCursor)
        self.btn_preview.setFixedHeight(34)
        self.btn_preview.clicked.connect(self.toggle_preview)
        btn_row.addWidget(self.btn_preview)

        self.btn_download = QPushButton("Download")
        self.btn_download.setCursor(Qt.PointingHandCursor)
        self.btn_download.setFixedHeight(34)
        self.btn_download.setStyleSheet(ACCENT_BUTTON_QSS)
        self.btn_download.clicked.connect(self.download_item)
        btn_row.addWidget(self.btn_download)

        if is_custom:
            self.btn_edit = QPushButton("Edit in Builder")
            self.btn_edit.setCursor(Qt.PointingHandCursor)
            self.btn_edit.setFixedHeight(34)
            self.btn_edit.clicked.connect(self.edit_in_studio)
            btn_row.addWidget(self.btn_edit)

        btn_row.addStretch()

        btn_close = QPushButton("Close")
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setFixedHeight(34)
        btn_close.clicked.connect(self.close)
        btn_row.addWidget(btn_close)

        layout.addLayout(btn_row)

    def toggle_preview(self):
        if not self.is_previewing:
            self.is_previewing = True
            self.btn_preview.setText("Stop Preview")
            self.btn_preview.setStyleSheet(DANGER_BUTTON_QSS)
            self.apply_preview_hardware()
        else:
            self._stop_preview_mode()

    def apply_preview_hardware(self):
        _preview_item_on_hardware(self.parent_app, self.item_data)

    def _stop_preview_mode(self):
        if self.is_previewing:
            self.is_previewing = False
            self.btn_preview.setText("Preview Effect")
            self.btn_preview.setStyleSheet("")
            _restore_app_mode(self.parent_app, self.previous_mode)

    def download_item(self):
        ok, final_name, kind_label = _install_item_to_library(self.parent_app, self.item_data)
        if ok:
            QMessageBox.information(
                self,
                "Success",
                f"{kind_label} '{final_name}' downloaded to your local library!",
            )

    def edit_in_studio(self):
        c_data = self.item_data.get("custom_effect_data")
        if not c_data or not isinstance(c_data, dict):
            return
        import copy

        c_data = copy.deepcopy(c_data)
        from core.custom_effects_io import save_custom_effect

        save_custom_effect(c_data, overwrite=False)
        if self.parent_app and hasattr(self.parent_app, "reload_custom_effects"):
            self.parent_app.reload_custom_effects()

        effect_name = c_data.get("name", self.item_data.get("preset_name", "Untitled"))
        self._stop_preview_mode()
        self.close()
        if self.marketplace_dialog:
            self.marketplace_dialog.close()

        if self.parent_app:
            from custom_builder_gui import EffectStudioDialog

            studio = EffectStudioDialog(self.parent_app)
            idx = studio.effect_selector_combo.findText(effect_name)
            if idx >= 0:
                studio.effect_selector_combo.setCurrentIndex(idx)
                studio.on_load_effect_selected(idx)
            studio.exec()

    def closeEvent(self, event):
        self._stop_preview_mode()
        super().closeEvent(event)


class MarketplaceDialog(QDialog):
    """Minimalist deep-dark Community Marketplace dialog."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Community Marketplace")
        lock_fixed_dialog(self, 860, 620)
        self.setStyleSheet(
            APP_STYLESHEET
            + "\nQDialog { background-color: #09090B; color: #F4F4F6; }\n"
            + "\nQScrollArea { border: none; background: transparent; }\n"
        )

        master_layout = QVBoxLayout(self)
        master_layout.setContentsMargins(20, 18, 20, 20)
        master_layout.setSpacing(14)

        top_header = QHBoxLayout()
        top_header.setSpacing(12)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title_lbl = QLabel("Community Marketplace")
        title_lbl.setStyleSheet("font-size: 18px; font-weight: 700; color: #F4F4F6;")
        sub_lbl = QLabel("Explore presets and custom lighting effects shared by the community.")
        sub_lbl.setStyleSheet("font-size: 12px; color: #9494A3;")
        title_col.addWidget(title_lbl)
        title_col.addWidget(sub_lbl)
        top_header.addLayout(title_col, stretch=1)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search name, author, or mode...")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.setFixedSize(220, 32)
        self.search_input.textChanged.connect(self._render_filtered_cards)
        top_header.addWidget(self.search_input)

        self.sort_combo = QComboBox()
        self.sort_combo.addItems(["Default", "Name (A–Z)", "Name (Z–A)", "Author (A–Z)"])
        self.sort_combo.setFixedSize(124, 32)
        self.sort_combo.setStyleSheet(COMBO_QSS)
        self.sort_combo.setToolTip("Sort marketplace creations")
        self.sort_combo.currentTextChanged.connect(self._render_filtered_cards)
        top_header.addWidget(self.sort_combo)

        self.btn_refresh = QPushButton("Refresh")
        self.btn_refresh.setCursor(Qt.PointingHandCursor)
        self.btn_refresh.setFixedHeight(32)
        self.btn_refresh.setStyleSheet(ACCENT_BUTTON_QSS)
        self.btn_refresh.clicked.connect(self.refresh_cloud_data)
        top_header.addWidget(self.btn_refresh)
        master_layout.addLayout(top_header)

        self.main_tabs = QTabWidget()
        self.main_tabs.setStyleSheet(SETTINGS_TABS_QSS)
        master_layout.addWidget(self.main_tabs, stretch=1)

        self.presets_grid_layout = self._build_grid_tab("Presets")
        self.custom_grid_layout = self._build_grid_tab("Custom Effects")
        self.init_upload_tab()

        self.cloud_data = {}
        self.refresh_cloud_data()

    def _build_grid_tab(self, tab_title: str) -> QGridLayout:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(14, 14, 14, 14)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        container.setStyleSheet("background: transparent;")
        grid = QGridLayout(container)
        grid.setContentsMargins(0, 0, 6, 0)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(12)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        scroll.setWidget(container)
        layout.addWidget(scroll)

        self.main_tabs.addTab(tab, tab_title)
        return grid

    def init_upload_tab(self):
        tab = QWidget()
        outer = QVBoxLayout(tab)
        outer.setContentsMargins(20, 20, 20, 20)
        outer.setSpacing(14)

        card = SurfaceCard(radius=12.0)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(14)

        eyebrow = QLabel("PUBLISH CREATION")
        eyebrow.setStyleSheet(
            "color: #6E6E7D; font-size: 10px; font-weight: 700; letter-spacing: 1.2px;"
        )
        layout.addWidget(eyebrow)

        header = QLabel("Share a Preset or Custom Effect with the Community")
        header.setStyleSheet("font-size: 15px; font-weight: 700; color: #F4F4F6;")
        layout.addWidget(header)

        lbl_css = "color: #9494A3; font-size: 12px; font-weight: 600;"
        form_grid = QGridLayout()
        form_grid.setHorizontalSpacing(16)
        form_grid.setVerticalSpacing(12)

        lbl1 = QLabel("Creation Type")
        lbl1.setStyleSheet(lbl_css)
        form_grid.addWidget(lbl1, 0, 0)
        self.upload_type_combo = QComboBox()
        self.upload_type_combo.addItems(["Preset", "Custom Effect"])
        self.upload_type_combo.setFixedHeight(32)
        self.upload_type_combo.setStyleSheet(COMBO_QSS)
        self.upload_type_combo.currentTextChanged.connect(self.on_upload_type_changed)
        form_grid.addWidget(self.upload_type_combo, 0, 1)

        lbl2 = QLabel("Item to Share")
        lbl2.setStyleSheet(lbl_css)
        form_grid.addWidget(lbl2, 1, 0, Qt.AlignTop)
        item_col = QVBoxLayout()
        item_col.setSpacing(4)
        self.item_select_combo = QComboBox()
        self.item_select_combo.setFixedHeight(32)
        self.item_select_combo.setStyleSheet(COMBO_QSS)
        item_col.addWidget(self.item_select_combo)
        self.upload_scope_hint = QLabel(
            "Built-in effects only. Share Custom Sequence effects using Creation Type → Custom Effect."
        )
        self.upload_scope_hint.setStyleSheet("color: #6E6E7D; font-size: 11px;")
        item_col.addWidget(self.upload_scope_hint)
        form_grid.addLayout(item_col, 1, 1)

        lbl3 = QLabel("Author Name (max 20)")
        lbl3.setStyleSheet(lbl_css)
        form_grid.addWidget(lbl3, 2, 0, Qt.AlignTop)
        author_box = QVBoxLayout()
        author_box.setSpacing(4)
        self.author_input = QLineEdit()
        self.author_input.setMaxLength(20)
        self.author_input.setFixedHeight(32)
        self.author_counter_lbl = QLabel("0/20")
        self.author_counter_lbl.setStyleSheet("color: #6E6E7D; font-size: 11px;")
        self.author_input.textChanged.connect(
            lambda t: self.author_counter_lbl.setText(f"{len(t)}/20")
        )
        author_box.addWidget(self.author_input)
        author_box.addWidget(self.author_counter_lbl, alignment=Qt.AlignRight)
        self.author_input.setPlaceholderText("Enter author name...")
        form_grid.addLayout(author_box, 2, 1)

        lbl4 = QLabel("Description (max 50)")
        lbl4.setStyleSheet(lbl_css)
        form_grid.addWidget(lbl4, 3, 0, Qt.AlignTop)
        desc_box_layout = QVBoxLayout()
        desc_box_layout.setSpacing(4)
        self.desc_input = QTextEdit()
        self.desc_input.setMaximumHeight(82)
        self.desc_counter_lbl = QLabel("0/50")
        self.desc_counter_lbl.setStyleSheet("color: #6E6E7D; font-size: 11px;")
        self.desc_input.textChanged.connect(self.on_desc_changed)
        desc_box_layout.addWidget(self.desc_input)
        desc_box_layout.addWidget(self.desc_counter_lbl, alignment=Qt.AlignRight)
        form_grid.addLayout(desc_box_layout, 3, 1)

        form_grid.setColumnStretch(1, 1)
        layout.addLayout(form_grid)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        self.btn_upload = QPushButton("Upload to Marketplace")
        self.btn_upload.setCursor(Qt.PointingHandCursor)
        self.btn_upload.setFixedHeight(36)
        self.btn_upload.setStyleSheet(
            "QPushButton { background: #00E5FF; color: #09090B; font-weight: 700; border: none; border-radius: 8px; padding: 0 20px; font-size: 13px; }"
            "QPushButton:hover { background: #33EBFF; }"
            "QPushButton:disabled { background: #1A1A21; color: #52525E; }"
        )
        self.btn_upload.clicked.connect(self.upload_action)
        btn_row.addWidget(self.btn_upload)
        layout.addLayout(btn_row)

        outer.addWidget(card)
        outer.addStretch()
        self.main_tabs.addTab(tab, "Upload Creation")

    def on_desc_changed(self):
        text = self.desc_input.toPlainText()
        if len(text) > 50:
            self.desc_input.blockSignals(True)
            self.desc_input.setPlainText(text[:50])
            cursor = self.desc_input.textCursor()
            cursor.movePosition(cursor.End)
            self.desc_input.setTextCursor(cursor)
            self.desc_input.blockSignals(False)
            text = text[:50]
        self.desc_counter_lbl.setText(f"{len(text)}/50")

    def on_upload_type_changed(self, text):
        self.item_select_combo.clear()
        is_preset = "Preset" in text
        if hasattr(self, "upload_scope_hint"):
            self.upload_scope_hint.setVisible(is_preset)
        if is_preset:
            if self.parent() and hasattr(self.parent(), "presets"):
                for p_name in sorted(self.parent().presets.keys()):
                    if _is_builtin_preset(self.parent().presets.get(p_name)):
                        self.item_select_combo.addItem(p_name)
        else:
            try:
                from core.custom_effects_io import list_custom_effects

                effects = list_custom_effects()
                for eff in effects:
                    e_name = eff.get("name", "Untitled")
                    self.item_select_combo.addItem(e_name, eff)
            except Exception as e:
                print(f"Error loading custom effects into upload combo: {e}")

    def _local_installed_sets(self):
        preset_names = set()
        custom_names = set()
        parent_app = self.parent()
        if parent_app and hasattr(parent_app, "presets") and isinstance(parent_app.presets, dict):
            preset_names = {str(k).strip().lower() for k in parent_app.presets.keys()}
        try:
            from core.custom_effects_io import list_custom_effects
            custom_names = {str(e.get("name", "")).strip().lower() for e in list_custom_effects()}
        except Exception:
            pass
        return preset_names, custom_names

    def refresh_cloud_data(self):
        if getattr(self, "fetch_worker", None) and self.fetch_worker.isRunning():
            return
        self.on_upload_type_changed(self.upload_type_combo.currentText())
        self._clear_layout(self.presets_grid_layout)
        self._clear_layout(self.custom_grid_layout)

        self._show_status_message(self.presets_grid_layout, "Loading community presets...", "#9494A3")
        self._show_status_message(self.custom_grid_layout, "Loading community custom effects...", "#9494A3")
        self.btn_refresh.setEnabled(False)

        self.fetch_worker = FetchCloudWorker()
        self.fetch_worker.data_fetched.connect(self.on_fetch_success)
        self.fetch_worker.error.connect(self.on_fetch_error)
        self.fetch_worker.start()

    def _clear_layout(self, layout):
        for r in range(layout.rowCount()):
            layout.setRowStretch(r, 0)
        while layout.count():
            child = layout.takeAt(0)
            w = child.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

    def _show_status_message(self, grid: QGridLayout, message: str, color: str = "#6E6E7D", show_clear: bool = False):
        box = QWidget()
        box.setStyleSheet("background: transparent;")
        vb = QVBoxLayout(box)
        vb.setContentsMargins(0, 48, 0, 20)
        vb.setSpacing(10)
        vb.setAlignment(Qt.AlignCenter)

        lbl = QLabel(message)
        lbl.setAlignment(Qt.AlignCenter)
        lbl.setStyleSheet(f"color: {color}; font-size: 13px; font-weight: 500;")
        vb.addWidget(lbl)

        if show_clear:
            btn_clear = QPushButton("Clear Search")
            btn_clear.setCursor(Qt.PointingHandCursor)
            btn_clear.setFixedHeight(28)
            btn_clear.setStyleSheet(ACCENT_BUTTON_QSS)
            btn_clear.clicked.connect(lambda: self.search_input.clear())
            vb.addWidget(btn_clear, alignment=Qt.AlignCenter)

        grid.addWidget(box, 0, 0, 1, 2)
        grid.setRowStretch(1, 1)

    def _render_filtered_cards(self, _text=""):
        self._clear_layout(self.presets_grid_layout)
        self._clear_layout(self.custom_grid_layout)

        if not self.cloud_data:
            self.main_tabs.setTabText(0, "Presets (0)")
            self.main_tabs.setTabText(1, "Custom Effects (0)")
            self._show_status_message(self.presets_grid_layout, "No presets found in the community feed.")
            self._show_status_message(self.custom_grid_layout, "No custom effects found in the community feed.")
            return

        query = self.search_input.text().strip().lower() if hasattr(self, "search_input") else ""
        sort_mode = self.sort_combo.currentText() if hasattr(self, "sort_combo") else "Default"
        installed_presets, installed_custom = self._local_installed_sets()

        preset_entries = []
        custom_entries = []
        seen_keys = set()

        for key, item in self.cloud_data.items():
            if not isinstance(item, dict):
                continue
            item_name = str(item.get("preset_name", "")).strip()
            author = str(item.get("author", "")).strip()
            is_custom = "custom_effect_data" in item
            dedup_id = (item_name.lower(), author.lower(), is_custom)
            if dedup_id in seen_keys:
                continue
            seen_keys.add(dedup_id)

            meta_text = _format_item_meta(item)
            if query:
                haystack = f"{item_name} {author} {item.get('description', '')} {meta_text}".lower()
                if query not in haystack:
                    continue

            if is_custom:
                custom_entries.append((key, item))
            else:
                preset_entries.append((key, item))

        if sort_mode == "Name (A–Z)":
            key_fn = lambda pair: str(pair[1].get("preset_name", "")).lower()
            preset_entries.sort(key=key_fn)
            custom_entries.sort(key=key_fn)
        elif sort_mode == "Name (Z–A)":
            key_fn = lambda pair: str(pair[1].get("preset_name", "")).lower()
            preset_entries.sort(key=key_fn, reverse=True)
            custom_entries.sort(key=key_fn, reverse=True)
        elif sort_mode == "Author (A–Z)":
            key_fn = lambda pair: (str(pair[1].get("author", "")).lower(), str(pair[1].get("preset_name", "")).lower())
            preset_entries.sort(key=key_fn)
            custom_entries.sort(key=key_fn)

        self.main_tabs.setTabText(0, f"Presets ({len(preset_entries)})")
        self.main_tabs.setTabText(1, f"Custom Effects ({len(custom_entries)})")

        self._populate_grid(
            self.presets_grid_layout,
            preset_entries,
            installed_presets,
            f"No presets match '{query}'." if query else "No presets found in the community feed.",
            is_search=bool(query),
        )
        self._populate_grid(
            self.custom_grid_layout,
            custom_entries,
            installed_custom,
            f"No custom effects match '{query}'." if query else "No custom effects found in the community feed.",
            is_search=bool(query),
        )

    def _populate_grid(self, grid: QGridLayout, entries, installed_set: set, empty_msg: str, is_search: bool):
        if not entries:
            self._show_status_message(grid, empty_msg, show_clear=is_search)
            return

        for idx, (key, item) in enumerate(entries):
            name_low = str(item.get("preset_name", "")).strip().lower()
            is_installed = name_low in installed_set
            card = MarketplaceItemCard(
                key,
                item,
                self.open_item_detail,
                on_download_callback=self.quick_download_card,
                is_installed=is_installed,
            )
            row, col = divmod(idx, 2)
            grid.addWidget(card, row, col)

        last_row = (len(entries) - 1) // 2 + 1
        grid.setRowStretch(last_row, 1)

    def quick_download_card(self, key, item_data):
        ok, final_name, kind_label = _install_item_to_library(self.parent(), item_data)
        if ok:
            self._render_filtered_cards()
            QMessageBox.information(
                self,
                "Downloaded",
                f"{kind_label} '{final_name}' downloaded to your local library!",
            )

    def on_fetch_success(self, data):
        self.btn_refresh.setEnabled(True)
        self.cloud_data = data or {}
        self._render_filtered_cards()

    def on_fetch_error(self, err_msg):
        self.btn_refresh.setEnabled(True)
        self._clear_layout(self.presets_grid_layout)
        self._show_status_message(self.presets_grid_layout, f"Error loading presets: {err_msg}", "#F87171")
        self._clear_layout(self.custom_grid_layout)
        self._show_status_message(self.custom_grid_layout, f"Error loading custom effects: {err_msg}", "#F87171")

    def open_item_detail(self, key, item_data):
        dlg = EffectDetailDialog(
            key, item_data, parent_app=self.parent(), marketplace_dialog=self
        )
        dlg.exec()
        self._render_filtered_cards()

    def upload_action(self):
        type_str = self.upload_type_combo.currentText().strip()
        selected_item_name = self.item_select_combo.currentText().strip()
        author_name = self.author_input.text().strip() or "Community Member"
        description = self.desc_input.toPlainText().strip()

        if not selected_item_name:
            msg = (
                "No built-in presets available to share.\n"
                "Presets created from Custom Effects cannot be uploaded as Presets—use Creation Type → Custom Effect instead."
                if "Preset" in type_str
                else "Please select a local item from the dropdown to share."
            )
            QMessageBox.warning(self, "No Selection", msg)
            return

        payload = {
            "preset_name": selected_item_name,
            "author": author_name,
            "description": description,
            "type": "custom_effect" if type_str == "Custom Effect" else "preset",
        }

        if type_str == "Preset":
            if (
                not self.parent()
                or not hasattr(self.parent(), "presets")
                or selected_item_name not in self.parent().presets
            ):
                QMessageBox.critical(
                    self, "Error", "Selected preset data not found in local library."
                )
                return
            preset_settings = self.parent().presets[selected_item_name]
            if not _is_builtin_preset(preset_settings):
                QMessageBox.warning(
                    self,
                    "Built-in Effects Only",
                    "Presets created from Custom Effects cannot be shared as Presets.\n"
                    "Please share the custom sequence under Creation Type → Custom Effect.",
                )
                return
            payload["settings"] = preset_settings
        else:
            eff_data = self.item_select_combo.currentData()
            if not eff_data:
                QMessageBox.critical(
                    self,
                    "Error",
                    "Selected custom effect data could not be retrieved.",
                )
                return
            payload["custom_effect_data"] = eff_data

        if len(json.dumps(payload).encode("utf-8")) > 256 * 1024:
            QMessageBox.critical(
                self,
                "Error",
                "Payload exceeds 256KB limit. Too many frames in custom effect.",
            )
            return

        if getattr(self, "upload_worker", None) and self.upload_worker.isRunning():
            return

        self.btn_upload.setEnabled(False)
        self.btn_upload.setText("Uploading...")
        self.upload_worker = UploadCloudWorker(payload)
        self.upload_worker.upload_success.connect(self._on_upload_success)
        self.upload_worker.error.connect(self._on_upload_error)
        self.upload_worker.start()

    def _on_upload_success(self):
        self.btn_upload.setEnabled(True)
        self.btn_upload.setText("Upload to Marketplace")
        self.desc_input.clear()
        selected = self.item_select_combo.currentText().strip()
        QMessageBox.information(
            self,
            "Uploaded",
            f"Creation '{selected}' successfully shared with the community!",
        )
        self.refresh_cloud_data()
        self.main_tabs.setCurrentIndex(
            1 if self.upload_type_combo.currentText().strip() == "Custom Effect" else 0
        )

    def _on_upload_error(self, err):
        self.btn_upload.setEnabled(True)
        self.btn_upload.setText("Upload to Marketplace")
        QMessageBox.critical(self, "Upload Error", f"Failed to upload creation:\n{err}")

    def closeEvent(self, event):
        if getattr(self, "fetch_worker", None) and self.fetch_worker.isRunning():
            self.fetch_worker.blockSignals(True)
            self.fetch_worker.wait(1000)
        if getattr(self, "upload_worker", None) and self.upload_worker.isRunning():
            self.upload_worker.blockSignals(True)
            self.upload_worker.wait(1000)
        super().closeEvent(event)


# Compatibility alias for any legacy imports
CloudHubDialog = MarketplaceDialog
