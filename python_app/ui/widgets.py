
import ctypes
import os
from PySide6.QtCore import (
    Qt,
    QTimer,
    QSize,
    QRectF,
    QPointF,
    QPropertyAnimation,
    QEasingCurve,
    Property,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QIcon,
    QPainter,
    QPainterPath,
    QPen,
    QFont,
    QMouseEvent,
)
from PySide6.QtWidgets import (
    QWidget,
    QFrame,
    QCheckBox,
    QSlider,
    QStyle,
    QStyleOptionSlider,
    QHBoxLayout,
    QVBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
)

from ui.theme import (
    GHOST_BUTTON_QSS,
    FONT_FAMILY,
    BG_CANVAS,
    BG_SIDEBAR,
    BG_CARD,
    BORDER_SUBTLE,
    ACCENT,
    TEXT_PRIMARY,
    TEXT_MUTED,
)


class AnimatedSlider(QSlider):
    """Smooth custom-painted slider with click-to-jump and antialiased thumb."""

    def __init__(self, orientation=Qt.Horizontal, parent=None):
        super().__init__(orientation, parent)
        self._hovered = False
        self.setCursor(Qt.PointingHandCursor)

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.isEnabled():
            opt = QStyleOptionSlider()
            self.initStyleOption(opt)
            sr = self.style().subControlRect(
                QStyle.CC_Slider, opt, QStyle.SC_SliderHandle, self
            )
            if not sr.contains(event.position().toPoint()):
                pad = 8.0
                usable_w = max(1.0, self.width() - 2.0 * pad)
                ratio = max(0.0, min(1.0, (event.position().x() - pad) / usable_w))
                val = round(self.minimum() + (self.maximum() - self.minimum()) * ratio)
                self.set_animated_value(int(val))
                event.accept()
                return
        super().mousePressEvent(event)

    def set_animated_value(self, val):
        if not hasattr(self, "anim"):
            self.anim = QPropertyAnimation(self, b"value")
            self.anim.setDuration(140)
            self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.stop()
        self.anim.setStartValue(self.value())
        self.anim.setEndValue(val)
        self.anim.start()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        w = float(self.width())
        h = float(self.height())
        cy = h / 2.0
        pad = 8.0
        usable_w = max(1.0, w - 2.0 * pad)

        span = max(1, self.maximum() - self.minimum())
        ratio = max(0.0, min(1.0, (self.value() - self.minimum()) / float(span)))
        handle_x = pad + ratio * usable_w

        enabled = self.isEnabled()
        track_h = 4.0
        track_rect = QRectF(pad, cy - track_h / 2.0, usable_w, track_h)

        # Background groove
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#23232D" if enabled else "#18181F"))
        painter.drawRoundedRect(track_rect, 2.0, 2.0)

        # Active fill (no gradients)
        if handle_x > pad:
            fill_rect = QRectF(pad, cy - track_h / 2.0, max(2.0, handle_x - pad), track_h)
            painter.setBrush(QColor(ACCENT if enabled else "#343440"))
            painter.drawRoundedRect(fill_rect, 2.0, 2.0)

        # Smooth antialiased circular thumb
        center = QPointF(handle_x, cy)
        if enabled:
            outer_r = 7.0 if self._hovered else 6.5
            painter.setBrush(QColor(ACCENT))
            painter.drawEllipse(center, outer_r, outer_r)
            inner_r = 3.5 if self._hovered else 4.2
            painter.setBrush(QColor("#F4F4F6"))
            painter.drawEllipse(center, inner_r, inner_r)
        else:
            painter.setBrush(QColor("#343440"))
            painter.drawEllipse(center, 5.5, 5.5)
            painter.setBrush(QColor("#1A1A21"))
            painter.drawEllipse(center, 3.0, 3.0)


class MainShellFrame(QWidget):
    """Frameless window container painted with subpixel-antialiased rounded corners."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._maximized = False
        self._sidebar_widget = None
        self._radius = 12.0

    def set_sidebar_widget(self, widget):
        self._sidebar_widget = widget

    def set_maximized_state(self, maximized: bool):
        self._maximized = bool(maximized)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        w = float(self.width())
        h = float(self.height())
        header_h = 46.0
        if self._maximized:
            clip_path = QPainterPath()
            clip_path.addRect(QRectF(0.0, 0.0, w, h))
            painter.fillPath(clip_path, QColor(BG_CANVAS))
            painter.fillRect(QRectF(0.0, 0.0, w, header_h), QColor("#0C0C10"))
            if self._sidebar_widget and self._sidebar_widget.isVisible():
                sw = float(self._sidebar_widget.width())
                painter.fillRect(QRectF(0.0, header_h, sw, max(0.0, h - header_h)), QColor(BG_SIDEBAR))
                painter.setPen(QPen(QColor("#22222B"), 1.0))
                painter.drawLine(QPointF(sw - 0.5, header_h), QPointF(sw - 0.5, h))
            painter.setPen(QPen(QColor("#22222B"), 1.0))
            painter.drawLine(QPointF(0.0, header_h - 0.5), QPointF(w, header_h - 0.5))
            return

        rect = QRectF(0.5, 0.5, max(1.0, w - 1.0), max(1.0, h - 1.0))
        clip_path = QPainterPath()
        clip_path.addRoundedRect(rect, self._radius, self._radius)

        painter.save()
        painter.setClipPath(clip_path)
        painter.fillPath(clip_path, QColor(BG_CANVAS))
        painter.fillRect(QRectF(0.0, 0.0, w, header_h), QColor("#0C0C10"))

        if self._sidebar_widget and self._sidebar_widget.isVisible():
            sw = float(self._sidebar_widget.width())
            painter.fillRect(QRectF(0.0, header_h, sw, max(0.0, h - header_h)), QColor(BG_SIDEBAR))
            painter.setPen(QPen(QColor("#22222B"), 1.0))
            painter.drawLine(QPointF(sw - 0.5, header_h), QPointF(sw - 0.5, h))

        painter.setPen(QPen(QColor("#22222B"), 1.0))
        painter.drawLine(QPointF(0.0, header_h - 0.5), QPointF(w, header_h - 0.5))
        painter.restore()

        # Smooth antialiased 1px outer border
        painter.setPen(QPen(QColor("#262631"), 1.0))
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(clip_path)


class SurfaceCard(QFrame):
    """Dark minimalist card painted cleanly with QPainter.Antialiasing."""

    def __init__(
        self,
        parent=None,
        radius: float = 12.0,
        bg_color: str = BG_CARD,
        border_color: str = BORDER_SUBTLE,
        hover_bg_color: str = "",
        hover_border_color: str = "",
        hover_enabled: bool = False,
    ):
        super().__init__(parent)
        self._radius = float(radius)
        self._bg_color = bg_color
        self._border_color = border_color
        self._hover_bg_color = hover_bg_color or "#181820"
        self._hover_border_color = hover_border_color or "#353544"
        self._hover_enabled = bool(hover_enabled)
        self._hovered = False
        self._selected = False
        self._accent_bar_color = ""
        self.setFrameShape(QFrame.NoFrame)

    def set_card_style(
        self,
        bg_color: str = None,
        border_color: str = None,
        accent_bar_color: str = "",
        selected: bool = False,
    ):
        if bg_color is not None:
            self._bg_color = bg_color
        if border_color is not None:
            self._border_color = border_color
        self._accent_bar_color = accent_bar_color
        self._selected = bool(selected)
        self.update()

    def enterEvent(self, event):
        if self._hover_enabled:
            self._hovered = True
            self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        if self._hover_enabled and self._hovered:
            self._hovered = False
            self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        rect = QRectF(0.5, 0.5, max(1.0, self.width() - 1.0), max(1.0, self.height() - 1.0))
        path = QPainterPath()
        path.addRoundedRect(rect, self._radius, self._radius)

        bg = self._hover_bg_color if (self._hovered and not self._selected) else self._bg_color
        bdr = self._hover_border_color if (self._hovered and not self._selected) else self._border_color

        painter.save()
        painter.setClipPath(path)
        painter.fillPath(path, QColor(bg))
        if self._accent_bar_color:
            painter.fillRect(QRectF(0.0, 0.0, 3.5, float(self.height())), QColor(self._accent_bar_color))
        painter.restore()

        painter.setPen(QPen(QColor(bdr), 1.0))
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(path)


class SmoothToggle(QCheckBox):
    """Crisp custom-painted pill toggle switch (drop-in replacement for QCheckBox)."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self._thumb_progress = 1.0 if self.isChecked() else 0.0
        self._hovered = False
        self._anim = QPropertyAnimation(self, b"thumb_progress", self)
        self._anim.setDuration(140)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(26)
        self.toggled.connect(self._animate_to)

    def _get_thumb_progress(self) -> float:
        return self._thumb_progress

    def _set_thumb_progress(self, value: float):
        self._thumb_progress = float(value)
        self.update()

    thumb_progress = Property(float, _get_thumb_progress, _set_thumb_progress)

    def _animate_to(self, checked: bool):
        self._anim.stop()
        self._anim.setStartValue(self._thumb_progress)
        self._anim.setEndValue(1.0 if checked else 0.0)
        self._anim.start()

    def setChecked(self, checked: bool):
        super().setChecked(checked)
        if self._anim.state() != QPropertyAnimation.State.Running:
            self._thumb_progress = 1.0 if bool(checked) else 0.0
            self.update()

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def sizeHint(self):
        fm = self.fontMetrics()
        text_w = fm.horizontalAdvance(self.text()) + (14 if self.text() else 0)
        return QSize(40 + text_w + 6, max(28, fm.height() + 8))

    def minimumSizeHint(self):
        return self.sizeHint()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        track_w = 38.0
        track_h = 20.0
        track_x = 1.0
        track_y = (self.height() - track_h) / 2.0
        track_rect = QRectF(track_x, track_y, track_w, track_h)
        if self._anim.state() != QPropertyAnimation.State.Running:
            self._thumb_progress = 1.0 if self.isChecked() else 0.0
        t = self._thumb_progress
        enabled = self.isEnabled()

        # Interpolate track fill smoothly
        off_bg = QColor("#1F1F28" if enabled else "#16161C")
        on_bg = QColor("#00D4ED" if enabled else "#24474D")
        bg = QColor(
            int(off_bg.red() + (on_bg.red() - off_bg.red()) * t),
            int(off_bg.green() + (on_bg.green() - off_bg.green()) * t),
            int(off_bg.blue() + (on_bg.blue() - off_bg.blue()) * t),
        )
        border_col = QColor("#00E5FF" if (t > 0.5 and enabled) else ("#3A3A4A" if self._hovered else "#2C2C38"))

        painter.setPen(QPen(border_col, 1.0))
        painter.setBrush(bg)
        painter.drawRoundedRect(track_rect, track_h / 2.0, track_h / 2.0)

        # Thumb circle
        thumb_r = 7.0
        start_cx = track_x + 10.0
        end_cx = track_x + track_w - 10.0
        cx = start_cx + (end_cx - start_cx) * t
        cy = track_y + track_h / 2.0
        thumb_col = QColor("#09090B" if t > 0.5 else ("#D4D4DC" if self._hovered else "#9494A3"))
        if not enabled:
            thumb_col = QColor("#52525E")

        painter.setPen(Qt.NoPen)
        painter.setBrush(thumb_col)
        painter.drawEllipse(QPointF(cx, cy), thumb_r, thumb_r)

        # Label
        if self.text():
            text_rect = QRectF(
                track_x + track_w + 12.0,
                0.0,
                max(0.0, self.width() - (track_x + track_w + 12.0)),
                float(self.height()),
            )
            painter.setFont(QFont(FONT_FAMILY, 10, QFont.Medium))
            painter.setPen(QColor(TEXT_PRIMARY if enabled else TEXT_MUTED))
            painter.drawText(text_rect, Qt.AlignVCenter | Qt.AlignLeft, self.text())


class _WindowControlButton(QPushButton):
    """Vector-painted window control button (minimize, maximize/restore, close)."""

    def __init__(self, kind: str, parent=None, window_owner=None):
        super().__init__(parent)
        self._kind = kind
        self._window_owner = window_owner
        self._hovered = False
        self._pressed = False
        self.setFixedSize(30, 26)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover, True)

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self._pressed = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.LeftButton:
            self._pressed = True
            self.update()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent):
        if self._pressed:
            self._pressed = False
            self.update()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        if self._hovered:
            if self._kind == "close":
                bg = QColor("#D93E43" if self._pressed else "#E5484D")
            else:
                bg = QColor("#252530" if self._pressed else "#1E1E27")
            painter.setPen(Qt.NoPen)
            painter.setBrush(bg)
            painter.drawRoundedRect(rect, 7.0, 7.0)

        fg = QColor("#FFFFFF") if self._hovered else QColor("#9A9AA8")
        cx = self.width() * 0.5
        cy = self.height() * 0.5

        pen = QPen(fg, 1.35, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)

        if self._kind == "minimize":
            painter.drawLine(QPointF(cx - 5.0, cy), QPointF(cx + 5.0, cy))
        elif self._kind == "maximize":
            is_max = bool(self._window_owner and self._window_owner.isMaximized())
            if is_max:
                painter.drawRoundedRect(QRectF(cx - 3.0, cy - 5.0, 7.5, 7.5), 1.4, 1.4)
                painter.setBrush(QColor("#1E1E27" if self._hovered else "#0C0C10"))
                painter.drawRoundedRect(QRectF(cx - 5.0, cy - 2.5, 7.5, 7.5), 1.4, 1.4)
            else:
                painter.drawRoundedRect(QRectF(cx - 4.8, cy - 4.8, 9.6, 9.6), 1.6, 1.6)
        elif self._kind == "close":
            painter.drawLine(QPointF(cx - 4.2, cy - 4.2), QPointF(cx + 4.2, cy + 4.2))
            painter.drawLine(QPointF(cx + 4.2, cy - 4.2), QPointF(cx - 4.2, cy + 4.2))


class MinimalTitleBar(QWidget):
    """Minimalist frameless window titlebar with integrated nav and status pill."""

    def __init__(self, parent, icon_path=""):
        super().__init__(parent)
        self.parent = parent
        self.setFixedHeight(46)
        self.setStyleSheet("MinimalTitleBar { background: transparent; }")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 0, 12, 1)
        layout.setSpacing(8)

        if icon_path and os.path.exists(icon_path):
            logo = QLabel()
            logo.setPixmap(QIcon(icon_path).pixmap(18, 18))
            logo.setFixedSize(20, 20)
            layout.addWidget(logo, alignment=Qt.AlignVCenter)

        title = QLabel("4-Zone RGB Toolkit")
        title.setStyleSheet(
            "color: #F4F4F6; font-size: 13px; font-weight: 700; letter-spacing: 0.3px;"
        )
        layout.addWidget(title, alignment=Qt.AlignVCenter)

        layout.addStretch()

        nav_pill = SurfaceCard(
            radius=8.0,
            bg_color="#14141A",
            border_color="#23232D",
        )
        nav_pill.setFixedHeight(30)
        nav_pill.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        nav_layout = QHBoxLayout(nav_pill)
        nav_layout.setContentsMargins(3, 3, 3, 3)
        nav_layout.setSpacing(2)

        self.btn_studio = QPushButton("Builder")
        self.btn_studio.setFixedHeight(24)
        self.btn_studio.setCursor(Qt.PointingHandCursor)
        self.btn_studio.setToolTip("Open Custom Effect Builder")
        self.btn_studio.setStyleSheet(GHOST_BUTTON_QSS)
        if hasattr(self.parent, "open_effect_studio"):
            self.btn_studio.clicked.connect(self.parent.open_effect_studio)
        nav_layout.addWidget(self.btn_studio)

        self.btn_marketplace = QPushButton("Marketplace")
        self.btn_marketplace.setFixedHeight(24)
        self.btn_marketplace.setCursor(Qt.PointingHandCursor)
        self.btn_marketplace.setToolTip("Community Marketplace")
        self.btn_marketplace.setStyleSheet(GHOST_BUTTON_QSS)
        if hasattr(self.parent, "open_cloud_hub"):
            self.btn_marketplace.clicked.connect(self.parent.open_cloud_hub)
        nav_layout.addWidget(self.btn_marketplace)

        self.btn_settings = QPushButton(" Settings")
        self.btn_settings.setCheckable(True)
        self.btn_settings.setFixedHeight(24)
        self.btn_settings.setCursor(Qt.PointingHandCursor)
        self.btn_settings.setToolTip("Application Settings & Hotkeys")
        assets_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets")
        settings_svg = os.path.join(assets_dir, "settings.svg")
        if os.path.exists(settings_svg):
            self.btn_settings.setIcon(QIcon(settings_svg))
            self.btn_settings.setIconSize(QSize(13, 13))
        self.btn_settings.setStyleSheet(GHOST_BUTTON_QSS)
        if hasattr(self.parent, "toggle_settings"):
            self.btn_settings.clicked.connect(self.parent.toggle_settings)
        nav_layout.addWidget(self.btn_settings)

        layout.addWidget(nav_pill, alignment=Qt.AlignVCenter)

        self.btn_help = QPushButton("Help")
        self.btn_help.setFixedHeight(26)
        self.btn_help.setCursor(Qt.PointingHandCursor)
        self.btn_help.setToolTip("Help / Report Issue")
        self.btn_help.setStyleSheet(GHOST_BUTTON_QSS)
        if hasattr(self.parent, "show_help_dialog"):
            self.btn_help.clicked.connect(self.parent.show_help_dialog)
        layout.addWidget(self.btn_help, alignment=Qt.AlignVCenter)

        divider = QWidget()
        divider.setFixedSize(1, 16)
        divider.setStyleSheet("background-color: #24242E;")
        layout.addWidget(divider, alignment=Qt.AlignVCenter)

        is_fixed_parent = (
            self.parent is not None
            and self.parent.minimumWidth() == self.parent.maximumWidth()
            and self.parent.minimumHeight() == self.parent.maximumHeight()
        )
        self.btn_minimize = _WindowControlButton("minimize", self)
        self.btn_minimize.clicked.connect(self.parent.minimize_app)

        self.btn_maximize = _WindowControlButton("maximize", self, window_owner=self.parent)
        self.btn_maximize.clicked.connect(self.toggle_maximize)

        self.btn_close = _WindowControlButton("close", self)
        self.btn_close.clicked.connect(self.parent.close)

        layout.addWidget(self.btn_minimize, alignment=Qt.AlignVCenter)
        if is_fixed_parent:
            self.btn_maximize.hide()
        else:
            layout.addWidget(self.btn_maximize, alignment=Qt.AlignVCenter)
        layout.addWidget(self.btn_close, alignment=Qt.AlignVCenter)

    def set_settings_active(self, active: bool):
        self.btn_settings.blockSignals(True)
        self.btn_settings.setChecked(bool(active))
        self.btn_settings.blockSignals(False)

    def toggle_maximize(self):
        if (
            self.parent is not None
            and self.parent.minimumWidth() == self.parent.maximumWidth()
            and self.parent.minimumHeight() == self.parent.maximumHeight()
        ):
            return
        if self.parent.isMaximized():
            self.parent.showNormal()
        else:
            self.parent.showMaximized()

    def mouseDoubleClickEvent(self, event: QMouseEvent):
        if event.button() == Qt.LeftButton:
            self.toggle_maximize()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.LeftButton:
            try:
                ctypes.windll.user32.ReleaseCapture()
                hwnd = int(self.parent.winId())
                ctypes.windll.user32.SendMessageW(hwnd, 161, 2, 0)
                return
            except Exception:
                pass
        super().mousePressEvent(event)


class InteractiveKeyboardWidget(QWidget):
    """Unified flat-satin QPainter 4-zone live RGB preview and click-to-edit zone selector."""

    zone_clicked = Signal(int)

    def __init__(self, parent_app, parent=None):
        super().__init__(parent)
        self.parent_app = parent_app
        self.zones_editable = True
        self.live_preview_enabled = True
        self.hovered_zone = -1
        self._display_colors = [[255, 255, 255] for _ in range(4)]

        self.setMouseTracking(True)
        self.setMinimumHeight(106)
        self.setMaximumHeight(134)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(20)

    def set_zones_editable(self, editable: bool):
        self.zones_editable = bool(editable)
        self.setCursor(Qt.PointingHandCursor if self.zones_editable else Qt.ArrowCursor)
        self.update()

    def set_live_preview_enabled(self, enabled: bool):
        self.live_preview_enabled = bool(enabled)
        self.update()

    def _resolve_zone_colors(self):
        app = self.parent_app
        mode = getattr(app, "current_mode_name", "Off")

        if mode == "Off" or getattr(app, "_is_power_policy_forcing_off", False):
            return [[19, 19, 24] for _ in range(4)]

        if self.live_preview_enabled and hasattr(app, "effect_manager"):
            em = app.effect_manager
            with em._lock:
                has_active = em.active_effect is not None
                live = list(em.current_colors)
                if getattr(em.active_effect, "ignore_global_brightness", False):
                    bright_mult = 1.0
                else:
                    bright_mult = max(0.0, min(1.0, em.global_config.get("brightness", 100) / 100.0))
                dim_mult = getattr(em, "theater_dim_factor", 1.0)
                if em.active_effect and "ambient" in getattr(em.active_effect, "effect_name", "").lower():
                    dim_mult = 1.0
            scale = bright_mult * dim_mult
            if has_active and len(live) >= 12:
                return [
                    [
                        max(0, min(255, int(live[i * 3] * scale))),
                        max(0, min(255, int(live[i * 3 + 1] * scale))),
                        max(0, min(255, int(live[i * 3 + 2] * scale))),
                    ]
                    for i in range(4)
                ]

        if self.zones_editable:
            zc = getattr(app, "zone_colors", [[255, 255, 255] for _ in range(4)])
            bright = 1.0
            if hasattr(app, "bright_slider"):
                bright = max(0.18, app.bright_slider.value() / 100.0)
            return [
                [int(c[0] * bright), int(c[1] * bright), int(c[2] * bright)]
                for c in zc[:4]
            ]

        return [[24, 24, 31] for _ in range(4)]

    def _tick(self):
        if not self.isVisible():
            return
        new_colors = self._resolve_zone_colors()
        if new_colors != self._display_colors:
            self._display_colors = new_colors
            self.update()

    def refresh_now(self):
        self._display_colors = self._resolve_zone_colors()
        self.update()

    def _zone_rects(self):
        w = self.width()
        h = self.height()
        pad_x = 8.0
        pad_y = 8.0
        gap = 10.0
        inner_w = max(40.0, w - 2.0 * pad_x)
        inner_h = max(36.0, h - 2.0 * pad_y)
        zone_w = (inner_w - 3.0 * gap) / 4.0
        return [
            QRectF(pad_x + i * (zone_w + gap), pad_y, zone_w, inner_h)
            for i in range(4)
        ]

    def mouseMoveEvent(self, event: QMouseEvent):
        pos = event.position()
        hit = -1
        for i, rect in enumerate(self._zone_rects()):
            if rect.contains(pos):
                hit = i
                break
        if hit != self.hovered_zone:
            self.hovered_zone = hit
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        if self.hovered_zone != -1:
            self.hovered_zone = -1
            self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.LeftButton and self.zones_editable:
            pos = event.position()
            for i, rect in enumerate(self._zone_rects()):
                if rect.contains(pos):
                    self.zone_clicked.emit(i)
                    event.accept()
                    return
        super().mousePressEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        # Flat recessed keyboard chassis with smooth antialiased corners
        chassis_rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        painter.setPen(QPen(QColor("#22222B"), 1.0))
        painter.setBrush(QColor("#0D0D11"))
        painter.drawRoundedRect(chassis_rect, 10.0, 10.0)

        rects = self._zone_rects()
        static_zc = getattr(self.parent_app, "zone_colors", [[255, 255, 255] for _ in range(4)])

        for i, rect in enumerate(rects):
            r, g, b = self._display_colors[i]

            # Flat satin keycap color (zero radial or linear gradients)
            fill_r = int(18 + (r - 18) * 0.86)
            fill_g = int(18 + (g - 18) * 0.86)
            fill_b = int(24 + (b - 24) * 0.86)
            tile_col = QColor(
                max(0, min(255, fill_r)),
                max(0, min(255, fill_g)),
                max(0, min(255, fill_b)),
            )

            is_hovered = self.zones_editable and i == self.hovered_zone
            if is_hovered:
                painter.setPen(QPen(QColor(ACCENT), 1.6))
            else:
                border_col = (
                    QColor(255, 255, 255, 42 if self.zones_editable else 18)
                )
                painter.setPen(QPen(border_col, 1.0))

            painter.setBrush(tile_col)
            painter.drawRoundedRect(rect, 8.5, 8.5)

            # High-contrast zone label
            lum = (0.299 * fill_r + 0.587 * fill_g + 0.114 * fill_b) / 255.0
            label_col = (
                QColor("#09090B")
                if lum > 0.56
                else QColor(244, 244, 246, 225 if self.zones_editable else 100)
            )
            painter.setPen(label_col)
            painter.setFont(QFont(FONT_FAMILY, 9, QFont.DemiBold))

            if is_hovered:
                sr, sg, sb = static_zc[i] if i < len(static_zc) else (r, g, b)
                text = f"Zone {i + 1}\n#{sr:02X}{sg:02X}{sb:02X}"
            else:
                text = f"Z{i + 1}"
            painter.drawText(rect, Qt.AlignCenter, text)


class _ControlTitleLabel(QLabel):
    """QLabel that automatically splits 'Title: Value' updates into title + badge."""

    def __init__(self, initial_text: str, value_badge: QLabel, parent=None):
        self._value_badge = value_badge
        super().__init__(parent)
        self.setText(initial_text)

    def setText(self, text: str):
        if ":" in text:
            title, val = text.split(":", 1)
            super().setText(title.strip())
            self._value_badge.setText(val.strip())
        else:
            super().setText(text)
            self._value_badge.setText("")


class SlimControlRow(QWidget):
    """Minimalist two-line slider control row with value pill and micro steppers."""

    def __init__(
        self,
        title: str,
        min_val: int,
        max_val: int,
        default_val: int,
        tick_interval: int = 10,
        step: int = 5,
        parent=None,
    ):
        super().__init__(parent)
        self._step = step

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 2, 0, 2)
        root.setSpacing(6)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(6)

        self.value_badge = QLabel("")
        self.value_badge.setStyleSheet(
            "QLabel { color: #00E5FF; background-color: #12252C; "
            "border: 1px solid #1C4E59; border-radius: 6px; "
            "padding: 1px 8px; font-size: 11px; font-weight: 700; }"
            "QLabel:disabled { color: #52525E; background-color: #16161C; "
            "border-color: #22222B; }"
        )

        self.label = _ControlTitleLabel(title, self.value_badge)
        self.label.setStyleSheet(
            "QLabel { color: #D4D4DC; font-size: 12px; font-weight: 600; }"
            "QLabel:disabled { color: #5A5A66; }"
        )
        top.addWidget(self.label)
        top.addStretch()
        top.addWidget(self.value_badge)

        stepper_css = """
            QPushButton {
                background: #18181F;
                color: #8C8C9B;
                border: 1px solid #262631;
                border-radius: 6px;
                font-size: 12px;
                font-weight: 700;
                padding: 0px;
            }
            QPushButton:hover {
                background: #23232C;
                color: #F4F4F6;
                border-color: #363645;
            }
            QPushButton:disabled {
                background: transparent;
                color: #3D3D48;
                border-color: #1D1D25;
            }
        """

        self.btn_minus = QPushButton("−")
        self.btn_minus.setFixedSize(21, 21)
        self.btn_minus.setCursor(Qt.PointingHandCursor)
        self.btn_minus.setStyleSheet(stepper_css)

        self.btn_plus = QPushButton("+")
        self.btn_plus.setFixedSize(21, 21)
        self.btn_plus.setCursor(Qt.PointingHandCursor)
        self.btn_plus.setStyleSheet(stepper_css)

        top.addWidget(self.btn_minus)
        top.addWidget(self.btn_plus)
        root.addLayout(top)

        self.slider = AnimatedSlider(Qt.Horizontal)
        self.slider.setRange(min_val, max_val)
        self.slider.setValue(default_val)
        self.slider.setTickPosition(AnimatedSlider.NoTicks)
        self.slider.setFixedHeight(20)
        root.addWidget(self.slider)

        self.btn_minus.clicked.connect(
            lambda: self.slider.set_animated_value(
                max(self.slider.minimum(), self.slider.value() - self._step)
            )
        )
        self.btn_plus.clicked.connect(
            lambda: self.slider.set_animated_value(
                min(self.slider.maximum(), self.slider.value() + self._step)
            )
        )


class AllZonesColorBar(QPushButton):
    """Antialiased full-width bar below the 4 zones to select one color for all zones."""

    def __init__(self, initial_color=None, parent=None):
        super().__init__(parent)
        self._color = [255, 255, 255]
        self._hovered = False
        self._pressed = False
        self.set_color(initial_color or [255, 255, 255])
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(38)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setAttribute(Qt.WA_Hover, True)
        self.setMouseTracking(True)

    def set_color(self, rgb):
        if rgb and len(rgb) >= 3:
            self._color = [
                max(0, min(255, int(rgb[0]))),
                max(0, min(255, int(rgb[1]))),
                max(0, min(255, int(rgb[2]))),
            ]
        self.update()

    def color(self):
        return list(self._color)

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self._pressed = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.LeftButton and self.isEnabled():
            self._pressed = True
            self.update()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent):
        if self._pressed:
            self._pressed = False
            self.update()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        enabled = self.isEnabled()
        w = self.width()
        h = self.height()
        r, g, b = self._color

        outer_rect = QRectF(0.5, 0.5, w - 1.0, h - 1.0)
        if not enabled:
            bg_col = QColor("#101015")
            border_col = QColor("#1E1E26")
            border_w = 1.0
        elif self._pressed:
            bg_col = QColor("#181820")
            border_col = QColor(ACCENT)
            border_w = 1.4
        elif self._hovered:
            bg_col = QColor("#14141B")
            border_col = QColor(ACCENT)
            border_w = 1.4
        else:
            bg_col = QColor("#0D0D11")
            border_col = QColor("#22222B")
            border_w = 1.0

        painter.setPen(QPen(border_col, border_w))
        painter.setBrush(bg_col)
        painter.drawRoundedRect(outer_rect, 9.0, 9.0)

        pad_x = 12.0
        swatch_w = min(156.0, max(96.0, w * 0.24))
        swatch_h = 22.0
        swatch_x = w - pad_x - swatch_w
        swatch_y = (h - swatch_h) * 0.5
        swatch_rect = QRectF(swatch_x, swatch_y, swatch_w, swatch_h)

        # Left label
        text_right = swatch_x - 10.0
        title_rect = QRectF(pad_x, 0.0, max(40.0, text_right - pad_x), h)
        painter.setFont(QFont(FONT_FAMILY, 9, QFont.DemiBold))
        painter.setPen(QColor("#F4F4F6") if enabled else QColor("#52525E"))
        title_metrics = painter.fontMetrics()
        title_text = "All Zones"
        painter.drawText(title_rect, Qt.AlignVCenter | Qt.AlignLeft, title_text)

        title_w = title_metrics.horizontalAdvance(title_text)
        sub_x = pad_x + title_w + 10.0
        if text_right - sub_x > 70.0:
            sub_rect = QRectF(sub_x, 0.0, text_right - sub_x, h)
            painter.setFont(QFont(FONT_FAMILY, 8))
            painter.setPen(QColor("#8A8A99") if enabled else QColor("#454550"))
            sub_text = (
                "Apply one color to all zones"
                if enabled
                else "Locked by active effect"
            )
            painter.drawText(
                sub_rect,
                Qt.AlignVCenter | Qt.AlignLeft,
                painter.fontMetrics().elidedText(
                    sub_text, Qt.ElideRight, int(sub_rect.width())
                ),
            )

        # Right solid color bar swatch with hex label
        if enabled:
            fill_r = max(0, min(255, int(18 + (r - 18) * 0.90)))
            fill_g = max(0, min(255, int(18 + (g - 18) * 0.90)))
            fill_b = max(0, min(255, int(24 + (b - 24) * 0.90)))
            swatch_bg = QColor(fill_r, fill_g, fill_b)
            swatch_bd = (
                QColor(255, 255, 255, 95)
                if self._hovered
                else QColor(255, 255, 255, 45)
            )
            lum = (0.299 * fill_r + 0.587 * fill_g + 0.114 * fill_b) / 255.0
            hex_fg = QColor("#09090B") if lum > 0.56 else QColor("#F4F4F6")
        else:
            swatch_bg = QColor("#18181F")
            swatch_bd = QColor("#252530")
            hex_fg = QColor("#52525E")

        painter.setPen(QPen(swatch_bd, 1.0))
        painter.setBrush(swatch_bg)
        painter.drawRoundedRect(swatch_rect, 6.0, 6.0)

        painter.setFont(QFont(FONT_FAMILY, 8, QFont.DemiBold))
        painter.setPen(hex_fg)
        painter.drawText(swatch_rect, Qt.AlignCenter, f"#{r:02X}{g:02X}{b:02X}")


class CheckmarkBox(QCheckBox):
    """Crisp antialiased rounded checkmark toggle styled for dark obsidian surfaces."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self._hovered = False
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(28)

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def sizeHint(self):
        fm = self.fontMetrics()
        text_w = fm.horizontalAdvance(self.text())
        return QSize(16 + (8 + text_w if text_w else 0) + 6, 28)

    def minimumSizeHint(self):
        return self.sizeHint()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        enabled = self.isEnabled()
        checked = self.isChecked()
        box_size = 16.0
        box_x = 1.0
        box_y = (self.height() - box_size) * 0.5
        box_rect = QRectF(box_x, box_y, box_size, box_size)

        if not enabled:
            bg_col = QColor("#14141A")
            bd_col = QColor("#22222B")
            text_col = QColor("#52525E")
        elif checked:
            bg_col = QColor(ACCENT)
            bd_col = QColor(ACCENT)
            text_col = QColor("#F4F4F6")
        else:
            bg_col = QColor("#16161C")
            bd_col = QColor("#00E5FF") if self._hovered else QColor("#323240")
            text_col = QColor("#E4E4E9" if self._hovered else "#B4B4C2")

        painter.setPen(QPen(bd_col, 1.2 if (self._hovered or checked) else 1.0))
        painter.setBrush(bg_col)
        painter.drawRoundedRect(box_rect, 4.5, 4.5)

        if checked:
            check_pen = QPen(
                QColor("#09090B" if enabled else "#3A3A46"),
                1.9,
                Qt.SolidLine,
                Qt.RoundCap,
                Qt.RoundJoin,
            )
            painter.setPen(check_pen)
            painter.setBrush(Qt.NoBrush)
            path = QPainterPath()
            path.moveTo(box_x + 3.8, box_y + 8.3)
            path.lineTo(box_x + 6.7, box_y + 11.2)
            path.lineTo(box_x + 12.2, box_y + 4.9)
            painter.drawPath(path)

        if self.text():
            painter.setPen(text_col)
            painter.setFont(QFont(FONT_FAMILY, 9, QFont.DemiBold))
            text_rect = QRectF(
                box_x + box_size + 8.0,
                0.0,
                max(0.0, self.width() - (box_x + box_size + 8.0)),
                float(self.height()),
            )
            painter.drawText(text_rect, Qt.AlignVCenter | Qt.AlignLeft, self.text())
