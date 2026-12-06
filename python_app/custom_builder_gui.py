# GUI components separated from main.py
import os
import sys
from PySide6.QtCore import (
    Qt,
    QTimer,
    QPropertyAnimation,
    QEasingCurve,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QPainter,
    QPen,
    QMovie,
    QPixmap,
    QKeySequence,
)
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QComboBox,
    QPushButton,
    QApplication,
    QDialog,
    QScrollArea,
    QLineEdit,
    QSpinBox,
    QGridLayout,
    QFrame,
    QSizePolicy,
    QPlainTextEdit,
    QFileDialog,
    QMessageBox,
    QColorDialog,
)

from ui.theme import (
    APP_STYLESHEET,
    COMBO_QSS,
    ACCENT_BUTTON_QSS,
    DANGER_BUTTON_QSS,
    enable_dark_titlebar,
    lock_fixed_dialog,
)
from ui.widgets import AnimatedSlider, SurfaceCard


def _normalize_hotkey_key_name(key_name, shift_active=False):
    if not key_name:
        return ""
    key_name = str(key_name).lower().strip()
    if shift_active:
        # Map shift-modified symbols back to their base number keys for consistency
        shift_map = {
            "!": "1",
            "@": "2",
            "#": "3",
            "£": "3",
            "$": "4",
            "₹": "4",
            "€": "4",
            "%": "5",
            "^": "6",
            "&": "7",
            "*": "8",
            "(": "9",
            ")": "0",
            "_": "-",
            "+": "=",
            "{": "[",
            "}": "]",
            ":": ";",
            '"': "'",
            "<": ",",
            ">": ".",
            "?": "/",
        }
        key_name = shift_map.get(key_name, key_name)
    return key_name


class FadeDialog(QDialog):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        lock_fixed_dialog(self)

    def showEvent(self, event):
        super().showEvent(event)
        enable_dark_titlebar(self)
        self.setWindowOpacity(0.0)
        self.fade_in = QPropertyAnimation(self, b"windowOpacity")
        self.fade_in.setDuration(220)
        self.fade_in.setStartValue(0.0)
        self.fade_in.setEndValue(1.0)
        self.fade_in.setEasingCurve(QEasingCurve.OutCubic)
        self.fade_in.start()

    def closeEvent(self, event):
        if not getattr(self, "_closing", False):
            self._closing = True
            event.ignore()
            self.fade_out = QPropertyAnimation(self, b"windowOpacity")
            self.fade_out.setDuration(130)
            self.fade_out.setStartValue(1.0)
            self.fade_out.setEndValue(0.0)
            self.fade_out.finished.connect(self._finish_close)
            self.fade_out.start()
        else:
            self._closing = False
            event.accept()

    def _finish_close(self):
        self.close()


class AnimatedInfoIcon(QLabel):
    def __init__(self, tooltip_text, parent=None):
        super().__init__("ⓘ", parent)
        self.setToolTip(tooltip_text)
        self.setCursor(Qt.PointingHandCursor)

        self.anim = QVariantAnimation(self)
        self.anim.setDuration(150)
        self.anim.valueChanged.connect(self._on_color_change)
        self._on_color_change(QColor(138, 138, 152, 160))

    def _on_color_change(self, color):
        self.setStyleSheet(f"color: {color.name(QColor.HexArgb)}; font-size: 13px; font-weight: bold;")

    def enterEvent(self, event):
        self.anim.stop()
        self.anim.setStartValue(QColor(138, 138, 152, 160))
        self.anim.setEndValue(QColor(0, 229, 255, 255))
        self.anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.anim.stop()
        self.anim.setStartValue(QColor(0, 229, 255, 255))
        self.anim.setEndValue(QColor(138, 138, 152, 160))
        self.anim.start()
        super().leaveEvent(event)


class GlowButton(QPushButton):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setCursor(Qt.PointingHandCursor)


class LogsDialog(FadeDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Application Logs")
        lock_fixed_dialog(self, 700, 420, window_mode=True)
        self.setStyleSheet(APP_STYLESHEET)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setStyleSheet(
            "background-color: #131318; color: #D4D4DC; border: 1px solid #22222B; "
            "border-radius: 10px; padding: 10px; font-family: 'Consolas', 'Courier New', monospace; font-size: 12px;"
        )
        layout.addWidget(self.log_view)
        button_layout = QHBoxLayout()
        button_layout.setSpacing(8)
        self.btn_clear = QPushButton("Clear")
        self.btn_clear.setCursor(Qt.PointingHandCursor)
        self.btn_copy = QPushButton("Copy All")
        self.btn_copy.setCursor(Qt.PointingHandCursor)
        self.btn_copy.setStyleSheet(ACCENT_BUTTON_QSS)
        self.btn_close = QPushButton("Close")
        self.btn_close.setCursor(Qt.PointingHandCursor)
        self.btn_clear.clicked.connect(self.clear_logs)
        self.btn_copy.clicked.connect(self.copy_logs)
        self.btn_close.clicked.connect(self.close)
        button_layout.addStretch()
        button_layout.addWidget(self.btn_clear)
        button_layout.addWidget(self.btn_copy)
        button_layout.addWidget(self.btn_close)
        layout.addLayout(button_layout)
        self.update_timer = QTimer(self)
        self.update_timer.timeout.connect(self.refresh)
        self.update_timer.start(500)
        self.last_text_length = 0  # Track text length to avoid redundant updates

    def refresh(self):
        try:
            text = ""
            if hasattr(sys.stdout, "get_text") and hasattr(sys.stderr, "get_text"):
                text = sys.stdout.get_text() + sys.stderr.get_text()
            # Only update if text actually grew (avoid full replacement on every tick)
            if len(text) > self.last_text_length:
                # Instead of full replacement, append new content
                old_text = self.log_view.toPlainText()
                if old_text != text:
                    self.log_view.setPlainText(text)
                    self.last_text_length = len(text)
            self.log_view.verticalScrollBar().setValue(
                self.log_view.verticalScrollBar().maximum()
            )
        except Exception:
            pass

    def clear_logs(self):
        try:
            if hasattr(sys.stdout, "clear"): sys.stdout.clear()
            if hasattr(sys.stderr, "clear"): sys.stderr.clear()
            self.last_text_length = 0
            self.log_view.clear()
        except Exception:
            pass

    def copy_logs(self):
        try:
            clipboard = QApplication.clipboard()
            clipboard.setText(self.log_view.toPlainText())
        except Exception:
            pass



class KeyboardPreviewWidget(QWidget):
    def __init__(self, parent_app, parent=None):
        super().__init__(parent)
        self.parent_app = parent_app
        self.last_colors = None  # Track last color state to avoid unnecessary repaints
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        self.zone_widgets = []
        for _ in range(4):
            w = QFrame()
            w.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
            w.setMinimumHeight(64)
            w.setStyleSheet(
                "background-color: black; border-radius: 8px; border: 1px solid rgba(255,255,255,0.12);"
            )
            layout.addWidget(w)
            self.zone_widgets.append(w)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_colors)
        self.timer.start(50)

    def update_colors(self):
        try:
            colors = None
            if hasattr(self.parent_app, "effect_manager"):
                with self.parent_app.effect_manager._lock:
                    colors = list(self.parent_app.effect_manager.current_colors)
            else:
                colors = getattr(self.parent_app, "custom_colors", [0] * 12)
                
            # Only update if colors changed to avoid expensive CSS recalculation
            if colors and colors != self.last_colors and len(colors) >= 12:
                self.last_colors = colors[:]  # Store copy
                for i in range(4):
                    r = max(0, min(255, int(colors[i * 3])))
                    g = max(0, min(255, int(colors[i * 3 + 1])))
                    b = max(0, min(255, int(colors[i * 3 + 2])))
                    self.zone_widgets[i].setStyleSheet(
                        f"background-color: rgb({r},{g},{b}); border-radius: 8px; border: 1px solid rgba(255,255,255,0.12);"
                    )
        except Exception:
            pass




class HotkeyDialog(FadeDialog):
    def __init__(self, parent_app, existing_key=None, existing_data=None):
        super().__init__(parent_app)
        self.parent_app = parent_app
        self.existing_key = existing_key
        self.setWindowTitle("Edit Hotkey" if existing_key else "Add Hotkey")
        self.setFixedWidth(400)
        self.setStyleSheet(APP_STYLESHEET)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        # Header
        title = QLabel("Hotkey Configuration")
        title.setStyleSheet(
            "font-size: 17px; font-weight: 700; color: #F4F4F6; margin-bottom: 4px;"
        )
        layout.addWidget(title)

        # Key Combination
        layout.addWidget(
            QLabel(
                "KEY COMBINATION",
                styleSheet="color: #6E6E7D; font-size: 10px; font-weight: 700; letter-spacing: 1px;",
            )
        )
        self.recorder = HotkeyRecorderButton(existing_key)
        self.recorder.setFixedHeight(36)
        self.recorder.setToolTip("Recommended: Ctrl+Shift+1 to Ctrl+Shift+9")
        layout.addWidget(self.recorder)
        layout.addWidget(
            QLabel(
                "Tip: Click and press your key combo (e.g., Ctrl+Shift+A)",
                styleSheet="color: #6E6E7D; font-size: 11px;",
            )
        )

        # Action Type
        layout.addWidget(
            QLabel(
                "TRIGGER ACTION",
                styleSheet="color: #6E6E7D; font-size: 10px; font-weight: 700; letter-spacing: 1px;",
            )
        )
        self.type_combo = QComboBox()
        self.type_combo.addItems(["Mode", "Preset"])
        self.type_combo.setFixedHeight(35)
        self.type_combo.setStyleSheet(COMBO_QSS)
        self.type_combo.currentTextChanged.connect(self.populate_targets)
        layout.addWidget(self.type_combo)

        # Action Target
        layout.addWidget(
            QLabel(
                "ACTION TARGET",
                styleSheet="color: #6E6E7D; font-size: 10px; font-weight: 700; letter-spacing: 1px;",
            )
        )
        self.target_combo = QComboBox()
        self.target_combo.setFixedHeight(35)
        self.target_combo.setStyleSheet(COMBO_QSS)
        layout.addWidget(self.target_combo)

        # Spacer
        layout.addSpacing(8)

        # Buttons
        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        self.btn_cancel = GlowButton("Cancel")
        self.btn_cancel.setFixedHeight(35)
        self.btn_cancel.clicked.connect(self.reject)

        self.btn_save = GlowButton("Save Binding")
        self.btn_save.setFixedHeight(35)
        self.btn_save.clicked.connect(self.on_save)
        self.btn_save.setStyleSheet(
            "QPushButton { background: #00E5FF; color: #09090B; font-weight: 700; border: none; border-radius: 8px; } "
            "QPushButton:hover { background: #33EBFF; }"
        )

        btn_row.addWidget(self.btn_cancel, 1)
        btn_row.addWidget(self.btn_save, 2)
        layout.addLayout(btn_row)

        self.recorder.recording_state_changed.connect(self._toggle_global_listener)

        # Initialize
        if existing_data:
            self.type_combo.setCurrentText(existing_data.get("type", "Mode").title())
            self.populate_targets(existing_data.get("type", "Mode").title())
            self.target_combo.setCurrentText(existing_data.get("target", ""))
        else:
            self.populate_targets("Mode")
        self.setFixedSize(400, self.sizeHint().height())

    def _toggle_global_listener(self, is_recording):
        if hasattr(self.parent_app, "hotkey_listener"):
            self.parent_app.hotkey_listener.set_paused(is_recording)

    def populate_targets(self, h_type):
        self.target_combo.clear()
        if h_type == "Mode":
            hardware = getattr(self.parent_app, "HARDWARE_MODES", [])
            software = getattr(self.parent_app, "SOFTWARE_MODES", [])
            self.target_combo.addItems(hardware + software)
        else:
            self.target_combo.addItems(
                list(getattr(self.parent_app, "presets", {}).keys())
            )

        has_targets = self.target_combo.count() > 0
        self.target_combo.setEnabled(has_targets)
        self.btn_save.setEnabled(has_targets)

    def on_save(self):
        key = self.recorder.key_combination
        if not key or key == "Click to record...":
            QMessageBox.warning(
                self, "Invalid Key", "Please record a key combination first."
            )
            return

        h_type = self.type_combo.currentText().lower()
        target = self.target_combo.currentText()

        is_valid, err = self.parent_app.validate_hotkey_combo(key)
        if not is_valid:
            QMessageBox.warning(self, "Invalid Hotkey", err)
            return

        # Reserved warnings
        warnings = self.parent_app.get_reserved_hotkey_warnings(key)
        if warnings:
            warn_msg = (
                "The following potential conflicts were detected:\n\n"
                + "\n".join(warnings)
                + "\n\nSave anyway?"
            )
            res = QMessageBox.warning(
                self,
                "System Shortcut Conflict",
                warn_msg,
                QMessageBox.Yes | QMessageBox.No,
            )
            if res == QMessageBox.No:
                return

        # Check for conflict if it's a NEW key or changed from existing
        if key != self.existing_key and key in self.parent_app.hotkeys:
            existing = self.parent_app.hotkeys[key]
            QMessageBox.warning(
                self,
                "Conflict",
                f"'{key}' is already assigned to [{existing['type'].title()}] {existing['target']}.",
            )
            return

        # Successful validation
        self.result_data = (key, h_type, target)
        self.accept()

    def get_data(self):
        return getattr(self, "result_data", None)


class HotkeyRecorderButton(QPushButton):
    recording_state_changed = Signal(bool)

    _IDLE_CSS = (
        "QPushButton { background-color: #18181F; color: #F4F4F6; border: 1px solid #282833; border-radius: 8px; padding: 5px; font-weight: 600; }"
        "QPushButton:hover { background-color: #21212A; border-color: #383846; }"
        "QWidget:focus { border: 1px solid #00E5FF; }"
    )
    _REC_CSS = (
        "QPushButton { background-color: #13252C; color: #00E5FF; border: 1px solid #00E5FF; border-radius: 8px; padding: 5px; font-weight: 600; }"
    )

    def __init__(self, key_combination="", parent=None):
        super().__init__(parent)
        self.key_combination = key_combination or "Click to record..."
        self.setText(self.key_combination)
        self.recording = False
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet(self._IDLE_CSS)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.recording = True
            self.recording_state_changed.emit(True)
            self.setText("Recording... (Press keys)")
            self.setStyleSheet(self._REC_CSS)
            self.setFocus()
            event.accept()
        else:
            super().mousePressEvent(event)

    def keyPressEvent(self, event):
        if self.recording:
            if event.key() in (
                Qt.Key_Shift,
                Qt.Key_Control,
                Qt.Key_Meta,
                Qt.Key_Alt,
                Qt.Key_AltGr,
            ):
                return
            modifiers = event.modifiers()
            parts = []
            if modifiers & Qt.ControlModifier:
                parts.append("ctrl")
            if modifiers & Qt.AltModifier:
                parts.append("alt")
            if modifiers & Qt.ShiftModifier:
                parts.append("shift")
            if modifiers & Qt.MetaModifier:
                parts.append("win")

            # Get the key name from Qt
            key_name = QKeySequence(event.key()).toString()
            key_name = _normalize_hotkey_key_name(
                key_name, bool(modifiers & Qt.ShiftModifier)
            )

            if key_name:
                parts.append(key_name)
                combo = "+".join(parts)
            else:
                combo = ""

            self.key_combination = combo
            self.setText(combo if combo else "Click to record...")
            self.recording = False
            self.recording_state_changed.emit(False)
            self.setStyleSheet(self._IDLE_CSS)
            self.clearFocus()
            event.accept()
        else:
            super().keyPressEvent(event)

    def focusOutEvent(self, event):
        if self.recording:
            self.recording = False
            self.recording_state_changed.emit(False)
            self.setText(self.key_combination or "Click to record...")
            self.setStyleSheet(self._IDLE_CSS)
        super().focusOutEvent(event)




class GifSplashScreen(QWidget):
    def __init__(self, gif_path, main_window):
        super().__init__()
        self.main_window = main_window
        self._fade_done = False
        
        # Transparent, frameless window
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.SplashScreen)
        self.setAttribute(Qt.WA_TranslucentBackground)
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        
        self.label = QLabel()
        self.label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.label)
        
        # Load GIF
        self.movie = QMovie(gif_path)
        self.movie.setSpeed(150)  # Make animation 50% faster
        # Lock splash screen to the exact fixed ratio of the main app window
        self.setFixedSize(700, 400)
        
        # Connect frame change to detect when it ends and render smoothly
        self.movie.frameChanged.connect(self.check_frame)
        self.movie.start()

    def check_frame(self, frameNumber):
        # Smoothly scale the current frame to fix pixelation
        img = self.movie.currentImage()
        scaled_img = img.scaled(self.size(), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        self.label.setPixmap(QPixmap.fromImage(scaled_img))
        
        # Stop at the very last frame
        if self.movie.frameCount() > 0 and frameNumber >= self.movie.frameCount() - 1:
            self.movie.stop()
            self.fade_out()
            
    def fade_out(self):
        self.animation = QPropertyAnimation(self, b"windowOpacity")
        self.animation.setDuration(300)  # 300ms fade out (faster)
        self.animation.setStartValue(1.0)
        self.animation.setEndValue(0.0)
        self.animation.finished.connect(self.on_fade_finished)
        self.animation.start()

    def set_main_window(self, main_window):
        """Attach the main window safely, showing it immediately if splash already finished."""
        self.main_window = main_window
        if self._fade_done and self.main_window is not None:
            self.main_window.show()
            self.deleteLater()

    def on_fade_finished(self):
        self._fade_done = True
        if hasattr(self, "movie") and self.movie:
            self.movie.stop()
            self.movie.deleteLater()
            self.movie = None
        if hasattr(self, "label") and self.label:
            self.label.clear()
        self.close()
        if self.main_window is not None:
            self.main_window.show()
            self.deleteLater()

class _ZoneSwatch(QWidget):
    """Antialiased rounded swatch dot/square for sequence frame preview cards."""

    def __init__(self, rgb, parent=None):
        super().__init__(parent)
        self._color = QColor(rgb[0], rgb[1], rgb[2])
        self.setFixedSize(13, 13)

    def set_rgb(self, rgb):
        self._color = QColor(rgb[0], rgb[1], rgb[2])
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(QColor(255, 255, 255, 75), 1.0))
        painter.setBrush(self._color)
        painter.drawRoundedRect(0.5, 0.5, self.width() - 1.0, self.height() - 1.0, 3.5, 3.5)


class FrameCardWidget(SurfaceCard):
    """Minimalist antialiased frame card for vertical sequence timeline."""

    def __init__(self, index, frame_data, is_selected, on_click_callback, is_last=False, parent=None):
        super().__init__(
            parent,
            radius=9.0,
            bg_color="#16161C",
            border_color="#24242E",
            hover_bg_color="#1D1D25",
            hover_border_color="#353545",
            hover_enabled=True,
        )
        self.index = index
        self.on_click_callback = on_click_callback
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(44)

        self.set_selected(is_selected)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 6, 12, 6)
        layout.setSpacing(8)

        lbl = QLabel(f"Frame {index + 1}")
        lbl.setStyleSheet("font-weight: 600; color: #F4F4F6; font-size: 12px; border: none; background: transparent;")
        layout.addWidget(lbl)

        # 4 Zone Color previews
        swatch_layout = QHBoxLayout()
        swatch_layout.setSpacing(4)
        zones = frame_data.get("zones", [[0, 0, 0] for _ in range(4)])
        self._swatches = []
        for z in range(4):
            z_rgb = zones[z] if z < len(zones) else [0, 0, 0]
            sw = _ZoneSwatch(z_rgb)
            swatch_layout.addWidget(sw)
            self._swatches.append(sw)
        layout.addLayout(swatch_layout)

        layout.addStretch()

        self.info_lbl = QLabel()
        self.info_lbl.setStyleSheet("color: #9494A3; font-size: 11px; font-weight: 500; border: none; background: transparent;")
        layout.addWidget(self.info_lbl)
        self._apply_meta(frame_data, is_last)

    def _apply_meta(self, frame_data, is_last):
        hold_ms = int(round(float(frame_data.get("hold_ms", 600) or 600)))
        t_raw = str(frame_data.get("transition_style", "smooth")).lower()
        t_label = "Quick" if t_raw == "quick" else "Smooth"
        loop_badge = " ↻" if is_last else ""
        self.info_lbl.setText(f"{hold_ms}ms · {t_label}{loop_badge}")
        if is_last:
            self.setToolTip(
                f"Frame {self.index + 1} (Last frame): its style ({t_label}) decides whether the loop wraps smoothly or snaps quickly back to Frame 1."
            )
        else:
            self.setToolTip(f"Click to select and inspect Frame {self.index + 1} in the timeline sequence.")

    def update_card(self, frame_data, is_selected, is_last=False):
        self.set_selected(is_selected)
        zones = frame_data.get("zones", [[0, 0, 0] for _ in range(4)])
        for z in range(4):
            z_rgb = zones[z] if z < len(zones) else [0, 0, 0]
            if z < len(self._swatches):
                self._swatches[z].set_rgb(z_rgb)

        self._apply_meta(frame_data, is_last)

    def set_selected(self, is_selected):
        if is_selected:
            self.set_card_style(
                bg_color="#122228",
                border_color="#1D5C6B",
                accent_bar_color="#00E5FF",
                selected=True,
            )
        else:
            self.set_card_style(
                bg_color="#16161C",
                border_color="#24242E",
                accent_bar_color="",
                selected=False,
            )

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.on_click_callback(self.index)
        super().mousePressEvent(event)


class EffectStudioDialog(QDialog):
    """
    Custom Effect Studio & Sequence Designer.
    Minimalist deep-dark workspace matching the main app aesthetic.
    """
    def __init__(self, parent_app=None):
        super().__init__(parent_app)
        self.parent_app = parent_app
        enable_dark_titlebar(self)
        self.setWindowTitle("Effect Builder")
        lock_fixed_dialog(self, 940, 620)

        from core.custom_effects_io import list_custom_effects, save_custom_effect, delete_custom_effect, load_custom_effect_by_name
        self.list_custom_effects = list_custom_effects
        self.save_custom_effect = save_custom_effect
        self.delete_custom_effect = delete_custom_effect
        self.load_custom_effect_by_name = load_custom_effect_by_name

        self.setStyleSheet(APP_STYLESHEET + "\nQDialog { background-color: #09090B; color: #F4F4F6; }\n")

        # Initial clean sequence frames (single hold_ms + transition_style per frame)
        self.frames = [
            {
                "zones": [[0, 229, 255], [0, 180, 255], [140, 0, 255], [255, 50, 90]],
                "hold_ms": 600,
                "transition_style": "smooth",
            }
        ]
        self.selected_frame_idx = 0
        self._preview_paused = False

        # Save previous active mode
        self.previous_mode = None
        self.pre_studio_custom_config = None
        if self.parent_app and hasattr(self.parent_app, "mode_list") and self.parent_app.mode_list.currentItem():
            self.previous_mode = self.parent_app.mode_list.currentItem().text()

        if self.previous_mode == "Custom Sequence" and self.parent_app and hasattr(self.parent_app, "effect_manager"):
            import copy
            self.pre_studio_custom_config = copy.deepcopy(self.parent_app.effect_manager.global_config)
            loaded_frames = self.pre_studio_custom_config.get("frames", [])
            if loaded_frames:
                self.frames = [self._normalize_frame(f) for f in loaded_frames]

        self._update_timer = QTimer(self)
        self._update_timer.setSingleShot(True)
        self._update_timer.setInterval(80)
        self._update_timer.timeout.connect(self._do_live_update_hardware)

        self._build_ui()

        if getattr(self, 'pre_studio_custom_config', None):
            if "speed" in self.pre_studio_custom_config:
                self.default_speed_slider.setValue(self.pre_studio_custom_config["speed"])
            if "brightness" in self.pre_studio_custom_config:
                self.default_bright_slider.setValue(self.pre_studio_custom_config["brightness"])

        self.refresh_saved_effects_combo()
        self._last_loaded_combo_idx = 0
        self.rebuild_frame_list()
        self.load_frame_into_inspector(0)
        self._clean_snapshot = self._current_snapshot()

        # Force physical hardware to software static mode so stream is live
        if self.parent_app:
            if hasattr(self.parent_app, "kb") and self.parent_app.kb:
                try:
                    self.parent_app.kb.set_effect("static")
                except Exception:
                    pass
            if hasattr(self.parent_app, "effect_manager") and self.parent_app.effect_manager:
                self.parent_app.effect_manager.set_effect("Custom Sequence")
                self._do_live_update_hardware()

    @staticmethod
    def _normalize_frame(frame: dict) -> dict:
        """Normalize loaded/imported frame dicts to the unified single-hold-time schema."""
        raw_zones = frame.get("zones", [[0, 0, 0] for _ in range(4)])
        zones = []
        for z in range(4):
            zc = raw_zones[z] if z < len(raw_zones) else [0, 0, 0]
            zones.append([max(0, min(255, int(zc[c]))) if c < len(zc) else 0 for c in range(3)])

        raw_hold = frame.get("hold_ms", 600)
        try:
            hold_ms = int(round(float(raw_hold))) if raw_hold is not None else 600
        except (TypeError, ValueError):
            hold_ms = 600
        if hold_ms <= 0:
            try:
                hold_ms = int(round(float(frame.get("transition_ms", 600))))
            except (TypeError, ValueError):
                hold_ms = 600
        hold_ms = max(50, min(20000, hold_ms))

        style = "quick" if str(frame.get("transition_style", "smooth")).strip().lower() == "quick" else "smooth"
        return {
            "zones": zones,
            "hold_ms": hold_ms,
            "transition_style": style,
        }

    def live_update_hardware(self):
        """Schedules a debounced hardware update to prevent flooding."""
        if hasattr(self, "_update_timer"):
            self._update_timer.start()

    def _do_live_update_hardware(self):
        """Pushes current sequence payload (or paused frame preview) live to hardware."""
        if self.parent_app and hasattr(self.parent_app, "effect_manager") and self.parent_app.effect_manager:
            if len(self.frames) == 0:
                black_sequence = [{
                    "zones": [[0, 0, 0], [0, 0, 0], [0, 0, 0], [0, 0, 0]],
                    "hold_ms": 1000,
                    "transition_style": "quick",
                }]
                self.parent_app.effect_manager.update_config("frames", black_sequence)
                self.parent_app.effect_manager.update_config("speed", 50)
                self.parent_app.effect_manager.update_config("brightness", 0)
            else:
                import copy
                if getattr(self, "_preview_paused", False) and 0 <= self.selected_frame_idx < len(self.frames):
                    preview_frames = [{
                        "zones": copy.deepcopy(self.frames[self.selected_frame_idx]["zones"]),
                        "hold_ms": 1000,
                        "transition_style": "quick",
                    }]
                else:
                    preview_frames = copy.deepcopy(self.frames)
                self.parent_app.effect_manager.update_config("frames", preview_frames)
                self.parent_app.effect_manager.update_config("speed", self.default_speed_slider.value())
                self.parent_app.effect_manager.update_config("brightness", self.default_bright_slider.value())

    def _current_snapshot(self):
        import copy
        name = self.name_input.text().strip() if hasattr(self, "name_input") else ""
        speed = self.default_speed_slider.value() if hasattr(self, "default_speed_slider") else 50
        bright = self.default_bright_slider.value() if hasattr(self, "default_bright_slider") else 100
        return (name, speed, bright, [self._normalize_frame(f) for f in copy.deepcopy(self.frames)])

    def _is_dirty(self) -> bool:
        clean = getattr(self, "_clean_snapshot", None)
        return clean is not None and self._current_snapshot() != clean

    def _confirm_discard_if_dirty(self) -> bool:
        if not self._is_dirty():
            return True
        reply = QMessageBox.question(
            self,
            "Unsaved Changes",
            "You have unsaved changes in Effect Builder. Save before leaving?",
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
            QMessageBox.Save,
        )
        if reply == QMessageBox.Save:
            return bool(self.save_effect_action())
        return reply == QMessageBox.Discard

    def closeEvent(self, event):
        if not getattr(self, "_closing_confirmed", False) and not self._confirm_discard_if_dirty():
            event.ignore()
            return
        if hasattr(self, "_update_timer"):
            self._update_timer.stop()
        self._restore_previous_effect()
        super().closeEvent(event)

    def reject(self):
        if not self._confirm_discard_if_dirty():
            return
        self._closing_confirmed = True
        if hasattr(self, "_update_timer"):
            self._update_timer.stop()
        self._restore_previous_effect()
        super().reject()

    def accept(self):
        if hasattr(self, "_update_timer"):
            self._update_timer.stop()
        self.pre_studio_custom_config = None  # Don't restore if accepted!
        self._restore_previous_effect()
        super().accept()

    def _restore_previous_effect(self):
        if self.parent_app and hasattr(self.parent_app, "effect_manager") and getattr(self, "pre_studio_custom_config", None) is not None:
            if "frames" in self.pre_studio_custom_config:
                self.parent_app.effect_manager.update_config("frames", self.pre_studio_custom_config["frames"])
            if "speed" in self.pre_studio_custom_config:
                self.parent_app.effect_manager.update_config("speed", self.pre_studio_custom_config["speed"])
            if "brightness" in self.pre_studio_custom_config:
                self.parent_app.effect_manager.update_config("brightness", self.pre_studio_custom_config["brightness"])
        if getattr(self, "parent_app", None) and getattr(self, "previous_mode", None):
            try:
                items = self.parent_app.mode_list.findItems(self.previous_mode, Qt.MatchExactly)
                if items and len(items) > 0:
                    self.parent_app.mode_list.setCurrentItem(items[0])
                    if hasattr(self.parent_app, "apply_effect"):
                        self.parent_app.apply_effect()
            except Exception:
                pass

    def _build_ui(self):
        master_layout = QVBoxLayout(self)
        master_layout.setContentsMargins(18, 16, 18, 18)
        master_layout.setSpacing(14)

        # --- Clean Studio Header Bar ---
        top_bar = QHBoxLayout()
        top_bar.setContentsMargins(0, 0, 0, 0)
        top_bar.setSpacing(10)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        studio_title = QLabel("Effect Builder")
        studio_title.setStyleSheet("color: #F4F4F6; font-size: 18px; font-weight: 700;")
        studio_sub = QLabel("Craft custom 4-zone keyframe sequences with live hardware preview.")
        studio_sub.setStyleSheet("color: #9494A3; font-size: 12px;")
        title_col.addWidget(studio_title)
        title_col.addWidget(studio_sub)
        top_bar.addLayout(title_col, stretch=1)

        self.btn_new = QPushButton("New")
        self.btn_new.setCursor(Qt.PointingHandCursor)
        self.btn_new.setFixedHeight(30)
        self.btn_new.setToolTip("Start a clean new custom effect sequence.")
        self.btn_new.clicked.connect(self.new_effect_action)
        top_bar.addWidget(self.btn_new)

        self.btn_import = QPushButton("Import")
        self.btn_import.setCursor(Qt.PointingHandCursor)
        self.btn_import.setFixedHeight(30)
        self.btn_import.setToolTip("Import a custom effect sequence from an external JSON file.")
        self.btn_import.clicked.connect(self.import_json_action)
        top_bar.addWidget(self.btn_import)

        self.btn_export = QPushButton("Export")
        self.btn_export.setCursor(Qt.PointingHandCursor)
        self.btn_export.setFixedHeight(30)
        self.btn_export.setToolTip("Export the current effect sequence as a standalone JSON file.")
        self.btn_export.clicked.connect(self.export_json_action)
        top_bar.addWidget(self.btn_export)

        self.btn_delete = QPushButton("Delete")
        self.btn_delete.setCursor(Qt.PointingHandCursor)
        self.btn_delete.setFixedHeight(30)
        self.btn_delete.setToolTip("Permanently remove the selected custom effect from your library.")
        self.btn_delete.setStyleSheet(DANGER_BUTTON_QSS)
        self.btn_delete.clicked.connect(self.delete_effect_action)
        top_bar.addWidget(self.btn_delete)

        self.btn_save = QPushButton("Save Effect")
        self.btn_save.setCursor(Qt.PointingHandCursor)
        self.btn_save.setFixedHeight(30)
        self.btn_save.setToolTip("Save this complete animation sequence directly to your custom library.")
        self.btn_save.setStyleSheet(
            "QPushButton { background: #00E5FF; color: #09090B; border: none; border-radius: 8px; font-weight: 700; font-size: 12px; padding: 0 16px; }"
            "QPushButton:hover { background: #33EBFF; }"
        )
        self.btn_save.clicked.connect(self.save_effect_action)
        top_bar.addWidget(self.btn_save)

        master_layout.addLayout(top_bar)

        # --- Config SurfaceCard ---
        header_card = SurfaceCard(radius=12.0)
        h_layout = QVBoxLayout(header_card)
        h_layout.setContentsMargins(16, 14, 16, 14)
        h_layout.setSpacing(10)

        badge_css = (
            "color: #00E5FF; background-color: #12252C; border: 1px solid #1C4E59; "
            "border-radius: 6px; padding: 1px 8px; font-size: 11px; font-weight: 700;"
        )

        grid_inputs = QGridLayout()
        grid_inputs.setHorizontalSpacing(16)
        grid_inputs.setVerticalSpacing(10)

        lbl_name = QLabel("Effect Name")
        lbl_name.setStyleSheet("color: #9494A3; font-size: 12px; font-weight: 600;")
        grid_inputs.addWidget(lbl_name, 0, 0)
        self.name_input = QLineEdit("Custom Effect 1")
        self.name_input.setFixedHeight(30)
        self.name_input.setToolTip("Enter a unique title for this custom sequence effect.")
        self.name_input.textChanged.connect(self.live_update_hardware)
        grid_inputs.addWidget(self.name_input, 0, 1)

        lbl_load = QLabel("Saved Effects")
        lbl_load.setStyleSheet("color: #9494A3; font-size: 12px; font-weight: 600;")
        grid_inputs.addWidget(lbl_load, 0, 2)
        self.effect_selector_combo = QComboBox()
        self.effect_selector_combo.setFixedHeight(30)
        self.effect_selector_combo.setStyleSheet(COMBO_QSS)
        self.effect_selector_combo.setToolTip("Select and load a previously created custom effect from your library.")
        self.effect_selector_combo.activated.connect(self.on_load_effect_selected)
        grid_inputs.addWidget(self.effect_selector_combo, 0, 3)

        # Default Speed Slider & Pill
        lbl_speed = QLabel("Default Speed")
        lbl_speed.setStyleSheet("color: #9494A3; font-size: 12px; font-weight: 600;")
        grid_inputs.addWidget(lbl_speed, 1, 0)
        speed_box = QHBoxLayout()
        speed_box.setSpacing(10)
        self.default_speed_slider = AnimatedSlider(Qt.Horizontal)
        self.default_speed_slider.setRange(1, 100)
        self.default_speed_slider.setValue(50)
        self.default_speed_slider.setFixedHeight(20)
        self.default_speed_slider.setToolTip("Default animation playback speed percentage when applied.")
        self.default_speed_val_lbl = QLabel("50")
        self.default_speed_val_lbl.setMinimumWidth(34)
        self.default_speed_val_lbl.setAlignment(Qt.AlignCenter)
        self.default_speed_val_lbl.setStyleSheet(badge_css)
        self.default_speed_slider.valueChanged.connect(self._on_speed_changed)
        speed_box.addWidget(self.default_speed_slider, stretch=1)
        speed_box.addWidget(self.default_speed_val_lbl)
        grid_inputs.addLayout(speed_box, 1, 1)

        # Default Brightness Slider & Pill
        lbl_bright = QLabel("Default Brightness")
        lbl_bright.setStyleSheet("color: #9494A3; font-size: 12px; font-weight: 600;")
        grid_inputs.addWidget(lbl_bright, 1, 2)
        bright_box = QHBoxLayout()
        bright_box.setSpacing(10)
        self.default_bright_slider = AnimatedSlider(Qt.Horizontal)
        self.default_bright_slider.setRange(0, 100)
        self.default_bright_slider.setValue(100)
        self.default_bright_slider.setFixedHeight(20)
        self.default_bright_slider.setToolTip("Default LED brightness intensity percentage when applied.")
        self.default_bright_val_lbl = QLabel("100")
        self.default_bright_val_lbl.setMinimumWidth(34)
        self.default_bright_val_lbl.setAlignment(Qt.AlignCenter)
        self.default_bright_val_lbl.setStyleSheet(badge_css)
        self.default_bright_slider.valueChanged.connect(lambda v: (self.default_bright_val_lbl.setText(str(v)), self.live_update_hardware()))
        bright_box.addWidget(self.default_bright_slider, stretch=1)
        bright_box.addWidget(self.default_bright_val_lbl)
        grid_inputs.addLayout(bright_box, 1, 3)

        grid_inputs.setColumnStretch(1, 1)
        grid_inputs.setColumnStretch(3, 1)
        h_layout.addLayout(grid_inputs)
        master_layout.addWidget(header_card, stretch=0)

        # --- Main Workspace Split ---
        workspace_layout = QHBoxLayout()
        workspace_layout.setSpacing(14)

        # Left Side: Sequence Timeline Card
        left_card = SurfaceCard(radius=12.0)
        left_card.setMinimumWidth(308)
        left_card.setMaximumWidth(346)
        left_box = QVBoxLayout(left_card)
        left_box.setContentsMargins(14, 14, 14, 14)
        left_box.setSpacing(10)

        left_hdr = QHBoxLayout()
        left_hdr.setContentsMargins(0, 0, 0, 0)
        left_lbl = QLabel("SEQUENCE TIMELINE")
        left_lbl.setStyleSheet("color: #6E6E7D; font-weight: 700; font-size: 10px; letter-spacing: 1.2px;")
        left_hdr.addWidget(left_lbl)
        left_hdr.addStretch()

        self.btn_add_frame = QPushButton("+ Add Frame")
        self.btn_add_frame.setCursor(Qt.PointingHandCursor)
        self.btn_add_frame.setFixedHeight(26)
        self.btn_add_frame.setToolTip("Append a new RGB frame to the end of the timeline sequence.")
        self.btn_add_frame.setStyleSheet(ACCENT_BUTTON_QSS)
        self.btn_add_frame.clicked.connect(self.add_frame_action)
        left_hdr.addWidget(self.btn_add_frame)
        left_box.addLayout(left_hdr)

        timeline_meta_row = QHBoxLayout()
        timeline_meta_row.setContentsMargins(0, 0, 0, 0)
        timeline_meta_row.setSpacing(8)
        self.loop_summary_lbl = QLabel("1 frame · 0.60s loop")
        self.loop_summary_lbl.setStyleSheet("color: #9494A3; font-size: 11px; font-weight: 500;")
        timeline_meta_row.addWidget(self.loop_summary_lbl)
        timeline_meta_row.addStretch()

        self.btn_toggle_play = QPushButton("Playing Loop")
        self.btn_toggle_play.setCheckable(True)
        self.btn_toggle_play.setChecked(True)
        self.btn_toggle_play.setCursor(Qt.PointingHandCursor)
        self.btn_toggle_play.setFixedHeight(24)
        self.btn_toggle_play.setToolTip("Toggle between live looping preview and freezing hardware preview on the currently selected frame.")
        self.btn_toggle_play.clicked.connect(self.toggle_preview_playback)
        timeline_meta_row.addWidget(self.btn_toggle_play)
        left_box.addLayout(timeline_meta_row)
        self._update_play_toggle_style()

        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.NoFrame)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll_area.setStyleSheet("QScrollArea { border: none; background: transparent; }")

        self.scroll_content = QWidget()
        self.scroll_content.setStyleSheet("background: transparent;")
        self.frames_list_layout = QVBoxLayout(self.scroll_content)
        self.frames_list_layout.setContentsMargins(0, 0, 4, 0)
        self.frames_list_layout.setSpacing(6)
        self.frames_list_layout.setAlignment(Qt.AlignTop)
        self.scroll_area.setWidget(self.scroll_content)
        left_box.addWidget(self.scroll_area, stretch=1)

        workspace_layout.addWidget(left_card, stretch=0)

        # Right Side: Frame Inspector SurfaceCard
        self.inspector_group = SurfaceCard(radius=12.0)
        ins_main_layout = QVBoxLayout(self.inspector_group)
        ins_main_layout.setContentsMargins(18, 16, 18, 16)
        ins_main_layout.setSpacing(12)

        ins_hdr = QHBoxLayout()
        ins_hdr.setContentsMargins(0, 0, 0, 0)
        ins_hdr.setSpacing(6)
        self.inspector_lbl = QLabel("Frame 1 Inspector")
        self.inspector_lbl.setStyleSheet("color: #F4F4F6; font-size: 16px; font-weight: 700;")
        ins_hdr.addWidget(self.inspector_lbl)
        ins_hdr.addStretch()

        self.btn_move_up = QPushButton("Up")
        self.btn_move_up.setFixedHeight(27)
        self.btn_move_up.setCursor(Qt.PointingHandCursor)
        self.btn_move_up.setToolTip("Move this frame one step earlier in the sequence.")
        self.btn_move_up.clicked.connect(self.move_frame_up_action)
        ins_hdr.addWidget(self.btn_move_up)

        self.btn_move_down = QPushButton("Down")
        self.btn_move_down.setFixedHeight(27)
        self.btn_move_down.setCursor(Qt.PointingHandCursor)
        self.btn_move_down.setToolTip("Move this frame one step later in the sequence.")
        self.btn_move_down.clicked.connect(self.move_frame_down_action)
        ins_hdr.addWidget(self.btn_move_down)

        self.btn_dup_frame = QPushButton("Duplicate")
        self.btn_dup_frame.setFixedHeight(27)
        self.btn_dup_frame.setCursor(Qt.PointingHandCursor)
        self.btn_dup_frame.setToolTip("Duplicate the currently selected frame into an identical new frame right after it.")
        self.btn_dup_frame.clicked.connect(self.duplicate_frame_action)
        ins_hdr.addWidget(self.btn_dup_frame)

        self.btn_del_frame = QPushButton("Remove")
        self.btn_del_frame.setFixedHeight(27)
        self.btn_del_frame.setCursor(Qt.PointingHandCursor)
        self.btn_del_frame.setToolTip("Delete the currently selected frame from the timeline sequence.")
        self.btn_del_frame.setStyleSheet(DANGER_BUTTON_QSS)
        self.btn_del_frame.clicked.connect(self.delete_frame_action)
        ins_hdr.addWidget(self.btn_del_frame)
        ins_main_layout.addLayout(ins_hdr)

        ins_div1 = QFrame()
        ins_div1.setFixedHeight(1)
        ins_div1.setStyleSheet("background-color: #1F1F27;")
        ins_main_layout.addWidget(ins_div1)

        ins_scroll = QScrollArea()
        ins_scroll.setWidgetResizable(True)
        ins_scroll.setFrameShape(QFrame.NoFrame)
        ins_scroll.setStyleSheet("QScrollArea { border: none; background: transparent; } QWidget#InsContent { background: transparent; }")

        ins_content = QWidget()
        ins_content.setObjectName("InsContent")
        ins_layout = QVBoxLayout(ins_content)
        ins_layout.setContentsMargins(0, 2, 4, 2)
        ins_layout.setSpacing(14)

        # Zone Colors section
        zone_lbl = QLabel("ZONE COLORS")
        zone_lbl.setStyleSheet("color: #6E6E7D; font-size: 10px; font-weight: 700; letter-spacing: 1.2px;")
        ins_layout.addWidget(zone_lbl)

        z_row = QHBoxLayout()
        z_row.setSpacing(10)
        self.zone_buttons = []
        for i in range(4):
            btn = QPushButton(f"Zone {i+1}")
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFixedHeight(42)
            btn.setToolTip(f"Click to select an RGB color for Keyboard Zone {i+1} on this frame.")
            btn.setStyleSheet(
                "QPushButton { background: #1A1A21; color: #F4F4F6; border: 1px solid #2E2E3A; border-radius: 9px; font-weight: 700; font-size: 12px; padding: 0px; }"
            )
            btn.clicked.connect(lambda *args, z_idx=i: self.pick_zone_color(z_idx))
            self.zone_buttons.append(btn)
            z_row.addWidget(btn)
        ins_layout.addLayout(z_row)

        a_row = QHBoxLayout()
        a_row.setSpacing(8)
        self.btn_set_all = QPushButton("Set All Zones")
        self.btn_set_all.setCursor(Qt.PointingHandCursor)
        self.btn_set_all.setFixedHeight(28)
        self.btn_set_all.setToolTip("Apply a single RGB color simultaneously across all 4 zones of this frame.")
        self.btn_set_all.setStyleSheet(ACCENT_BUTTON_QSS)
        self.btn_set_all.clicked.connect(self.pick_all_zones_color)
        a_row.addWidget(self.btn_set_all, stretch=2)

        self.btn_gradient_zones = QPushButton("Gradient (Z1→Z4)")
        self.btn_gradient_zones.setCursor(Qt.PointingHandCursor)
        self.btn_gradient_zones.setFixedHeight(28)
        self.btn_gradient_zones.setToolTip("Smoothly blend Zones 2 and 3 between Zone 1 and Zone 4.")
        self.btn_gradient_zones.clicked.connect(self.gradient_zones_action)
        a_row.addWidget(self.btn_gradient_zones, stretch=2)

        self.btn_shift_left = QPushButton("Shift Left")
        self.btn_shift_left.setCursor(Qt.PointingHandCursor)
        self.btn_shift_left.setFixedHeight(28)
        self.btn_shift_left.setToolTip("Shift all zone colors one position leftwards across the keyboard layout.")
        self.btn_shift_left.clicked.connect(self.shift_colors_left)
        a_row.addWidget(self.btn_shift_left, stretch=1)

        self.btn_shift_right = QPushButton("Shift Right")
        self.btn_shift_right.setCursor(Qt.PointingHandCursor)
        self.btn_shift_right.setFixedHeight(28)
        self.btn_shift_right.setToolTip("Shift all zone colors one position rightwards across the keyboard layout.")
        self.btn_shift_right.clicked.connect(self.shift_colors_right)
        a_row.addWidget(self.btn_shift_right, stretch=1)
        ins_layout.addLayout(a_row)

        ins_div2 = QFrame()
        ins_div2.setFixedHeight(1)
        ins_div2.setStyleSheet("background-color: #1F1F27;")
        ins_layout.addWidget(ins_div2)

        # Timing & Loop section (single Hold Time per frame)
        timing_lbl = QLabel("TIMING AND LOOPING")
        timing_lbl.setStyleSheet("color: #6E6E7D; font-size: 10px; font-weight: 700; letter-spacing: 1.2px;")
        ins_layout.addWidget(timing_lbl)

        spin_css = (
            "QSpinBox { background-color: #18181F; color: #F4F4F6; border: 1px solid #282833; "
            "border-radius: 8px; padding: 4px 10px; font-size: 12px; font-weight: 600; }"
            "QSpinBox::up-button, QSpinBox::down-button { width: 0px; }"
            "QSpinBox:focus { border-color: #00E5FF; }"
        )

        timing_grid = QGridLayout()
        timing_grid.setHorizontalSpacing(12)
        timing_grid.setVerticalSpacing(6)

        lbl_ts = QLabel("Transition Style")
        lbl_ts.setStyleSheet("color: #9494A3; font-size: 11px; font-weight: 600;")
        timing_grid.addWidget(lbl_ts, 0, 0)
        self.trans_combo = QComboBox()
        self.trans_combo.addItems(["Smooth", "Quick (Instant)"])
        self.trans_combo.setFixedHeight(32)
        self.trans_combo.setStyleSheet(COMBO_QSS)
        self.trans_combo.setToolTip(
            "Smooth: blend steadily into the next frame over Hold Time. "
            "Quick: stay solid for Hold Time then snap. The last frame controls how the loop returns to Frame 1."
        )
        self.trans_combo.currentTextChanged.connect(self.on_trans_style_changed)
        timing_grid.addWidget(self.trans_combo, 1, 0)

        lbl_hold = QLabel("Hold Time (ms)")
        lbl_hold.setStyleSheet("color: #9494A3; font-size: 11px; font-weight: 600;")
        timing_grid.addWidget(lbl_hold, 0, 1)
        self.hold_spin = QSpinBox()
        self.hold_spin.setRange(50, 20000)
        self.hold_spin.setSingleStep(50)
        self.hold_spin.setValue(600)
        self.hold_spin.setFixedHeight(32)
        self.hold_spin.setStyleSheet(spin_css)
        self.hold_spin.setToolTip("Duration (in milliseconds) for this frame before reaching the next frame.")
        self.hold_spin.valueChanged.connect(self.on_hold_time_changed)
        timing_grid.addWidget(self.hold_spin, 1, 1)

        timing_grid.setColumnStretch(0, 1)
        timing_grid.setColumnStretch(1, 1)
        ins_layout.addLayout(timing_grid)

        t_row2 = QHBoxLayout()
        t_row2.setSpacing(8)
        self.btn_apply_trans_all = QPushButton("Apply Style to All")
        self.btn_apply_trans_all.setFixedHeight(28)
        self.btn_apply_trans_all.setCursor(Qt.PointingHandCursor)
        self.btn_apply_trans_all.setToolTip("Apply this Transition Style across every frame in the timeline.")
        self.btn_apply_trans_all.clicked.connect(self.apply_trans_to_all)
        t_row2.addWidget(self.btn_apply_trans_all)

        self.btn_apply_hold_all = QPushButton("Apply Hold Time to All")
        self.btn_apply_hold_all.setFixedHeight(28)
        self.btn_apply_hold_all.setCursor(Qt.PointingHandCursor)
        self.btn_apply_hold_all.setToolTip("Set this exact Hold Time (ms) across every frame in the timeline.")
        self.btn_apply_hold_all.clicked.connect(self.apply_hold_to_all)
        t_row2.addWidget(self.btn_apply_hold_all)
        t_row2.addStretch()
        ins_layout.addLayout(t_row2)

        self.loop_hint_lbl = QLabel("")
        self.loop_hint_lbl.setWordWrap(True)
        self.loop_hint_lbl.setStyleSheet("color: #7E7E8F; font-size: 11px;")
        ins_layout.addWidget(self.loop_hint_lbl)

        ins_layout.addStretch()
        ins_scroll.setWidget(ins_content)
        ins_main_layout.addWidget(ins_scroll, stretch=1)

        workspace_layout.addWidget(self.inspector_group, stretch=1)
        master_layout.addLayout(workspace_layout, stretch=1)

    def _on_speed_changed(self, value):
        self.default_speed_val_lbl.setText(str(value))
        self._update_loop_summary()
        self.live_update_hardware()

    def _update_play_toggle_style(self):
        if not hasattr(self, "btn_toggle_play"):
            return
        if self._preview_paused:
            self.btn_toggle_play.setText("Static Frame")
            self.btn_toggle_play.setStyleSheet(
                "QPushButton { background: #262018; color: #FFBD44; border: 1px solid #664D1E; border-radius: 6px; font-size: 11px; font-weight: 700; padding: 0 10px; }"
                "QPushButton:hover { background: #332A1E; }"
            )
        else:
            self.btn_toggle_play.setText("Playing Loop")
            self.btn_toggle_play.setStyleSheet(
                "QPushButton { background: #12252C; color: #00E5FF; border: 1px solid #1C4E59; border-radius: 6px; font-size: 11px; font-weight: 700; padding: 0 10px; }"
                "QPushButton:hover { background: #163039; }"
            )

    def toggle_preview_playback(self):
        self._preview_paused = not self._preview_paused
        self.btn_toggle_play.setChecked(not self._preview_paused)
        self._update_play_toggle_style()
        self._do_live_update_hardware()

    def _update_loop_summary(self):
        n = len(self.frames)
        if hasattr(self, "loop_summary_lbl"):
            if n == 0:
                self.loop_summary_lbl.setText("0 frames · Black output")
            else:
                base_ms = sum(int(f.get("hold_ms", 600) or 600) for f in self.frames)
                speed_val = self.default_speed_slider.value() if hasattr(self, "default_speed_slider") else 50
                speed_mult = max(0.1, min(4.0, speed_val / 50.0))
                real_sec = (base_ms / 1000.0) / speed_mult
                noun = "frame" if n == 1 else "frames"
                self.loop_summary_lbl.setText(f"{n} {noun} · {real_sec:.2f}s loop")

        if hasattr(self, "loop_hint_lbl"):
            if n == 0:
                self.loop_hint_lbl.setText("Add a frame to start building a looping sequence.")
            elif n == 1:
                self.loop_hint_lbl.setText("Single frame holds steady. Add a second frame to animate and loop.")
            else:
                last_style = str(self.frames[-1].get("transition_style", "smooth")).lower()
                if last_style == "quick":
                    self.loop_hint_lbl.setText(
                        f"Loop mode: Quick snap (Frame {n} holds solid, then cuts straight back to Frame 1)."
                    )
                else:
                    self.loop_hint_lbl.setText(
                        f"Loop mode: Smooth blend (Frame {n} glides continuously back into Frame 1 with zero pause)."
                    )

    def refresh_saved_effects_combo(self):
        self.effect_selector_combo.blockSignals(True)
        self.effect_selector_combo.clear()
        self.effect_selector_combo.addItem("-- Select Saved Effect --")
        effects = self.list_custom_effects()
        for eff in effects:
            self.effect_selector_combo.addItem(eff.get("name", "Untitled"), eff)
        self.effect_selector_combo.blockSignals(False)

    def rebuild_frame_list(self):
        n = len(self.frames)
        if self.frames_list_layout.count() == n:
            # Optimised update in place
            for idx, f_data in enumerate(self.frames):
                is_selected = (idx == self.selected_frame_idx)
                is_last = (idx == n - 1)
                card = self.frames_list_layout.itemAt(idx).widget()
                if isinstance(card, FrameCardWidget):
                    card.update_card(f_data, is_selected, is_last=is_last)
            self._update_loop_summary()
            return

        while self.frames_list_layout.count():
            child = self.frames_list_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        for idx, f_data in enumerate(self.frames):
            is_selected = (idx == self.selected_frame_idx)
            is_last = (idx == n - 1)
            card = FrameCardWidget(idx, f_data, is_selected, self.select_frame, is_last=is_last)
            self.frames_list_layout.addWidget(card)
        self._update_loop_summary()

    def select_frame(self, index):
        if 0 <= index < len(self.frames):
            self.selected_frame_idx = index
            for i in range(self.frames_list_layout.count()):
                w = self.frames_list_layout.itemAt(i).widget()
                if isinstance(w, FrameCardWidget):
                    w.set_selected(w.index == index)
            self.load_frame_into_inspector(index)
            if getattr(self, "_preview_paused", False):
                self.live_update_hardware()

    def load_frame_into_inspector(self, index):
        if index < 0 or index >= len(self.frames) or len(self.frames) == 0:
            self.inspector_lbl.setText("No Frames (Black Static Output)")
            for btn in self.zone_buttons:
                btn.setStyleSheet("background-color: #141419; color: #52525E; border: 1px solid #22222B; border-radius: 9px; margin: 0px; padding: 0px; font-weight: 600;")
                btn.setEnabled(False)
            self.btn_set_all.setEnabled(False)
            self.btn_gradient_zones.setEnabled(False)
            self.btn_shift_left.setEnabled(False)
            self.btn_shift_right.setEnabled(False)
            self.hold_spin.setEnabled(False)
            self.btn_apply_hold_all.setEnabled(False)
            self.trans_combo.setEnabled(False)
            self.btn_apply_trans_all.setEnabled(False)
            self.btn_move_up.setEnabled(False)
            self.btn_move_down.setEnabled(False)
            self.btn_dup_frame.setEnabled(False)
            self.btn_del_frame.setEnabled(False)
            return

        for btn in self.zone_buttons:
            btn.setEnabled(True)
        self.btn_set_all.setEnabled(True)
        self.btn_gradient_zones.setEnabled(True)
        self.btn_shift_left.setEnabled(True)
        self.btn_shift_right.setEnabled(True)
        self.hold_spin.setEnabled(True)
        self.btn_apply_hold_all.setEnabled(True)
        self.trans_combo.setEnabled(True)
        self.btn_apply_trans_all.setEnabled(True)
        self.btn_move_up.setEnabled(index > 0)
        self.btn_move_down.setEnabled(index < len(self.frames) - 1)
        self.btn_dup_frame.setEnabled(True)
        self.btn_del_frame.setEnabled(True)

        f = self.frames[index]
        is_last = (index == len(self.frames) - 1 and len(self.frames) > 1)
        self.inspector_lbl.setText(f"Frame {index + 1} Inspector" + (" (Last · Loop Wrap)" if is_last else ""))

        zones = f.get("zones", [[255, 0, 0], [0, 255, 0], [0, 0, 255], [255, 255, 0]])
        for z in range(4):
            z_rgb = zones[z] if z < len(zones) else [255, 255, 255]
            c = QColor(z_rgb[0], z_rgb[1], z_rgb[2])
            btn = self.zone_buttons[z]
            btn.setToolTip(f"Zone {z + 1}: RGB({c.red()}, {c.green()}, {c.blue()}) · {c.name().upper()}")
            btn.setStyleSheet(
                f"QPushButton {{ background-color: {c.name()}; color: {'#09090B' if c.lightness() > 135 else '#F4F4F6'}; font-weight: 700; border: 1px solid #3C3C4A; border-radius: 9px; margin: 0px; padding: 0px; }}"
                f"QPushButton:hover {{ border: 1.5px solid #00E5FF; }}"
            )

        self.hold_spin.blockSignals(True)
        self.hold_spin.setValue(int(round(float(f.get("hold_ms", 600) or 600))))
        self.hold_spin.blockSignals(False)

        self.trans_combo.blockSignals(True)
        style = str(f.get("transition_style", "smooth")).lower()
        self.trans_combo.setCurrentText("Quick (Instant)" if style == "quick" else "Smooth")
        self.trans_combo.blockSignals(False)

    def pick_zone_color(self, zone_idx):
        if self.selected_frame_idx < 0 or self.selected_frame_idx >= len(self.frames):
            return
        curr_zones = self.frames[self.selected_frame_idx].get("zones", [[0, 0, 0] for _ in range(4)])
        c_rgb = curr_zones[zone_idx] if zone_idx < len(curr_zones) else [0, 0, 0]
        initial_color = QColor(c_rgb[0], c_rgb[1], c_rgb[2])

        color = QColorDialog.getColor(
            initial_color,
            self,
            f"Select Color for Zone {zone_idx+1}",
            options=QColorDialog.DontUseNativeDialog,
        )
        if color.isValid():
            curr_zones[zone_idx] = [color.red(), color.green(), color.blue()]
            self.frames[self.selected_frame_idx]["zones"] = curr_zones
            self.load_frame_into_inspector(self.selected_frame_idx)
            self.rebuild_frame_list()
            self.live_update_hardware()

    def pick_all_zones_color(self):
        if self.selected_frame_idx < 0 or self.selected_frame_idx >= len(self.frames):
            return
        curr_zones = self.frames[self.selected_frame_idx].get("zones", [[0, 0, 0] for _ in range(4)])
        c_rgb = curr_zones[0] if len(curr_zones) > 0 else [0, 0, 0]
        initial_color = QColor(c_rgb[0], c_rgb[1], c_rgb[2])

        color = QColorDialog.getColor(
            initial_color,
            self,
            "Select Color for All Zones",
            options=QColorDialog.DontUseNativeDialog,
        )
        if color.isValid():
            new_rgb = [color.red(), color.green(), color.blue()]
            self.frames[self.selected_frame_idx]["zones"] = [new_rgb[:] for _ in range(4)]
            self.load_frame_into_inspector(self.selected_frame_idx)
            self.rebuild_frame_list()
            self.live_update_hardware()

    def gradient_zones_action(self):
        """Interpolates Zones 2 and 3 smoothly between Zone 1 and Zone 4."""
        if self.selected_frame_idx < 0 or self.selected_frame_idx >= len(self.frames):
            return
        curr_zones = self.frames[self.selected_frame_idx].get("zones", [[0, 0, 0] for _ in range(4)])
        if len(curr_zones) == 4:
            c0 = curr_zones[0]
            c3 = curr_zones[3]
            z1 = [int(round(c0[i] + (c3[i] - c0[i]) / 3.0)) for i in range(3)]
            z2 = [int(round(c0[i] + (c3[i] - c0[i]) * (2.0 / 3.0))) for i in range(3)]
            self.frames[self.selected_frame_idx]["zones"] = [list(c0), z1, z2, list(c3)]
            self.load_frame_into_inspector(self.selected_frame_idx)
            self.rebuild_frame_list()
            self.live_update_hardware()

    def shift_colors_left(self):
        if self.selected_frame_idx < 0 or self.selected_frame_idx >= len(self.frames):
            return
        curr_zones = self.frames[self.selected_frame_idx].get("zones", [[0, 0, 0] for _ in range(4)])
        if len(curr_zones) == 4:
            shifted = [curr_zones[1], curr_zones[2], curr_zones[3], curr_zones[0]]
            self.frames[self.selected_frame_idx]["zones"] = shifted
            self.load_frame_into_inspector(self.selected_frame_idx)
            self.rebuild_frame_list()
            self.live_update_hardware()

    def shift_colors_right(self):
        if self.selected_frame_idx < 0 or self.selected_frame_idx >= len(self.frames):
            return
        curr_zones = self.frames[self.selected_frame_idx].get("zones", [[0, 0, 0] for _ in range(4)])
        if len(curr_zones) == 4:
            shifted = [curr_zones[3], curr_zones[0], curr_zones[1], curr_zones[2]]
            self.frames[self.selected_frame_idx]["zones"] = shifted
            self.load_frame_into_inspector(self.selected_frame_idx)
            self.rebuild_frame_list()
            self.live_update_hardware()

    def on_hold_time_changed(self, value):
        if 0 <= self.selected_frame_idx < len(self.frames):
            self.frames[self.selected_frame_idx]["hold_ms"] = value
            self.rebuild_frame_list()
            self.live_update_hardware()

    def on_trans_style_changed(self, text):
        if 0 <= self.selected_frame_idx < len(self.frames):
            style = "quick" if "Quick" in text else "smooth"
            self.frames[self.selected_frame_idx]["transition_style"] = style
            self.rebuild_frame_list()
            self.live_update_hardware()

    def apply_hold_to_all(self):
        if 0 <= self.selected_frame_idx < len(self.frames):
            target_hold = self.frames[self.selected_frame_idx].get("hold_ms", 600)
            for f in self.frames:
                f["hold_ms"] = target_hold
            self.rebuild_frame_list()
            self.live_update_hardware()

    def apply_trans_to_all(self):
        if 0 <= self.selected_frame_idx < len(self.frames):
            target_style = self.frames[self.selected_frame_idx].get("transition_style", "smooth")
            for f in self.frames:
                f["transition_style"] = target_style
            self.rebuild_frame_list()
            self.live_update_hardware()

    def move_frame_up_action(self):
        idx = self.selected_frame_idx
        if 1 <= idx < len(self.frames):
            self.frames[idx - 1], self.frames[idx] = self.frames[idx], self.frames[idx - 1]
            self.selected_frame_idx = idx - 1
            self.rebuild_frame_list()
            self.load_frame_into_inspector(self.selected_frame_idx)
            self.live_update_hardware()

    def move_frame_down_action(self):
        idx = self.selected_frame_idx
        if 0 <= idx < len(self.frames) - 1:
            self.frames[idx], self.frames[idx + 1] = self.frames[idx + 1], self.frames[idx]
            self.selected_frame_idx = idx + 1
            self.rebuild_frame_list()
            self.load_frame_into_inspector(self.selected_frame_idx)
            self.live_update_hardware()

    def add_frame_action(self):
        if self.frames and self.selected_frame_idx >= 0:
            ref = self.frames[self.selected_frame_idx]
            new_frame = {
                "zones": [[0, 0, 0], [0, 0, 0], [0, 0, 0], [0, 0, 0]],
                "hold_ms": ref.get("hold_ms", 600),
                "transition_style": ref.get("transition_style", "smooth"),
            }
        else:
            new_frame = {
                "zones": [[0, 0, 0], [0, 0, 0], [0, 0, 0], [0, 0, 0]],
                "hold_ms": 600,
                "transition_style": "smooth",
            }
        self.frames.append(new_frame)
        self.selected_frame_idx = len(self.frames) - 1
        self.rebuild_frame_list()
        self.load_frame_into_inspector(self.selected_frame_idx)
        self.live_update_hardware()

    def duplicate_frame_action(self):
        if 0 <= self.selected_frame_idx < len(self.frames):
            copied = self._normalize_frame(self.frames[self.selected_frame_idx])
            self.frames.insert(self.selected_frame_idx + 1, copied)
            self.selected_frame_idx += 1
            self.rebuild_frame_list()
            self.load_frame_into_inspector(self.selected_frame_idx)
            self.live_update_hardware()

    def delete_frame_action(self):
        if len(self.frames) == 0:
            return
        if 0 <= self.selected_frame_idx < len(self.frames):
            self.frames.pop(self.selected_frame_idx)
            self.selected_frame_idx = max(0, self.selected_frame_idx - 1) if self.frames else -1
            self.rebuild_frame_list()
            self.load_frame_into_inspector(self.selected_frame_idx)
            self.live_update_hardware()

    def new_effect_action(self):
        if not self._confirm_discard_if_dirty():
            return
        self.name_input.setText("Custom Effect 1")
        self.default_speed_slider.setValue(50)
        self.default_bright_slider.setValue(100)
        self.frames = [
            {
                "zones": [[0, 229, 255], [0, 180, 255], [140, 0, 255], [255, 50, 90]],
                "hold_ms": 600,
                "transition_style": "smooth",
            }
        ]
        self.selected_frame_idx = 0
        self.effect_selector_combo.blockSignals(True)
        self.effect_selector_combo.setCurrentIndex(0)
        self.effect_selector_combo.blockSignals(False)
        self._last_loaded_combo_idx = 0
        self.rebuild_frame_list()
        self.load_frame_into_inspector(0)
        self.live_update_hardware()
        self._clean_snapshot = self._current_snapshot()

    def save_effect_action(self) -> bool:
        name = self.name_input.text().strip()
        if not name:
            QMessageBox.warning(self, "Invalid Name", "Please enter a valid effect name.")
            return False
        if self.effect_selector_combo.findText(name) != -1:
            reply = QMessageBox.question(self, "Overwrite?", f"An effect named '{name}' already exists. Overwrite?", QMessageBox.Yes | QMessageBox.No)
            if reply == QMessageBox.No:
                return False
        clean_frames = [self._normalize_frame(f) for f in self.frames]
        data = {
            "name": name,
            "loop": True,
            "default_speed": self.default_speed_slider.value(),
            "default_brightness": self.default_bright_slider.value(),
            "frames": clean_frames,
        }
        saved_path = self.save_custom_effect(data)
        self.refresh_saved_effects_combo()
        idx = self.effect_selector_combo.findText(name)
        if idx >= 0:
            self.effect_selector_combo.blockSignals(True)
            self.effect_selector_combo.setCurrentIndex(idx)
            self.effect_selector_combo.blockSignals(False)
            self._last_loaded_combo_idx = idx
        if self.parent_app and hasattr(self.parent_app, "reload_custom_effects"):
            self.parent_app.reload_custom_effects()
        self._clean_snapshot = self._current_snapshot()
        QMessageBox.information(self, "Saved", f"Effect '{name}' saved successfully to AppData!\nSaved to: {saved_path}")
        return True

    def delete_effect_action(self):
        name = self.name_input.text().strip()
        data = self.effect_selector_combo.currentData()
        filepath = data.get("filepath") if (data and isinstance(data, dict)) else None
        target_name = (data.get("name") if (data and isinstance(data, dict)) else None) or name
        has_saved_target = bool((filepath and os.path.exists(filepath)) or (name and self.load_custom_effect_by_name(name) is not None))
        if not has_saved_target:
            QMessageBox.warning(self, "Nothing Selected", "Select a saved effect or enter an existing saved effect name to delete.")
            return

        reply = QMessageBox.question(
            self,
            "Delete Effect",
            f"Permanently delete saved effect '{target_name}'?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return

        deleted = False
        if filepath and os.path.exists(filepath):
            try:
                os.remove(filepath)
                deleted = True
            except Exception as e:
                print(f"Error deleting file {filepath}: {e}")
        if name and not deleted:
            deleted = self.delete_custom_effect(name)

        if deleted:
            self.refresh_saved_effects_combo()
            self._last_loaded_combo_idx = 0
            if self.parent_app and hasattr(self.parent_app, "reload_custom_effects"):
                self.parent_app.reload_custom_effects()
            QMessageBox.information(self, "Deleted", f"Effect '{target_name}' has been permanently deleted.")
        else:
            QMessageBox.warning(self, "Delete Failed", "Could not find or delete the specified effect file.")

    def on_load_effect_selected(self, index):
        data = self.effect_selector_combo.currentData()
        if not (data and isinstance(data, dict)):
            self._last_loaded_combo_idx = 0
            return
        if not self._confirm_discard_if_dirty():
            self.effect_selector_combo.blockSignals(True)
            self.effect_selector_combo.setCurrentIndex(getattr(self, "_last_loaded_combo_idx", 0))
            self.effect_selector_combo.blockSignals(False)
            return
        self._last_loaded_combo_idx = index
        self.name_input.setText(data.get("name", ""))
        self.default_speed_slider.setValue(data.get("default_speed", 50))
        self.default_bright_slider.setValue(data.get("default_brightness", 100))
        raw_frames = data.get("frames", [])
        self.frames = [self._normalize_frame(f) for f in raw_frames] if raw_frames else []
        self.selected_frame_idx = 0 if len(self.frames) > 0 else -1
        self.rebuild_frame_list()
        self.load_frame_into_inspector(self.selected_frame_idx)
        self.live_update_hardware()
        self._clean_snapshot = self._current_snapshot()

    def import_json_action(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import Custom Effect JSON", "", "JSON Files (*.json)")
        if path and os.path.exists(path):
            try:
                import json
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if "frames" not in data or not isinstance(data["frames"], list):
                        raise ValueError("Missing or invalid 'frames' list.")
                    for frame in data["frames"]:
                        if "zones" not in frame or not isinstance(frame["zones"], list): raise ValueError("Invalid zones format.")
                        if "hold_ms" not in frame or not isinstance(frame["hold_ms"], (int, float)) or frame["hold_ms"] < 0: raise ValueError("Invalid hold_ms.")
                        if "transition_style" not in frame: raise ValueError("Missing transition_style.")
                    normalized = [self._normalize_frame(fr) for fr in data["frames"]]
                    self.name_input.setText(data.get("name", os.path.splitext(os.path.basename(path))[0]))
                    self.default_speed_slider.setValue(data.get("default_speed", 50))
                    self.default_bright_slider.setValue(data.get("default_brightness", 100))
                    self.frames = normalized
                    self.selected_frame_idx = 0 if len(self.frames) > 0 else -1
                    self.rebuild_frame_list()
                    self.load_frame_into_inspector(self.selected_frame_idx)
                    self.live_update_hardware()
                    self._clean_snapshot = self._current_snapshot()
                    QMessageBox.information(self, "Imported", "Custom effect JSON imported successfully!")
            except Exception as e:
                QMessageBox.critical(self, "Import Error", f"Failed to import JSON: {e}")

    def export_json_action(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export Custom Effect JSON", f"{self.name_input.text().strip()}.json", "JSON Files (*.json)")
        if path:
            try:
                import json
                data = {
                    "name": self.name_input.text().strip(),
                    "loop": True,
                    "default_speed": self.default_speed_slider.value(),
                    "default_brightness": self.default_bright_slider.value(),
                    "frames": [self._normalize_frame(f) for f in self.frames],
                }
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(data, f, indent=2)
                QMessageBox.information(self, "Exported", f"Exported successfully to {path}")
            except Exception as e:
                QMessageBox.critical(self, "Export Error", f"Failed to export JSON: {e}")


if __name__ == '__main__':
    pass
