<div align="center">
  <h1>
    <img src="assets/rgb_wheel.ico" alt="Icon" width="96" height="96" align="center">
    4-Zone RGB Toolkit
  </h1>

  <p>
    A modern, lightweight hardware & software RGB controller built for <strong>Lenovo LOQ</strong> and <strong>Legion</strong> laptops with 4-Zone RGB keyboards — featuring a deep-dark UI, an integrated <strong>Effect Builder</strong>, <strong>Global Hotkeys</strong>, and a <strong>Community Marketplace</strong>.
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

## Installation & Windows SmartScreen Notice

### Option A: Standalone Executable (Recommended)
1. Download `4_Zone_Rgb_Toolkit.exe` from the [Latest Release](https://github.com/AFcoder10/4-Zone-Keyboard-RGB-Toolkit/releases/latest).
2. Run the executable.

> **Windows SmartScreen ("Windows protected your PC") — Safe to Run:**
> Because this is a free, open-source community release without a paid Microsoft Authenticode certificate, Windows Defender SmartScreen may show an *"Unknown publisher"* warning the first time you launch the `.exe`.
>
> The app is **completely safe** and compiled directly from the public source code in this repository. To continue:
> 1. Click **More info** on the SmartScreen popup.
> 2. Click **Run anyway** to launch **4-Zone RGB Toolkit**.

### Option B: Run from Source
```powershell
git clone https://github.com/AFcoder10/4-Zone-Keyboard-RGB-Toolkit.git
cd 4-Zone-Keyboard-RGB-Toolkit
pip install -r requirements.txt
python python_app/main.py
```
*(Optional CLI flag: pass `--hidden` to launch directly into the system tray.)*

---

## Lighting Modes (Complete List)

Use the sidebar category tabs (**All**, **HW**, **FX**, **Custom**) to filter modes. Every built-in mode saves its own slider and option values independently, and includes a **Reset** button to restore defaults.

### Hardware Modes (`HW`)
Run directly on the keyboard controller firmware:

| Mode | Description | Available Controls |
| --- | --- | --- |
| **Off** | Turns all keyboard lighting off. | — |
| **Static** | Applies a solid color independently to each of the 4 zones (`Z1–Z4`). | Brightness, Zone 1–4 Colors, All-Zones Bar |
| **Breath** | Smoothly pulses the selected zone colors in and out. | Brightness, Speed, Zone 1–4 Colors, All-Zones Bar |
| **Smooth** | Runs the keyboard firmware's built-in smooth color cycle. | Brightness, Speed |
| **Wave** | Hardware-driven directional color wave across all 4 zones. | Brightness, Speed, Direction (`Left` / `Right`), `Fill Mode` |

### Software Modes (`FX` & `Custom`)
Driven in real time by the toolkit's software engine:

| Mode | Description | Available Controls |
| --- | --- | --- |
| **Smooth Wave** | Silky multi-color gradient sweep across Z1–Z4 with customizable palettes and black wipes. | Brightness, Speed, Direction (`Left` / `Right`), Palette (`RGBW`, `Pastel`, `Custom 4-Color`), `Fill Mode`, `Fill with Black` |
| **Lightning** | Cinematic storm flashes with staged strikes, flicker, and natural afterglow. | Brightness, Speed, Storm Intensity |
| **Party** | Beat-style energetic party lighting with tempo-driven color bursts. | Brightness, Speed, Flicker |
| **Realistic Fire** | Warm, flickering ember simulation with deep red and orange motion. | Brightness, Speed |
| **Scanner (Cylon)** | Classic bouncing scanner eye sweeping back and forth across the 4 zones. | Brightness, Speed, `Rainbow Sweep`, Custom Zone Colors |
| **Aurora Borealis** | Flowing cool-toned northern lights waves drifting softly across zones. | Brightness, Speed, Flicker |
| **Meteor Shower** | Fast glowing streaks with bright heads and fading tails. | Brightness, Speed, Custom Zone Colors |
| **Ambient Screen Color** | Low-latency screen mirroring onto Z1–Z4 with flash boost. | Brightness, Ambient FPS, Vibrance, Screen Region (`Full Screen`, `Cinema Crop`, `Lower Edge`) |
| **Battery Visualizer** | Maps current laptop battery percentage and charge state across Z1–Z4. | Brightness |
| **Mouse-Reactive Aura** | Shifts and animates zone colors dynamically in response to mouse movement. | Brightness, Speed, Custom Zone Colors |
| **Live Audio Visualizer** | Beat-reactive visualizer driven by system audio with anti-flash beat sync. | Brightness, Speed, Flicker, Visual Style (`Smooth VU`, `Center Shockwave`, `4-Band EQ`), Color Mode (`Dynamic Rainbow`, `Custom Colors`, `Drop Ember`, `Neon Pulse`) |
| **Temperature Mode** | Displays CPU average core temperature on Zones 1 & 2 and GPU core temperature on Zones 3 & 4 (Blue `<40°C` to Flashing Red `>100°C`). | Brightness, Speed |
| **Reactive Typing** | Illuminates and animates zones dynamically as you type. | Brightness, Speed, Style (`Fade`, `Ripple`), `Rainbow Reactive`, Custom Zone Colors |
| **Custom Sequence(s)** | Any multi-frame keyframe animations you create in **Effect Builder** or download from **Marketplace** appear directly under `Custom`. | Brightness, Speed (scaled relative to Builder defaults) |

---

## Core Features

### Main Dashboard & Live Preview
- **Interactive 4-Zone Keyboard (`Z1–Z4`)**: Click any individual zone card to pick its color, or use the **All Zones** color bar underneath to tint all four zones at once.
- **Live Preview**: Toggle **Live Preview** on/off to see animated lighting effects rendered directly inside the app's keyboard visual in real time.
- **System Tray Integration**: Quick **Restore** and **Quit** actions from the Windows notification area.

### Settings (`General` & `Hotkeys`)

#### General Tab
- **Application Behavior**:
  - **Minimize to Tray**: Keep the app running in the background tray when closing the main window.
  - **Launch on Windows Startup**: Automatically start silently when signing into Windows.
  - **Start Minimized (System Tray)**: Launch directly into the tray without opening the window.
  - **Show Splash Screen on Boot**: Play the animated boot splash screen on startup.
  - **Auto-Update (Silent)**: Automatically download and apply new GitHub releases on startup.
- **Power Management**:
  - **Eco Mode: Turn off when unplugged**: Turn off keyboard RGB automatically on battery power.
  - **Eco Mode: Turn off on Battery Saver**: Turn off keyboard RGB when Windows Battery Saver activates.
  - **Cinema Mode: Auto-dim in Fullscreen Video**: Smoothly fades lighting out over 2.5s during fullscreen video playback (browsers, Netflix, VLC — skipped for Ambient Screen Color) and wakes immediately on mouse movement or keypress.
  - **Display Sync: Turn off LEDs with display**: Syncs keyboard LEDs with monitor sleep/wake state.
- **Startup Configuration**:
  - **Default Startup Preset**: Pick any saved preset to apply automatically when the app starts.
- **Maintenance & Tools**:
  - **View Logs**: Inspect live/diagnostic runtime logs inside the built-in log viewer.
  - **Update Cache**: Clear cached update downloads/metadata.
  - **Reset Application**: Reset saved settings, presets, and cached state cleanly.

#### Hotkeys Tab
- **Global Hotkeys**: Switch modes or presets instantly using keyboard shortcuts — even when the app is minimized or in-game.
- **Manage & Backup**: Search hotkeys, **Add Hotkey**, **Remove Selected**, **Clear All**, **Export Hotkeys**, and **Import Hotkeys** (`.json`).

### Community Marketplace
Open **Marketplace** from the top bar to browse, preview, download, and share community creations:
- **3 Dedicated Tabs**: **Presets**, **Custom Effects**, and **Upload Creation**.
- **Search & Sort**: Filter in real time by name, author, or mode, and sort by `Default`, `Name (A–Z)`, `Name (Z–A)`, or `Author (A–Z)`.
- **Live Hardware Preview**: Open any card to inspect its zone color strip and click **Preview Effect** to test it live on your keyboard (your previous mode is automatically restored when closing).
- **One-Click Download & Builder Handoff**: Click **Download** to install directly into your local Presets or Custom Effects library, or click **Edit in Builder** on any custom effect to customize its frames immediately.
- **Publish Creations**: Share your own **Preset** or **Custom Effect** via the **Upload Creation** tab with an author name (up to 20 characters) and short description (up to 50 characters).

---

## Complete User Guides (UI & JSON)

### 1. Effect Builder Guide (UI & JSON)

#### Using the Effect Builder UI
1. Click **Builder** in the top navigation bar.
2. Set an **Effect Name**, **Default Speed** (`1–100`), and **Default Brightness** (`0–100`) at the top (or pick an existing effect from **Saved Effects**).
3. Build your sequence in the **Sequence Timeline** on the left:
   - Click **+ Add Frame** to append frames.
   - Toggle **Playing Loop** / **Static Frame** to switch between looping your full animation or freezing hardware preview on the currently selected frame.
4. Edit each frame in the **Frame Inspector** on the right:
   - Click **Up**, **Down**, **Duplicate**, or **Remove** to reorder or manage frames.
   - Click **Zone 1–4** to color individual zones, or use **Set All Zones**, **Gradient (Z1→Z4)** (auto-blends Z2 & Z3 between Z1 and Z4), **Shift Left**, and **Shift Right**.
   - Set **Transition Style** per frame:
     - **Smooth**: Glides continuously into the next frame over **Hold Time (ms)** (`50–20000`). The last frame's style controls how seamlessly Frame N loops back to Frame 1.
     - **Quick (Instant)**: Holds solid for **Hold Time (ms)** and snaps to the next frame.
   - Use **Apply Style to All** or **Apply Hold Time to All** for quick batch edits.
5. Click **Save Effect** to add it to the main app's `Custom` mode list, or **Export** / **Import** in the top bar for `.json` files.

#### Using Effect Builder JSON (Import / Export)
Use **Import** / **Export** inside Effect Builder to load or share standalone `.json` sequences. Each frame requires `zones` (4 `[R, G, B]` integer arrays `0–255`), `hold_ms` (`50–20000`, numeric `>= 0` on import), and `transition_style` (`"smooth"` or `"quick"`):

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

---

### 2. Presets Guide (UI & JSON)

#### Using Presets in the UI
- **Apply**: Select any preset from the **PRESETS** dropdown at the bottom-left sidebar.
- **Save**: Configure your desired mode, zone colors, brightness, speed, and options, then click **`+`** next to the dropdown and enter a preset name.
- **Manage / Backup**: Click **`⋯`** to open the preset menu:
  - **Delete Selected Preset**
  - **Import Presets...** (merges presets from a `.json` file into your library)
  - **Export Presets...** (saves all your presets to a `.json` file)

#### Presets JSON Format (Import / Export)
Preset exports wrap a `presets` dictionary keyed by preset name (on import, you can provide either `{ "presets": { ... } }` or the inner `{ "<Preset Name>": { ... } }` dictionary directly):

```json
{
  "version": "4.0",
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

---

### 3. Global Hotkeys Guide (UI & JSON)

#### Using Hotkeys in the UI
1. Open **Settings → Hotkeys**.
2. Click **+ Add Hotkey**, record your key combination, and choose whether it triggers a **Mode** or a **Preset** and select the target.
3. Double-click an existing binding to edit it, select an entry and click **Remove Selected**, or click **Clear All** to wipe all bindings.
4. Use **Export Hotkeys** / **Import Hotkeys** to back up or share shortcut setups.

#### Hotkeys JSON Format (Import / Export)
Each hotkey entry maps a lowercase shortcut string to `{ "type": "mode" | "preset", "target": "<Name>" }` (on import, either `{ "hotkeys": { ... } }` or the direct mapping is accepted):

```json
{
  "version": "4.0",
  "exported_at": 1796372867,
  "hotkeys": {
    "ctrl+alt+1": {
      "type": "mode",
      "target": "Smooth Wave"
    },
    "ctrl+alt+2": {
      "type": "preset",
      "target": "Ambient Chill"
    },
    "ctrl+alt+0": {
      "type": "mode",
      "target": "Off"
    }
  }
}
```

---

### 4. Community Marketplace Quick Guide (UI)
1. Click **Marketplace** in the top navigation bar.
2. Switch between **Presets** and **Custom Effects**, or filter using the search box and sort dropdown.
3. Click **View / Details** on any card to:
   - Click **Preview Effect** and see it live on your keyboard before downloading.
   - Click **Download** to save it locally (downloaded presets appear in the sidebar **Presets** dropdown; custom effects appear under **Custom** in **Lighting Modes** and in **Effect Builder → Saved Effects**).
   - Click **Edit in Builder** (for custom effects) to inspect or tweak frames in **Effect Builder**.
4. Open the **Upload Creation** tab to publish your own preset or custom sequence to the community.

---

## Hardware Compatibility

| Hardware / OS | Support |
| --- | --- |
| **Lenovo Legion Series** (2020–2024, 4-Zone RGB) | Supported |
| **Lenovo LOQ Series** (2023–2024, 4-Zone RGB) | Supported |
| **OS** | Windows 10 / Windows 11 |

> **Note:** Using this software on unsupported hardware (such as per-key RGB keyboards or non-Lenovo devices) may result in failure to locate the controller or unexpected behavior. For best results, ensure Lenovo Vantage lighting controls are not fighting for HID control simultaneously.

---

*Give a star if you like the app!*

Inspired by [L5P-Keyboard-RGB](https://github.com/4JX/L5P-Keyboard-RGB) by 4JX.
