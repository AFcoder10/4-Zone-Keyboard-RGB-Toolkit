# 4-Zone Keyboard RGB Toolkit - v4.0 Update

Welcome to the **v4.0** release. This update introduces a refreshed deep-dark UI, overhauled Ambient Screen Sync and Live Audio Visualizer engines, and graduates Effect Builder and Community Marketplace out of Beta.

## What's New

### Refreshed UI & Non-Resizable Windows
* Modernized deep-dark interface using the bundled **Nohemi** font, surface cards, and a cleaner titlebar (`4-Zone RGB Toolkit`).
* Added an **All Zones** color picker bar and defaulted initial zones to clean white.
* Locked all application windows and dialogs to fixed non-resizable sizes with working native close controls.

### Upgraded Ambient Screen Sync & Audio Visualizer
* **Ambient Screen Color**: Reduced capture/EMA latency with flash transient detection so sudden screen flashes stand out cleanly while keeping steady colors smooth.
* **Live Audio Visualizer**: Refined beat detection and brightness smoothing to reduce harsh flashing while keeping music energetic across all 4 zones.
* **Smooth Wave & Lightning**: Improved Smooth Wave blending (including black fill transitions) and refined subtle white Lightning flashes.

### Effect Builder & Marketplace 1.0
* Simplified **Effect Builder** to a single **Hold Time (ms)** per frame with zero-pause smooth looping (the last frame controls Smooth vs. Quick loop wrapping), frame reordering (`Up` / `Down`), `Gradient (Z1→Z4)`, `Playing Loop / Static Frame` toggle, `New` reset, delete confirmation, and unsaved-changes prompts.
* Upgraded **Community Marketplace** with a 2-column card layout, sorting, tab counts, `Saved` indicators, in-modal-only preset previews, and built-in-effect-only preset upload validation.

## Bug Fixes and Improvements
* Fixed startup toggle states not persisting visually across launches.
* Removed redundant brightness double-scaling in Custom Sequence playback and bumped release metadata to **v4.0** for seamless upgrades from **v3.4**.
* Removed the legacy Valorant Spike Timer mode and cleaned up unused modules/imports.
