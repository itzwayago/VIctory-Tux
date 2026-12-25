# VIctory-Tux

**Xbox Series compatibility runtime for Linux through Wine / Proton and vkd3d-proton.**

[Download the nightly](https://github.com/itzwayago/VIctory-Tux/releases/tag/v0.9.0-nightly.20261225.4) · [Stable 0.8.0](https://github.com/itzwayago/VIctory-Tux/releases/tag/v0.8.0) · [Report a run](https://github.com/itzwayago/VIctory-Tux/issues/new?template=benchmark-report.yml) · [0.8.0 guide in Russian](README.ru.md)

> **December 25 · 0.9.0 nightly 04**
>
> I no longer have the RTX 2060 SUPER and Fedora setup I used for the November builds. I can build this version and check the components, but I haven't run a game on Linux with it. If you have a Radeon or GeForce card, please try a short run. Reports of black screens or failed launches are just as useful as FPS numbers.

![The Nightly 04 launcher with Tux in aviators on the Play page](https://github.com/itzwayago/VIctory-Tux/releases/download/v0.9.0-nightly.20261225.4/VIctory-Tux-04-Play.png)

### New in Nightly 04

One screen shadow shader that used to be skipped now translates for both Radeon and GeForce. Radeon cards also get their own clean-up passes, ported from VODKA RDNA, Darner and Larp. The launcher has a new look. The launch button now stays at the bottom of every page, and Tux finally has sunglasses.

I checked the generated code and the individual programs. I have not measured frame rates.

**The first launch after updating builds the shader cache again.** Let it finish before you judge performance.

### Testers wanted

| Your hardware | What I'd like to know |
| --- | --- |
| Radeon RX 6000, 7000 or 9000 | Does it start? Record one run normally and one with **Previous shader translation** turned on. |
| GeForce RTX 20 to 50 | Does it start, and do shadows look right? The Radeon passes stay off on your card. |
| Any card with 8 GB or less | Try **Keep render targets in VRAM** on a long drive. Watch for late or blurry textures. |
| Steam Deck, Intel Arc, laptops with two GPUs | A launch report is enough. I have no data for these at all. |

![Graphics options with the switches for shader and memory comparisons](https://github.com/itzwayago/VIctory-Tux/releases/download/v0.9.0-nightly.20261225.4/VIctory-Tux-04-Graphics.png)

Both switches are under **Graphics → Advanced options**. The steps are in the [testing guide](docs/NIGHTLY.md). [Send your result](https://github.com/itzwayago/VIctory-Tux/issues/new?template=benchmark-report.yml), including when nothing changed or it got worse.

Nightly 03 added frame rate targets, split frame pacing and Wine memory reservation. They are still here and the last two are still off by default.

Choose a profile in **Play**, adjust rendering in **Graphics** and set up Gamescope, MangoHud or bindings in **Controls**. **System** checks your folders and lets you select a custom Proton installation. Open **Benchmarks** for frame captures and **Console** for the exact command and live output. Use Ctrl+1 through Ctrl+6 to switch pages. The new interface requires PySide6 or PyQt6 with QtSvg. Tk remains a basic fallback.

## What to try

| Change | What to look for |
| --- | --- |
| Wine memory | Try **Graphics → Advanced → Reserve pages on Wine** separately if you see crashes while moving through an area. Report whether you reached the same spot. |
| Proton selection | Check **System**. Automatic selection now prefers GE-Proton 11-16 or newer, then Proton Experimental. You can pin a folder. |
| Memory pressure | Does the game recover after a busy drive? Do textures become blurry or take longer to load? |
| Hybrid CPUs | Check stutters on processors with performance and efficiency cores. |
| AMD hardware detection | Check the reported VRAM with `--gpu=amd`, especially on systems with integrated graphics. |
| GPU detiling, opt-in | Compare the same route with and without `--gpu-detile`. Watch for black or corrupted surfaces. |
| Frame capture | Use `--bench` or **Capture frame times**. Select **Open capture** after quitting. |

This build keeps the VIctory-NVIDIA base and backports selected changes from Darner, VODKA, VODKA RDNA and LarpCity. [Engineering notes](docs/NIGHTLY.md) cover the changes, their sources and the switches to turn them off. The [November benchmarks](https://github.com/itzwayago/VIctory-Tux/tree/v0.8.0#verified-benchmarks-rtx-2060-super-8-gb-linux) belong to 0.8.0.

## Try it alongside stable

You'll need an x86-64-v3 CPU, Linux, Bash, Python 3.10+, Git, curl, a Vulkan driver, Proton with vkd3d-proton and your own supported game files. The GUI uses PySide6 or PyQt6, with a basic Tk fallback. The installer checks for `d3dcompiler_47.dll` and can use winetricks if installed.

```bash
git clone --depth 1 --branch v0.9.0-nightly.20261225.4 https://github.com/itzwayago/VIctory-Tux.git tux-nightly
cd tux-nightly
export VICTORY_RUNTIME_DIR="$PWD/runtime"
bash linux/install.sh --no-desktop
bash linux/launcher.sh
```

Keep the nightly runtime separate from your stable prefix, cache and saves. The installer checks the nightly executable against its SHA-256 file. If you prefer the portable archive, extract it, enter its directory and use `bash linux/install.sh --skip-exe --no-desktop`. The archive includes the runtime and launch scripts. It contains no game files or GPU SDKs.

**From a terminal**, replace the example folder with your own. The first command checks your setup without starting Wine.

```bash
export VICTORY_GAME_DIR="/path/to/your/game"
bash linux/play.sh balanced --no-fg --dry-run
bash linux/play.sh balanced --no-fg --bench
```

## Send a useful result in two minutes

Warm up the cache first. Load a repeatable scene, play for at least two minutes, then quit promptly. Run the exact report command printed by the launcher or select the capture in the GUI. A loading screen or a long pause counts towards the report. Repeat with the same save, settings and route if you change one option.

[Share your numbers](https://github.com/itzwayago/VIctory-Tux/issues/new?template=benchmark-report.yml) or [report a launch problem](https://github.com/itzwayago/VIctory-Tux/issues/new?template=bug-report.yml). Include the build, GPU, VRAM, CPU, driver, distro, Proton version, resolution and frame generation setting. Please leave out private paths and game data. Nothing is uploaded automatically.

[Build and testing](docs/NIGHTLY.md) · [Changelog](CHANGELOG.md) · [Credits](CREDITS.md) · [GPL-3.0-or-later](LICENSE) · [Asset policy](docs/asset-policy.md)
