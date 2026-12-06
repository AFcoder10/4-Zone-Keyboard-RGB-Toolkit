
import os
import sys
import subprocess

# Prevent OpenBLAS/OMP from spawning 15+ worker threads reserving ~500 MB when numpy loads
for _env_var in (
    "OPENBLAS_NUM_THREADS",
    "OMP_NUM_THREADS",
    "MKL_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
):
    os.environ.setdefault(_env_var, "1")

from utils.system_info import get_laptop_model
import time
import ctypes
import json
from ctypes.wintypes import MSG

try:
    import pynput  # noqa: F401
    HAS_PYNPUT = True
except ImportError:
    HAS_PYNPUT = False
try:
    import psutil

    HAS_PSUTIL = True
except ImportError:
    HAS_PSUTIL = False
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QColorDialog,
    QGridLayout,
    QSizePolicy,
    QStackedLayout,
    QSystemTrayIcon,
    QMenu,
    QComboBox,
    QInputDialog,
    QMessageBox,
    QDialog,
    QProgressDialog,
    QTextBrowser,
    QGraphicsOpacityEffect,
    QFrame,
    QFileDialog,
    QTabWidget,
    QScrollArea,
    QLineEdit,
    QAbstractItemView,
    QToolButton,
)
from PySide6.QtCore import (
    Qt,
    QSize,
    QTimer,
    QSettings,
    Signal,
    QThread,
    QPropertyAnimation,
    QEasingCurve,
    QUrl,
    Slot,
    QEvent,
)
from PySide6.QtGui import QColor, QIcon, QAction, QDesktopServices
from mobile_server import MobileServer
import winreg
from core.keyboard import RGBKeyboard
from core.manager import EffectManager
from core.theater_mode import (
    TheaterModeManager,
    DisplayOffManager,
    DisplayOffEventFilter,
    GUID_CONSOLE_DISPLAY_STATE,
    GUID_MONITOR_POWER_ON,
    GUID_SESSION_DISPLAY_STATUS,
)
from custom_builder_gui import (
    _normalize_hotkey_key_name,
    FadeDialog,
    AnimatedInfoIcon,
    LogsDialog,
    HotkeyDialog,
    GifSplashScreen,
    EffectStudioDialog,
)
from ui import (
    APP_STYLESHEET,
    SETTINGS_TABS_QSS,
    COMBO_QSS,
    MENU_QSS,
    PILL_BUTTON_QSS,
    ACCENT_BUTTON_QSS,
    DANGER_BUTTON_QSS,
    MainShellFrame,
    SurfaceCard,
    SmoothToggle,
    MinimalTitleBar,
    InteractiveKeyboardWidget,
    SlimControlRow,
    AllZonesColorBar,
    CheckmarkBox,
    apply_app_theme,
    enable_dark_titlebar,
    lock_fixed_dialog,
)
import threading
from threading import Lock
from collections import deque
import urllib.request
import urllib.error
import tempfile
import traceback


CURRENT_VERSION = "v4.1"


class SYSTEM_POWER_STATUS(ctypes.Structure):
    _fields_ = [
        ("ACLineStatus", ctypes.c_ubyte),
        ("BatteryFlag", ctypes.c_ubyte),
        ("BatteryLifePercent", ctypes.c_ubyte),
        ("SystemStatusFlag", ctypes.c_ubyte),
        ("BatteryLifeTime", ctypes.c_uint),
        ("BatteryFullLifeTime", ctypes.c_uint),
    ]


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_uint32),
        ("Data2", ctypes.c_uint16),
        ("Data3", ctypes.c_uint16),
        ("Data4", ctypes.c_ubyte * 8),
    ]


# Windows power mode overlay GUID for "Best power efficiency" (aka Energy Saver mode)
GUID_OVERLAY_BEST_POWER_EFFICIENCY = GUID(
    0x961CC777,
    0x2547,
    0x4F9D,
    (ctypes.c_ubyte * 8)(0x81, 0x74, 0x7D, 0x86, 0x18, 0x1B, 0x8A, 0x7A),
)

WM_POWERBROADCAST = 0x0218
PBT_POWERSETTINGCHANGE = 0x8013

class POWERBROADCAST_SETTING(ctypes.Structure):
    _fields_ = [
        ("PowerSetting", GUID),
        ("DataLength", ctypes.c_uint32),
        ("Data", ctypes.c_ubyte * 4),
    ]


def _guid_equals(a, b):
    return (
        a.Data1 == b.Data1
        and a.Data2 == b.Data2
        and a.Data3 == b.Data3
        and bytes(a.Data4) == bytes(b.Data4)
    )


# Battery cache: updated every 500ms to avoid expensive repeated calls in tight loops
_battery_cache = {"percent": 0, "charging": True, "last_update": 0}





def _resolve_original_exe_path():
    if not getattr(sys, "frozen", False):
        return None
    candidates = []
    if getattr(sys, "executable", None):
        candidates.append(os.path.abspath(sys.executable))
    if len(sys.argv) > 0 and sys.argv[0]:
        candidates.append(os.path.abspath(sys.argv[0]))
    for candidate in candidates:
        if candidate and os.path.exists(candidate):
            return candidate
    return candidates[0] if candidates else None


def _ps_escape(value):
    # Escape content for use in PowerShell double-quoted strings.
    return str(value).replace("`", "``").replace('"', '`"').replace("$", "`$")


def sanitized_child_env(base_env=None, include_pythonpath=False, force_re_extract=False):
    env = dict(base_env or os.environ)
    if force_re_extract:
        # PyInstaller one-file processes pass runtime extraction hints through
        # environment variables. If inherited by child processes after parent
        # teardown, they can reference deleted _MEI temp folders and trigger
        # "Failed to load Python DLL" errors.
        env.pop("_MEIPASS", None)
        env.pop("_MEIPASS2", None)
        for key in [k for k in env if k.startswith("_PYI_")]:
            env.pop(key, None)

        # Remove the temp folder from PATH (crucial to avoid "Python DLL not found"
        # if the child process inherits a PATH pointing to a deleted _MEI folder)
        if getattr(sys, "frozen", False):
            meipass = getattr(sys, "_MEIPASS", None)
            if meipass:
                # Find the PATH key (case-insensitive search for Windows compat)
                path_key = next((k for k in env if k.lower() == "path"), None)
                if path_key:
                    path_sep = os.pathsep
                    current_path_list = env[path_key].split(path_sep)

                    # Normalize paths for comparison
                    mei_normalized = os.path.normcase(os.path.abspath(meipass))

                    new_path_list = []
                    for p in current_path_list:
                        # Guard against empty paths which abspath might resolve to CWD
                        if not p.strip():
                            continue
                        p_normalized = os.path.normcase(os.path.abspath(p))
                        if p_normalized != mei_normalized:
                            new_path_list.append(p)

                    env[path_key] = path_sep.join(new_path_list)

        # Ensure frozen child re-exec starts with a fresh extraction context.
        env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"

    if include_pythonpath:
        env["PYTHONPATH"] = os.pathsep.join(sys.path)
    else:
        env.pop("PYTHONPATH", None)
    return env


# Simple in-memory log buffer that mirrors stdout/stderr and retains recent output
class LogBuffer:
    def __init__(self, orig_stream, max_chars=1_000_000):
        self.orig = orig_stream
        self.lock = Lock()
        self.lines = deque()
        self.max_chars = max_chars
        self.current_chars = 0

    def write(self, s):
        with self.lock:
            self.lines.append(s)
            self.current_chars += len(s)
            while self.current_chars > self.max_chars and self.lines:
                self.current_chars -= len(self.lines.popleft())
        try:
            self.orig.write(s)
        except Exception:
            pass

    def flush(self):
        try:
            self.orig.flush()
        except Exception:
            pass

    def get_text(self):
        with self.lock:
            return "".join(self.lines)

    def clear(self):
        with self.lock:
            self.lines.clear()
            self.current_chars = 0

    def isatty(self):
        if hasattr(self.orig, 'isatty'):
            return self.orig.isatty()
        return False


# Install global buffers so prints and errors are captured
_ORIG_STDOUT = sys.stdout
_ORIG_STDERR = sys.stderr
_STDOUT_BUFFER = LogBuffer(_ORIG_STDOUT)
_STDERR_BUFFER = LogBuffer(_ORIG_STDERR)
sys.stdout = _STDOUT_BUFFER
sys.stderr = _STDERR_BUFFER





class GlobalHotkeyListener(QThread):
    hotkey_triggered = Signal(str)
    any_key_pressed = Signal()

    def __init__(self, hotkeys_dict, parent=None):
        super().__init__(parent)
        import threading
        self.lock = threading.Lock()
        self.hotkeys_dict = hotkeys_dict
        self.modifiers = set()
        self.running = True
        self.paused = False
        self.listener = None
        self.trigger_cooldown_ms = 220
        self.last_trigger_times = {}

    def run(self):
        if not HAS_PYNPUT:
            return
        from pynput import keyboard

        def on_press(key):
            if not self.running:
                return False
            if self.paused:
                return

            try:
                self.any_key_pressed.emit()
            except Exception:
                pass

            # Map modifier keys
            with self.lock:
                if key in (keyboard.Key.ctrl_l, keyboard.Key.ctrl_r):
                    self.modifiers.add("ctrl")
                elif key in (keyboard.Key.alt_l, keyboard.Key.alt_r, keyboard.Key.alt_gr):
                    self.modifiers.add("alt")
                elif key in (keyboard.Key.shift_l, keyboard.Key.shift_r):
                    self.modifiers.add("shift")
                elif key in (keyboard.Key.cmd, keyboard.Key.cmd_l, keyboard.Key.cmd_r):
                    self.modifiers.add("win")
                else:
                    # Regular key pressed, build combination
                    parts = []
                    # Ensure the same order as the recorder: ctrl, alt, shift, win
                    if "ctrl" in self.modifiers:
                        parts.append("ctrl")
                    if "alt" in self.modifiers:
                        parts.append("alt")
                    if "shift" in self.modifiers:
                        parts.append("shift")
                    if "win" in self.modifiers:
                        parts.append("win")

                # Whether or not it was a modifier, we want to know if shift is active
                # for the normalization later
                shift_active = "shift" in self.modifiers

            if key not in (keyboard.Key.ctrl_l, keyboard.Key.ctrl_r, keyboard.Key.alt_l, keyboard.Key.alt_r, keyboard.Key.alt_gr, keyboard.Key.shift_l, keyboard.Key.shift_r, keyboard.Key.cmd, keyboard.Key.cmd_l, keyboard.Key.cmd_r):

                char = None
                try:
                    # Use canonical to get the unmodified character
                    # This avoids issues where Ctrl+A becomes \x01
                    if self.listener:
                        base_key = self.listener.canonical(key)
                        if hasattr(base_key, "char") and base_key.char:
                            char = base_key.char.lower()
                        elif hasattr(base_key, "name") and base_key.name:
                            char = base_key.name.lower()
                except Exception:
                    pass

                # Fallback to standard pynput key detection if canonical failed
                if not char:
                    try:
                        if hasattr(key, "char") and key.char:
                            char = key.char.lower()
                        elif hasattr(key, "name") and key.name:
                            char = key.name.lower()
                        elif hasattr(key, "vk") and key.vk:
                            # Final fallback for some Windows letters
                            if 65 <= key.vk <= 90:
                                char = chr(key.vk + 32)
                            else:
                                char = str(key.vk)
                    except Exception:
                        pass

                if char:
                    char = _normalize_hotkey_key_name(char, shift_active)

                    parts.append(char)
                    combo = "+".join(parts)
                    if combo in self.hotkeys_dict:
                        now = time.monotonic()
                        last_time = self.last_trigger_times.get(combo, 0)
                        if (now - last_time) * 1000 >= self.trigger_cooldown_ms:
                            self.last_trigger_times[combo] = now
                            self.hotkey_triggered.emit(combo)

        def on_release(key):
            with self.lock:
                if key in (keyboard.Key.ctrl_l, keyboard.Key.ctrl_r):
                    self.modifiers.discard("ctrl")
                elif key in (keyboard.Key.alt_l, keyboard.Key.alt_r, keyboard.Key.alt_gr):
                    self.modifiers.discard("alt")
                elif key in (keyboard.Key.shift_l, keyboard.Key.shift_r):
                    self.modifiers.discard("shift")
                elif key in (keyboard.Key.cmd, keyboard.Key.cmd_l, keyboard.Key.cmd_r):
                    self.modifiers.discard("win")

        self.listener = keyboard.Listener(on_press=on_press, on_release=on_release)
        with self.listener:
            try:
                self.listener.join()
            except Exception as e:
                print(f"Hotkey listener thread error: {e}")

    def update_hotkeys(self, new_hotkeys):
        self.hotkeys_dict = dict(new_hotkeys)

    def set_paused(self, paused):
        self.paused = bool(paused)
        if self.paused:
            with self.lock:
                self.modifiers.clear()

    def stop(self):
        self.running = False
        if self.listener:
            try:
                self.listener.stop()
            except Exception:
                pass
        self.quit()
        # Give the thread a moment to finish, but don't hang indefinitely
        if not self.wait(1000):
            # If it didn't finish, we might need to be more aggressive,
            # but usually quit/wait is enough if listener stopped.
            pass


class UpdateDownloader(QThread):
    progress = Signal(int)
    finished = Signal(str)
    error = Signal(str)

    def __init__(self, url):
        super().__init__()
        self.url = url
        self._is_canceled = False
        
    def cancel(self):
        self._is_canceled = True

    def run(self):
        try:
            req = urllib.request.Request(
                self.url, headers={"User-Agent": "Mozilla/5.0"}
            )
            with urllib.request.urlopen(req, timeout=30) as response:
                total_size = int(response.headers.get("content-length", 0))
                tmp_dir = tempfile.gettempdir()
                dest_path = os.path.join(tmp_dir, "4_Zone_Rgb_Toolkit_Updated.exe")

                with open(dest_path, "wb") as f:
                    downloaded = 0
                    while True:
                        if self._is_canceled:
                            return
                        chunk = response.read(65536)
                        if not chunk:
                            break
                        f.write(chunk)
                        downloaded += len(chunk)
                        if total_size > 0:
                            percent = int((downloaded / total_size) * 100)
                            self.progress.emit(percent)
                if not self._is_canceled:
                    if total_size > 0 and downloaded != total_size:
                        self.error.emit(f"Download incomplete: {downloaded}/{total_size} bytes")
                        return
                    try:
                        with open(dest_path, "rb") as bf:
                            if bf.read(2) != b"MZ":
                                self.error.emit("Downloaded file is corrupt (invalid executable).")
                                return
                    except Exception as e:
                        self.error.emit(f"Could not verify executable: {e}")
                        return
                    self.finished.emit(dest_path)
        except Exception as e:
            if not self._is_canceled:
                self.error.emit(str(e))

class RGBControllerApp(QMainWindow):
    # ***<module>.RGBControllerApp: Failure: Different bytecode
    update_available = Signal(str, str, str)

    def __init__(self):
        super().__init__()
        apply_app_theme(QApplication.instance())
        self.setWindowTitle("4 Zone Rgb Toolkit")

        self.laptop_model = get_laptop_model()
        self.custom_colors = [0] * 12
        self._remote_state_lock = Lock()
        self._remote_state = {}
        
        self.mobile_server = MobileServer(self, port=6767)
        self.mobile_server.start()
        
        try:
            from fastapi_server import FastAPIThread
            self.fastapi_server = FastAPIThread(self, port=8000)
            self.fastapi_server.start()
        except Exception as e:
            print(f"Failed to start FastAPI server: {e}")
        
        self.original_exe_path = _resolve_original_exe_path()
        self.setFixedSize(880, 590)
        self.icon_path = os.path.join(
            os.path.dirname(__file__), "assets", "rgb_wheel.ico"
        )
        self.setWindowIcon(QIcon(self.icon_path))
        self.setWindowFlags(
            Qt.Window
            | Qt.FramelessWindowHint
            | Qt.WindowSystemMenuHint
            | Qt.WindowMinimizeButtonHint
            | Qt.WindowCloseButtonHint
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        enable_dark_titlebar(self)
        self.setStyleSheet(APP_STYLESHEET)
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        master_layout = QVBoxLayout(central_widget)
        master_layout.setContentsMargins(0, 0, 0, 0)
        main_container = MainShellFrame()
        main_container.setObjectName("MainContainer")
        main_container.setProperty("maximized", False)
        self.main_container = main_container
        master_layout.addWidget(main_container)
        app_layout = QVBoxLayout(main_container)
        app_layout.setContentsMargins(0, 0, 0, 0)
        app_layout.setSpacing(0)
        self.title_bar = MinimalTitleBar(self, self.icon_path)
        app_layout.addWidget(self.title_bar)
        self.stack = QStackedLayout()
        app_layout.addLayout(self.stack)
        main_view = QWidget()
        main_layout = QHBoxLayout(main_view)
        QApplication.processEvents()
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        self.stack.addWidget(main_view)
        self.settings_view = QWidget()
        settings_layout = QVBoxLayout(self.settings_view)
        settings_layout.setContentsMargins(24, 16, 24, 20)
        settings_layout.setSpacing(12)
        settings_header = QHBoxLayout()
        settings_header.addWidget(
            QLabel(
                "Settings",
                styleSheet="color: #F4F4F6; font-size: 18px; font-weight: 700;",
            )
        )
        settings_header.addStretch()
        self.btn_close_settings = QPushButton("Done")
        self.btn_close_settings.setFixedHeight(28)
        self.btn_close_settings.setCursor(Qt.PointingHandCursor)
        self.btn_close_settings.setStyleSheet(ACCENT_BUTTON_QSS)
        self.btn_close_settings.clicked.connect(self.toggle_settings)
        settings_header.addWidget(self.btn_close_settings)
        settings_layout.addLayout(settings_header)
        self.settings_tabs = QTabWidget()
        self.settings_tabs.setStyleSheet(SETTINGS_TABS_QSS)

        general_tab = QWidget()
        general_layout = QVBoxLayout(general_tab)
        general_layout.setContentsMargins(0, 10, 0, 0)
        gen_scroll = QScrollArea()
        gen_scroll.setWidgetResizable(True)
        gen_scroll.setStyleSheet(
            "QScrollArea { border: none; background: transparent; } QWidget#GenScrollContent { background: transparent; }"
        )
        gen_content = QWidget()
        gen_content.setObjectName("GenScrollContent")
        gen_content_layout = QVBoxLayout(gen_content)
        gen_content_layout.setContentsMargins(4, 0, 10, 0)
        gen_content_layout.setSpacing(6)

        def create_section_header(title):
            container = QWidget()
            layout = QHBoxLayout(container)
            layout.setContentsMargins(0, 14, 0, 4)
            label = QLabel(title.upper())
            label.setStyleSheet(
                "color: #6E6E7D; font-size: 10px; font-weight: 700; letter-spacing: 1.2px;"
            )
            line = QFrame()
            line.setFrameShape(QFrame.HLine)
            line.setStyleSheet(
                "background: #1F1F27; height: 1px; border: none;"
            )
            layout.addWidget(label)
            layout.addWidget(line)
            layout.setStretch(1, 1)
            return container

        def add_setting_row(card_layout, toggle, tooltip_text, add_divider=True):
            row = QHBoxLayout()
            row.setContentsMargins(0, 2, 0, 2)
            row.setSpacing(10)
            row.addWidget(toggle, stretch=1)
            row.addWidget(AnimatedInfoIcon(tooltip_text))
            card_layout.addLayout(row)
            if add_divider:
                sep = QFrame()
                sep.setFixedHeight(1)
                sep.setStyleSheet("background-color: #1D1D25;")
                card_layout.addWidget(sep)

        # --- Section: Behavior ---
        gen_content_layout.addWidget(create_section_header("Application Behavior"))
        behavior_card = SurfaceCard(radius=12.0)
        behavior_card.setObjectName("SettingsCard")
        behavior_layout = QVBoxLayout(behavior_card)
        behavior_layout.setContentsMargins(16, 10, 16, 10)
        behavior_layout.setSpacing(6)

        self.minimize_to_tray_cb = SmoothToggle("Minimize to Tray")
        self.minimize_to_tray_cb.toggled.connect(self.save_settings)
        add_setting_row(
            behavior_layout,
            self.minimize_to_tray_cb,
            "Keeps the app running in the background system tray\nwhen you close the main window.",
        )

        self.launch_on_start_cb = SmoothToggle("Launch on Windows Startup")
        self.launch_on_start_cb.toggled.connect(self.save_settings)
        add_setting_row(
            behavior_layout,
            self.launch_on_start_cb,
            "Automatically starts the RGB toolkit silently\nwhen you log into Windows.",
        )

        self.start_minimized_cb = SmoothToggle("Start Minimized (System Tray)")
        self.start_minimized_cb.toggled.connect(self.on_start_minimized_toggled)
        add_setting_row(
            behavior_layout,
            self.start_minimized_cb,
            "Launches the application silently into the system tray\nwithout showing the main window.",
        )

        self.boot_gif_cb = SmoothToggle("Show Splash Screen on Boot")
        self.boot_gif_cb.toggled.connect(self.on_boot_gif_toggled)
        add_setting_row(
            behavior_layout,
            self.boot_gif_cb,
            "Plays the boot GIF animation when launching the app.",
        )

        self.auto_update_cb = SmoothToggle("Auto-Update (Silent)")
        self.auto_update_cb.toggled.connect(self.save_settings)
        add_setting_row(
            behavior_layout,
            self.auto_update_cb,
            "When enabled, the app will automatically download and apply\nnew updates on startup without prompting you.",
            add_divider=False,
        )

        gen_content_layout.addWidget(behavior_card)

        # --- Section: Power ---
        gen_content_layout.addWidget(create_section_header("Power Management"))
        power_card = SurfaceCard(radius=12.0)
        power_card.setObjectName("SettingsCard")
        power_layout = QVBoxLayout(power_card)
        power_layout.setContentsMargins(16, 10, 16, 10)
        power_layout.setSpacing(6)

        self.turn_off_unplugged_cb = SmoothToggle("Eco Mode: Turn off when unplugged")
        self.turn_off_unplugged_cb.toggled.connect(self.on_power_policy_setting_changed)
        add_setting_row(
            power_layout,
            self.turn_off_unplugged_cb,
            "Automatically turns off all RGB lighting to save power\nwhen the laptop charger is disconnected.",
        )

        self.turn_off_battery_saver_cb = SmoothToggle("Eco Mode: Turn off on Battery Saver")
        self.turn_off_battery_saver_cb.toggled.connect(self.on_power_policy_setting_changed)
        add_setting_row(
            power_layout,
            self.turn_off_battery_saver_cb,
            "Turns off RGB lighting when Windows\nenters Battery Saver mode.",
        )

        self.theater_mode_cb = SmoothToggle("Cinema Mode: Auto-dim in Fullscreen Video")
        self.theater_mode_cb.toggled.connect(self.on_theater_mode_setting_changed)
        add_setting_row(
            power_layout,
            self.theater_mode_cb,
            "Smoothly fades keyboard lighting away over 2.5s when watching\nfullscreen video (browsers, Netflix, VLC - except Ambient mode).\nInstantly wakes up on mouse movement or keypress.",
        )

        self.display_off_sync_cb = SmoothToggle("Display Sync: Turn off LEDs with display")
        self.display_off_sync_cb.toggled.connect(self.on_display_off_sync_changed)
        add_setting_row(
            power_layout,
            self.display_off_sync_cb,
            "Turns off keyboard lighting when your display turns off,\nand restores it when the display wakes up.",
            add_divider=False,
        )

        gen_content_layout.addWidget(power_card)

        # --- Section: Startup ---
        gen_content_layout.addWidget(create_section_header("Startup Configuration"))
        startup_box = SurfaceCard(radius=12.0)
        startup_box.setObjectName("SettingsCard")
        startup_layout = QVBoxLayout(startup_box)
        startup_layout.setContentsMargins(16, 12, 16, 12)
        startup_layout.setSpacing(8)
        startup_layout.addWidget(
            QLabel(
                "Default Startup Preset:",
                styleSheet="color: #9494A3; font-size: 12px; font-weight: 500;",
            )
        )
        self.startup_preset_combo = QComboBox()
        self.startup_preset_combo.setFixedHeight(32)
        self.startup_preset_combo.setStyleSheet(COMBO_QSS)
        self.startup_preset_combo.currentTextChanged.connect(self.save_settings)
        startup_layout.addWidget(self.startup_preset_combo)
        gen_content_layout.addWidget(startup_box)

        # --- Section: Maintenance ---
        gen_content_layout.addWidget(create_section_header("Maintenance & Tools"))
        maintenance_grid = QGridLayout()
        maintenance_grid.setSpacing(10)

        self.btn_view_logs = QPushButton("View Logs")
        self.btn_view_logs.setCursor(Qt.PointingHandCursor)
        self.btn_view_logs.setFixedHeight(36)
        self.btn_view_logs.setStyleSheet(ACCENT_BUTTON_QSS)
        self.btn_view_logs.clicked.connect(self.show_logs)
        maintenance_grid.addWidget(self.btn_view_logs, 0, 0)

        self.btn_clear_update_cache = QPushButton("Update Cache")
        self.btn_clear_update_cache.setCursor(Qt.PointingHandCursor)
        self.btn_clear_update_cache.setFixedHeight(36)
        self.btn_clear_update_cache.clicked.connect(self.clear_update_cache)
        maintenance_grid.addWidget(self.btn_clear_update_cache, 0, 1)

        self.btn_clear_cache = QPushButton("Reset Application")
        self.btn_clear_cache.setCursor(Qt.PointingHandCursor)
        self.btn_clear_cache.setFixedHeight(40)
        self.btn_clear_cache.setStyleSheet(DANGER_BUTTON_QSS)
        self.btn_clear_cache.clicked.connect(self.clear_cache)
        maintenance_grid.addWidget(self.btn_clear_cache, 1, 0, 1, 2)

        gen_content_layout.addLayout(maintenance_grid)

        version_label = QLabel(f"Version: {CURRENT_VERSION}  •  Model: {self.laptop_model}")
        version_label.setAlignment(Qt.AlignCenter)
        version_label.setStyleSheet(
            'color: #5A5A66; margin-top: 20px; font-size: 10px; font-weight: bold; font-family: "Nohemi", "Segoe UI Variable", sans-serif;'
        )
        gen_content_layout.addWidget(version_label)

        gen_content_layout.addStretch()
        gen_scroll.setWidget(gen_content)
        general_layout.addWidget(gen_scroll)
        self.settings_tabs.addTab(general_tab, "General")
        # --- Hotkeys Tab ---
        hotkeys_tab = QWidget()
        hotkeys_tab_layout = QVBoxLayout(hotkeys_tab)
        hotkeys_tab_layout.setContentsMargins(0, 0, 0, 0)
        hotkeys_tab_layout.setSpacing(0)

        hotkeys_scroll = QScrollArea()
        hotkeys_scroll.setWidgetResizable(True)
        hotkeys_scroll.setFrameShape(QFrame.NoFrame)
        hotkeys_scroll.setStyleSheet(
            "QScrollArea { border: none; background: transparent; }"
        )

        hotkeys_content = QWidget()
        hotkeys_layout = QVBoxLayout(hotkeys_content)
        hotkeys_layout.setContentsMargins(14, 14, 14, 14)
        hotkeys_layout.setSpacing(10)

        self.hotkeys_filter_input = QLineEdit()
        self.hotkeys_filter_input.setPlaceholderText("Search hotkeys...")
        self.hotkeys_filter_input.setClearButtonEnabled(True)
        self.hotkeys_filter_input.setFixedHeight(34)
        hotkeys_layout.addWidget(self.hotkeys_filter_input)
        self.hotkeys_filter_input.textChanged.connect(self.apply_hotkeys_filter)

        self.hotkeys_list = QListWidget()
        self.hotkeys_list.setMinimumHeight(130)
        self.hotkeys_list.setMaximumHeight(300)
        self.hotkeys_list.setSpacing(3)
        self.hotkeys_list.setStyleSheet("""
            QListWidget {
                background: #131318;
                border: 1px solid #22222B;
                border-radius: 10px;
                padding: 5px;
                outline: none;
            }
            QListWidget::item {
                background: #18181F;
                border-radius: 7px;
                padding: 9px 12px;
                color: #F4F4F6;
                margin: 2px 4px;
            }
            QListWidget::item:selected {
                background: #13252C;
                color: #00E5FF;
                border: 1px solid #1C5A66;
            }
        """)
        self.hotkeys_list.itemDoubleClicked.connect(self.on_hotkey_item_activated)
        hotkeys_layout.addWidget(self.hotkeys_list)

        plus_icon_path = os.path.join(
            os.path.dirname(__file__), "assets", "plus.svg"
        ).replace("\\", "/")
        minus_icon_path = os.path.join(
            os.path.dirname(__file__), "assets", "minus.svg"
        ).replace("\\", "/")

        hotkey_btns_row = QHBoxLayout()
        hotkey_btns_row.setSpacing(10)

        self.btn_add_hotkey = QPushButton(" Add Hotkey")
        self.btn_add_hotkey.setCursor(Qt.PointingHandCursor)
        self.btn_add_hotkey.setIcon(QIcon(plus_icon_path))
        self.btn_add_hotkey.setFixedHeight(35)
        self.btn_add_hotkey.clicked.connect(self.add_hotkey)
        self.btn_add_hotkey.setStyleSheet(ACCENT_BUTTON_QSS)

        self.btn_remove_hotkey = QPushButton(" Remove Selected")
        self.btn_remove_hotkey.setCursor(Qt.PointingHandCursor)
        self.btn_remove_hotkey.setIcon(QIcon(minus_icon_path))
        self.btn_remove_hotkey.setFixedHeight(35)
        self.btn_remove_hotkey.clicked.connect(self.remove_hotkey)

        self.btn_clear_hotkeys = QPushButton(" Clear All")
        self.btn_clear_hotkeys.setCursor(Qt.PointingHandCursor)
        self.btn_clear_hotkeys.setFixedHeight(35)
        self.btn_clear_hotkeys.clicked.connect(self.clear_all_hotkeys)
        self.btn_clear_hotkeys.setStyleSheet(DANGER_BUTTON_QSS)

        hotkey_btns_row.addWidget(self.btn_add_hotkey)
        hotkey_btns_row.addWidget(self.btn_remove_hotkey)
        hotkey_btns_row.addWidget(self.btn_clear_hotkeys)
        hotkeys_layout.addLayout(hotkey_btns_row)

        hotkey_io_row = QHBoxLayout()
        hotkey_io_row.setSpacing(10)

        self.btn_export_hotkeys = QPushButton("Export Hotkeys")
        self.btn_export_hotkeys.setCursor(Qt.PointingHandCursor)
        self.btn_export_hotkeys.setFixedHeight(32)
        self.btn_export_hotkeys.clicked.connect(self.export_hotkeys)

        self.btn_import_hotkeys = QPushButton("Import Hotkeys")
        self.btn_import_hotkeys.setCursor(Qt.PointingHandCursor)
        self.btn_import_hotkeys.setFixedHeight(32)
        self.btn_import_hotkeys.clicked.connect(self.import_hotkeys)

        hotkey_io_row.addWidget(self.btn_export_hotkeys)
        hotkey_io_row.addWidget(self.btn_import_hotkeys)
        hotkeys_layout.addLayout(hotkey_io_row)

        hotkeys_layout.addStretch()
        if not HAS_PYNPUT:
            hotkeys_layout.addWidget(
                QLabel(
                    "⚠️ 'pynput' not installed. Hotkeys will not work globally.",
                    styleSheet="color: #F87171; font-size: 12px; margin-top: 10px;",
                )
            )
        else:
            hotkeys_layout.addWidget(
                QLabel(
                    "ⓘ Hotkeys work globally, even when minimized.",
                    styleSheet="color: #9494A3; font-size: 11px; margin-top: 10px;",
                )
            )

        hotkeys_scroll.setWidget(hotkeys_content)
        hotkeys_tab_layout.addWidget(hotkeys_scroll)

        self.update_hotkeys_list_height()

        self.settings_tabs.addTab(hotkeys_tab, "Hotkeys")
        settings_layout.addWidget(self.settings_tabs)
        self.stack.addWidget(self.settings_view)

        self.tray_icon = QSystemTrayIcon(self)
        self.tray_icon.setIcon(QIcon(self.icon_path))
        tray_menu = QMenu()
        restore_action = QAction("Restore", self)
        restore_action.triggered.connect(self.restore_app)
        quit_action = QAction("Quit", self)
        quit_action.triggered.connect(self.tray_quit)
        tray_menu.addAction(restore_action)
        tray_menu.addAction(quit_action)
        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.activated.connect(self.on_tray_activated)
        self.tray_icon.show()
        from core.config import SOFTWARE_MODES, HARDWARE_MODES, DEFAULT_CONTROL_SETTINGS, DEFAULT_MODE_SETTINGS
        self.SOFTWARE_MODES = list(SOFTWARE_MODES)
        self.HARDWARE_MODES = HARDWARE_MODES
        self.default_control_settings = dict(DEFAULT_CONTROL_SETTINGS)
        self.DEFAULT_MODE_SETTINGS = DEFAULT_MODE_SETTINGS
        self.mode_settings = self.build_default_mode_settings()
        self.wave_direction = "right"
        self.smooth_wave_direction = "right"
        self.zone_colors = [
            [255, 255, 255],
            [255, 255, 255],
            [255, 255, 255],
            [255, 255, 255],
        ]
        self.color_buttons = []
        self.global_color = [255, 255, 255]
        self.presets = {}

        # --- Left Sidebar (Modes + Presets) ---
        self.sidebar_panel = QWidget()
        self.sidebar_panel.setObjectName("SidebarPanel")
        self.sidebar_panel.setFixedWidth(238)
        self.sidebar_panel.setStyleSheet("QWidget#SidebarPanel { background: transparent; border: none; }")
        self.main_container.set_sidebar_widget(self.sidebar_panel)
        sidebar_layout = QVBoxLayout(self.sidebar_panel)
        sidebar_layout.setContentsMargins(12, 14, 12, 14)
        sidebar_layout.setSpacing(10)

        modes_eyebrow = QLabel("LIGHTING MODES")
        modes_eyebrow.setProperty("class", "SectionEyebrow")
        sidebar_layout.addWidget(modes_eyebrow)

        # Full-width segmented category filter bar
        filter_bar = SurfaceCard(radius=8.0, bg_color="#131318", border_color="#22222B")
        filter_row = QHBoxLayout(filter_bar)
        filter_row.setContentsMargins(3, 3, 3, 3)
        filter_row.setSpacing(2)
        self._mode_filter = "all"
        self._mode_filter_buttons = {}
        for cat_key, cat_label in (("all", "All"), ("hardware", "HW"), ("software", "FX"), ("custom", "Custom")):
            fbtn = QPushButton(cat_label)
            fbtn.setCheckable(True)
            fbtn.setChecked(cat_key == "all")
            fbtn.setFixedHeight(24)
            fbtn.setCursor(Qt.PointingHandCursor)
            fbtn.setStyleSheet(
                "QPushButton { background: transparent; color: #7C7C8C; border: none; "
                "border-radius: 6px; padding: 0 6px; font-size: 11px; font-weight: 600; }"
                "QPushButton:hover { color: #F4F4F6; background: #1A1A21; }"
                "QPushButton:checked { background: #13252C; color: #00E5FF; }"
            )
            fbtn.clicked.connect(lambda _=False, k=cat_key: self.set_mode_filter(k))
            self._mode_filter_buttons[cat_key] = fbtn
            filter_row.addWidget(fbtn, stretch=1)
        sidebar_layout.addWidget(filter_bar)

        self.mode_list = QListWidget()
        self.mode_list.setObjectName("ModeList")
        self.mode_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.mode_list.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.mode_list.verticalScrollBar().setSingleStep(15)
        self.mode_list.setSpacing(1)
        self.mode_list.addItems(self.HARDWARE_MODES + self.SOFTWARE_MODES)
        self.mode_list.setCurrentRow(0)
        self.mode_list.currentTextChanged.connect(self.on_mode_changed)
        sidebar_layout.addWidget(self.mode_list, stretch=1)

        sidebar_sep = QFrame()
        sidebar_sep.setFixedHeight(1)
        sidebar_sep.setStyleSheet("background-color: #1D1D25;")
        sidebar_layout.addWidget(sidebar_sep)

        # Compact Presets card at bottom of sidebar
        preset_group = SurfaceCard(radius=12.0)
        self.preset_group = preset_group
        preset_card_layout = QVBoxLayout(preset_group)
        preset_card_layout.setContentsMargins(10, 10, 10, 10)
        preset_card_layout.setSpacing(8)

        preset_hdr = QHBoxLayout()
        preset_hdr.setContentsMargins(0, 0, 0, 0)
        preset_eyebrow = QLabel("PRESETS")
        preset_eyebrow.setProperty("class", "SectionEyebrow")
        preset_hdr.addWidget(preset_eyebrow)
        preset_hdr.addStretch()
        preset_card_layout.addLayout(preset_hdr)

        preset_row = QHBoxLayout()
        preset_row.setContentsMargins(0, 0, 0, 0)
        preset_row.setSpacing(6)

        self.preset_combo = QComboBox()
        self.preset_combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.preset_combo.setFixedHeight(30)
        self.preset_combo.setStyleSheet(COMBO_QSS)
        self.preset_combo.activated.connect(self.apply_preset_from_ui)

        self.btn_save_preset = QPushButton("+")
        self.btn_save_preset.setFixedSize(30, 30)
        self.btn_save_preset.setCursor(Qt.PointingHandCursor)
        self.btn_save_preset.setToolTip("Save current state as a new preset")
        self.btn_save_preset.setStyleSheet(
            "QPushButton { background: #12252C; color: #00E5FF; border: 1px solid #1C5A66; border-radius: 8px; font-size: 15px; font-weight: 700; padding: 0; }"
            "QPushButton:hover { background: #00E5FF; color: #09090B; border-color: #00E5FF; }"
        )
        self.btn_save_preset.clicked.connect(self.save_new_preset)

        self.btn_preset_menu = QToolButton()
        self.btn_preset_menu.setText("⋯")
        self.btn_preset_menu.setFixedSize(30, 30)
        self.btn_preset_menu.setCursor(Qt.PointingHandCursor)
        self.btn_preset_menu.setPopupMode(QToolButton.InstantPopup)
        self.btn_preset_menu.setToolTip("Manage presets (Delete, Import, Export)")
        self.btn_preset_menu.setStyleSheet(
            "QToolButton { background: #18181F; color: #9494A3; border: 1px solid #282833; border-radius: 8px; font-size: 14px; font-weight: 700; padding: 0; }"
            "QToolButton:hover { background: #23232C; color: #F4F4F6; border-color: #363645; }"
            "QToolButton::menu-indicator { image: none; }"
        )
        preset_menu = QMenu(self.btn_preset_menu)
        preset_menu.setStyleSheet(MENU_QSS)
        act_del = preset_menu.addAction("Delete Selected Preset")
        act_del.triggered.connect(self.delete_preset)
        preset_menu.addSeparator()
        act_imp = preset_menu.addAction("Import Presets...")
        act_imp.triggered.connect(self.import_presets)
        act_exp = preset_menu.addAction("Export Presets...")
        act_exp.triggered.connect(self.export_presets)
        self.btn_preset_menu.setMenu(preset_menu)

        preset_row.addWidget(self.preset_combo, stretch=1)
        preset_row.addWidget(self.btn_save_preset)
        preset_row.addWidget(self.btn_preset_menu)
        preset_card_layout.addLayout(preset_row)
        sidebar_layout.addWidget(preset_group)

        main_layout.addWidget(self.sidebar_panel)

        # --- Right Main Canvas ---
        canvas_scroll = QScrollArea()
        canvas_scroll.setWidgetResizable(True)
        canvas_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        canvas_scroll.setFrameShape(QFrame.NoFrame)
        canvas_scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")

        canvas_widget = QWidget()
        canvas_widget.setStyleSheet("background: transparent;")
        canvas_layout = QVBoxLayout(canvas_widget)
        canvas_layout.setContentsMargins(20, 16, 20, 20)
        canvas_layout.setSpacing(14)

        # Card 1: Unified Interactive 4-Zone Keyboard + Live Preview
        self.colors_group = SurfaceCard(radius=12.0)
        self.preview_panel = self.colors_group
        zone_card_layout = QVBoxLayout(self.colors_group)
        zone_card_layout.setContentsMargins(16, 14, 16, 14)
        zone_card_layout.setSpacing(10)

        zone_hdr = QHBoxLayout()
        zone_hdr.setContentsMargins(0, 0, 0, 0)
        zone_hdr.setSpacing(10)

        zone_title_col = QVBoxLayout()
        zone_title_col.setContentsMargins(0, 0, 0, 0)
        zone_title_col.setSpacing(2)

        zone_eyebrow = QLabel("Keyboard Zones")
        zone_eyebrow.setStyleSheet("color: #F4F4F6; font-size: 15px; font-weight: 700;")
        zone_title_col.addWidget(zone_eyebrow)

        self.zone_hint_label = QLabel("Click a zone or bar below to customize")
        self.zone_hint_label.setStyleSheet("color: #9494A3; font-size: 12px;")
        zone_title_col.addWidget(self.zone_hint_label)
        zone_hdr.addLayout(zone_title_col, stretch=1)

        self.btn_preview_toggle_small = QPushButton("Live Preview")
        self.btn_preview_toggle_small.setCheckable(True)
        self.btn_preview_toggle_small.setChecked(True)
        self.btn_preview_toggle_small.setCursor(Qt.PointingHandCursor)
        self.btn_preview_toggle_small.setFixedHeight(27)
        self.btn_preview_toggle_small.setStyleSheet(PILL_BUTTON_QSS)
        self.btn_preview_toggle_small.setToolTip("Toggle live animated RGB preview")
        self.btn_preview_toggle_small.clicked.connect(self.set_preview_visible)
        zone_hdr.addWidget(self.btn_preview_toggle_small, alignment=Qt.AlignVCenter)

        zone_card_layout.addLayout(zone_hdr)

        self.interactive_keyboard = InteractiveKeyboardWidget(self, self.colors_group)
        self.interactive_keyboard.zone_clicked.connect(self.pick_color)
        self.embedded_preview = self.interactive_keyboard
        self.preview_enabled = True
        self.preview_user_enabled = True
        self.preview_forced_by_mode = False
        zone_card_layout.addWidget(self.interactive_keyboard)

        self.global_color_btn = AllZonesColorBar(self.global_color, self.colors_group)
        self.global_color_btn.setToolTip("Set a unified color across all 4 keyboard zones")
        self.global_color_btn.clicked.connect(self.pick_global_color)
        zone_card_layout.addWidget(self.global_color_btn)

        canvas_layout.addWidget(self.colors_group)

        # Card 2: Active Mode & Dynamic Controls
        controls_card = SurfaceCard(radius=12.0)
        controls_card_layout = QVBoxLayout(controls_card)
        controls_card_layout.setContentsMargins(18, 16, 18, 16)
        controls_card_layout.setSpacing(12)

        mode_hdr = QHBoxLayout()
        mode_hdr.setContentsMargins(0, 0, 0, 0)
        mode_hdr.setSpacing(10)

        mode_title_col = QVBoxLayout()
        mode_title_col.setContentsMargins(0, 0, 0, 0)
        mode_title_col.setSpacing(2)

        self.active_mode_title = QLabel("Off")
        self.active_mode_title.setStyleSheet(
            "color: #F4F4F6; font-size: 17px; font-weight: 700;"
        )
        mode_title_col.addWidget(self.active_mode_title)

        self.mode_description_label = QLabel(
            "Select an effect to see a quick description."
        )
        self.mode_description_label.setWordWrap(True)
        self.mode_description_label.setStyleSheet(
            "color: #9494A3; font-size: 12px;"
        )
        mode_title_col.addWidget(self.mode_description_label)
        mode_hdr.addLayout(mode_title_col, stretch=1)

        self.btn_reset_mode = QPushButton("Reset")
        self.btn_reset_mode.setFixedHeight(28)
        self.btn_reset_mode.setCursor(Qt.PointingHandCursor)
        self.btn_reset_mode.setToolTip("Reset this mode's controls to defaults")
        self.btn_reset_mode.setStyleSheet(
            "QPushButton { background: transparent; color: #9494A3; border: 1px solid #262631; border-radius: 7px; padding: 0 12px; font-size: 11px; font-weight: 600; }"
            "QPushButton:hover { background: #261E14; border-color: #705425; color: #FBBF24; }"
        )
        self.btn_reset_mode.clicked.connect(self.reset_current_mode_settings)
        mode_hdr.addWidget(self.btn_reset_mode, alignment=Qt.AlignTop)

        controls_card_layout.addLayout(mode_hdr)

        hdr_divider = QFrame()
        hdr_divider.setFixedHeight(1)
        hdr_divider.setStyleSheet("background-color: #1F1F27;")
        controls_card_layout.addWidget(hdr_divider)

        self.controls_slot = QWidget()
        self.controls_slot.setStyleSheet("background: transparent;")
        controls_layout = QVBoxLayout(self.controls_slot)
        controls_layout.setContentsMargins(0, 2, 0, 0)
        controls_layout.setSpacing(10)

        self.off_hint_label = QLabel(
            "Lighting is turned off. Pick any hardware, software, or custom mode from the sidebar to light up your keyboard."
        )
        self.off_hint_label.setWordWrap(True)
        self.off_hint_label.setStyleSheet("color: #6E6E7D; font-size: 12px; padding: 6px 0;")
        self.off_hint_label.hide()
        controls_layout.addWidget(self.off_hint_label)

        # Brightness
        self.bright_row = SlimControlRow("Brightness: 100%", 0, 100, 100, 10, 5)
        self.bright_label = self.bright_row.label
        self.bright_slider = self.bright_row.slider
        self.btn_bright_minus = self.bright_row.btn_minus
        self.btn_bright_plus = self.bright_row.btn_plus
        self.bright_slider.valueChanged.connect(self.on_bright_changed)
        controls_layout.addWidget(self.bright_row)
        self.bright_widgets = [self.bright_row]

        # Vibrance
        self.vibrance_row = SlimControlRow("Vibrance: 1.8x", 5, 30, 18, 5, 2)
        self.vibrance_label = self.vibrance_row.label
        self.vibrance_slider = self.vibrance_row.slider
        self.btn_vib_minus = self.vibrance_row.btn_minus
        self.btn_vib_plus = self.vibrance_row.btn_plus
        self.vibrance_slider.valueChanged.connect(self.on_vibrance_changed)
        controls_layout.addWidget(self.vibrance_row)
        self.vibrance_widgets = [self.vibrance_row]
        self.vibrance_row.hide()

        # Speed
        self.speed_row = SlimControlRow("Animation Speed: 20%", 1, 100, 20, 10, 5)
        self.speed_label = self.speed_row.label
        self.speed_slider = self.speed_row.slider
        self.btn_speed_minus = self.speed_row.btn_minus
        self.btn_speed_plus = self.speed_row.btn_plus
        self.speed_slider.valueChanged.connect(self.on_speed_changed)
        controls_layout.addWidget(self.speed_row)
        self.speed_widgets = [self.speed_row]

        # Storm Intensity (Lightning)
        self.storm_row = SlimControlRow("Storm Intensity: 50%", 1, 100, 50, 5, 5)
        self.storm_label = self.storm_row.label
        self.storm_slider = self.storm_row.slider
        self.btn_storm_minus = self.storm_row.btn_minus
        self.btn_storm_plus = self.storm_row.btn_plus
        self.storm_slider.valueChanged.connect(self.on_storm_changed)
        controls_layout.addWidget(self.storm_row)
        self.storm_widgets = [self.storm_row]
        self.storm_row.hide()

        # Ambient FPS
        self.ambient_fps_row = SlimControlRow("Ambient FPS: 25", 5, 60, 25, 5, 5)
        self.ambient_fps_label = self.ambient_fps_row.label
        self.ambient_fps_slider = self.ambient_fps_row.slider
        self.btn_ambient_fps_minus = self.ambient_fps_row.btn_minus
        self.btn_ambient_fps_plus = self.ambient_fps_row.btn_plus
        self.ambient_fps_slider.valueChanged.connect(self.on_ambient_fps_changed)
        controls_layout.addWidget(self.ambient_fps_row)
        self.ambient_fps_widgets = [self.ambient_fps_row]
        self.ambient_fps_row.hide()

        # Flicker Reduction (Audio Visualizer)
        self.flicker_row = SlimControlRow("Flicker Reduction: 0", 0, 50, 0, 5, 5)
        self.flicker_label = self.flicker_row.label
        self.flicker_slider = self.flicker_row.slider
        self.btn_flicker_minus = self.flicker_row.btn_minus
        self.btn_flicker_plus = self.flicker_row.btn_plus
        self.flicker_slider.valueChanged.connect(self.on_flicker_changed)
        controls_layout.addWidget(self.flicker_row)
        self.flicker_widgets = [self.flicker_row]
        self.flicker_row.hide()

        self.control_value_labels = [
            self.bright_label,
            self.vibrance_label,
            self.speed_label,
            self.storm_label,
            self.ambient_fps_label,
            self.flicker_label,
        ]

        # Wave direction toggle (for hardware Wave mode)
        self.wave_dir_widget = QWidget()
        wave_dir_layout = QHBoxLayout(self.wave_dir_widget)
        wave_dir_layout.setContentsMargins(0, 0, 0, 0)
        wave_dir_layout.setSpacing(6)
        self.wave_dir_left_btn = QPushButton("Left")
        self.wave_dir_right_btn = QPushButton("Right")
        for btn in (self.wave_dir_left_btn, self.wave_dir_right_btn):
            btn.setCheckable(True)
            btn.setFixedHeight(28)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setStyleSheet(PILL_BUTTON_QSS)
        self.wave_dir_right_btn.setChecked(True)
        self.wave_dir_left_btn.clicked.connect(lambda: self.set_wave_direction("left"))
        self.wave_dir_right_btn.clicked.connect(lambda: self.set_wave_direction("right"))
        wave_dir_layout.addWidget(self.wave_dir_left_btn)
        wave_dir_layout.addWidget(self.wave_dir_right_btn)
        self.wave_dir_widget.hide()

        # Smooth Wave direction toggle (software Smooth Wave)
        self.smooth_wave_dir_widget = QWidget()
        smooth_wave_dir_layout = QHBoxLayout(self.smooth_wave_dir_widget)
        smooth_wave_dir_layout.setContentsMargins(0, 0, 0, 0)
        smooth_wave_dir_layout.setSpacing(6)
        self.smooth_wave_dir_left_btn = QPushButton("Left")
        self.smooth_wave_dir_right_btn = QPushButton("Right")
        for btn in (self.smooth_wave_dir_left_btn, self.smooth_wave_dir_right_btn):
            btn.setCheckable(True)
            btn.setFixedHeight(28)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setStyleSheet(PILL_BUTTON_QSS)
        self.smooth_wave_dir_right_btn.setChecked(True)
        self.smooth_wave_dir_left_btn.clicked.connect(lambda: self.set_smooth_wave_direction("left"))
        self.smooth_wave_dir_right_btn.clicked.connect(lambda: self.set_smooth_wave_direction("right"))
        smooth_wave_dir_layout.addWidget(self.smooth_wave_dir_left_btn)
        smooth_wave_dir_layout.addWidget(self.smooth_wave_dir_right_btn)
        self.smooth_wave_dir_widget.hide()

        # Mode option pills & combos
        self.scanner_rainbow_cb = QPushButton("Rainbow Sweep")
        self.scanner_rainbow_cb.setCheckable(True)
        self.scanner_rainbow_cb.setFixedHeight(28)
        self.scanner_rainbow_cb.setCursor(Qt.PointingHandCursor)
        self.scanner_rainbow_cb.setStyleSheet(PILL_BUTTON_QSS)
        self.scanner_rainbow_cb.clicked.connect(self.on_scanner_rainbow_toggled)
        self.scanner_rainbow_cb.hide()

        self.reactive_rainbow_cb = QPushButton("Rainbow Reactive")
        self.reactive_rainbow_cb.setCheckable(True)
        self.reactive_rainbow_cb.setFixedHeight(28)
        self.reactive_rainbow_cb.setCursor(Qt.PointingHandCursor)
        self.reactive_rainbow_cb.setStyleSheet(PILL_BUTTON_QSS)
        self.reactive_rainbow_cb.clicked.connect(self.on_reactive_rainbow_toggled)
        self.reactive_rainbow_cb.hide()

        self.wave_fill_cb = QPushButton("Fill Mode")
        self.wave_fill_cb.setCheckable(True)
        self.wave_fill_cb.setFixedHeight(28)
        self.wave_fill_cb.setCursor(Qt.PointingHandCursor)
        self.wave_fill_cb.setStyleSheet(PILL_BUTTON_QSS)
        self.wave_fill_cb.clicked.connect(self.on_wave_fill_toggled)
        self.wave_fill_cb.hide()

        self.wave_fill_black_cb = CheckmarkBox("Fill with Black")
        self.wave_fill_black_cb.setToolTip(
            "Alternate each color wipe with a smooth fade to black (Color → Black → Color)"
        )
        self.wave_fill_black_cb.clicked.connect(self.on_wave_fill_black_toggled)
        self.wave_fill_black_cb.hide()

        self.smooth_wave_palette_combo = QComboBox()
        self.smooth_wave_palette_combo.addItems(["RGBW", "Pastel", "Custom 4-Color"])
        self.smooth_wave_palette_combo.setCurrentText("RGBW")
        self.smooth_wave_palette_combo.setFixedSize(145, 28)
        self.smooth_wave_palette_combo.setCursor(Qt.PointingHandCursor)
        self.smooth_wave_palette_combo.setStyleSheet(COMBO_QSS)
        self.smooth_wave_palette_combo.currentTextChanged.connect(
            self.on_smooth_wave_palette_changed
        )
        self.smooth_wave_palette_combo.hide()

        self.reactive_style_combo = QComboBox()
        self.reactive_style_combo.addItems(["Fade", "Ripple"])
        self.reactive_style_combo.setCurrentText("Fade")
        self.reactive_style_combo.setFixedSize(130, 28)
        self.reactive_style_combo.setCursor(Qt.PointingHandCursor)
        self.reactive_style_combo.setStyleSheet(COMBO_QSS)
        self.reactive_style_combo.currentTextChanged.connect(
            self.on_reactive_style_changed
        )
        self.reactive_style_combo.hide()

        self.ambient_region_combo = QComboBox()
        self.ambient_region_combo.addItems(["Full Screen", "Cinema Crop", "Lower Edge"])
        self.ambient_region_combo.setCurrentText("Full Screen")
        self.ambient_region_combo.setFixedSize(145, 28)
        self.ambient_region_combo.setCursor(Qt.PointingHandCursor)
        self.ambient_region_combo.setToolTip(
            "Full Screen: entire display  |  Cinema Crop: skips black bars  |  Lower Edge: samples near keyboard"
        )
        self.ambient_region_combo.setStyleSheet(COMBO_QSS)
        self.ambient_region_combo.currentTextChanged.connect(
            self.on_ambient_region_changed
        )
        self.ambient_region_combo.hide()

        self.audio_style_combo = QComboBox()
        self.audio_style_combo.addItems(["Smooth VU", "Center Shockwave", "4-Band EQ"])
        self.audio_style_combo.setCurrentText("Smooth VU")
        self.audio_style_combo.setFixedSize(155, 28)
        self.audio_style_combo.setCursor(Qt.PointingHandCursor)
        self.audio_style_combo.setToolTip(
            "Smooth VU: level bar  |  Center Shockwave: center-out beat bloom  |  4-Band EQ: freq per zone"
        )
        self.audio_style_combo.setStyleSheet(COMBO_QSS)
        self.audio_style_combo.currentTextChanged.connect(
            self.on_audio_style_changed
        )
        self.audio_style_combo.hide()

        self.audio_color_combo = QComboBox()
        self.audio_color_combo.addItems(["Dynamic Rainbow", "Custom Colors", "Drop Ember", "Neon Pulse"])
        self.audio_color_combo.setCurrentText("Dynamic Rainbow")
        self.audio_color_combo.setFixedSize(150, 28)
        self.audio_color_combo.setCursor(Qt.PointingHandCursor)
        self.audio_color_combo.setToolTip("Visualizer color palette (choose Custom Colors to use your zone colors)")
        self.audio_color_combo.setStyleSheet(COMBO_QSS)
        self.audio_color_combo.currentTextChanged.connect(
            self.on_audio_color_mode_changed
        )
        self.audio_color_combo.hide()

        # Bottom controls row
        self.bottom_row = QWidget()
        bottom_layout = QHBoxLayout(self.bottom_row)
        bottom_layout.setContentsMargins(0, 4, 0, 0)
        bottom_layout.setSpacing(8)
        bottom_layout.addWidget(self.scanner_rainbow_cb)
        bottom_layout.addWidget(self.reactive_rainbow_cb)
        bottom_layout.addWidget(self.wave_dir_widget)
        bottom_layout.addWidget(self.smooth_wave_dir_widget)
        bottom_layout.addWidget(self.audio_style_combo)
        bottom_layout.addStretch()
        bottom_layout.addWidget(self.smooth_wave_palette_combo)
        bottom_layout.addWidget(self.reactive_style_combo)
        bottom_layout.addWidget(self.ambient_region_combo)
        bottom_layout.addWidget(self.audio_color_combo)
        bottom_layout.addWidget(self.wave_fill_cb)
        bottom_layout.addWidget(self.wave_fill_black_cb)
        controls_layout.addWidget(self.bottom_row)

        controls_card_layout.addWidget(self.controls_slot)
        canvas_layout.addWidget(controls_card)
        canvas_layout.addStretch(1)

        canvas_scroll.setWidget(canvas_widget)
        main_layout.addWidget(canvas_scroll, stretch=1)

        self.reload_custom_effects()
        self.kb = None
        self.visualizer_process = None
        self.visualizer_script_path = os.path.normcase(
            os.path.abspath(
                os.path.join(os.path.dirname(__file__), "audio_visualizer.py")
            )
        )
        self.visualizer_launch_signature = None
        self.temperature_worker_process = None
        self.temperature_worker_script_path = os.path.normcase(
            os.path.abspath(
                os.path.join(os.path.dirname(__file__), "temperature_worker.py")
            )
        )
        self.timer_interval_active_ms = 33
        self.timer_interval_idle_ms = 150

        # Thread safety lock for custom_colors
        self.color_lock = threading.Lock()

        self.current_timer_base_ms = self.timer_interval_active_ms
        self.is_window_active = True
        self.turn_off_when_unplugged = False
        self.turn_off_when_battery_saver = False
        self._is_power_policy_forcing_off = False
        self.cinema_mode_enabled = False
        self.display_off_sync_enabled = False
        self.power_policy_timer = QTimer(self)
        self.power_policy_timer.setInterval(2000)
        self.power_policy_timer.timeout.connect(self.poll_power_policy)
        # Power policy timer will start conditionally based on settings when they're loaded
        self.battery_cache_timer = QTimer(self)
        self.battery_cache_timer.setInterval(500)
        self.battery_cache_timer.timeout.connect(self.update_battery_cache)
        self.battery_cache_timer.start()
        self.last_activity = time.monotonic()
        self.sct = None
        self.preview_window = None
        self.frames_editor = None
        QApplication.processEvents()
        try:
            self.effect_manager = EffectManager()
            self.effect_manager.start()
            self.kb = self.effect_manager.kb
        except ValueError as e:
            print(f"Error initializing keyboard: {e}")
        self.force_quit = False
        self.hotkeys = {}
        self.hotkey_listener = GlobalHotkeyListener(self.hotkeys)
        self.hotkey_listener.hotkey_triggered.connect(self.on_global_hotkey_triggered)
        self.hotkey_listener.start()
        
        # Cinema Mode / Theater Auto-Dim Subsystem
        self.theater_manager = TheaterModeManager(self)
        self.theater_manager.dim_factor_changed.connect(self.on_theater_dim_factor_changed)
        self.hotkey_listener.any_key_pressed.connect(self.theater_manager.on_user_activity)

        self.display_off_manager = DisplayOffManager(self)
        self.display_off_manager.display_turned_off.connect(self._on_display_turned_off)
        self.display_off_manager.display_turned_on.connect(self._on_display_turned_on)

        # Install application-level native event filter so events are never missed even when hidden/in-tray
        self._power_event_filter = DisplayOffEventFilter(self.display_off_manager)
        QApplication.instance().installNativeEventFilter(self._power_event_filter)

        self._display_power_notify_handles = []
        self._wts_registered_hwnd = None
        try:
            from ctypes import wintypes
            user32 = ctypes.windll.user32
            user32.RegisterPowerSettingNotification.argtypes = [
                wintypes.HANDLE,
                ctypes.c_void_p,
                wintypes.DWORD,
            ]
            user32.RegisterPowerSettingNotification.restype = wintypes.HANDLE

            _hwnd = int(self.winId())

            # Register for Windows Session notifications (e.g. Win+L screen lock/unlock)
            try:
                if ctypes.windll.wtsapi32.WTSRegisterSessionNotification(_hwnd, 0):
                    self._wts_registered_hwnd = _hwnd
            except Exception as e:
                print(f"[DisplayOffSync] WTS session notification failed: {e}")

            # Register Console Display State (Windows 8/10/11: 0=off, 1=on, 2=dimmed)
            h_console = user32.RegisterPowerSettingNotification(
                _hwnd,
                ctypes.byref(GUID_CONSOLE_DISPLAY_STATE),
                0,
            )
            if h_console:
                self._display_power_notify_handles.append(h_console)

            # Register Monitor Power On (0=off, 1=on)
            h_mon = user32.RegisterPowerSettingNotification(
                _hwnd,
                ctypes.byref(GUID_MONITOR_POWER_ON),
                0,
            )
            if h_mon:
                self._display_power_notify_handles.append(h_mon)

            # Register Session Display Status (0=off, 1=on, 2=dimmed)
            h_session = user32.RegisterPowerSettingNotification(
                _hwnd,
                ctypes.byref(GUID_SESSION_DISPLAY_STATUS),
                0,
            )
            if h_session:
                self._display_power_notify_handles.append(h_session)
            print(f"[DisplayOffSync] Registered power notification handles: {self._display_power_notify_handles}")
        except Exception as e:
            print(f"[DisplayOffSync] Could not register power setting notification: {e}")
        

        
        self.load_settings()
        self.apply_effect()
        self.refresh_remote_state_snapshot()

        self.update_available.connect(self.prompt_update)
        threading.Thread(target=self.check_for_updates, daemon=True).start()

    def check_for_updates(self):
        url = "https://api.github.com/repos/AFcoder10/4-Zone-Keyboard-RGB-Toolkit/releases/latest"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=10) as response:
                data = json.loads(response.read().decode())
                latest_version = data.get("tag_name", "")
                
                def _to_tuple(v):
                    import re
                    return tuple(map(int, re.findall(r'\d+', v)))
                    
                if latest_version and _to_tuple(latest_version) > _to_tuple(CURRENT_VERSION):
                    exe_url = ""
                    for asset in data.get("assets", []):
                        asset_name = asset.get("name", "")
                        if asset_name.endswith(".exe") and "Setup" not in asset_name:
                            exe_url = asset.get("browser_download_url")
                            break
                    if exe_url:
                        self.update_available.emit(
                            latest_version,
                            exe_url,
                            data.get("body", "Bug fixes and improvements."),
                        )
        except Exception as e:
            print("Update check failed:", e)

    def prompt_update(self, latest_version, exe_url, release_notes):
        if self.auto_update_cb.isChecked():
            self.perform_update_download(exe_url, latest_version)
            return

        dialog = QDialog(self)
        dialog.setWindowTitle(f"Update Available: {latest_version}")
        lock_fixed_dialog(dialog, 980, 500)
        dialog.setStyleSheet("QDialog { background-color: #09090B; color: #F4F4F6; }")

        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        lbl = QLabel(
            f"A new version of 4 Zone RGB Toolkit ({latest_version}) is available!\n"
            f"You are currently running {CURRENT_VERSION}.\n\nRelease Notes:"
        )
        lbl.setStyleSheet("font-weight: 700; font-size: 16px; color: #F4F4F6;")
        layout.addWidget(lbl)

        browser = QTextBrowser()
        browser.setMarkdown(release_notes)
        browser.setStyleSheet(
            "background-color: #131318; color: #E4E4E9; border: 1px solid #22222B; border-radius: 10px; padding: 14px; font-size: 14px;"
        )
        layout.addWidget(browser)

        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        btn_remind = QPushButton("Remind Me Later")
        btn_remind.setCursor(Qt.PointingHandCursor)
        btn_remind.setFixedHeight(34)
        btn_remind.clicked.connect(dialog.reject)

        btn_install = QPushButton("Install Now")
        btn_install.setCursor(Qt.PointingHandCursor)
        btn_install.setFixedHeight(34)
        btn_install.setStyleSheet(ACCENT_BUTTON_QSS)
        btn_install.clicked.connect(dialog.accept)

        btn_layout.addWidget(btn_remind)
        btn_layout.addWidget(btn_install)
        layout.addLayout(btn_layout)

        if dialog.exec() == QDialog.Accepted:
            self.perform_update_download(exe_url, latest_version)

    def perform_update_download(self, url, version):
        self.progress_dlg = QProgressDialog(
            f"Downloading update ({CURRENT_VERSION} -> {version})...", "Cancel", 0, 100, None
        )
        self.progress_dlg.setWindowTitle("Update")
        self.progress_dlg.setWindowFlags(Qt.Window | Qt.WindowStaysOnTopHint)
        self.progress_dlg.setWindowModality(Qt.ApplicationModal)
        self.progress_dlg.setAutoClose(True)
        self.progress_dlg.show()

        self.downloader = UpdateDownloader(url)
        self.downloader.progress.connect(self.progress_dlg.setValue)
        self.downloader.finished.connect(self.apply_update_and_restart)
        def on_download_error(e):
            if hasattr(self, 'progress_dlg') and self.progress_dlg:
                self.progress_dlg.reset()
                self.progress_dlg.hide()
                self.progress_dlg.close()
            QMessageBox.critical(self, "Update Failed", f"Failed to download update:\n{e}")
        self.downloader.error.connect(on_download_error)
        self.progress_dlg.canceled.connect(self._handle_download_cancel)
        self.downloader.start()

    def _handle_download_cancel(self):
        self.downloader.cancel()
        try:
            self.downloader.progress.disconnect(self.progress_dlg.setValue)
            self.downloader.finished.disconnect(self.apply_update_and_restart)
        except Exception:
            pass
        self.progress_dlg.reset()
        self.progress_dlg.deleteLater()
        self.progress_dlg.hide()
        self.progress_dlg.deleteLater()

    def apply_update_and_restart(self, downloaded_exe):
        if hasattr(self, "progress_dlg"):
            self.progress_dlg.close()

        current_exe = self.original_exe_path or (
            sys.executable if getattr(sys, "frozen", False) else __file__
        )
        if not getattr(sys, "frozen", False):
            QMessageBox.information(
                self,
                "Update Downloaded",
                f"Update downloaded to {downloaded_exe}. Since you are running from source, you must manually replace your files.",
            )
            return

        restart_exe = self.original_exe_path or current_exe
        tmp_dir = tempfile.gettempdir()
        ps_path = os.path.join(tmp_dir, "updater.ps1")
        log_path = os.path.join(tmp_dir, "updater.log")
        pid = os.getpid()

        # Check if destination is in a protected directory (Program Files)
        dest_lower = current_exe.lower()
        needs_elevation = ("\\program files\\" in dest_lower or "\\program files (x86)\\" in dest_lower)

        with open(ps_path, "w") as f:
            f.write(f"$appPid = {pid}\n")
            f.write('$src     = "' + _ps_escape(downloaded_exe) + '"\n')
            f.write('$dest    = "' + _ps_escape(current_exe) + '"\n')
            f.write('$restart = "' + _ps_escape(restart_exe) + '"\n')
            f.write('$logFile = "' + _ps_escape(log_path) + '"\n')
            f.write('$oldExe  = "$dest.old"\n')
            f.write("\n")
            f.write("function Log($msg) { $ts = Get-Date -Format 'yyyy-MM-dd HH:mm:ss'; Add-Content -Path $logFile -Value \"[$ts] $msg\" }\n")
            f.write("\n")
            f.write("Log 'Updater started'\n")
            f.write("Log \"PID=$appPid src=$src dest=$dest restart=$restart\"\n")
            f.write("\n# Wait for the app process to exit\n")
            f.write(
                "try { if ($appPid -ne (Get-Process explorer -ErrorAction SilentlyContinue).Id) "
                "{ Wait-Process -Id $appPid -Timeout 30 -ErrorAction SilentlyContinue } } catch {}\n"
            )
            f.write("Start-Sleep -Seconds 2\n")
            f.write("Log 'App process exited'\n")

            # Step 1: Rename old exe out of the way (Windows allows renaming in-use files)
            f.write("\n# Step 1: Rename old exe out of the way\n")
            f.write(
                "$renameSuccess = $false\n"
                "for ($i = 0; $i -lt 20; $i++) {\n"
                "    try {\n"
                "        if (Test-Path $oldExe) { Remove-Item -Path $oldExe -Force -ErrorAction Stop }\n"
                "        Rename-Item -Path $dest -NewName ([System.IO.Path]::GetFileName($oldExe)) -Force -ErrorAction Stop\n"
                "        $renameSuccess = $true\n"
                '        Log "Rename succeeded on attempt $i"\n'
                "        break\n"
                "    } catch {\n"
                '        Log "Rename attempt $i failed: $_"\n'
                "        Start-Sleep -Milliseconds 1000\n"
                "    }\n"
                "}\n"
            )

            # Step 2: Copy new exe into place
            f.write("\n# Step 2: Copy new exe into place\n")
            f.write(
                "$copySuccess = $false\n"
                "if ($renameSuccess) {\n"
                "    try {\n"
                "        Copy-Item -Path $src -Destination $dest -Force -ErrorAction Stop\n"
                "        $copySuccess = $true\n"
                '        Log "Copy succeeded"\n'
                "    } catch {\n"
                '        Log "Copy failed: $_ - rolling back rename"\n'
                "        try { Rename-Item -Path $oldExe -NewName ([System.IO.Path]::GetFileName($dest)) -Force -ErrorAction Stop } catch {}\n"
                "    }\n"
                "} else {\n"
                "    # Fallback: direct copy if rename failed (exe already exited)\n"
                "    for ($i = 0; $i -lt 20; $i++) {\n"
                "        try {\n"
                "            Copy-Item -Path $src -Destination $dest -Force -ErrorAction Stop\n"
                "            $copySuccess = $true\n"
                '            Log "Direct copy succeeded on attempt $i"\n'
                "            break\n"
                "        } catch {\n"
                '            Log "Direct copy attempt $i failed: $_"\n'
                "            Start-Sleep -Milliseconds 1000\n"
                "        }\n"
                "    }\n"
                "}\n"
            )

            # Step 3: Cleanup and restart
            f.write("\n# Step 3: Cleanup and restart\n")
            f.write(
                "if ($copySuccess) {\n"
                "    Remove-Item -Path $src -Force -ErrorAction SilentlyContinue\n"
                "    Remove-Item -Path $oldExe -Force -ErrorAction SilentlyContinue\n"
                '    Log "Cleanup done, launching new version"\n'
                "} else {\n"
                '    Log "UPDATE FAILED - could not replace executable"\n'
                "}\n"
            )

            # Clear PyInstaller environment
            f.write("\n# Clear PyInstaller environment variables\n")
            f.write("Remove-Item env:_MEIPASS2 -ErrorAction SilentlyContinue\n")
            f.write("Remove-Item env:_MEIPASS -ErrorAction SilentlyContinue\n")
            f.write(
                'Get-ChildItem env: | Where-Object {$_.Name -like "_PYI_*"} | ForEach-Object { Remove-Item "env:$($_.Name)" -ErrorAction SilentlyContinue }\n'
            )
            f.write('$env:PYINSTALLER_RESET_ENVIRONMENT = "1"\n')

            # Launch the new version
            f.write(
                "if (Test-Path $restart) { Start-Process -FilePath $restart } "
                "elseif (Test-Path $dest) { Start-Process -FilePath $dest }\n"
            )
            f.write("Log 'Updater finished'\n")
            f.write(
                "Remove-Item -Path $MyInvocation.MyCommand.Path -Force -ErrorAction SilentlyContinue\n"
            )

        # If the exe lives in Program Files, re-launch the script with elevation
        ps_args = [
            "powershell", "-WindowStyle", "Hidden",
            "-ExecutionPolicy", "Bypass", "-File", ps_path,
        ]
        if needs_elevation:
            # Wrap in a Start-Process -Verb RunAs to get UAC elevation
            escaped_ps_path = _ps_escape(ps_path)
            ps_args = [
                "powershell", "-WindowStyle", "Hidden", "-Command",
                f'Start-Process powershell -ArgumentList "-WindowStyle Hidden -ExecutionPolicy Bypass -File `"{escaped_ps_path}`"" -Verb RunAs -WindowStyle Hidden',
            ]

        updater_env = sanitized_child_env(os.environ, include_pythonpath=False, force_re_extract=True)
        subprocess.Popen(
            ps_args,
            creationflags=subprocess.CREATE_NO_WINDOW,
            env=updater_env,
        )
        self.force_quit = True
        if hasattr(self, "hotkey_listener"):
            self.hotkey_listener.stop()
        self.close()
        if QApplication.instance():
            QApplication.instance().quit()
        os._exit(0)

    def _sync_preview_toggle_button(self):
        if not hasattr(self, "btn_preview_toggle_small"):
            return
        self.btn_preview_toggle_small.blockSignals(True)
        self.btn_preview_toggle_small.setChecked(bool(self.preview_enabled))
        self.btn_preview_toggle_small.setText("Preview")
        forced_off = bool(getattr(self, "preview_forced_by_mode", False))
        self.btn_preview_toggle_small.setEnabled(not forced_off)
        if forced_off:
            self.btn_preview_toggle_small.setToolTip(
                "Live animation preview is auto-disabled for this mode."
            )
        else:
            self.btn_preview_toggle_small.setToolTip("Toggle live animated RGB preview")
        self.btn_preview_toggle_small.blockSignals(False)

    def save_preview_preference(self):
        settings = QSettings("4ZoneRgbToolkit", "Preferences")
        settings.setValue(
            "preview_user_enabled", bool(getattr(self, "preview_user_enabled", True))
        )
        settings.sync()
        self.refresh_remote_state_snapshot()

    def refresh_remote_state_snapshot(self):
        """Capture a thread-safe snapshot of UI/controller state for server threads."""
        if not hasattr(self, "_remote_state_lock"):
            return
        try:
            zone_hexes = [
                "#%02x%02x%02x" % (c[0], c[1], c[2])
                for c in getattr(self, "zone_colors", [[255, 255, 255]] * 4)[:4]
            ]
        except Exception:
            zone_hexes = ["#ff0000", "#00ff00", "#0000ff", "#ffff00"]

        snapshot = {
            "available_modes": list(getattr(self, "HARDWARE_MODES", []))
            + list(getattr(self, "SOFTWARE_MODES", [])),
            "mode": getattr(self, "current_mode_name", "Static"),
            "speed": self.speed_slider.value() if hasattr(self, "speed_slider") else 50,
            "brightness": self.bright_slider.value() if hasattr(self, "bright_slider") else 100,
            "direction": getattr(self, "wave_direction", "left"),
            "storm_intensity": self.storm_slider.value() if hasattr(self, "storm_slider") else 50,
            "vibrance": self.vibrance_slider.value() if hasattr(self, "vibrance_slider") else 15,
            "ambient_fps": self.ambient_fps_slider.value() if hasattr(self, "ambient_fps_slider") else 10,
            "flicker": self.flicker_slider.value() if hasattr(self, "flicker_slider") else 15,
            "wave_fill": self.wave_fill_cb.isChecked() if hasattr(self, "wave_fill_cb") else False,
            "smooth_wave_palette": self.smooth_wave_palette_combo.currentText()
            if hasattr(self, "smooth_wave_palette_combo")
            else "RGBW",
            "scanner_rainbow": self.scanner_rainbow_cb.isChecked()
            if hasattr(self, "scanner_rainbow_cb")
            else False,
            "reactive_rainbow": self.reactive_rainbow_cb.isChecked()
            if hasattr(self, "reactive_rainbow_cb")
            else False,
            "zone_colors": zone_hexes,
        }
        with self._remote_state_lock:
            self._remote_state = snapshot

    def get_remote_state_snapshot(self) -> dict:
        """Return a thread-safe copy of the latest UI state for background servers."""
        if not hasattr(self, "_remote_state_lock"):
            return {}
        with self._remote_state_lock:
            snap = dict(self._remote_state)
            if "available_modes" in snap:
                snap["available_modes"] = list(snap["available_modes"])
            if "zone_colors" in snap:
                snap["zone_colors"] = list(snap["zone_colors"])
            return snap

    def _set_preview_visible_internal(self, visible):
        requested_visible = bool(visible)

        if getattr(self, "preview_window", None) is not None:
            self.preview_window.close()
            self.preview_window = None

        self.preview_enabled = requested_visible
        if hasattr(self, "interactive_keyboard"):
            self.interactive_keyboard.set_live_preview_enabled(requested_visible)
            self.interactive_keyboard.refresh_now()

        self._sync_preview_toggle_button()

    def apply_preview_mode_policy(self, mode_name):
        restricted_mode = mode_name in self.HARDWARE_MODES
        self.preview_forced_by_mode = restricted_mode
        if restricted_mode:
            if self.preview_enabled:
                self._set_preview_visible_internal(False)
            else:
                self._sync_preview_toggle_button()
        else:
            desired_visible = bool(getattr(self, "preview_user_enabled", True))
            if self.preview_enabled != desired_visible:
                self._set_preview_visible_internal(desired_visible)
            else:
                self._sync_preview_toggle_button()

    def set_preview_visible(self, visible):
        self.preview_user_enabled = bool(visible)
        self.save_preview_preference()
        if getattr(self, "preview_forced_by_mode", False):
            self._set_preview_visible_internal(False)
        else:
            self._set_preview_visible_internal(self.preview_user_enabled)

    def toggle_preview(self):
        self.set_preview_visible(not getattr(self, "preview_user_enabled", True))

    def clear_update_cache(self):
        tmp = tempfile.gettempdir()
        deleted = 0
        patterns = ["4_Zone_Rgb_Toolkit_Updated.exe", "updater.ps1", "updater.bat"]
        for name in patterns:
            path = os.path.join(tmp, name)
            if os.path.exists(path):
                try:
                    os.remove(path)
                    deleted += 1
                except Exception as e:
                    print(f"Failed to remove update cache file {path}: {e}")
        if deleted > 0:
            QMessageBox.information(
                self,
                "Update Cache Cleared",
                f"Removed {deleted} leftover update file(s) from your Temp folder.",
            )
        else:
            QMessageBox.information(
                self,
                "Update Cache",
                "No leftover update files found. Nothing to clear!",
            )

    def build_default_mode_settings(self):
        defaults = {}
        for m in (self.HARDWARE_MODES + self.SOFTWARE_MODES):
            mode_dict = dict(self.default_control_settings)
            if hasattr(self, "DEFAULT_MODE_SETTINGS") and m in self.DEFAULT_MODE_SETTINGS:
                mode_dict.update(self.DEFAULT_MODE_SETTINGS[m])
            defaults[m] = mode_dict
        return defaults

    def save_runtime_state_settings(self):
        settings = QSettings("4ZoneRgbToolkit", "Preferences")
        settings.setValue("mode_settings", json.dumps(self.mode_settings))
        settings.setValue("zone_colors", json.dumps(self.zone_colors))
        settings.setValue("global_color", json.dumps(self.global_color))
        current_mode = (
            self.mode_list.currentItem().text()
            if self.mode_list.currentItem()
            else "Off"
        )
        settings.setValue("last_mode", current_mode)
        settings.setValue(
            "preview_user_enabled", bool(getattr(self, "preview_user_enabled", True))
        )
        settings.sync()
        self.refresh_remote_state_snapshot()

    def refresh_remote_state_snapshot(self):
        """Capture a thread-safe snapshot of UI/controller state for server threads."""
        if not hasattr(self, "_remote_state_lock"):
            return
        try:
            zone_hexes = [
                "#%02x%02x%02x" % (c[0], c[1], c[2])
                for c in getattr(self, "zone_colors", [[255, 255, 255]] * 4)[:4]
            ]
        except Exception:
            zone_hexes = ["#ff0000", "#00ff00", "#0000ff", "#ffff00"]

        snapshot = {
            "available_modes": list(getattr(self, "HARDWARE_MODES", []))
            + list(getattr(self, "SOFTWARE_MODES", [])),
            "mode": getattr(self, "current_mode_name", "Static"),
            "speed": self.speed_slider.value() if hasattr(self, "speed_slider") else 50,
            "brightness": self.bright_slider.value() if hasattr(self, "bright_slider") else 100,
            "direction": getattr(self, "wave_direction", "left"),
            "storm_intensity": self.storm_slider.value() if hasattr(self, "storm_slider") else 50,
            "vibrance": self.vibrance_slider.value() if hasattr(self, "vibrance_slider") else 15,
            "ambient_fps": self.ambient_fps_slider.value() if hasattr(self, "ambient_fps_slider") else 10,
            "flicker": self.flicker_slider.value() if hasattr(self, "flicker_slider") else 15,
            "wave_fill": self.wave_fill_cb.isChecked() if hasattr(self, "wave_fill_cb") else False,
            "smooth_wave_palette": self.smooth_wave_palette_combo.currentText()
            if hasattr(self, "smooth_wave_palette_combo")
            else "RGBW",
            "scanner_rainbow": self.scanner_rainbow_cb.isChecked()
            if hasattr(self, "scanner_rainbow_cb")
            else False,
            "reactive_rainbow": self.reactive_rainbow_cb.isChecked()
            if hasattr(self, "reactive_rainbow_cb")
            else False,
            "zone_colors": zone_hexes,
        }
        with self._remote_state_lock:
            self._remote_state = snapshot

    def get_remote_state_snapshot(self) -> dict:
        """Return a thread-safe copy of the latest UI state for background servers."""
        if not hasattr(self, "_remote_state_lock"):
            return {}
        with self._remote_state_lock:
            snap = dict(self._remote_state)
            if "available_modes" in snap:
                snap["available_modes"] = list(snap["available_modes"])
            if "zone_colors" in snap:
                snap["zone_colors"] = list(snap["zone_colors"])
            return snap

    def update_mode_description(self, mode_name):
        descriptions = {
            "Off": "Turns all keyboard lighting off.",
            "Static": "Applies one solid color to each zone.",
            "Breath": "Pulses the selected zone colors in and out.",
            "Smooth": "Runs the keyboard firmware smooth transition effect.",
            "Wave": "Uses the hardware wave effect with selectable direction.",
            "Smooth Wave": "Silky gradient sweep across zones. Supports palettes and Fill Mode wipes.",
            "Lightning": "Cinematic storm flashes with staged strikes, flicker, and afterglow.",
            "Party": "Beat-style party lighting with tempo-driven color bursts.",
            "Realistic Fire": "Hot ember-style flicker with deep red and orange motion.",
            "Scanner (Cylon)": "A bouncing scanner eye with optional rainbow sweep.",
            "Aurora Borealis": "Flowing cool-toned waves drifting softly across the zones.",
            "Meteor Shower": "Fast streaks with bright heads and fading tails.",
            "Christmas Lights": "4-LED Christmas Combination Mode: cycles every 5s across Steady, Chasing, Twinkle, Alternate Flash & Fade In/Out.",
            "Ambient Screen Color": "Mirrors the display onto the keyboard with adjustable FPS and vibrance.",
            "Battery Visualizer": "Maps battery level across the four keyboard zones.",
            "Mouse-Reactive Aura": "Shifts lighting in response to mouse movement.",
            "Live Audio Visualizer": "Beat-reactive 4-zone visualizer with Center Shockwave, 4-Band EQ, and Smooth VU modes.",
            "Temperature Mode": "Displays CPU average core temp on Zones 1 & 2, and GPU core temp on Zones 3 & 4. Colors range from Blue (<40°C) to Flashing Red (>100°C).",
        }
        self.mode_description_label.setText(
            descriptions.get(
                mode_name,
                "Configure the selected effect using the controls on the left.",
            )
        )

    def sync_control_label_widths(self):
        return

    def update_preset_toolbar_layout(self, force=False):
        return

    def set_mode_filter(self, category: str):
        self._mode_filter = category
        if hasattr(self, "_mode_filter_buttons"):
            for key, btn in self._mode_filter_buttons.items():
                btn.blockSignals(True)
                btn.setChecked(key == category)
                btn.blockSignals(False)
        if not hasattr(self, "mode_list"):
            return
        from core.config import SOFTWARE_MODES as BASE_SOFTWARE_MODES
        hw_set = set(self.HARDWARE_MODES)
        base_sw_set = set(BASE_SOFTWARE_MODES)
        for i in range(self.mode_list.count()):
            item = self.mode_list.item(i)
            name = item.text()
            if category == "all":
                show = True
            elif category == "hardware":
                show = name in hw_set
            elif category == "software":
                show = name in base_sw_set
            elif category == "custom":
                show = (name not in hw_set) and (name not in base_sw_set)
            else:
                show = True
            item.setHidden(not show)

    def update_zone_color_controls_state(self, mode_name=None):
        mode_name = mode_name or (
            self.mode_list.currentItem().text()
            if self.mode_list.currentItem()
            else None
        )
        smooth_wave_custom = (
            mode_name == "Smooth Wave"
            and self.smooth_wave_palette_combo.currentText() == "Custom 4-Color"
        )
        audio_custom = (
            mode_name == "Live Audio Visualizer"
            and hasattr(self, "audio_color_combo")
            and self.audio_color_combo.currentText() == "Custom Colors"
        )
        is_zones_enabled = (
            mode_name in ("Static", "Breath", "Mouse-Reactive Aura", "Scanner (Cylon)", "Reactive Typing")
            or smooth_wave_custom
            or audio_custom
        )
        if hasattr(self, "interactive_keyboard"):
            self.interactive_keyboard.set_zones_editable(is_zones_enabled)
            self.interactive_keyboard.refresh_now()
        if hasattr(self, "global_color_btn"):
            self.global_color_btn.setEnabled(is_zones_enabled)
        if hasattr(self, "zone_hint_label"):
            self.zone_hint_label.setText(
                "Click a zone or bar below to customize" if is_zones_enabled else "Colors driven by active effect"
            )

    # --- Hotkeys UI Logic ---
    def refresh_hotkeys_ui(self):
        self.hotkeys_list.clear()
        for k, v in self.hotkeys.items():
            item = QListWidgetItem(f"{k}  →  [{v['type'].title()}] {v['target']}")
            item.setData(Qt.UserRole, k)
            self.hotkeys_list.addItem(item)
        self.apply_hotkeys_filter()

    def apply_hotkeys_filter(self):
        query = ""
        if hasattr(self, "hotkeys_filter_input"):
            query = self.hotkeys_filter_input.text().strip().lower()
        for i in range(self.hotkeys_list.count()):
            item = self.hotkeys_list.item(i)
            visible = query in item.text().lower() if query else True
            item.setHidden(not visible)

    def update_hotkeys_list_height(self):
        if not hasattr(self, "hotkeys_list"):
            return
        # Keep the list comfortably sized based on current window height.
        target_height = int(self.height() * 0.24)
        target_height = max(130, min(300, target_height))
        self.hotkeys_list.setMinimumHeight(target_height)

    def on_hotkey_item_activated(self, item):
        key = item.data(Qt.UserRole)
        data = self.hotkeys.get(key)
        if data:
            dialog = HotkeyDialog(self, key, data)
            if dialog.exec():
                new_data = dialog.get_data()
                if new_data:
                    self._do_update_hotkey(key, *new_data)

    def validate_hotkey_combo(self, combo):
        parts = [p.strip().lower() for p in str(combo or "").split("+") if p.strip()]
        if not parts:
            return False, "Please record a valid key combination first."

        modifiers = {"ctrl", "alt", "shift", "win"}
        has_modifier = any(part in modifiers for part in parts)
        has_trigger_key = any(part not in modifiers for part in parts)

        if not has_modifier:
            return False, "Use at least one modifier key (Ctrl, Alt, Shift, or Win)."
        if not has_trigger_key:
            return (
                False,
                "Add a non-modifier key (recommended: Ctrl+Shift+1 to Ctrl+Shift+9).",
            )

        return True, ""

    def get_reserved_hotkey_warnings(self, combo):
        key = str(combo or "").strip().lower()
        warnings = []

        exact_reserved = {
            "ctrl+alt+delete": "Secure Attention Sequence and cannot be captured reliably.",
            "alt+tab": "Windows task switcher shortcut and may conflict with normal app usage.",
            "alt+f4": "Close window shortcut and may close the active application.",
            "win+l": "Locks Windows session.",
            "win+d": "Shows desktop and may interrupt focus.",
        }

        if key in exact_reserved:
            warnings.append(f"{combo}: {exact_reserved[key]}")

        if key.startswith("win+"):
            warnings.append(
                f"{combo}: Windows key combinations are often reserved by the OS."
            )

        return warnings

    def sanitize_hotkeys_data(self, raw_hotkeys):
        cleaned = {}
        changed = False

        if not isinstance(raw_hotkeys, dict):
            return {}, True

        for raw_key, raw_value in raw_hotkeys.items():
            key = str(raw_key or "").strip().lower()
            if not key:
                changed = True
                continue

            if not isinstance(raw_value, dict):
                changed = True
                continue

            h_type = str(raw_value.get("type", "")).strip().lower()
            target = str(raw_value.get("target", "")).strip()
            if h_type not in ("mode", "preset") or not target:
                changed = True
                continue

            is_valid_combo, _ = self.validate_hotkey_combo(key)
            if not is_valid_combo:
                changed = True
                continue

            normalized = {"type": h_type, "target": target}
            if key in cleaned and cleaned[key] != normalized:
                changed = True

            cleaned[key] = normalized
            if raw_key != key:
                changed = True
            if raw_value.get("type") != h_type or raw_value.get("target") != target:
                changed = True

        return cleaned, changed

    def add_hotkey(self):
        dialog = HotkeyDialog(self)
        if dialog.exec():
            data = dialog.get_data()
            if data:
                self._do_update_hotkey(None, *data)

    def _do_update_hotkey(self, old_key, new_key, h_type, target):
        if old_key and old_key in self.hotkeys:
            del self.hotkeys[old_key]

        self.hotkeys[new_key] = {"type": h_type, "target": target}
        self.refresh_hotkeys_ui()
        if hasattr(self, "hotkey_listener"):
            self.hotkey_listener.update_hotkeys(self.hotkeys)
        self.save_settings()

    def clear_all_hotkeys(self):
        if not self.hotkeys:
            QMessageBox.information(self, "Clear Hotkeys", "No hotkeys to clear.")
            return
        reply = QMessageBox.question(
            self,
            "Clear Hotkeys",
            "Remove all hotkeys?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        self.hotkeys.clear()
        self.refresh_hotkeys_ui()
        if hasattr(self, "hotkey_listener"):
            self.hotkey_listener.update_hotkeys(self.hotkeys)
        self.save_settings()

    def remove_hotkey(self):
        items = self.hotkeys_list.selectedItems()
        if items:
            key_part = items[0].data(Qt.UserRole) or items[0].text().split("  →  ")[0]
            if key_part in self.hotkeys:
                del self.hotkeys[key_part]
            self.refresh_hotkeys_ui()
            if hasattr(self, "hotkey_listener"):
                self.hotkey_listener.update_hotkeys(self.hotkeys)
            self.save_settings()

    def export_hotkeys(self):
        if not self.hotkeys:
            QMessageBox.information(
                self, "Export Hotkeys", "There are no hotkeys to export yet."
            )
            return
        default_name = f"4_zone_rgb_hotkeys_{CURRENT_VERSION}.json"
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Export Hotkeys", default_name, "JSON Files (*.json)"
        )
        if not file_path:
            return
        payload = {
            "version": CURRENT_VERSION,
            "exported_at": int(time.time()),
            "hotkeys": self.hotkeys,
        }
        try:
            with open(file_path, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2)
            QMessageBox.information(
                self,
                "Export Hotkeys",
                f"Exported {len(self.hotkeys)} hotkey(s) successfully.",
            )
        except Exception as e:
            QMessageBox.warning(
                self, "Export Hotkeys", f"Failed to export hotkeys:\n{e}"
            )

    def import_hotkeys(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Import Hotkeys", "", "JSON Files (*.json)"
        )
        if not file_path:
            return
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                payload = json.load(f)
            imported = (
                payload.get("hotkeys", payload) if isinstance(payload, dict) else None
            )
            cleaned, _ = self.sanitize_hotkeys_data(imported)
            if not cleaned:
                raise ValueError("File does not contain any valid hotkey bindings.")
            self.hotkeys.update(cleaned)
            self.refresh_hotkeys_ui()
            self.hotkey_listener.update_hotkeys(self.hotkeys)
            self.save_settings()
            QMessageBox.information(
                self,
                "Import Hotkeys",
                f"Imported {len(cleaned)} hotkey(s) successfully.",
            )
        except Exception as e:
            QMessageBox.warning(
                self, "Import Hotkeys", f"Failed to import hotkeys:\n{e}"
            )

    def on_global_hotkey_triggered(self, hotkey_id):
        # Called from background thread signal
        data = self.hotkeys.get(hotkey_id)
        if not data:
            return

        target = data["target"]
        if data["type"] == "mode":
            items = self.mode_list.findItems(target, Qt.MatchExactly)
            if items:
                self.mode_list.setCurrentItem(items[0])
                self.on_mode_changed(target)
        elif data["type"] == "preset":
            self.apply_preset_logic(target)
            idx = self.preset_combo.findText(target)
            if idx >= 0:
                self.preset_combo.setCurrentIndex(idx)

    def load_settings(self):
        settings = QSettings("4ZoneRgbToolkit", "Preferences")

        self.hotkeys = {}

        # 1. Load existing flat hotkeys if any
        hotkeys_json = settings.value("hotkeys", "{}")
        if isinstance(hotkeys_json, (str, bytes, bytearray)) and hotkeys_json:
            try:
                loaded = json.loads(hotkeys_json)
                self.hotkeys, _ = self.sanitize_hotkeys_data(loaded)
            except Exception:
                pass

        # 2. Check for profiles and migrate the active one if it exists
        profiles_json = settings.value("hotkey_profiles", "")
        if isinstance(profiles_json, (str, bytes, bytearray)) and profiles_json:
            try:
                profiles = json.loads(profiles_json)
                active_profile_name = settings.value("active_hotkey_profile", "Default")

                migration_data = None
                if active_profile_name in profiles:
                    migration_data = profiles[active_profile_name]
                elif profiles:
                    migration_data = list(profiles.values())[0]

                if migration_data:
                    cleaned_migration, _ = self.sanitize_hotkeys_data(migration_data)
                    # Profiles take precedence during migration if flat hotkeys were empty
                    if not self.hotkeys:
                        self.hotkeys = cleaned_migration
                    else:
                        self.hotkeys.update(cleaned_migration)

                # Cleanup legacy keys after migration check
                settings.remove("hotkey_profiles")
                settings.remove("active_hotkey_profile")
            except Exception:
                pass

        self.refresh_hotkeys_ui()
        if hasattr(self, "hotkey_listener"):
            self.hotkey_listener.update_hotkeys(self.hotkeys)

        self.minimize_to_tray_cb.blockSignals(True)
        self.launch_on_start_cb.blockSignals(True)
        self.start_minimized_cb.blockSignals(True)
        self.boot_gif_cb.blockSignals(True)
        self.auto_update_cb.blockSignals(True)
        self.turn_off_unplugged_cb.blockSignals(True)
        self.turn_off_battery_saver_cb.blockSignals(True)
        self.theater_mode_cb.blockSignals(True)
        self.display_off_sync_cb.blockSignals(True)
        if hasattr(self, "startup_preset_combo"):
            self.startup_preset_combo.blockSignals(True)
        min_val = settings.value("minimize_to_tray", False)
        min_to_tray = (
            str(min_val).lower() == "true"
            if isinstance(min_val, str)
            else bool(min_val)
        )
        self.minimize_to_tray_cb.setChecked(min_to_tray)
        launch_val = settings.value("launch_on_start", True)
        launch_start = (
            str(launch_val).lower() == "true"
            if isinstance(launch_val, str)
            else bool(launch_val)
        )
        self.launch_on_start_cb.setChecked(launch_start)
        start_min_val = settings.value("start_minimized", False)
        start_min = (
            str(start_min_val).lower() == "true"
            if isinstance(start_min_val, str)
            else bool(start_min_val)
        )
        self.start_minimized_cb.setChecked(start_min)
        self.boot_gif_cb.setChecked(
            settings.value("show_boot_gif", False, type=bool)
        )
        self.auto_update_cb.setChecked(
            settings.value("auto_update", False, type=bool)
        )
        unplugged_val = settings.value("turn_off_when_unplugged", False)
        self.turn_off_when_unplugged = (
            str(unplugged_val).lower() == "true"
            if isinstance(unplugged_val, str)
            else bool(unplugged_val)
        )
        self.turn_off_unplugged_cb.setChecked(self.turn_off_when_unplugged)
        battery_saver_val = settings.value("turn_off_when_battery_saver", False)
        self.turn_off_when_battery_saver = (
            str(battery_saver_val).lower() == "true"
            if isinstance(battery_saver_val, str)
            else bool(battery_saver_val)
        )
        self.turn_off_battery_saver_cb.setChecked(self.turn_off_when_battery_saver)
        
        cinema_val = settings.value("cinema_mode_enabled", False)
        self.cinema_mode_enabled = (
            str(cinema_val).lower() == "true"
            if isinstance(cinema_val, str)
            else bool(cinema_val)
        )
        self.theater_mode_cb.setChecked(self.cinema_mode_enabled)
        if hasattr(self, "theater_manager"):
            self.theater_manager.set_enabled(self.cinema_mode_enabled)

        display_off_val = settings.value("display_off_sync_enabled", False)
        self.display_off_sync_enabled = (
            str(display_off_val).lower() == "true"
            if isinstance(display_off_val, str)
            else bool(display_off_val)
        )
        self.display_off_sync_cb.setChecked(self.display_off_sync_enabled)
        if hasattr(self, "display_off_manager"):
            self.display_off_manager.set_enabled(self.display_off_sync_enabled)
        
        # Start power policy timer if either setting is enabled
        if self.turn_off_when_unplugged or self.turn_off_when_battery_saver:
            self.power_policy_timer.start()
        presets_json = settings.value("saved_presets", "{}")
        if isinstance(presets_json, (str, bytes, bytearray)) and presets_json:
            try:
                self.presets = json.loads(presets_json)
            except Exception:
                self.presets = {}
        mode_settings_json = settings.value("mode_settings", "")
        loaded_mode_settings = self.build_default_mode_settings()
        if isinstance(mode_settings_json, (str, bytes, bytearray)) and mode_settings_json:
            try:
                parsed_mode_settings = json.loads(mode_settings_json)
                if isinstance(parsed_mode_settings, dict):
                    for mode_name, mode_data in parsed_mode_settings.items():
                        if mode_name in loaded_mode_settings and isinstance(
                            mode_data, dict
                        ):
                            loaded_mode_settings[mode_name].update(mode_data)
                            if (
                                mode_name == "Live Audio Visualizer"
                                and "audio_style" not in mode_data
                            ):
                                if mode_data.get("brightness", 100) == 0:
                                    loaded_mode_settings[mode_name]["brightness"] = 100
                                if mode_data.get("speed", 60) == 20:
                                    loaded_mode_settings[mode_name]["speed"] = 60
                                if mode_data.get("flicker", 14) == 0:
                                    loaded_mode_settings[mode_name]["flicker"] = 14
            except Exception as e:
                print(f"Failed to load mode settings: {e}")
                settings.setValue("mode_settings_backup_corrupted", mode_settings_json)
                try:
                    from PySide6.QtWidgets import QMessageBox
                    QMessageBox.warning(self, "Settings Error", "Your mode settings were corrupted. They have been backed up and defaults restored.")
                except Exception:
                    pass
        self.mode_settings = loaded_mode_settings
        saved_zone_colors = settings.value("zone_colors", "")
        if isinstance(saved_zone_colors, (str, bytes, bytearray)) and saved_zone_colors:
            try:
                parsed_zc = json.loads(saved_zone_colors)
                if (
                    isinstance(parsed_zc, list)
                    and len(parsed_zc) == 4
                    and all(isinstance(c, list) and len(c) == 3 for c in parsed_zc)
                ):
                    self.zone_colors = [[max(0, min(255, int(v))) for v in c] for c in parsed_zc]
                    with self.color_lock:
                        for i in range(4):
                            self.custom_colors[i * 3 : i * 3 + 3] = self.zone_colors[i]
            except Exception:
                pass
        saved_global_color = settings.value("global_color", "")
        if isinstance(saved_global_color, (str, bytes, bytearray)) and saved_global_color:
            try:
                parsed_gc = json.loads(saved_global_color)
                if isinstance(parsed_gc, list) and len(parsed_gc) == 3:
                    self.global_color = [max(0, min(255, int(v))) for v in parsed_gc]
                    self.update_button_color(self.global_color_btn, self.global_color)
            except Exception:
                pass
        if hasattr(self, "interactive_keyboard"):
            self.interactive_keyboard.refresh_now()
        preview_val = settings.value("preview_user_enabled", True)
        self.preview_user_enabled = (
            str(preview_val).lower() == "true"
            if isinstance(preview_val, str)
            else bool(preview_val)
        )
        self.update_preset_combos()
        startup_p = settings.value("startup_preset", "None (Use Last State)")
        if startup_p in self.presets or startup_p == "None (Use Last State)":
            self.startup_preset_combo.setCurrentText(startup_p)
        last_mode = settings.value("last_mode", "Off")
        if hasattr(self, "startup_preset_combo"):
            self.startup_preset_combo.blockSignals(False)
        self.minimize_to_tray_cb.blockSignals(False)
        self.launch_on_start_cb.blockSignals(False)
        self.start_minimized_cb.blockSignals(False)
        self.boot_gif_cb.blockSignals(False)
        self.auto_update_cb.blockSignals(False)
        self.turn_off_unplugged_cb.blockSignals(False)
        self.turn_off_battery_saver_cb.blockSignals(False)
        self.theater_mode_cb.blockSignals(False)
        self.display_off_sync_cb.blockSignals(False)
        if startup_p in self.presets:
            if self.presets[startup_p].get("mode") in ("Temperature Mode", "Pomodoro Timer", "Valorant Spike Timer"):
                startup_p = "None (Use Last State)"
                last_mode = "Off"
                self.startup_preset_combo.blockSignals(True)
                self.startup_preset_combo.setCurrentText("None (Use Last State)")
                self.startup_preset_combo.blockSignals(False)

        if startup_p in self.presets:
            self.apply_preset_logic(startup_p)
        else:
            if last_mode in ("Temperature Mode", "Pomodoro Timer", "Valorant Spike Timer"):
                last_mode = "Off"
            items = self.mode_list.findItems(last_mode, Qt.MatchExactly)
            if items:
                self.mode_list.setCurrentItem(items[0])
                self.on_mode_changed(last_mode)
        current_mode = (
            self.mode_list.currentItem().text()
            if self.mode_list.currentItem()
            else "Off"
        )
        self.apply_preview_mode_policy(current_mode)
        self.refresh_power_policy_state()
        settings.sync()

    def save_settings(self, *args):
        settings = QSettings("4ZoneRgbToolkit", "Preferences")
        settings.setValue("hotkeys", json.dumps(self.hotkeys))
        settings.setValue("minimize_to_tray", self.minimize_to_tray_cb.isChecked())
        settings.setValue("show_boot_gif", self.boot_gif_cb.isChecked())
        settings.setValue("startup_preset", self.startup_preset_combo.currentText())
        settings.setValue("saved_presets", json.dumps(self.presets))
        settings.setValue("mode_settings", json.dumps(self.mode_settings))
        settings.setValue("zone_colors", json.dumps(self.zone_colors))
        settings.setValue("global_color", json.dumps(self.global_color))
        current_mode = (
            self.mode_list.currentItem().text()
            if self.mode_list.currentItem()
            else "Off"
        )
        settings.setValue("last_mode", current_mode)
        settings.setValue(
            "preview_user_enabled", bool(getattr(self, "preview_user_enabled", True))
        )
        launch_start = self.launch_on_start_cb.isChecked()
        settings.setValue("launch_on_start", launch_start)
        settings.setValue("start_minimized", self.start_minimized_cb.isChecked())
        settings.remove("telemetry_enabled")
        settings.remove("telemetry_v3_3_migrated")
        settings.setValue("auto_update", self.auto_update_cb.isChecked())
        settings.setValue(
            "turn_off_when_unplugged", self.turn_off_unplugged_cb.isChecked()
        )
        settings.setValue(
            "turn_off_when_battery_saver", self.turn_off_battery_saver_cb.isChecked()
        )
        settings.setValue(
            "cinema_mode_enabled", self.theater_mode_cb.isChecked()
        )
        settings.setValue(
            "display_off_sync_enabled", self.display_off_sync_cb.isChecked()
        )
        settings.sync()

        self.manage_startup_registry(launch_start)

    def on_theater_mode_setting_changed(self, *args):
        self.cinema_mode_enabled = self.theater_mode_cb.isChecked()
        self.save_settings()
        if hasattr(self, "theater_manager"):
            self.theater_manager.set_enabled(self.cinema_mode_enabled)

    def on_display_off_sync_changed(self, *args):
        self.display_off_sync_enabled = self.display_off_sync_cb.isChecked()
        self.save_settings()
        if hasattr(self, "display_off_manager"):
            self.display_off_manager.set_enabled(self.display_off_sync_enabled)

    def _on_display_turned_off(self):
        """Called when display turns off — immediately turn off keyboard LEDs."""
        if not getattr(self, "display_off_sync_enabled", False):
            return
        print("[DisplayOffSync] Turning off keyboard LEDs due to display off.")
        try:
            self.stop_temperature_worker()
            if hasattr(self, "effect_manager"):
                self.effect_manager.turn_off()
            if self.kb:
                self.kb.set_effect("static")
                self.kb.set_solid_color(0, 0, 0)
        except Exception as e:
            print(f"[DisplayOffSync] Error turning off LEDs: {e}")

    def _on_display_turned_on(self):
        """Called when display wakes up — restore keyboard LEDs to current effect."""
        if not getattr(self, "display_off_sync_enabled", False):
            return
        print("[DisplayOffSync] Restoring keyboard LEDs due to display on.")
        try:
            self.apply_effect()
        except Exception as e:
            print(f"[DisplayOffSync] Error restoring LEDs: {e}")

    def on_theater_dim_factor_changed(self, factor: float):
        # Do not dim when Ambient mode is active
        current_mode = getattr(self, "current_mode_name", "")
        if "ambient" in str(current_mode).lower():
            return

        # Update dim factor in effect_manager for software effects
        if hasattr(self, "effect_manager"):
            self.effect_manager.theater_dim_factor = factor
            
        # Also handle hardware modes (Static, Breath, Wave, Smooth) if active
        current_mode = getattr(self, "current_mode_name", None)
        if current_mode in getattr(self, "HARDWARE_MODES", ()):
            if current_mode == "Off":
                return
            if not getattr(self, "kb", None):
                return
            try:
                hw_speed = max(1, min(4, int(self.speed_slider.value() / 25) + 1))
                # Scale hardware brightness down smoothly with factor
                effective_bright = (self.bright_slider.value() / 100.0) * factor
                hw_brightness = max(0, min(4, int(effective_bright * 4)))
                colors = [int(c * effective_bright) for rgb in self.zone_colors for c in rgb]
                
                if factor <= 0.02:
                    # Keyboard dimmed to black
                    self.kb.set_effect("static")
                    self.kb.set_solid_color(0, 0, 0)
                else:
                    if current_mode == "Static":
                        self.kb.set_effect("static")
                        self.kb.set_colors(colors)
                    elif current_mode == "Breath":
                        self.kb.set_effect("breath", speed=hw_speed, brightness=max(1, hw_brightness))
                        self.kb.set_colors(colors)
                    elif current_mode == "Wave":
                        self.kb.set_effect("wave", speed=hw_speed, brightness=max(1, hw_brightness), direction=self.wave_direction)
                    elif current_mode == "Smooth":
                        self.kb.set_effect("smooth", speed=hw_speed, brightness=max(1, hw_brightness))
            except Exception:
                pass



    def on_power_policy_setting_changed(self, *args):
        self.turn_off_when_unplugged = self.turn_off_unplugged_cb.isChecked()
        self.turn_off_when_battery_saver = self.turn_off_battery_saver_cb.isChecked()
        self.save_settings()
        # Start/stop timer based on whether either setting is enabled
        either_enabled = (
            self.turn_off_when_unplugged or self.turn_off_when_battery_saver
        )
        if either_enabled and not self.power_policy_timer.isActive():
            self.power_policy_timer.start()
        elif not either_enabled and self.power_policy_timer.isActive():
            self.power_policy_timer.stop()
            self._is_power_policy_forcing_off = False
        self.refresh_power_policy_state()
        self.apply_effect()

    def _is_energy_saver_overlay_enabled(self):
        try:
            overlay_guid = GUID()
            rc = ctypes.windll.powrprof.PowerGetEffectiveOverlayScheme(
                ctypes.byref(overlay_guid)
            )
            if rc == 0:
                return _guid_equals(overlay_guid, GUID_OVERLAY_BEST_POWER_EFFICIENCY)
        except Exception:
            pass
        return False

    def _read_system_power_status(self):
        status = SYSTEM_POWER_STATUS()
        try:
            ok = ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status))
        except Exception:
            ok = 0
        if ok:
            # ACLineStatus: 0=offline, 1=online, 255=unknown
            unplugged = status.ACLineStatus == 0
            # SystemStatusFlag bit 0 indicates Battery Saver status on Windows.
            battery_saver = bool(status.SystemStatusFlag & 0x01)
            # Windows 11 Energy Saver can be exposed through power overlay mode.
            battery_saver = battery_saver or self._is_energy_saver_overlay_enabled()
            return unplugged, battery_saver
        if HAS_PSUTIL:
            try:
                battery = psutil.sensors_battery()
                if battery is not None:
                    return (
                        not bool(battery.power_plugged),
                        self._is_energy_saver_overlay_enabled(),
                    )
            except Exception:
                pass
        return False, self._is_energy_saver_overlay_enabled()

    def refresh_power_policy_state(self):
        self.turn_off_when_unplugged = bool(self.turn_off_unplugged_cb.isChecked())
        self.turn_off_when_battery_saver = bool(
            self.turn_off_battery_saver_cb.isChecked()
        )
        unplugged, battery_saver = self._read_system_power_status()
        self._is_power_policy_forcing_off = (
            self.turn_off_when_unplugged and unplugged
        ) or (self.turn_off_when_battery_saver and battery_saver)
        return self._is_power_policy_forcing_off

    def poll_power_policy(self):
        old_state = bool(getattr(self, "_is_power_policy_forcing_off", False))
        new_state = self.refresh_power_policy_state()
        if old_state != new_state:
            self.apply_effect()

    def update_battery_cache(self):
        """Update battery cache every 500ms to avoid expensive repeated calls in tight loops."""
        try:
            if HAS_PSUTIL:
                battery = psutil.sensors_battery()
                if battery:
                    _battery_cache["percent"] = battery.percent
                    _battery_cache["charging"] = battery.power_plugged
                    _battery_cache["last_update"] = time.monotonic()
                    if hasattr(self, "effect_manager"):
                        self.effect_manager.update_config("battery_percent", battery.percent)
                        self.effect_manager.update_config("battery_charging", battery.power_plugged)
        except Exception:
            pass

    def clear_cache(self):
        reply = QMessageBox.warning(
            self,
            "Clear Cache & Reset",
            "WARNING: This will permanently delete all your saved presets, startup configurations, and reset the application to factory defaults.\n\nAre you absolutely sure you want to proceed?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply == QMessageBox.Yes:
            settings = QSettings("4ZoneRgbToolkit", "Preferences")
            settings.clear()
            settings.sync()
            self.manage_startup_registry(True)
            reset_blocked = [
                self.minimize_to_tray_cb,
                self.launch_on_start_cb,
                self.start_minimized_cb,
                self.boot_gif_cb,
                self.auto_update_cb,
                self.turn_off_unplugged_cb,
                self.turn_off_battery_saver_cb,
                self.theater_mode_cb,
                self.display_off_sync_cb,
                self.startup_preset_combo,
                self.wave_fill_cb,
                self.wave_fill_black_cb,
                self.scanner_rainbow_cb,
                self.reactive_rainbow_cb,
                self.smooth_wave_palette_combo,
                self.reactive_style_combo,
                self.ambient_region_combo,
                self.audio_style_combo,
                self.audio_color_combo,
                self.bright_slider,
                self.vibrance_slider,
                self.speed_slider,
                self.storm_slider,
                self.ambient_fps_slider,
                self.flicker_slider,
            ]
            for w in reset_blocked:
                w.blockSignals(True)
            try:
                self.minimize_to_tray_cb.setChecked(False)
                self.launch_on_start_cb.setChecked(True)
                self.start_minimized_cb.setChecked(False)
                self.boot_gif_cb.setChecked(False)
                self.auto_update_cb.setChecked(False)
                self.turn_off_unplugged_cb.setChecked(False)
                self.turn_off_battery_saver_cb.setChecked(False)
                self.theater_mode_cb.setChecked(False)
                self.display_off_sync_cb.setChecked(False)
                self.turn_off_when_unplugged = False
                self.turn_off_when_battery_saver = False
                self.cinema_mode_enabled = False
                self.display_off_sync_enabled = False
                if hasattr(self, "power_policy_timer") and self.power_policy_timer.isActive():
                    self.power_policy_timer.stop()
                if hasattr(self, "theater_manager"):
                    self.theater_manager.set_enabled(False)
                if hasattr(self, "display_off_manager"):
                    self.display_off_manager.set_enabled(False)
                self._is_power_policy_forcing_off = False
                self.presets = {}
                self.hotkeys = {}
                self.zone_colors = [[255, 255, 255] for _ in range(4)]
                self.global_color = [255, 255, 255]
                with self.color_lock:
                    for i in range(4):
                        self.custom_colors[i * 3 : i * 3 + 3] = [255, 255, 255]
                self.update_button_color(self.global_color_btn, self.global_color)
                if hasattr(self, "interactive_keyboard"):
                    self.interactive_keyboard.refresh_now()
                if hasattr(self, "hotkey_listener"):
                    self.hotkey_listener.update_hotkeys(self.hotkeys)
                if hasattr(self, "refresh_hotkeys_ui"):
                    self.refresh_hotkeys_ui()
                self.mode_settings = self.build_default_mode_settings()
                self.wave_direction = "right"
                self.smooth_wave_direction = "right"
                self.preview_user_enabled = True
                self.preview_forced_by_mode = False
                self.wave_fill_cb.setChecked(False)
                self.wave_fill_black_cb.setChecked(False)
                self.scanner_rainbow_cb.setChecked(False)
                self.reactive_rainbow_cb.setChecked(False)
                self.smooth_wave_palette_combo.setCurrentText("RGBW")
                self.reactive_style_combo.setCurrentText("Fade")
                self.ambient_region_combo.setCurrentText("Full Screen")
                self.audio_style_combo.setCurrentText("Smooth VU")
                self.audio_color_combo.setCurrentText("Dynamic Rainbow")
                self.update_preset_combos()
                self.startup_preset_combo.setCurrentText("None (Use Last State)")
                self.bright_slider.setValue(100)
                self.vibrance_slider.setValue(18)
                self.speed_slider.setValue(20)
                self.storm_slider.setValue(50)
                self.ambient_fps_slider.setValue(25)
                self.flicker_slider.setValue(0)
            finally:
                for w in reset_blocked:
                    w.blockSignals(False)
            self.refresh_power_policy_state()
            self.mode_list.setCurrentRow(0)
            items = self.mode_list.findItems("Static", Qt.MatchExactly)
            if items:
                self.mode_list.setCurrentItem(items[0])
            self.on_mode_changed("Static")
            self.save_settings()
            QMessageBox.information(
                self,
                "Cache Cleared",
                "The application cache has been successfully reset to default settings.",
            )
            self.toggle_settings()

    def show_logs(self):
        try:
            if not hasattr(self, "logs_dialog") or self.logs_dialog is None:
                self.logs_dialog = LogsDialog(self)
            self.logs_dialog.show()
            self.logs_dialog.raise_()
        except Exception as e:
            print(f"Failed to show logs dialog: {e}")

    def fade_out_lights(self):
        if not self.kb:
            return
        
        with self.color_lock:
            start_colors = list(self.custom_colors)
        if sum(start_colors) == 0:
            # If current custom color buffer is black, we just use a dim white as a starting point to fade from
            # if we were previously in a hardware effect.
            start_colors = [100] * 12
            
        steps = 5
        delay = 0.01
        
        for step in range(steps):
            factor = 1.0 - (step / float(steps - 1))
            faded = [int(c * factor) for c in start_colors]
            try:
                self.kb.set_colors(faded)
            except Exception:
                pass
            time.sleep(delay)
            # Process events so the UI doesn't completely freeze during the 0.4s fade
            QApplication.processEvents()
            
        try:
            self.kb.set_effect("static")
            self.kb.set_solid_color(0, 0, 0)
        except Exception:
            pass

    def apply_preset_from_ui(self, index):
        preset_name = self.preset_combo.itemText(index)
        self.apply_preset_logic(preset_name)

    def apply_preset_logic(self, preset_name):
        if preset_name not in self.presets:
            return
        else:
            p = self.presets[preset_name]
            blocked_widgets = [
                self.mode_list,
                self.bright_slider,
                self.vibrance_slider,
                self.speed_slider,
                self.storm_slider,
                self.ambient_fps_slider,
                self.flicker_slider,
                self.wave_fill_cb,
                self.wave_fill_black_cb,
                self.scanner_rainbow_cb,
                self.smooth_wave_palette_combo,
                self.ambient_region_combo,
                self.audio_style_combo,
                self.audio_color_combo,
            ]
            for widget in blocked_widgets:
                widget.blockSignals(True)
            try:
                preset_mode = p.get("mode", "Static")
                if preset_mode in ("Wave (Left)", "Wave (Right)"):
                    self.wave_direction = "left" if "Left" in preset_mode else "right"
                    preset_mode = "Wave"
                if preset_mode in ("Smooth Wave (Left)", "Smooth Wave (Right)"):
                    self.smooth_wave_direction = (
                        "left" if "Left" in preset_mode else "right"
                    )
                    preset_mode = "Smooth Wave"
                items = self.mode_list.findItems(preset_mode, Qt.MatchExactly)
                if items:
                    self.mode_list.setCurrentItem(items[0])
                self.bright_slider.setValue(p.get("brightness", 100))
                self.vibrance_slider.setValue(p.get("vibrance", 15))
                self.speed_slider.setValue(p.get("speed", 20))
                self.storm_slider.setValue(
                    p.get(
                        "storm_intensity",
                        self.default_control_settings["storm_intensity"],
                    )
                )
                self.ambient_fps_slider.setValue(
                    p.get("ambient_fps", self.default_control_settings["ambient_fps"])
                )
                self.flicker_slider.setValue(
                    p.get("flicker", self.default_control_settings["flicker"])
                )
                raw_colors = p.get("colors", [[255, 0, 0] for _ in range(4)])
                self.zone_colors = [list(c) for c in raw_colors[:4]]
                while len(self.zone_colors) < 4:
                    self.zone_colors.append([255, 0, 0])
                for i in range(4):
                    if i < len(self.color_buttons):
                        self.update_button_color(self.color_buttons[i], self.zone_colors[i])
                if "global_color" in p and isinstance(p["global_color"], list):
                    self.global_color = list(p["global_color"])
                    self.update_button_color(self.global_color_btn, self.global_color)
                if hasattr(self, "interactive_keyboard"):
                    self.interactive_keyboard.refresh_now()
                self.scanner_rainbow_cb.setChecked(
                    bool(p.get("scanner_rainbow", False))
                )
                self.wave_fill_cb.setChecked(bool(p.get("wave_fill", False)))
                self.wave_fill_black_cb.setChecked(
                    bool(p.get("wave_fill_black", False))
                )
                palette_name = p.get(
                    "smooth_wave_palette",
                    self.default_control_settings["smooth_wave_palette"],
                )
                if self.smooth_wave_palette_combo.findText(palette_name) == -1:
                    palette_name = self.default_control_settings["smooth_wave_palette"]
                self.smooth_wave_palette_combo.setCurrentText(palette_name)
                region_name = p.get(
                    "ambient_region",
                    self.default_control_settings["ambient_region"],
                )
                if self.ambient_region_combo.findText(region_name) == -1:
                    region_name = self.default_control_settings["ambient_region"]
                self.ambient_region_combo.setCurrentText(region_name)
                a_style = p.get(
                    "audio_style", self.default_control_settings["audio_style"]
                )
                if self.audio_style_combo.findText(a_style) == -1:
                    a_style = self.default_control_settings["audio_style"]
                self.audio_style_combo.setCurrentText(a_style)
                a_color = p.get(
                    "audio_color_mode",
                    self.default_control_settings["audio_color_mode"],
                )
                if self.audio_color_combo.findText(a_color) == -1:
                    a_color = self.default_control_settings["audio_color_mode"]
                self.audio_color_combo.setCurrentText(a_color)
                if "wave_dir" in p:
                    self.set_wave_direction(p["wave_dir"], apply_now=False)
                elif p.get("mode") in ("Wave (Left)", "Wave (Right)"):
                    self.set_wave_direction(
                        "left" if "Left" in p.get("mode") else "right", apply_now=False
                    )
                if "smooth_wave_dir" in p:
                    self.set_smooth_wave_direction(
                        p["smooth_wave_dir"], apply_now=False
                    )
                elif p.get("mode") in ("Smooth Wave (Left)", "Smooth Wave (Right)"):
                    self.set_smooth_wave_direction(
                        "left" if "Left" in p.get("mode") else "right", apply_now=False
                    )
                mode_key = preset_mode
                self.mode_settings.setdefault(
                    mode_key, dict(self.default_control_settings)
                )
                self.mode_settings[mode_key].update(
                    {
                        "brightness": self.bright_slider.value(),
                        "vibrance": self.vibrance_slider.value(),
                        "speed": self.speed_slider.value(),
                        "storm_intensity": self.storm_slider.value(),
                        "ambient_fps": self.ambient_fps_slider.value(),
                        "ambient_region": self.ambient_region_combo.currentText(),
                        "audio_style": self.audio_style_combo.currentText(),
                        "audio_color_mode": self.audio_color_combo.currentText(),
                        "flicker": self.flicker_slider.value(),
                        "wave_fill": self.wave_fill_cb.isChecked(),
                        "wave_fill_black": self.wave_fill_black_cb.isChecked(),
                        "scanner_rainbow": self.scanner_rainbow_cb.isChecked(),
                        "smooth_wave_palette": self.smooth_wave_palette_combo.currentText(),
                        "wave_direction": self.wave_direction,
                        "smooth_wave_direction": self.smooth_wave_direction,
                    }
                )
            finally:
                for widget in blocked_widgets:
                    widget.blockSignals(False)
            self.on_mode_changed(preset_mode)

    def save_new_preset(self):
        name, ok = QInputDialog.getText(
            self, "Save Preset", "Enter a name for this preset:"
        )
        if ok and name.strip():
            name = name.strip()
            current_mode = (
                self.mode_list.currentItem().text()
                if self.mode_list.currentItem()
                else "Static"
            )
            self.presets[name] = {
                "mode": current_mode,
                "brightness": self.bright_slider.value(),
                "vibrance": self.vibrance_slider.value(),
                "speed": self.speed_slider.value(),
                "storm_intensity": self.storm_slider.value(),
                "ambient_fps": self.ambient_fps_slider.value(),
                "ambient_region": self.ambient_region_combo.currentText(),
                "audio_style": self.audio_style_combo.currentText(),
                "audio_color_mode": self.audio_color_combo.currentText(),
                "flicker": self.flicker_slider.value(),
                "colors": [list(c) for c in self.zone_colors],
                "global_color": list(self.global_color),
                "scanner_rainbow": self.scanner_rainbow_cb.isChecked(),
                "wave_fill": self.wave_fill_cb.isChecked(),
                "wave_fill_black": self.wave_fill_black_cb.isChecked(),
                "smooth_wave_palette": self.smooth_wave_palette_combo.currentText(),
                "wave_dir": self.wave_direction,
                "smooth_wave_dir": self.smooth_wave_direction,
            }
            self.update_preset_combos()
            self.save_settings()
            self.preset_combo.setCurrentText(name)

    def delete_preset(self):
        name = self.preset_combo.currentText()
        if not name:
            return
        else:
            reply = QMessageBox.question(
                self,
                "Delete Preset",
                f"Are you sure you want to delete the preset '{name}'?",
                QMessageBox.Yes | QMessageBox.No,
            )
            if reply == QMessageBox.Yes:
                if name in self.presets:
                    del self.presets[name]
                self.update_preset_combos()
                self.save_settings()

    def update_preset_combos(self):
        self.preset_combo.blockSignals(True)
        self.preset_combo.clear()
        self.preset_combo.addItems(self.presets.keys())
        self.preset_combo.blockSignals(False)
        curr_startup = self.startup_preset_combo.currentText()
        self.startup_preset_combo.blockSignals(True)
        self.startup_preset_combo.clear()
        self.startup_preset_combo.addItem("None (Use Last State)")
        self.startup_preset_combo.addItems(self.presets.keys())
        if curr_startup in self.presets or curr_startup == "None (Use Last State)":
            self.startup_preset_combo.setCurrentText(curr_startup)
        self.startup_preset_combo.blockSignals(False)
        # Auto-refresh logic if relevant

    @Slot(bool)
    def on_start_minimized_toggled(self, checked):
        if checked:
            self.boot_gif_cb.blockSignals(True)
            self.boot_gif_cb.setChecked(False)
            self.boot_gif_cb.blockSignals(False)
        self.save_settings()

    @Slot(bool)
    def on_boot_gif_toggled(self, checked):
        if checked:
            self.start_minimized_cb.blockSignals(True)
            self.start_minimized_cb.setChecked(False)
            self.start_minimized_cb.blockSignals(False)
        self.save_settings()

    def manage_startup_registry(self, enabled):
        key_path = "Software\\Microsoft\\Windows\\CurrentVersion\\Run"
        key_name = "4ZoneRgbToolkit"
        try:
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_ALL_ACCESS
            )
            if enabled:
                if getattr(sys, "frozen", False):
                    exe_path = sys.executable
                    target = f'"{exe_path}" --hidden'
                else:
                    pythonw_path = sys.executable.replace("python.exe", "pythonw.exe")
                    if not os.path.exists(pythonw_path):
                        pythonw_path = sys.executable
                    script_path = os.path.abspath(__file__)
                    target = f'"{pythonw_path}" "{script_path}" --hidden'
                winreg.SetValueEx(key, key_name, 0, winreg.REG_SZ, target)
            else:
                try:
                    winreg.DeleteValue(key, key_name)
                except FileNotFoundError:
                    pass
            winreg.CloseKey(key)
        except Exception as e:
            print(f"Failed to modify startup registry: {e}")

    def load_mode_controls(self, mode_name):
        settings = dict(self.default_control_settings)
        settings.update(self.mode_settings.get(mode_name, {}))
        self.mode_settings[mode_name] = dict(settings)
        slider_map = [
            (self.bright_slider, "brightness"),
            (self.vibrance_slider, "vibrance"),
            (self.speed_slider, "speed"),
            (self.storm_slider, "storm_intensity"),
            (self.ambient_fps_slider, "ambient_fps"),
            (self.flicker_slider, "flicker"),
        ]

        def _coerce_slider_setting(slider, key):
            default_value = self.default_control_settings.get(key, slider.value())
            raw_value = settings.get(key, default_value)
            try:
                value = int(raw_value)
            except (TypeError, ValueError):
                value = int(default_value)
            # If persisted data is out-of-range (for example from older builds),
            # fall back to the current default instead of snapping to slider max.
            if value < slider.minimum() or value > slider.maximum():
                value = int(default_value)
            return value

        for slider, key in slider_map:
            if slider is None:
                continue
            slider.blockSignals(True)
            normalized_value = _coerce_slider_setting(slider, key)
            slider.setValue(normalized_value)
            slider.blockSignals(False)
            settings[key] = normalized_value
        self.mode_settings[mode_name] = dict(settings)
        self.bright_label.setText(f"Brightness: {self.bright_slider.value()}%")
        self.vibrance_label.setText(f"Vibrance: {self.vibrance_slider.value() / 10.0}x")
        self.speed_label.setText(f"Animation Speed: {self.speed_slider.value()}%")
        self.storm_label.setText(f"Storm Intensity: {self.storm_slider.value()}%")
        self.ambient_fps_label.setText(
            f"Ambient FPS: {self.ambient_fps_slider.value()}"
        )
        self.flicker_label.setText(f"Flicker Reduction: {self.flicker_slider.value()}")
        self.wave_fill_cb.blockSignals(True)
        self.wave_fill_cb.setChecked(bool(settings.get("wave_fill", False)))
        self.wave_fill_cb.blockSignals(False)
        self.wave_fill_black_cb.blockSignals(True)
        self.wave_fill_black_cb.setChecked(
            bool(settings.get("wave_fill_black", False))
        )
        self.wave_fill_black_cb.blockSignals(False)
        self.scanner_rainbow_cb.blockSignals(True)
        self.scanner_rainbow_cb.setChecked(bool(settings.get("scanner_rainbow", False)))
        self.scanner_rainbow_cb.blockSignals(False)
        self.reactive_rainbow_cb.blockSignals(True)
        self.reactive_rainbow_cb.setChecked(bool(settings.get("reactive_rainbow", False)))
        self.reactive_rainbow_cb.blockSignals(False)
        self.smooth_wave_palette_combo.blockSignals(True)
        palette_name = settings.get(
            "smooth_wave_palette", self.default_control_settings["smooth_wave_palette"]
        )
        if self.smooth_wave_palette_combo.findText(palette_name) == -1:
            palette_name = self.default_control_settings["smooth_wave_palette"]
        self.smooth_wave_palette_combo.setCurrentText(palette_name)
        self.smooth_wave_palette_combo.blockSignals(False)
        self.reactive_style_combo.blockSignals(True)
        style_name = settings.get(
            "reactive_style", self.default_control_settings["reactive_style"]
        )
        if self.reactive_style_combo.findText(style_name) == -1:
            style_name = self.default_control_settings["reactive_style"]
        self.reactive_style_combo.setCurrentText(style_name)
        self.reactive_style_combo.blockSignals(False)
        self.ambient_region_combo.blockSignals(True)
        region_name = settings.get(
            "ambient_region", self.default_control_settings["ambient_region"]
        )
        if self.ambient_region_combo.findText(region_name) == -1:
            region_name = self.default_control_settings["ambient_region"]
        self.ambient_region_combo.setCurrentText(region_name)
        self.ambient_region_combo.blockSignals(False)
        self.audio_style_combo.blockSignals(True)
        a_style = settings.get(
            "audio_style", self.default_control_settings["audio_style"]
        )
        if self.audio_style_combo.findText(a_style) == -1:
            a_style = self.default_control_settings["audio_style"]
        self.audio_style_combo.setCurrentText(a_style)
        self.audio_style_combo.blockSignals(False)
        self.audio_color_combo.blockSignals(True)
        a_color = settings.get(
            "audio_color_mode", self.default_control_settings["audio_color_mode"]
        )
        if self.audio_color_combo.findText(a_color) == -1:
            a_color = self.default_control_settings["audio_color_mode"]
        self.audio_color_combo.setCurrentText(a_color)
        self.audio_color_combo.blockSignals(False)
        self.wave_direction = settings.get(
            "wave_direction", self.default_control_settings["wave_direction"]
        )
        self.wave_dir_left_btn.setChecked(self.wave_direction == "left")
        self.wave_dir_right_btn.setChecked(self.wave_direction == "right")
        self.smooth_wave_direction = settings.get(
            "smooth_wave_direction",
            self.default_control_settings["smooth_wave_direction"],
        )
        self.smooth_wave_dir_left_btn.setChecked(self.smooth_wave_direction == "left")
        self.smooth_wave_dir_right_btn.setChecked(self.smooth_wave_direction == "right")
        self.update_zone_color_controls_state(mode_name)

    def update_mode_setting(self, key, value):
        mode_name = (
            self.mode_list.currentItem().text()
            if self.mode_list.currentItem()
            else None
        )
        if not mode_name:
            return
        if mode_name not in self.mode_settings:
            defaults = dict(self.default_control_settings)
            defaults.update(self.DEFAULT_MODE_SETTINGS.get(mode_name, {}))
            self.mode_settings[mode_name] = defaults
        self.mode_settings[mode_name][key] = value
        self.save_runtime_state_settings()

    @Slot(str)
    def set_wave_direction(self, direction, apply_now=True):
        self.wave_direction = direction
        self.wave_dir_left_btn.setChecked(direction == "left")
        self.wave_dir_right_btn.setChecked(direction == "right")
        self.mode_settings.setdefault("Wave", dict(self.default_control_settings))
        self.mode_settings["Wave"]["wave_direction"] = direction
        self.save_runtime_state_settings()
        if (
            apply_now
            and self.mode_list.currentItem()
            and self.mode_list.currentItem().text() == "Wave"
        ):
            self.apply_effect()

    @Slot(str)
    def set_smooth_wave_direction(self, direction, apply_now=True):
        self.smooth_wave_direction = direction
        self.smooth_wave_dir_left_btn.setChecked(direction == "left")
        self.smooth_wave_dir_right_btn.setChecked(direction == "right")
        self.mode_settings.setdefault(
            "Smooth Wave", dict(self.default_control_settings)
        )
        self.mode_settings["Smooth Wave"]["smooth_wave_direction"] = direction
        self.save_runtime_state_settings()
        if (
            apply_now
            and self.mode_list.currentItem()
            and self.mode_list.currentItem().text() == "Smooth Wave"
        ):
            self.apply_effect()

    def update_button_color(self, btn, rgb):
        r, g, b = int(rgb[0]), int(rgb[1]), int(rgb[2])
        if hasattr(btn, "set_color"):
            btn.set_color([r, g, b])
            return
        luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255
        text_color = "black" if luminance > 0.5 else "white"
        btn.setStyleSheet(
            f"""
            QPushButton {{
                background-color: rgb({r}, {g}, {b});
                color: {text_color};
                border: 1px solid #383846;
                border-radius: 7px;
                font-family: 'Nohemi', 'Segoe UI Variable', 'Segoe UI', sans-serif;
                font-weight: 600;
            }}
            QPushButton:hover {{
                border: 1px solid #FFFFFF;
                background-color: rgb({min(255, int(r * 1.1))}, {min(255, int(g * 1.1))}, {min(255, int(b * 1.1))});
            }}
        """
        )

    def pick_color(self, zone_idx):
        r, g, b = self.zone_colors[zone_idx]
        current_color = QColor(r, g, b)
        color = QColorDialog.getColor(
            current_color, self, f"Select Color for Zone {zone_idx + 1}",
            options=QColorDialog.DontUseNativeDialog
        )
        if color.isValid():
            self.zone_colors[zone_idx] = [color.red(), color.green(), color.blue()]
            with self.color_lock:
                self.custom_colors[zone_idx * 3] = color.red()
                self.custom_colors[zone_idx * 3 + 1] = color.green()
                self.custom_colors[zone_idx * 3 + 2] = color.blue()
            if zone_idx < len(self.color_buttons):
                self.update_button_color(
                    self.color_buttons[zone_idx], self.zone_colors[zone_idx]
                )
            if hasattr(self, "interactive_keyboard"):
                self.interactive_keyboard.refresh_now()
            self.save_runtime_state_settings()
            self.apply_effect()

    def pick_global_color(self):
        r, g, b = self.global_color
        current_color = QColor(r, g, b)
        color = QColorDialog.getColor(
            current_color, self, "Select Master Keyboard Color",
            options=QColorDialog.DontUseNativeDialog
        )
        if color.isValid():
            r, g, b = (color.red(), color.green(), color.blue())
            self.global_color = [r, g, b]
            self.update_button_color(self.global_color_btn, self.global_color)
            for i in range(4):
                self.zone_colors[i] = [r, g, b]
                with self.color_lock:
                    self.custom_colors[i * 3] = r
                    self.custom_colors[i * 3 + 1] = g
                    self.custom_colors[i * 3 + 2] = b
                if i < len(self.color_buttons):
                    self.update_button_color(self.color_buttons[i], [r, g, b])
            if hasattr(self, "interactive_keyboard"):
                self.interactive_keyboard.refresh_now()
            self.save_runtime_state_settings()
            self.apply_effect()

    @Slot(bool)
    def on_scanner_rainbow_toggled(self, checked):
        self.update_mode_setting("scanner_rainbow", bool(checked))
        self.apply_effect()

    @Slot(bool)
    def on_reactive_rainbow_toggled(self, checked):
        self.update_mode_setting("reactive_rainbow", bool(checked))
        if hasattr(self, 'effect_manager'):
            self.effect_manager.update_config("reactive_rainbow", bool(checked))

    @Slot(bool)
    def on_wave_fill_toggled(self, checked):
        self.update_mode_setting("wave_fill", bool(checked))
        if hasattr(self, "wave_fill_black_cb"):
            current = (
                self.mode_list.currentItem().text()
                if self.mode_list.currentItem()
                else ""
            )
            self.wave_fill_black_cb.setVisible("Smooth Wave" in current and bool(checked))
        if checked:
            # Save the user's previous speed before enforcing 40%
            self._pre_fill_speed = self.speed_slider.value()
            self.speed_slider.set_animated_value(40)
            self.update_mode_setting("speed", 40)
        else:
            # Restore the user's previous speed if we saved one
            if hasattr(self, "_pre_fill_speed"):
                self.speed_slider.set_animated_value(self._pre_fill_speed)
                self.update_mode_setting("speed", self._pre_fill_speed)
        self.apply_effect()

    @Slot(bool)
    def on_wave_fill_black_toggled(self, checked):
        self.update_mode_setting("wave_fill_black", bool(checked))
        if hasattr(self, "effect_manager"):
            self.effect_manager.update_config("wave_fill_black", bool(checked))
        self.apply_effect()

    def on_smooth_wave_palette_changed(self, palette_name):
        self.update_mode_setting("smooth_wave_palette", palette_name)
        self.apply_effect()
        self.update_zone_color_controls_state()

    def on_reactive_style_changed(self, style_name):
        self.update_mode_setting("reactive_style", style_name)
        if hasattr(self, 'effect_manager'):
            self.effect_manager.update_config("reactive_style", style_name.lower())
        self.update_zone_color_controls_state(
            "Smooth Wave"
            if self.mode_list.currentItem()
            and self.mode_list.currentItem().text() == "Smooth Wave"
            else None
        )
        if (
            self.mode_list.currentItem()
            and self.mode_list.currentItem().text() == "Smooth Wave"
        ):
            self.apply_effect()

    def on_ambient_region_changed(self, region_name):
        self.update_mode_setting("ambient_region", region_name)
        if hasattr(self, "effect_manager"):
            self.effect_manager.update_config("ambient_region", region_name)

    def on_audio_style_changed(self, style_name):
        self.update_mode_setting("audio_style", style_name)
        if hasattr(self, "effect_manager"):
            self.effect_manager.update_config("audio_style", style_name)

    def on_audio_color_mode_changed(self, color_mode):
        self.update_mode_setting("audio_color_mode", color_mode)
        if hasattr(self, "effect_manager"):
            self.effect_manager.update_config("audio_color_mode", color_mode)
        self.update_zone_color_controls_state()

    def get_smooth_wave_fill_palette(self):
        palette_name = self.smooth_wave_palette_combo.currentText()
        if palette_name == "Pastel":
            return [
                (255.0, 179.0, 186.0),
                (186.0, 255.0, 201.0),
                (186.0, 225.0, 255.0),
                (255.0, 255.0, 255.0),
            ]
        if palette_name == "Custom 4-Color":
            return [
                tuple(float(channel) for channel in color) for color in self.zone_colors
            ]
        return [
            (255.0, 0.0, 0.0),
            (0.0, 255.0, 0.0),
            (0.0, 0.0, 255.0),
            (255.0, 255.0, 255.0),
        ]

    def open_effect_studio(self):
        try:
            dialog = EffectStudioDialog(self)
            dialog.exec()
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to open Effect Studio:\n{str(e)}")

    def reload_custom_effects(self):
        try:
            from core.config import SOFTWARE_MODES as BASE_SOFTWARE_MODES
            from core.custom_effects_io import list_custom_effects
            custom_list = list_custom_effects()
            valid_custom_names = {eff.get("name") for eff in custom_list if eff.get("name")}

            prev_custom_names = [
                name for name in self.SOFTWARE_MODES if name not in BASE_SOFTWARE_MODES
            ]
            # Remove deleted custom effects from self.SOFTWARE_MODES and self.mode_list
            self.SOFTWARE_MODES = list(BASE_SOFTWARE_MODES)
            for name in prev_custom_names:
                if name not in valid_custom_names:
                    if hasattr(self, "mode_list") and self.mode_list:
                        items = self.mode_list.findItems(name, Qt.MatchExactly)
                        for item in items:
                            row = self.mode_list.row(item)
                            self.mode_list.takeItem(row)

            # Add new custom effects to self.SOFTWARE_MODES and self.mode_list
            for name in sorted(valid_custom_names):
                if name not in self.SOFTWARE_MODES:
                    self.SOFTWARE_MODES.append(name)
                    if hasattr(self, "mode_list") and self.mode_list:
                        items = self.mode_list.findItems(name, Qt.MatchExactly)
                        if not items:
                            self.mode_list.addItem(name)

            self.set_mode_filter(getattr(self, "_mode_filter", "all"))
        except Exception as e:
            print(f"Failed loading custom effects into software modes: {e}")

    def open_cloud_hub(self):
        try:
            from cloud_hub import MarketplaceDialog
            dialog = MarketplaceDialog(self)
            dialog.exec()
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to open Marketplace:\n{str(e)}")

    def export_presets(self):
        if not self.presets:
            QMessageBox.information(
                self, "Export Presets", "There are no presets to export yet."
            )
            return
        default_name = f"4_zone_rgb_presets_{CURRENT_VERSION}.json"
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Export Presets", default_name, "JSON Files (*.json)"
        )
        if not file_path:
            return
        payload = {
            "version": CURRENT_VERSION,
            "exported_at": int(time.time()),
            "presets": self.presets,
        }
        try:
            with open(file_path, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2)
            QMessageBox.information(
                self,
                "Export Presets",
                f"Exported {len(self.presets)} preset(s) successfully.",
            )
        except Exception as e:
            QMessageBox.warning(
                self, "Export Presets", f"Failed to export presets:\n{e}"
            )

    def import_presets(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Import Presets", "", "JSON Files (*.json)"
        )
        if not file_path:
            return
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                payload = json.load(f)
            imported = (
                payload.get("presets", payload) if isinstance(payload, dict) else None
            )
            if not isinstance(imported, dict):
                raise ValueError("File does not contain a valid preset dictionary.")
            imported_count = 0
            for name, preset in imported.items():
                if isinstance(name, str) and isinstance(preset, dict):
                    self.presets[name] = preset
                    imported_count += 1
            self.update_preset_combos()
            self.save_settings()
            QMessageBox.information(
                self,
                "Import Presets",
                f"Imported {imported_count} preset(s) successfully.",
            )
        except Exception as e:
            QMessageBox.warning(
                self, "Import Presets", f"Failed to import presets:\n{e}"
            )

    def reset_current_mode_settings(self):
        mode_name = (
            self.mode_list.currentItem().text()
            if self.mode_list.currentItem()
            else None
        )
        if not mode_name:
            return
        defaults = dict(self.default_control_settings)
        defaults.update(self.DEFAULT_MODE_SETTINGS.get(mode_name, {}))
        self.mode_settings[mode_name] = defaults
        if mode_name == "Wave":
            self.wave_direction = self.default_control_settings["wave_direction"]
        if mode_name == "Smooth Wave":
            self.smooth_wave_direction = self.default_control_settings[
                "smooth_wave_direction"
            ]
        self.load_mode_controls(mode_name)
        self.on_mode_changed(mode_name)
        self.save_runtime_state_settings()

    def minimize_app(self):
        if self.minimize_to_tray_cb.isChecked():
            self.hide()
        else:
            self.showMinimized()

    def restore_app(self):
        self.show()
        self.activateWindow()

    def update_timer_interval(self):
        if hasattr(self, 'preview_timer'):
            self.preview_timer.setInterval(33 if getattr(self, 'is_window_active', True) else 100)

    def focusInEvent(self, event):
        self.is_window_active = True
        self.update_timer_interval()
        super().focusInEvent(event)

    def focusOutEvent(self, event):
        self.is_window_active = False
        self.update_timer_interval()
        super().focusOutEvent(event)

    def reset_mode_state(self):
        """Effect state is now managed inside each effect class — nothing to reset here."""
        pass

    def tray_quit(self):
        self.force_quit = True
        self.close()
        QApplication.instance().quit()

    def on_tray_activated(self, reason):
        if reason == QSystemTrayIcon.DoubleClick:
            self.restore_app()

    def switch_view_animated(self, index):
        if self.stack.currentIndex() == index:
            return

        self.stack.setCurrentIndex(index)
        if hasattr(self, "main_container"):
            self.main_container.update()
        if hasattr(self, "title_bar") and hasattr(self.title_bar, "set_settings_active"):
            self.title_bar.set_settings_active(index == 1)
        new_widget = self.stack.currentWidget()

        effect = new_widget.graphicsEffect()
        if not effect:
            effect = QGraphicsOpacityEffect(new_widget)
            new_widget.setGraphicsEffect(effect)

        self.fade_anim = QPropertyAnimation(effect, b"opacity")
        self.fade_anim.setDuration(140)
        self.fade_anim.setStartValue(0.25)
        self.fade_anim.setEndValue(1.0)
        self.fade_anim.setEasingCurve(QEasingCurve.InOutQuad)
        self.fade_anim.finished.connect(lambda: new_widget.setGraphicsEffect(None))
        self.fade_anim.start()

    def toggle_settings(self):
        if self.stack.currentIndex() == 0:
            self.switch_view_animated(1)
        else:
            self.switch_view_animated(0)


    def _set_mode_by_name(self, mode_name):
        if not hasattr(self, "mode_list"):
            return
        items = self.mode_list.findItems(mode_name, Qt.MatchExactly)
        if items:
            self.mode_list.setCurrentItem(items[0])
            self.reset_mode_state()

    @Slot(str)
    def set_mode_from_mobile(self, mode_name):
        items = self.mode_list.findItems(mode_name, Qt.MatchExactly)
        if items:
            self.mode_list.setCurrentItem(items[0])

    @Slot(int, QColor)
    def set_custom_color_from_mobile(self, zone_idx, color):
        if 0 <= zone_idx < 4:
            self.zone_colors[zone_idx] = [color.red(), color.green(), color.blue()]
            with self.color_lock:
                self.custom_colors[zone_idx * 3] = color.red()
                self.custom_colors[zone_idx * 3 + 1] = color.green()
                self.custom_colors[zone_idx * 3 + 2] = color.blue()
            if zone_idx < len(self.color_buttons):
                self.update_button_color(self.color_buttons[zone_idx], self.zone_colors[zone_idx])
            if hasattr(self, "interactive_keyboard"):
                self.interactive_keyboard.refresh_now()
            if hasattr(self, "effect_manager"):
                self.effect_manager.update_config("zone_colors", self.zone_colors)
            self.save_runtime_state_settings()
            if getattr(self, "current_mode_name", None) in ("Static", "Breath") and getattr(self, "kb", None):
                try:
                    self.kb.set_colors(self.custom_colors)
                except Exception:
                    pass

    def show_help_dialog(self):
        dialog = FadeDialog(self)
        dialog.setWindowTitle("Help & Support")
        lock_fixed_dialog(dialog, 440, 168)
        dialog.setStyleSheet("""
            QDialog {
                background-color: #09090B;
                color: #F4F4F6;
            }
            QLabel {
                color: #D4D4DC;
                font-size: 13px;
                font-family: 'Nohemi', 'Segoe UI Variable', sans-serif;
            }
        """)

        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(15)

        label = QLabel("Having issues or want to connect? Reach out below.")
        label.setAlignment(Qt.AlignCenter)
        layout.addWidget(label)

        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(10)

        btn_discord = QPushButton(" Discord")
        btn_discord.setIcon(QIcon(os.path.join(os.path.dirname(__file__), "assets", "discord.svg")))
        btn_discord.setIconSize(QSize(18, 18))
        btn_discord.setCursor(Qt.PointingHandCursor)
        btn_discord.setFixedHeight(35)
        btn_discord.setStyleSheet("""
            QPushButton {
                background-color: #2C2F33;
                color: white;
                font-weight: bold;
                border-radius: 6px;
                padding: 0 15px;
                font-size: 13px;
            }
            QPushButton:hover {
                background-color: #23272A;
            }
        """)
        btn_discord.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://discord.gg/ecKwmsDBXg")))
        btn_discord.clicked.connect(dialog.accept)

        btn_github = QPushButton(" GitHub Issues")
        btn_github.setIcon(QIcon(os.path.join(os.path.dirname(__file__), "assets", "github.svg")))
        btn_github.setIconSize(QSize(18, 18))
        btn_github.setCursor(Qt.PointingHandCursor)
        btn_github.setFixedHeight(35)
        btn_github.setStyleSheet("""
            QPushButton {
                background-color: #24292F;
                color: white;
                font-weight: bold;
                border-radius: 6px;
                padding: 0 15px;
                font-size: 13px;
            }
            QPushButton:hover {
                background-color: #1a1e23;
            }
        """)
        btn_github.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://github.com/AFcoder10/4-Zone-Keyboard-RGB-Toolkit/issues")))
        btn_github.clicked.connect(dialog.accept)

        btn_close = QPushButton("Close")
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setFixedHeight(35)
        btn_close.setStyleSheet("""
            QPushButton {
                background-color: rgba(255, 255, 255, 0.05);
                color: #E2E2E2;
                border: 1px solid rgba(255, 255, 255, 0.1);
                border-radius: 6px;
                padding: 0 20px;
                font-size: 13px;
            }
            QPushButton:hover {
                background-color: rgba(255, 255, 255, 0.1);
            }
        """)
        btn_close.clicked.connect(dialog.reject)

        btn_layout.addStretch()
        btn_layout.addWidget(btn_discord)
        btn_layout.addWidget(btn_github)
        btn_layout.addWidget(btn_close)
        btn_layout.addStretch()

        layout.addLayout(btn_layout)
        dialog.exec()

    def nativeEvent(self, eventType, message):
        if eventType == b"windows_generic_MSG":
            msg = MSG.from_address(message.__int__())
            if msg.message == 131 and msg.wParam:
                return (True, 0)
            # Handle display-off sync via WM_POWERBROADCAST
            if msg.message == WM_POWERBROADCAST:
                if msg.wParam == PBT_POWERSETTINGCHANGE and msg.lParam:
                    try:
                        ps = POWERBROADCAST_SETTING.from_address(msg.lParam)
                        data_val = int(ps.Data[0])
                        if hasattr(self, "display_off_manager"):
                            self.display_off_manager.handle_power_setting_change(ps.PowerSetting, data_val)
                    except Exception as e:
                        print(f"[DisplayOffSync] Error handling power setting change: {e}")
                elif msg.wParam == 0x0004:  # PBT_APMSUSPEND
                    if hasattr(self, "display_off_manager"):
                        self.display_off_manager.handle_sleep_state(True)
                elif msg.wParam in (0x0007, 0x0012):  # PBT_APMRESUMESUSPEND / PBT_APMRESUMEAUTOMATIC
                    if hasattr(self, "display_off_manager"):
                        self.display_off_manager.handle_sleep_state(False)
            elif msg.message == 0x0112:  # WM_SYSCOMMAND
                cmd = msg.wParam & 0xFFF0
                if cmd == 0xF170:  # SC_MONITORPOWER
                    if msg.lParam == 2:  # Monitor power off
                        if hasattr(self, "display_off_manager"):
                            self.display_off_manager.handle_sleep_state(True)
                    elif msg.lParam == -1:  # Monitor power on
                        if hasattr(self, "display_off_manager"):
                            self.display_off_manager.handle_sleep_state(False)
        return super().nativeEvent(eventType, message)

    def start_temperature_worker(self):
        stop_flag = os.path.join(tempfile.gettempdir(), "4zone_temp_worker_stop.flag")
        if os.path.exists(stop_flag):
            try:
                os.remove(stop_flag)
            except Exception:
                pass

        pid_file = os.path.join(tempfile.gettempdir(), "4zone_temp_worker.pid")
        if os.path.exists(pid_file):
            try:
                with open(pid_file, "r") as f:
                    worker_pid = int(f.read().strip())
                if psutil.pid_exists(worker_pid):
                    return  # Elevated worker is still alive
            except Exception:
                pass

        if hasattr(sys, "_MEIPASS"):
            cmd = [sys.executable, "--run-temperature-worker", str(os.getpid())]
        else:
            cmd = [
                sys.executable,
                self.temperature_worker_script_path,
                str(os.getpid()),
            ]

        env = os.environ.copy()
        if "PYTHONPATH" not in env:
            env["PYTHONPATH"] = os.path.dirname(os.path.normpath(__file__))

        try:
            self.temperature_worker_process = subprocess.Popen(
                cmd,
                creationflags=0x00000008,  # DETACHED_PROCESS
                env=env,
            )
        except Exception as e:
            print(f"Failed to start temperature worker: {e}")

    def stop_temperature_worker(self):
        stop_flag = os.path.join(tempfile.gettempdir(), "4zone_temp_worker_stop.flag")
        try:
            with open(stop_flag, "w") as f:
                f.write("stop")
        except Exception:
            pass
            
        if self.temperature_worker_process:
            try:
                self.temperature_worker_process.terminate()
            except Exception:
                pass
            self.temperature_worker_process = None

    def on_mode_changed(self, mode_name):
        if mode_name is None:
            return
        if getattr(self, "current_mode_name", None) != mode_name:
            self.reset_mode_state()
        self.current_mode_name = mode_name

        if hasattr(self, "active_mode_title"):
            self.active_mode_title.setText(mode_name)

        if mode_name == "Smooth Wave":
            if self.bright_slider.value() < 10:
                self.bright_slider.setValue(100)

        if mode_name == "Temperature Mode":
            self.start_temperature_worker()
            if hasattr(self, "effect_manager"):
                self.effect_manager.set_effect("Temperature Mode")
        else:
            self.stop_temperature_worker()

        if mode_name == "Reactive Typing":
            self.update_reactive_typing_settings()

        self.load_mode_controls(mode_name)
        self.update_mode_description(mode_name)
        self.update_zone_color_controls_state(mode_name)

        is_speed_enabled = mode_name not in (
            "Off",
            "Static",
            "Battery Visualizer",
            "Ambient Screen Color",
        )
        for w in self.speed_widgets:
            w.setEnabled(is_speed_enabled)
            w.setVisible(is_speed_enabled)

        is_bright_enabled = mode_name != "Off"
        self.bright_row.setEnabled(is_bright_enabled)
        self.bright_row.setVisible(is_bright_enabled)
        self.bright_label.setText(f"Brightness: {self.bright_slider.value()}%")

        if hasattr(self, "off_hint_label"):
            self.off_hint_label.setVisible(mode_name == "Off")
        if hasattr(self, "btn_reset_mode"):
            self.btn_reset_mode.setVisible(mode_name != "Off")

        if "Lightning" in mode_name:
            for w in self.storm_widgets:
                w.show()
            self.storm_label.setText(
                f"Storm Intensity: {self.storm_slider.value()}%"
            )
        else:
            for w in self.storm_widgets:
                w.hide()

        self.controls_slot.setEnabled(True)
        if mode_name == "Ambient Screen Color":
            for w in self.vibrance_widgets:
                w.show()
            for w in self.ambient_fps_widgets:
                w.show()
            for w in self.flicker_widgets:
                w.hide()
        elif "Live Audio Visualizer" in mode_name:
            for w in self.vibrance_widgets:
                w.hide()
            self.speed_label.setText(
                f"Beat Sensitivity: {self.speed_slider.value()}%"
            )
            self.flicker_label.setText(
                f"Smoothness (Anti-Flash): {self.flicker_slider.value()}"
            )
            for w in self.speed_widgets:
                w.show()
                w.setEnabled(True)
            for w in self.ambient_fps_widgets:
                w.hide()
            for w in self.flicker_widgets:
                w.show()
        else:
            for w in self.vibrance_widgets:
                w.hide()
            for w in self.ambient_fps_widgets:
                w.hide()
            for w in self.flicker_widgets:
                w.hide()

        if mode_name == "Wave":
            self.wave_dir_widget.show()
            self.set_wave_direction(self.wave_direction, apply_now=False)
        else:
            self.wave_dir_widget.hide()

        if mode_name == "Smooth Wave":
            self.smooth_wave_dir_widget.show()
            self.set_smooth_wave_direction(
                self.smooth_wave_direction, apply_now=False
            )
        else:
            self.smooth_wave_dir_widget.hide()

        if "Lightning" in mode_name:
            self.speed_label.setText(
                f"Lightning Frequency: {self.speed_slider.value()}%"
            )
        elif "Party" in mode_name:
            self.speed_label.setText(f"Party Tempo: {self.speed_slider.value()}%")
        elif "Live Audio Visualizer" in mode_name:
            self.speed_label.setText(
                f"Beat Sensitivity: {self.speed_slider.value()}%"
            )
        elif "Realistic Fire" in mode_name:
            self.speed_label.setText(
                f"Fire Flicker Speed: {self.speed_slider.value()}%"
            )
        elif "Scanner (Cylon)" in mode_name:
            self.speed_label.setText(
                f"Scanner Sweep Speed: {self.speed_slider.value()}%"
            )
        else:
            self.speed_label.setText(
                f"Animation Speed: {self.speed_slider.value()}%"
            )

        if "Smooth Wave" in mode_name:
            self.wave_fill_cb.show()
            self.smooth_wave_palette_combo.show()
            self.wave_fill_black_cb.setVisible(self.wave_fill_cb.isChecked())
        else:
            self.wave_fill_cb.hide()
            self.smooth_wave_palette_combo.hide()
            self.wave_fill_black_cb.hide()

        if "Reactive Typing" in mode_name:
            self.reactive_style_combo.show()
            self.reactive_rainbow_cb.show()
        else:
            self.reactive_style_combo.hide()
            self.reactive_rainbow_cb.hide()

        if "Scanner (Cylon)" in mode_name:
            self.scanner_rainbow_cb.show()
        else:
            self.scanner_rainbow_cb.hide()

        if "Ambient Screen Color" in mode_name:
            self.ambient_region_combo.show()
        else:
            self.ambient_region_combo.hide()

        if "Live Audio Visualizer" in mode_name:
            self.audio_style_combo.show()
            self.audio_color_combo.show()
        else:
            self.audio_style_combo.hide()
            self.audio_color_combo.hide()

        has_bottom_options = (
            mode_name
            in (
                "Wave",
                "Smooth Wave",
                "Reactive Typing",
                "Scanner (Cylon)",
                "Ambient Screen Color",
                "Live Audio Visualizer",
            )
        )
        if hasattr(self, "bottom_row"):
            self.bottom_row.setVisible(has_bottom_options)

        self.colors_group.show()

        self.apply_preview_mode_policy(mode_name)
        self.save_runtime_state_settings()
        self.apply_effect()

    def changeEvent(self, event):
        if event.type() == QEvent.WindowStateChange and hasattr(self, "main_container"):
            self.main_container.setProperty("maximized", self.isMaximized())
            if hasattr(self.main_container, "set_maximized_state"):
                self.main_container.set_maximized_state(self.isMaximized())
            self.main_container.style().unpolish(self.main_container)
            self.main_container.style().polish(self.main_container)
        super().changeEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.update_hotkeys_list_height()

    def closeEvent(self, event):
        if self.minimize_to_tray_cb.isChecked() and (not self.force_quit):
            event.ignore()
            self.hide()
            return
        else:
            if hasattr(self, "mobile_server"):
                try:
                    self.mobile_server.stop()
                except Exception:
                    pass
            self.stop_temperature_worker()
            if hasattr(self, "hotkey_listener"):
                self.hotkey_listener.stop()
            if getattr(self, "sct", None) is not None:
                self.sct.close()
            try:
                if self.kb:
                    self.fade_out_lights()
            except Exception as e:
                print(f"Failed to turn off keyboard LEDs: {e}")

            # Stop the EffectManager — this turns off LEDs and releases HID
            if hasattr(self, 'effect_manager'):
                self.effect_manager.stop()
            if hasattr(self, "tray_icon"):
                self.tray_icon.hide()
            if hasattr(self, "_power_event_filter") and self._power_event_filter:
                try:
                    QApplication.instance().removeNativeEventFilter(self._power_event_filter)
                except Exception:
                    pass
            if hasattr(self, "_wts_registered_hwnd") and self._wts_registered_hwnd:
                try:
                    ctypes.windll.wtsapi32.WTSUnRegisterSessionNotification(self._wts_registered_hwnd)
                except Exception:
                    pass
            if hasattr(self, "_display_power_notify_handles"):
                for h in self._display_power_notify_handles:
                    if h:
                        try:
                            ctypes.windll.user32.UnregisterPowerSettingNotification(h)
                        except Exception:
                            pass
            self.save_settings()
            super().closeEvent(event)

    def on_bright_changed(self, value):
        if hasattr(self, 'effect_manager'):
            self.effect_manager.update_config('brightness', value)
        self.bright_label.setText(f"Brightness: {value}%")
        if hasattr(self, "interactive_keyboard"):
            self.interactive_keyboard.refresh_now()
        mode_name = (
            self.mode_list.currentItem().text() if self.mode_list.currentItem() else ""
        )
        if "Live Audio Visualizer" not in mode_name:
            self.apply_effect()
        self.update_mode_setting("brightness", value)

    def on_speed_changed(self, value):
        if hasattr(self, 'effect_manager'): self.effect_manager.update_config('speed', value)
        mode_name = (
            self.mode_list.currentItem().text() if self.mode_list.currentItem() else ""
        )
        if "Lightning" in mode_name:
            self.speed_label.setText(f"Lightning Frequency: {value}%")
        elif "Live Audio Visualizer" in mode_name:
            self.speed_label.setText(f"Beat Sensitivity: {value}%")
        elif "Realistic Fire" in mode_name:
            self.speed_label.setText(f"Fire Flicker Speed: {value}%")
        elif "Scanner (Cylon)" in mode_name:
            self.speed_label.setText(f"Scanner Sweep Speed: {value}%")
        elif "Aurora Borealis" in mode_name:
            self.speed_label.setText(f"Aurora Shift Speed: {value}%")
        elif "Meteor Shower" in mode_name:
            self.speed_label.setText(f"Meteor Speed: {value}%")
        elif "Party" in mode_name:
            self.speed_label.setText(f"Party Tempo: {value}%")
        else:
            self.speed_label.setText(f"Animation Speed: {value}%")
        self.sync_control_label_widths()
        if "Live Audio Visualizer" in mode_name:
            pass
        else:
            self.apply_effect()
        self.update_mode_setting("speed", value)

    def on_storm_changed(self, value):
        self.storm_label.setText(f"Storm Intensity: {value}%")
        self.sync_control_label_widths()
        if hasattr(self, 'effect_manager'):
            self.effect_manager.update_config('storm_intensity', value)
        self.update_mode_setting("storm_intensity", value)
    def on_vibrance_changed(self, value):
        if hasattr(self, 'effect_manager'): self.effect_manager.update_config('vibrance', value)
        self.vibrance_label.setText(f"Vibrance: {value / 10.0}x")
        self.sync_control_label_widths()
        self.update_mode_setting("vibrance", value)

    def on_ambient_fps_changed(self, value):
        self.ambient_fps_label.setText(f"Ambient FPS: {value}")
        self.sync_control_label_widths()
        if hasattr(self, 'effect_manager'):
            self.effect_manager.update_config('ambient_fps', value)
        self.update_mode_setting("ambient_fps", value)

    def on_flicker_changed(self, value):
        mode_name = (
            self.mode_list.currentItem().text() if self.mode_list.currentItem() else ""
        )
        if "Live Audio Visualizer" in mode_name:
            self.flicker_label.setText(f"Smoothness (Anti-Flash): {value}")
        else:
            self.flicker_label.setText(f"Flicker Reduction: {value}")
        self.sync_control_label_widths()
        if hasattr(self, 'effect_manager'):
            self.effect_manager.update_config('flicker', value)
        self.update_mode_setting("flicker", value)

    def update_reactive_typing_settings(self):
        if not hasattr(self, 'effect_manager'): return
        self.effect_manager.update_config("speed", self.speed_slider.value())

    def apply_effect(self):
        if not self.mode_list.currentItem():
            return
        
        mode_name = self.mode_list.currentItem().text()
        self.current_mode_name = mode_name
        self.refresh_remote_state_snapshot()

        # If switching to Ambient mode, wake theater manager immediately so lights are full brightness
        if hasattr(self, "theater_manager") and "ambient" in str(mode_name).lower():
            self.theater_manager.wake_up(force=True)

        # If display is off under Display Sync, keep keyboard LEDs off
        if (
            getattr(self, "display_off_sync_enabled", False)
            and getattr(self, "display_off_manager", None)
            and self.display_off_manager.is_display_off
        ):
            self.stop_temperature_worker()
            if hasattr(self, "effect_manager"):
                self.effect_manager.turn_off()
            if self.kb:
                try:
                    self.kb.set_effect("static")
                    self.kb.set_solid_color(0, 0, 0)
                except Exception:
                    pass
            return

        if self.refresh_power_policy_state():
            self.stop_temperature_worker()
            if hasattr(self, "effect_manager"):
                self.effect_manager.turn_off()
            return

        if self.kb is None:
            if hasattr(self, "effect_manager"):
                self.kb = self.effect_manager.reacquire_keyboard()
            else:
                try:
                    self.kb = RGBKeyboard()
                except Exception:
                    self.kb = None

        if hasattr(self, "effect_manager"):
            if mode_name in self.HARDWARE_MODES:
                self.effect_manager.set_effect(None)
                if not self.kb:
                    return
                try:
                    hw_speed = max(1, min(4, int(self.speed_slider.value() / 25) + 1))
                    hw_brightness = max(1, min(4, int(self.bright_slider.value() / 25) + 1))
                    bright_mult = self.bright_slider.value() / 100.0
                    colors = [int(c * bright_mult) for rgb in self.zone_colors for c in rgb]
                    if mode_name == "Static":
                        self.kb.set_effect("static")
                        self.kb.set_colors(colors)
                    elif mode_name == "Breath":
                        self.kb.set_effect("breath", speed=hw_speed, brightness=hw_brightness)
                        self.kb.set_colors(colors)
                    elif mode_name == "Wave":
                        self.kb.set_effect("wave", speed=hw_speed, brightness=hw_brightness, direction=self.wave_direction)
                    elif mode_name == "Smooth":
                        self.kb.set_effect("smooth", speed=hw_speed, brightness=hw_brightness)
                    elif mode_name == "Off":
                        self.kb.set_effect("static")
                        self.kb.set_solid_color(0, 0, 0)
                except Exception as ex:
                    print(f"Warning: Failed to set hardware mode: {ex}")
            else:
                if self.kb:
                    self.kb.set_effect("static")
                self.effect_manager.update_config("speed", self.speed_slider.value())
                self.effect_manager.update_config("brightness", self.bright_slider.value())
                self.effect_manager.update_config("zone_colors", self.zone_colors)
                self.effect_manager.update_config("vibrance", self.vibrance_slider.value())
                self.effect_manager.update_config("flicker", self.flicker_slider.value())
                
                self.effect_manager.update_config("storm_intensity", self.storm_slider.value())
                self.effect_manager.update_config("ambient_fps", self.ambient_fps_slider.value())
                self.effect_manager.update_config("ambient_region", self.ambient_region_combo.currentText())
                self.effect_manager.update_config("audio_style", self.audio_style_combo.currentText())
                self.effect_manager.update_config("audio_color_mode", self.audio_color_combo.currentText())
                
                self.effect_manager.update_config("wave_fill", self.wave_fill_cb.isChecked())
                self.effect_manager.update_config("wave_fill_black", self.wave_fill_black_cb.isChecked())
                self.effect_manager.update_config("wave_direction", self.wave_direction)
                self.effect_manager.update_config("smooth_wave_direction", self.smooth_wave_direction)
                self.effect_manager.update_config("smooth_wave_palette", self.smooth_wave_palette_combo.currentText())
                self.effect_manager.update_config("reactive_style", self.reactive_style_combo.currentText().lower())
                self.effect_manager.update_config("reactive_rainbow", self.reactive_rainbow_cb.isChecked())
                self.effect_manager.update_config("scanner_rainbow", self.scanner_rainbow_cb.isChecked())
                
                if _battery_cache.get("last_update", 0) > 0:
                    self.effect_manager.update_config("battery_percent", _battery_cache.get("percent", 100))
                    self.effect_manager.update_config("battery_charging", _battery_cache.get("charging", False))
                    
                self.effect_manager.set_effect(mode_name)



if __name__ == "__main__":
    # Support two ways to launch the audio visualizer:
    # 1) Development: executing the script file directly (audio_visualizer.py)
    # 2) Bundled EXE: re-invoke the frozen executable with `--run-visualizer` flag
    if "--run-visualizer" in sys.argv or (
        len(sys.argv) > 1 and "audio_visualizer.py" in sys.argv[1]
    ):
        if "--run-visualizer" in sys.argv:
            sys.argv.remove("--run-visualizer")
        if len(sys.argv) > 1 and "audio_visualizer.py" in sys.argv[1]:
            sys.argv.remove(sys.argv[1])
        from audio_visualizer import AudioVisualizer

        try:
            visualizer = AudioVisualizer()
            visualizer.run()
        except Exception:
            traceback.print_exc()
        sys.exit(0)
    if "--run-temperature-worker" in sys.argv or (
        len(sys.argv) > 1 and "temperature_worker.py" in sys.argv[1]
    ):
        if "--run-temperature-worker" in sys.argv:
            sys.argv.remove("--run-temperature-worker")
        if len(sys.argv) > 1 and "temperature_worker.py" in sys.argv[1]:
            sys.argv.remove(sys.argv[1])
        import temperature_worker

        try:
            temperature_worker.main()
        except Exception:
            traceback.print_exc()
        sys.exit(0)
    if sys.platform == "win32":
        myappid = "adityafere.4zonergbtoolkit.app.1"
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(myappid)
        except Exception:
            pass
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    apply_app_theme(app)
    app.setStyleSheet(APP_STYLESHEET)

    mutex_name = "4ZoneRGBToolkit_SingleInstanceLock"
    mutex = ctypes.windll.kernel32.CreateMutexW(None, False, mutex_name)
    last_error = ctypes.windll.kernel32.GetLastError()

    if last_error == 183:  # ERROR_ALREADY_EXISTS
        QMessageBox.critical(
            None,
            "Already Running",
            "Another instance of 4 Zone RGB Toolkit is already running.",
        )
        sys.exit(0)
    
    settings = QSettings("4ZoneRgbToolkit", "Preferences")
    start_min_val = settings.value("start_minimized", False)
    start_min = (
        str(start_min_val).lower() == "true"
        if isinstance(start_min_val, str)
        else bool(start_min_val)
    )

    splash = None
    if "--hidden" not in sys.argv and not start_min:
        if getattr(sys, "frozen", False):
            base_dir = sys._MEIPASS
        else:
            base_dir = os.path.dirname(os.path.abspath(__file__))
        gif_path = os.path.join(base_dir, "assets", "boot.gif")
        if os.path.exists(gif_path) and settings.value("show_boot_gif", False, type=bool):
            splash = GifSplashScreen(gif_path, None)
            splash.show()
            app.processEvents()  # Paint the splash screen instantly

    # Initialize the heavy main application
    window = RGBControllerApp()
    
    if splash:
        splash.set_main_window(window)
    elif "--hidden" not in sys.argv and not start_min:
        window.show()
    sys.exit(app.exec())