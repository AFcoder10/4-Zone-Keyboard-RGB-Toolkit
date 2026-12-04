<div align="center">
  <h1>
    <img src="assets/rgb_wheel.ico" alt="Icon" width="96" height="96" align="center">
    4-Zone RGB Toolkit
  </h1>

  <p>
    A modern, lightweight hardware & software RGB controller built for <strong>Lenovo LOQ</strong> and <strong>Legion</strong> laptops with 4-Zone RGB keyboards — featuring a deep-dark UI, an integrated <strong>Effect Builder</strong>, and a <strong>Community Marketplace</strong>.
  </p>

  <p>
    <a href="https://github.com/AFcoder10/4-Zone-Keyboard-RGB-Toolkit/releases/latest">
      <img src="https://img.shields.io/github/v/release/AFcoder10/4-Zone-Keyboard-RGB-Toolkit?style=for-the-badge&color=00E5FF&label=Release" alt="Latest Release">
    </a>
    <img src="https://img.shields.io/badge/Platform-Windows%2010%20%2F%2011-0078D6?style=for-the-badge" alt="Windows 10/11">
    <a href="https://github.com/AFcoder10/4-Zone-Keyboard-RGB-Toolkit/releases">
      <img src="https://img.shields.io/github/downloads/AFcoder10/4-Zone-Keyboard-RGB-Toolkit/total?style=for-the-badge&color=22C55E" alt="Downloads">
    </a>
  </p>

  <p>
    <a href="https://github.com/AFcoder10/4-Zone-Keyboard-RGB-Toolkit/releases/latest"><strong>Download Latest (.exe)</strong></a> •
    <a href="https://afcoder10.github.io/4-Zone-Keyboard-RGB-Toolkit/"><strong>Website</strong></a> •
    <a href="RELEASE_NOTES.md"><strong>Release Notes</strong></a>
  </p>
</div>

---

## Preview

![Preview](assets/preview.png)

---

## Features

### Hardware Modes
- Off, Static, Breath, Smooth, Wave

### Software Modes
- **Smooth Wave** (with Fill Mode & Black Transition)
- **Lightning**, **Party**, **Realistic Fire**, **Scanner (Cylon)**, **Aurora Borealis**, **Meteor Shower**
- **Ambient Screen Color** (low-latency + flash boost)
- **Live Audio Visualizer** (anti-flash beat sync)
- **Battery Visualizer**, **Mouse-Reactive Aura**, **Temperature Mode**, **Reactive Typing**
- **Custom Sequence** (created with Effect Builder)

### Builder, Marketplace & Utilities
- **Effect Builder**: Single Hold Time per frame, zero-pause smooth looping, frame reordering, Z1–Z4 gradient tool, and live keyboard preview.
- **Community Marketplace**: Browse, search, sort, preview, and download presets or custom sequences shared by the community.
- **Cinema Mode & Display Sync**: Auto-dim on fullscreen video and turn off LEDs cleanly when your display sleeps or locks.
- **Hotkeys, System Tray & All-Zones Color Bar**: Instant global shortcut switching and one-click 4-zone tinting.

---

## Effect Builder Guide (UI & JSON)

You can create custom 4-zone animations either visually in the **Effect Builder** UI or by importing a `.json` file.

### 1. Using the UI
1. Click **Builder** in the top navigation bar.
2. Add frames to the timeline, drag/reorder them, or duplicate existing frames.
3. Click any zone (**Z1–Z4**) to pick a color, or use the **Z1–Z4 Gradient** tool to blend across all four zones.
4. Set **Hold Time (ms)** and **Transition Style** per frame, and toggle **Preview** to test live on your keyboard.
5. Save the effect to run it under **Custom Sequence**, or export it with **Export JSON**.

### 2. Using JSON (Import / Export)
Use **Import JSON** in the Effect Builder to load a custom sequence file. Each file requires `frames` with `zones` (4 hex colors), `hold_ms` (`>= 0`), and `transition_style`:

```json
{
  "name": "Cyber Pulse",
  "loop": true,
  "default_speed": 50,
  "default_brightness": 100,
  "frames": [
    {
      "zones": ["#7C3AED", "#2563EB", "#0EA5E9", "#14B8A6"],
      "hold_ms": 400,
      "transition_style": "smooth"
    },
    {
      "zones": ["#14B8A6", "#0EA5E9", "#2563EB", "#7C3AED"],
      "hold_ms": 400,
      "transition_style": "smooth"
    }
  ]
}
```

---

## Hardware Compatibility

| Hardware / OS | Support |
| --- | --- |
| **Lenovo Legion Series** (2020–2024, 4-Zone RGB) | Supported |
| **Lenovo LOQ Series** (2023–2024, 4-Zone RGB) | Supported |
| **OS** | Windows 10 / Windows 11 |

> **Note:** Using this software on unsupported hardware (such as per-key RGB keyboards or non-Lenovo devices) may result in failure to locate the controller or unexpected behavior.

---

## Installation

- **Executable (Recommended):** Download `4_Zone_Rgb_Toolkit.exe` from [Releases](https://github.com/AFcoder10/4-Zone-Keyboard-RGB-Toolkit/releases/latest) and run it.
- **From Source:**
  ```powershell
  git clone https://github.com/AFcoder10/4-Zone-Keyboard-RGB-Toolkit.git
  cd 4-Zone-Keyboard-RGB-Toolkit
  pip install -r requirements.txt
  python python_app/main.py
  ```

---

*Give a star if you like the app!*

Inspired by [L5P-Keyboard-RGB](https://github.com/4JX/L5P-Keyboard-RGB) by 4JX.
