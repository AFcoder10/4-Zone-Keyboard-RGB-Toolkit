# 4-Zone Keyboard RGB Toolkit - v4.1 Update

Welcome to the **v4.1** update. This release adds the new **Christmas Lights** software mode, cuts baseline memory usage by **~500 MB**, restores smooth rounded window corners, and resolves key background-thread and splash issues.

## What's New

### Christmas Lights Mode
* Added **Christmas Lights** — an automatic 4-LED combination controller cycling every 5 seconds with 2-turn cooldowns across **Steady On**, **Chasing / Running**, **Twinkle**, **Alternate Flash**, and **Fade In / Fade Out** using classic holiday palettes.

### Performance & Memory Optimization
* Prevented `numpy` (`libscipy_openblas64`) from eagerly importing at startup and spawning 15+ OpenBLAS worker threads, reducing idle Private RAM from **551+ MB** down to **~24 MB**.
* Lazy-loaded `mss`, `Pillow`, `numpy`, and `pyaudiowpatch` only when **Ambient Screen Color** or **Live Audio Visualizer** runs, and released Ambient frame buffers and splash `QMovie` caches cleanly.

### Bug Fixes & Polish
* Switched main window flags to `Qt.FramelessWindowHint` with DWM rounded corners so all four outer window corners stay smoothly rounded (`880×590`).
* Fixed mobile `on_reactive_rainbow_toggled` `@Slot(bool)` invocation, guarded the boot splash `None.show()` startup race, and added thread-safe remote state snapshots for background servers.
* Fixed a `build_exe.py` typo (`cs_file`) and updated `README.md` with full UI & JSON guides plus Windows SmartScreen instructions.
