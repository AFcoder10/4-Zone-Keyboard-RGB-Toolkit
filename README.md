<div align="center">
  <h1>
    <img src="assets/rgb_wheel.ico" alt="Icon" width="84" height="84" align="center">
    4-Zone RGB Toolkit
  </h1>

  <p>
    Lightweight hardware & software RGB controller for <strong>Lenovo LOQ</strong> and <strong>Legion</strong> 4-Zone RGB keyboards — featuring an <strong>Effect Builder</strong>, <strong>Global Hotkeys</strong>, and <strong>Community Marketplace</strong>.
  </p>

  <p>
    <a href="https://github.com/AFcoder10/4-Zone-Keyboard-RGB-Toolkit/releases/latest">
      <img src="https://img.shields.io/github/v/release/AFcoder10/4-Zone-Keyboard-RGB-Toolkit?style=for-the-badge&color=9E2F1B&label=Release" alt="Latest Release">
    </a>
    <img src="https://img.shields.io/badge/Platform-Windows%2010%20%2F%2011-0078D6?style=for-the-badge" alt="Windows 10/11">
    <a href="https://github.com/AFcoder10/4-Zone-Keyboard-RGB-Toolkit/releases/latest">
      <img src="https://img.shields.io/github/downloads/AFcoder10/4-Zone-Keyboard-RGB-Toolkit/latest/total?style=for-the-badge&color=11690E&label=Downloads" alt="Latest Release Downloads">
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

## Quick Start & SmartScreen

- **Executable (Recommended):** Download and run `4_Zone_Rgb_Toolkit.exe` from [Latest Release](https://github.com/AFcoder10/4-Zone-Keyboard-RGB-Toolkit/releases/latest).
- **From Source:**
  ```powershell
  git clone https://github.com/AFcoder10/4-Zone-Keyboard-RGB-Toolkit.git
  cd 4-Zone-Keyboard-RGB-Toolkit
  pip install -r requirements.txt
  python python_app/main.py   # optional: --hidden starts in system tray
  ```

> **Windows SmartScreen ("Windows protected your PC"):**
> This open-source `.exe` isn't code-signed with a paid certificate, so SmartScreen may flag *"Unknown publisher"* on first launch. It is **safe** and built directly from this repo's source — click **More info** → **Run anyway**.

---

## Lighting Modes

Filter modes in the sidebar by **All**, **HW**, **FX**, or **Custom**. Each mode saves its own settings and has a **Reset** button.

### Hardware Modes (`HW`)
| Mode | What it does | Controls |
| --- | --- | --- |
| **Off** | Turns all LEDs off | — |
| **Static** | Solid color per zone (`Z1–Z4`) | Brightness, Z1–Z4 Colors, All-Zones Bar |
| **Breath** | Pulses zone colors in and out | Brightness, Speed, Z1–Z4 Colors, All-Zones Bar |
| **Smooth** | Firmware color cycle | Brightness, Speed |
| **Wave** | Firmware directional wave | Brightness, Speed, Direction (`Left`/`Right`), `Fill Mode` |

### Software Modes (`FX` & `Custom`)
| Mode | What it does | Controls |
| --- | --- | --- |
| **Smooth Wave** | Silky multi-color gradient sweep | Brightness, Speed, Direction (`Left`/`Right`), Palette (`RGBW`, `Pastel`, `Custom 4-Color`), `Fill Mode`, `Fill with Black` |
| **Lightning** | Storm flashes with strikes & afterglow | Brightness, Speed, Storm Intensity |
| **Party** | Tempo-driven color bursts | Brightness, Speed, Flicker |
| **Realistic Fire** | Warm flickering ember glow | Brightness, Speed |
| **Scanner (Cylon)** | Bouncing eye sweep across zones | Brightness, Speed, `Rainbow Sweep`, Z1–Z4 Colors |
| **Aurora Borealis** | Soft drifting northern lights waves | Brightness, Speed, Flicker |
| **Meteor Shower** | Fast streaks with fading tails | Brightness, Speed, Z1–Z4 Colors |
| **Christmas Lights** | 4-LED Christmas Combination Mode cycling every 5s across `Steady On`, `Chasing / Running` (`1000→0100→0010→0001`), `Twinkle`, `Alternate Flash` (`1010→0101`), and `Fade In / Fade Out` with classic holiday palettes | Brightness, Speed |
| **Ambient Screen Color** | Low-latency screen mirroring | Brightness, Ambient FPS, Vibrance, Region (`Full Screen`, `Cinema Crop`, `Lower Edge`) |
| **Battery Visualizer** | Maps battery charge across `Z1–Z4` | Brightness |
| **Mouse-Reactive Aura** | Reacts to cursor movement | Brightness, Speed, Z1–Z4 Colors |
| **Live Audio Visualizer** | Beat-reactive system audio sync | Brightness, Speed, Flicker, Style (`Smooth VU`, `Center Shockwave`, `4-Band EQ`), Color (`Dynamic Rainbow`, `Custom Colors`, `Drop Ember`, `Neon Pulse`) |
| **Temperature Mode** | CPU (`Z1–Z2`) & GPU (`Z3–Z4`) temps (`<40°C` Blue → `>100°C` Red flash) | Brightness, Speed |
| **Reactive Typing** | Keys light up as you type | Brightness, Speed, Style (`Fade`, `Ripple`), `Rainbow Reactive`, Z1–Z4 Colors |
| **Custom Sequence(s)** | Custom keyframe loops (`Custom` tab) | Brightness, Speed (relative to Builder defaults) |

---

## Features & Settings

- **Interactive Keyboard & Live Preview**: Click **Z1–Z4** for individual colors or the **All Zones** bar to tint all zones together; toggle **Live Preview** on/off anytime.
- **System Tray**: **Restore** window or **Quit** cleanly from the tray icon.
- **Settings → General**:
  - **Behavior**: `Minimize to Tray`, `Launch on Windows Startup`, `Start Minimized (System Tray)`, `Show Splash Screen on Boot`, `Auto-Update (Silent)`
  - **Power**: `Eco Mode: Turn off when unplugged`, `Eco Mode: Turn off on Battery Saver`, `Cinema Mode` (fades LEDs over 2.5s in fullscreen video; wakes on input; skips Ambient mode), `Display Sync` (turns LEDs off/on with display)
  - **Startup & Tools**: `Default Startup Preset`, `View Logs`, `Update Cache`, `Reset Application`
- **Settings → Hotkeys**: Global shortcuts (active even minimized) to switch modes or presets; supports search, **Add/Edit/Remove/Clear**, and JSON import/export.
- **Community Marketplace**:
  - **Browse**: **Presets** & **Custom Effects** tabs with live search and sort (`Default`, `Name A–Z/Z–A`, `Author A–Z`).
  - **Test & Install**: Open any card to **Preview Effect** live on hardware (auto-restores on close), **Download**, or **Edit in Builder**.
  - **Publish**: Share presets or custom effects under **Upload Creation** (Author max 20 chars, Description max 50 chars).

---

## Guides (UI & JSON)

### 1. Effect Builder
- **UI**: Open **Builder** → set **Effect Name**, **Default Speed** (`1–100`), and **Default Brightness** (`0–100`) → click **+ Add Frame** → set **Zone 1–4** colors (or **Set All Zones**, **Gradient (Z1→Z4)**, **Shift Left/Right**) → pick **Transition Style** (`Smooth` or `Quick (Instant)`) and **Hold Time (ms)** (`50–20000`) → toggle **Playing Loop / Static Frame** → click **Save Effect** (or **Import / Export** JSON).
- **Tip**: Use **Apply Style to All** / **Apply Hold Time to All** for batch timing. Frame N's transition style controls how seamlessly it loops back to Frame 1.

<details>
<summary><strong>Effect Builder JSON Schema & Example (Import / Export)</strong></summary>

Each frame requires `zones` (4 `[R, G, B]` integer arrays `0–255`), `hold_ms` (`50–20000`), and `transition_style` (`"smooth"` or `"quick"`):

```json
{
  "name": "Cyber Pulse",
  "loop": true,
  "default_speed": 50,
  "default_brightness": 100,
  "frames": [
    {
      "zones": [[124, 58, 237], [37, 99, 235], [14, 165, 233], [20, 184, 166]],
      "hold_ms": 600,
      "transition_style": "smooth"
    },
    {
      "zones": [[20, 184, 166], [14, 165, 233], [37, 99, 235], [124, 58, 237]],
      "hold_ms": 600,
      "transition_style": "smooth"
    }
  ]
}
```
</details>

### 2. Presets
- **UI**: Select a preset in sidebar **PRESETS**, click **`+`** to save current mode/colors, or click **`⋯`** to **Delete Selected Preset**, **Import Presets...**, or **Export Presets...**.

<details>
<summary><strong>Presets JSON Schema & Example (Import / Export)</strong></summary>

Imports accept either `{ "presets": { ... } }` or a direct `{ "<Preset Name>": { ... } }` object:

```json
{
  "version": "4.1",
  "exported_at": 1796372867,
  "presets": {
    "Ambient Chill": {
      "mode": "Smooth Wave",
      "brightness": 100,
      "vibrance": 18,
      "speed": 20,
      "storm_intensity": 50,
      "ambient_fps": 25,
      "ambient_region": "Full Screen",
      "audio_style": "Smooth VU",
      "audio_color_mode": "Dynamic Rainbow",
      "flicker": 0,
      "colors": [[124, 58, 237], [37, 99, 235], [14, 165, 233], [20, 184, 166]],
      "global_color": [255, 252, 247],
      "scanner_rainbow": false,
      "wave_fill": false,
      "wave_fill_black": false,
      "smooth_wave_palette": "RGBW",
      "wave_dir": "right",
      "smooth_wave_dir": "right"
    }
  }
}
```
</details>

### 3. Global Hotkeys
- **UI**: Open **Settings → Hotkeys** → **+ Add Hotkey** → record key combo and pick **Mode** or **Preset** target. Double-click to edit, or use **Export Hotkeys** / **Import Hotkeys**.

<details>
<summary><strong>Hotkeys JSON Schema & Example (Import / Export)</strong></summary>

Maps lowercase key combos to `{ "type": "mode" | "preset", "target": "<Name>" }`:

```json
{
  "version": "4.1",
  "exported_at": 1796372867,
  "hotkeys": {
    "ctrl+alt+1": { "type": "mode", "target": "Smooth Wave" },
    "ctrl+alt+2": { "type": "preset", "target": "Ambient Chill" },
    "ctrl+alt+0": { "type": "mode", "target": "Off" }
  }
}
```
</details>

---

## Hardware Compatibility

| Laptop / OS | Support |
| --- | --- |
| **Lenovo Legion Series** (2020–2024, 4-Zone RGB) | Supported |
| **Lenovo LOQ Series** (2023–2024, 4-Zone RGB) | Supported |
| **OS** | Windows 10 / Windows 11 |

> **Note:** Unsupported devices (per-key RGB or non-Lenovo laptops) may fail to detect the controller. Disable Lenovo Vantage keyboard lighting if it conflicts over HID.

---

*Give a star if you like the app!* — Inspired by [L5P-Keyboard-RGB](https://github.com/4JX/L5P-Keyboard-RGB) by 4JX.
