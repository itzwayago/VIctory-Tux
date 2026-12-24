# VIctory-Tux

**Xbox Series compatibility runtime for Linux through Wine / Proton and vkd3d-proton.**

[Download the nightly](https://github.com/itzwayago/VIctory-Tux/releases/tag/v0.9.0-nightly.20261225.2) · [Stable 0.8.0](https://github.com/itzwayago/VIctory-Tux/releases/tag/v0.8.0) · [Report a run](https://github.com/itzwayago/VIctory-Tux/issues/new?template=benchmark-report.yml) · [0.8.0 guide in Russian](README.ru.md)

> **December 25 · 0.9.0 nightly 02**
>
> I no longer have the RTX 2060 SUPER and Fedora setup I used for the November builds. I can build this version and check the components, but I haven't run a game on Linux with it. If you have a Radeon or GeForce card, please try a short run. Reports of black screens or failed launches are just as useful as FPS numbers.

![VIctory-Tux launch profiles and quick settings](https://github.com/itzwayago/VIctory-Tux/releases/download/v0.9.0-nightly.20261225.2/VIctory-Tux-Play.png)

### New in Nightly 02

This update changes the Linux launcher only. The runtime binary is identical to the first December 25 nightly. Use the full archive or the tagged source tree to update the UI. Replacing the EXE alone leaves the old launcher in place.

Choose a profile in **Play**, adjust rendering in **Graphics** and set up Gamescope, MangoHud or bindings in **Controls**. **System** checks your folders and lets you select a custom Proton installation. Open **Benchmarks** for frame captures and **Console** for the exact command and live output. Use Ctrl+1 through Ctrl+6 to switch pages. The new interface requires PySide6 or PyQt6 with QtSvg. Tk remains a basic fallback.

## What to try

| Change | What to look for |
| --- | --- |
| Memory pressure | Does the game recover after a busy drive? Do textures become blurry or take longer to load? |
| Hybrid CPUs | Check stutters on processors with performance and efficiency cores. |
| AMD hardware detection | Check the reported VRAM with `--gpu=amd`, especially on systems with integrated graphics. |
| GPU detiling, opt-in | Compare the same route with and without `--gpu-detile`. Watch for black or corrupted surfaces. |
| Frame capture | Use `--bench` or **Capture frame times**. Select **View frame report** after quitting. |

This build keeps the VIctory-NVIDIA base and backports selected fixes from Darner. [Engineering notes](docs/NIGHTLY.md) cover the changes, their sources and the switches to turn them off. The [November benchmarks](https://github.com/itzwayago/VIctory-Tux/tree/v0.8.0#verified-benchmarks-rtx-2060-super-8-gb-linux) belong to 0.8.0.

## Try it alongside stable

You'll need an x86-64-v3 CPU, Linux, Bash, Python 3.10+, Git, curl, a Vulkan driver, Proton with vkd3d-proton and your own supported game files. The GUI uses PySide6 or PyQt6, with a basic Tk fallback. The installer checks for `d3dcompiler_47.dll` and can use winetricks if installed.

```bash
git clone --depth 1 --branch v0.9.0-nightly.20261225.2 https://github.com/itzwayago/VIctory-Tux.git tux-nightly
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
