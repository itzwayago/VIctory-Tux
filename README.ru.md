<div align="center">

# VIctory-Tux

**Оптимизированная под Linux сборка [VIctory](https://github.com/Marvisak/VIctory) (Wine / Proton + vkd3d-proton) — высокий FPS на 8+ ГБ видеокартах NVIDIA и AMD**

[![CI](https://github.com/itzwayago/VIctory-Tux/actions/workflows/ci.yml/badge.svg)](https://github.com/itzwayago/VIctory-Tux/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/itzwayago/VIctory-Tux?include_prereleases&color=blue)](https://github.com/itzwayago/VIctory-Tux/releases)
[![Stars](https://img.shields.io/github/stars/itzwayago/VIctory-Tux?style=flat)](https://github.com/itzwayago/VIctory-Tux/stargazers)
[![License: GPL-3.0-or-later](https://img.shields.io/badge/License-GPLv3%2B-blue.svg)](LICENSE)
[![Platform: Linux](https://img.shields.io/badge/Platform-Linux%20Wine%2FProton-orange.svg)](docs/LINUX_GUIDE.md)
[![English README](https://img.shields.io/badge/Language-English-blue.svg)](README.md)

[Быстрый старт](#быстрый-старт) · [Бенчмарки](#измеренные-результаты-rtx-2060-super-8-гб-linux) · [Матрица железа](#матрица-поддержки-железа) · [Linux-гайд](docs/LINUX_GUIDE.md) · [Отклонённые флаги](docs/REJECTED.md) · [Авторы](CREDITS.md)

</div>

> **Правовое примечание:** **В этом репозитории нет файлов игр, защищённых ресурсов, исполняемого кода игр или ключей.** Для запуска требуется собственный легально полученный дамп. Перед отправкой PR ознакомьтесь с [docs/asset-policy.md](docs/asset-policy.md). Проект не связан с Microsoft и разработчиками/издателями игр и не поддерживается ими.

### Главные цифры (`RTX 2060 SUPER 8 ГБ` · `i5-11400F` · `Linux 7.3.3`)

- **`2.41x` средний FPS:** `6.47 -> 15.61 FPS` (пик до **`21.7 FPS`**) в `936p x0.67 -> 1440p FSR`
- **`34.7x` плавнее 1% low:** рост с `0.31` до **`10.75 FPS`** (`-83%` среднего времени кадра: `379.0 -> 65.3 мс`)
- **Без подвисаний на текстурах:** `WAIT_RESIDENT` снижен с `52.2 с` до **`0.0 с`** (`0` циклов вытеснений `no-room`)
- **Полная стабильность:** `0` `Xid 109`, `0` `DeviceLost`, `0` вылетов за **10.7 минут** непрерывной игры (`7 791 МиБ` плато VRAM)

---

## Почему VIctory-Tux

Запуск Xbox Series тайтлов на Linux через `Wine + vkd3d-proton` упирается в узкие места, которых нет на нативной Windows 11:

1. **Конкуренция на блокировках Wine (`VirtualQuery` / `wineserver`):** связка `ntsync` + патченный `wineserver` (`rbtree` для отображений памяти) и кэш свободных регионов `VirtualQuery` убирают ~13 000 системных проверок на кадр и многосекундные фризы.
2. **Нехватка 8 ГБ VRAM и 256 МиБ PCIe BAR1:** дефолтные пороги буферов видеокарты в `1 МиБ` и крупные пулы быстро забивают 8 ГБ видеопамяти, вызывая лавину вытеснений `no-room` и **52+ секунды** пауз `WAIT_RESIDENT`. Понижение порога (`64 КиБ` / лимит `1 ГиБ`), размещение с выравниванием `4 КиБ`, переработка слотов и масштабирование бюджета (`92%`) сводят `WAIT_RESIDENT` к **0.0 с** при сохранении текстур и кожи персонажей.
3. **Особенности проприетарного драйвера NVIDIA (`620.x`):** расширения `VK_NV_raw_access_chains` и `VK_EXT_descriptor_heap`, скрытие NVIDIA GPU со стороны DXVK и принудительные списки расширения `Wave32 -> Wave64` вызывали зависания GPU (`Xid 109` / `DeviceLost`). В этой ветке (`c3ebb79`) проблемные принудительные списки удалены при сохранении безопасного `wide_last` Wave32.
4. **Производительность CPU-подготовки и шейдеров:** комбинация `INPLACE=1` (`VK_EXT_external_memory_host`), `ASYNC_SUBMIT=1` + `SUBMIT_FRAMES=2`, динамических меш-подсчётов (`VICTORY_MESH_DYN_COUNTS=1`), безопасного битового набора `SHADER_OPT=447`, рендер-портов `1/6/7`, `AVX2`, `mimalloc` и аппаратного апскейла `gamescope` FSR превращает слайд-шоу на 6 FPS в плавные **15.6 FPS в среднем и до 21.7 FPS** на обычной RTX 2060 SUPER 8 ГБ.

---

## Измеренные результаты (RTX 2060 SUPER 8 ГБ, Linux)

**Тестовый стенд (`26–27 ноября 2026`):**
- **ОС и ядро:** Fedora 45 KDE Plasma (Wayland), Linux `7.3.3`
- **CPU и ОЗУ:** Intel Core i5-11400F (6 ядер / 12 потоков Rocket Lake, `WINE_CPU_TOPOLOGY`), 32 ГБ DDR4
- **GPU и драйвер:** NVIDIA GeForce RTX 2060 SUPER 8 ГБ (`0x10de:0x1f06`, PCIe 3.0 x16, BAR1 256 МиБ), драйвер `620.70.06`
- **Монитор:** `2560x1440 @ 180 Гц`
- **Стек:** `Proton-CachyOS` (`11.0-20261125-base-242-g284a5cc3-x86_64_v3`, `ntsync`), `vkd3d-proton master` (`71cae091`, 3.2.0), `gamescope 3.16.29` (FSR sharpness 5 -> `2560x1440@180`), `gamemode`

### Базовый замер vs Финальный релиз (`c3ebb79`)

| Метрика | База #0 (`fast`, 720p x0.67) | Релиз `c3ebb79` (`balanced`, 936p x0.67 -> 1440p FSR) | Прирост |
|---|---|---|---|
| **Средний FPS** | `6.47` | **`15.61`** (мин `7.3` / макс **`21.7`**) | **`+141%` (`2.41x`)** |
| **Медианный FPS** | `6.90` | **`15.60`** | **`+126%` (`2.26x`)** |
| **p10 FPS** | `3.87` | **`13.18`** | **`+241%` (`3.41x`)** |
| **1% low FPS** | `0.31` | **`10.75`** | **`+3368%` (`34.7x`)** |
| **Время кадра (мед.)** | `144.3 мс` (ср. `379.0 мс`) | **`64.1 мс`** (ср. `65.3 мс`) | **`-56%` мед. / `-83%` ср.** |
| **Подготовка CPU** (`copies` / `desc`) | `76.7 мс` (`37.5` / `35.1`) | **`34.8 мс`** (`14.9` / `15.1`) | **`-55%`** |
| **Ожидание GPU (`settles`)** | `29.7 мс` | **`2.9 мс`** (`title mem read = 0.0 мс`) | **`-90%`** |
| **Copyback** | `26.4 мс` | `24.7 мс` | `-6%` |
| **`WAIT_RESIDENT`** | `52.2 с` суммарно | **`0.0 с`** | Устранено |
| **Вытеснения текстур (`no-room`)** | `75 500+` | **`0` / ровное плато** | Устранено |
| **`vkd3d_wave64` / `Xid 109` / Краши** | `2` / есть / зависания | **`0` / `0` / `0`** | Стабильно |

> **Качество картинки:** Вместо мыльного `720p` профиль `balanced` рендерит внутренний кадр в `1664x936 * 0.67` (`~1115x627`) и апскейлит до нативных `2560x1440` через `gamescope` FSR (`-F fsr --fsr-sharpness 5`), давая заметно более чёткий интерфейс и края при более чем двукратном росте FPS.

### Тест на выносливость (10.7 минут, `c3ebb79`)

Непрерывная сессия: **110 стабильных 3D-окон телеметрии**, 3 маршрута движения и вращения камеры, до `7 764` вызовов отрисовки на кадр (`draws/frame`), **11.0 ГБ** подгруженных текстур:

| Время | Темп. GPU | Мощность | Занято VRAM | Занято / свободно ОЗУ | Примечание |
|---|---|---|---|---|---|
| `T+105с` | `54.8°C` | `79.9 Вт` | `7 136 МиБ` | `27.6 ГиБ` / `4.3 ГиБ` | Загрузка и выход во двор |
| `T+200с` | `60.5°C` | `82.0 Вт` | `7 747 МиБ` | — | Движение и вращение камеры |
| `T+445с` | `62.5°C` | `79.3 Вт` | `7 797 МиБ` | — | Пик геометрии (`7 764 draws/frame`) |
| `T+645с` | `63.0°C` | `81.8 Вт` | **`7 791 МиБ`** (плато) | `30.5 ГиБ` / `1.5 ГиБ` | P0 `1800 МГц`, `0` крашей, `0` DeviceLost |

*(За 10.7 минут зафиксировано одно нефатальное уведомление ядра `NVRM: intermapRegisterDmaMapping` при `INPLACE=1` без какого-либо влияния на картинку; на проблемных ядрах используйте `VICTORY_INPLACE=0` или профиль `safe`.)*

---

## Что входит в сборку

- **Исправление `Xid 109` при Wave32 (`c3ebb79`):** убраны агрессивные принудительные списки Wave64, вешавшие видеокарты NVIDIA; сохранено безопасное планирование `wide_last` Wave32.
- **Динамический меш-пайплайн (`4cb22c4`):** динамические лимиты `GS_ALLOC_REQ` (`VICTORY_MESH_DYN_COUNTS=1`) и быстрые безопасные проходы компилятора (`SHADER_OPT=447`).
- **Оптимизация под 8 ГБ VRAM (`501939e`, `4474bd9`):** `4 КиБ` выравнивание размещений, битовые карты динамических слотов, переиспользование буферов, лимит пула `92%`, порог `64 КиБ` и `WAIT_RESIDENT=0` для Wine.
- **Рендер-порты и асинхронный сабмит (`3047515`, `e6835f1`, `3e3c9c6`, `05865b3`):** порты `1`, `6` (`PORT_GUARD=1`), `7` (`PORT_JOURNAL=1`), `PORT_CBV=1`, `INPLACE=1`, `ASYNC_SUBMIT=1`, `SUBMIT_FRAMES=2`, чтение текстур без блокировок, `AVX2`-поиск и `mimalloc`.
- **Исправления под Wine / Linux (`88be30e`, `fxceless#927`, `avatarmanz#166`, `#151`, `#114`):** работающая лицевая анимация, сохраняемый кэш пайплайнов `vkd3d-proton`, кэш дыр `VirtualQuery`, `WINE_CPU_TOPOLOGY` и ограниченное ожидание compute-пайплайнов.
- **Универсальный Linux-инструментарий (`linux/`, `tools/`):**
  - [linux/play.sh](linux/play.sh) — автоопределение видеокарты (NVIDIA `8 / 12 / 16+ ГБ` и AMD RADV), числа физических ядер CPU и SMT-топологии, разрешения/герцовки дисплея (или headless `gamescope`), бэкап последних 5 сохранений и безопасный запуск `gamemoderun` строго **после** `gamescope --`.
  - [linux/build.sh](linux/build.sh) — кросс-компиляция `release` (ThinLTO + `x86-64-v3`) или `diag` через `cargo-xwin` или `mingw-w64-gcc` с автоматической загрузкой BCPack-таблиц.
  - [tools/bench_parse.py](tools/bench_parse.py) и [tools/test_helper.py](tools/test_helper.py) — парсер логов с A/B сравнением и утилита воспроизводимых тестов.

---

## Быстрый старт

### 1. Зависимости

- `rustup` (версия описана в `rust-toolchain.toml`)
- `cargo-xwin` (рекомендуется) или `mingw-w64-gcc` (`x86_64-w64-mingw32-gcc`)
- `curl`, `python3`, `gamescope`, `gamemode`, `winetricks`
- **Proton-CachyOS (`x86_64_v3`)** (даёт `ntsync`, патченный `wineserver` с деревом `rbtree` и AVX2) — либо `GE-Proton10-34` с патченным `wineserver`
- **vkd3d-proton master** (от `71cae091` и новее)

### 2. Сборка `victory.exe`

```bash
git clone https://github.com/itzwayago/VIctory-Tux.git
cd VIctory-Tux

# Релизная сборка (автоматически скачает BCPack-таблицы через linux/fetch-tables.sh)
./linux/build.sh release

# Диагностическая сборка (если нужно снимать подробные метрики через bench_parse.py)
./linux/build.sh diag
```

### 3. Подготовка Proton, `vkd3d-proton` и `d3dcompiler_47.dll`

1. Укажите путь к Proton через `--proton=/путь/к/proton` или положите его в стандартную папку Steam `compatibilitytools.d` / `./proton-cachyos-nightly`.
2. При использовании свежей сборки `vkd3d-proton master` положите папку с `d3d12.dll` и `d3d12core.dll` в `./vkd3d-proton-master` или передайте `--vkd3d=/путь/к/x64`.
3. Один раз подготовьте нативную **`d3dcompiler_47.dll`** — положите её в `./runtime/bin/d3dcompiler_47.dll` или установите в префикс Wine через `winetricks` (иначе заставки и компиляция части шейдеров не работают):
   ```bash
   WINEPREFIX=./runtime/pfx winetricks -q d3dcompiler_47
   ```

### 4. Запуск

```bash
# Оптимальный режим по умолчанию (balanced: Series S 936p x0.67 + gamescope FSR)
./linux/play.sh balanced --game-dir=/путь/к/дампу --gamescope

# Максимальная чёткость на 936p (x0.75 + FSR)
./linux/play.sh sharp --game-dir=/путь/к/дампу

# Безопасный профиль для отладки или нестабильных драйверов
./linux/play.sh safe --game-dir=/путь/к/дампу

# Предпросмотр всех переменных окружения и путей без запуска
./linux/play.sh balanced --dry-run --game-dir=/путь/к/дампу
```

---

## Матрица поддержки железа

`linux/play.sh` автоматически определяет видеокарту (`nvidia-smi` / DRM `sysfs`) и физические ядра процессора:

| Класс видеокарты | Профиль `--gpu` | Рекомендуемый пресет | Основные настройки |
|---|---|---|---|
| **NVIDIA 8 ГБ** (`RTX 2060S`, `3060 Ti`, `3070`, `4060`) | `nvidia-8gb` | `balanced --gamescope` | `CARD_BUFFERS=1024M` (от `64K`), `TEX_ROOM=92%`, `SPLIT_LDS_OPT=1`, `nodxr` |
| **NVIDIA 12 ГБ** (`RTX 3060 12GB`, `4070`, `4070S`) | `nvidia-12gb` | `sharp` или `1440p-fsr` | `CARD_BUFFERS=1536M`, `TEX_ROOM=94%`, `STAGE=256M`, `SPLIT_LDS_OPT=1` |
| **NVIDIA 16 ГБ+** (`RTX 4080`, `4090`, `5080`, `5090`) | `nvidia-16gb` | `sharp` или `1440p-fsr` | `CARD_BUFFERS=2048M`, `TEX_ROOM=94%`, `STAGE=384M`, `SPLIT_LDS_OPT=1` |
| **AMD RADV <= 8 ГБ** (`RX 6600`, `7600`) | `amd` | `balanced --gamescope` | `CARD_BUFFERS=1024M`, `TEX_ROOM=92%`, `STAGE=192M`, `SPLIT_LDS_OPT=0` |
| **AMD RADV 12–24 ГБ** (`RX 6800`, `7800 XT`, `7900 XT/XTX`) | `amd` | `sharp` / `1440p-fsr` (по желанию `--rt`) | `CARD_BUFFERS=2048M`, `TEX_ROOM=94%`, `STAGE=384M`, `SPLIT_LDS_OPT=0` |

## Частые вопросы и диагностика

<details>
<summary>Решение типовых проблем (чёрные ролики, INPLACE=1, gamescope + gamemode, отправка замеров)</summary>

- **Чёрный экран на видеороликах или ошибки компиляции части шейдеров:** встроенный в Wine `d3dcompiler_47` здесь не подходит. Положите нативную `d3dcompiler_47.dll` в `./runtime/bin/d3dcompiler_47.dll` или установите её через `WINEPREFIX=./runtime/pfx winetricks -q d3dcompiler_47`.
- **Сообщение ядра `NVRM: intermapRegisterDmaMapping` при `INPLACE=1`:** на драйвере `620.70.06` за 10+ минут появилось одно нефатальное уведомление без влияния на рендер. Если на вашей системе возникают фризы или ошибки DMA, запускайте с `VICTORY_INPLACE=0` или используйте профиль `./linux/play.sh safe`.
- **`gamemoderun` не подхватывается вместе с `gamescope`:** во многих дистрибутивах у `gamescope` стоит бит `cap_sys_nice=ep`, из-за чего ядро сбрасывает `LD_PRELOAD` до `--`. Скрипт `linux/play.sh` автоматически ставит `gamemoderun` строго **после** `gamescope --`.
- **Как поделиться замером FPS:** прогоните лог через `./tools/bench_parse.py runtime/logs/victory-*.log` и откройте Issue по шаблону **[Hardware & FPS Benchmark Report](https://github.com/itzwayago/VIctory-Tux/issues/new?template=benchmark-report.yml)** (без файлов игр и скриншотов).

</details>

---

## Документация и дополнительные материалы

- **[docs/LINUX_GUIDE.md](docs/LINUX_GUIDE.md)** — подробный технический разбор всех нюансов Linux, NVIDIA `620.x`, `Proton-CachyOS v3` vs `v4-llvm`, `gamescope` `cap_sys_nice`, `gamemode`, headless-режима и потоков CPU.
- **[docs/REJECTED.md](docs/REJECTED.md)** — полный список из **17 проверенных и отклонённых параметров** с объяснением причин, просадок FPS и GPU-ошибок.
- **[docs/asset-policy.md](docs/asset-policy.md)** — правила чистоты репозитория (`cargo xtask policy`).
- **[CREDITS.md](CREDITS.md)** — благодарности авторам апстрима, форков и ключевых патчей.

## Лицензия

Проект распространяется под лицензией **GPL-3.0-or-later** ([LICENSE](LICENSE)), как и оригинальный [VIctory](https://github.com/Marvisak/VIctory). Внешние таблицы BCPack не включены в репозиторий и загружаются отдельно через [linux/fetch-tables.sh](linux/fetch-tables.sh).
