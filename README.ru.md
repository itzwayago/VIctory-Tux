<div align="center">

# VIctory-Tux

**Оптимизированная под Linux сборка [VIctory](https://github.com/Marvisak/VIctory) (Wine / Proton + vkd3d-proton) с упором на 8+ ГБ видеокарты NVIDIA и AMD**

[![CI](https://github.com/itzwayago/VIctory-Tux/actions/workflows/ci.yml/badge.svg)](https://github.com/itzwayago/VIctory-Tux/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/itzwayago/VIctory-Tux?include_prereleases&color=blue)](https://github.com/itzwayago/VIctory-Tux/releases)
[![Stars](https://img.shields.io/github/stars/itzwayago/VIctory-Tux?style=flat)](https://github.com/itzwayago/VIctory-Tux/stargazers)
[![License: GPL-3.0-or-later](https://img.shields.io/badge/License-GPLv3%2B-blue.svg)](LICENSE)
[![Platform: Linux](https://img.shields.io/badge/Platform-Linux%20Wine%2FProton-orange.svg)](docs/LINUX_GUIDE.md)
[![English README](https://img.shields.io/badge/Language-English-blue.svg)](README.md)

[Быстрый старт](#быстрый-старт) · [Бенчмарки](#измеренные-результаты-rtx-2060-super-8-гб-linux) · [Матрица железа](#матрица-поддержки-железа) · [Linux-гайд](docs/LINUX_GUIDE.md) · [Отклонённые флаги](docs/REJECTED.md) · [Авторы](CREDITS.md)

</div>

> **Правовое примечание:** **В этом репозитории нет файлов игр, защищённых ресурсов, исполняемого кода игр или ключей.** Для запуска требуется собственный легально полученный дамп. Перед отправкой PR ознакомьтесь с [docs/asset-policy.md](docs/asset-policy.md). Проект не связан с Microsoft и разработчиками/издателями игр и не поддерживается ими.

### Главные цифры (`v0.2.0` · `RTX 2060 SUPER 8 ГБ` · `i5-11400F` · `Linux 7.3.3`)

- **Узкое место по CPU снято (потолок `33-42 FPS`):** `preparing` снижен с `76.7` до **`20-24 мс`** (`-70%`), `desc heap sync` с `35.1` до **`3.4 мс`** (`desc asking 0.1 мс`), `copying back` с `26.4` до **`6.1-12.3 мс`**
- **На 99.94% меньше лишних копий view и на 87% меньше GPU-сравнений:** исправленный `VICTORY_SLOT_BIAS=1` (включая `tbuffer_load_format_*`) + `VICTORY_TABLE_NAMED_ONLY=1` (`~82 000` пропущенных слотов за кадр)
- **Чистая картинка и 0 циклов `no-room`:** выборочный mip-drop для текстур `2048px+` (на 8 ГБ), 3-уровневая очередь `TextureQueue`, сбалансированное освещение без пересветов и `-41%` нагрузки на полноэкранный пост-рендер в `1280x720 x0.80 -> 1440p` `gamescope` FSR 4
- **Нулевая аварийность:** `0` `Xid 109`, `0` `DeviceLost`, `0` вылетов, `0` вытеснений `no-room` при активном движении в открытом мире (пик **`21.6-25.6 FPS`**) и в тяжёлых интерьерах на `4 000-6 200 draws/frame` (до **`23.4 FPS`**, без пропущенных пайплайнов)

---

## Почему VIctory-Tux

Запуск Xbox Series тайтлов на Linux через `Wine + vkd3d-proton` упирается в узкие места, которых нет на Windows 11:

1. **Блокировки Wine (`VirtualQuery` / `wineserver`) и куча дескрипторов:** связка `ntsync` + патченный `wineserver` (`rbtree`), кэш дыр `VirtualQuery` и перехват `memcpy`/`memmove`/`RtlCopyMemory` из `ucrtbase` для `VICTORY_PORT_DESCRIPTORS=1` сжимают `desc heap sync` с `35.1` до **`3.4 мс`** (`0.00 missed/frame` в работе).
2. **Жёсткий лимит 8 ГБ VRAM и 256 МиБ PCIe BAR1:** связка `VICTORY_CARD_BUFFERS_MIN_KB=256` (лимит `1 ГиБ`), `VICTORY_CARD_ROOM_FOR_TARGETS_MB=1024`, выборочный `VICTORY_TEXTURE_MIP_DROP=1` (`MIN_SIZE=2048` для 8 ГБ карт), `4 КиБ` выравнивание, приоритетная `TextureQueue` и `WAIT_RESIDENT=0` полностью убирают `52+ с` паузы и лавину вытеснений `no-room`.
3. **Стабильность на драйвере NVIDIA (`620.x`):** отключение `VK_NV_raw_access_chains` и `VK_EXT_descriptor_heap`, удаление проблемных списков принудительного Wave64 (`c3ebb79`), суженный до аппаратных BVH/RT-проходов `VICTORY_SKIP_RT=1` и удаление опасных экспериментальных флагов дают **`0` `Xid 109`**.
4. **Пропускная способность CPU и GPU:** `VICTORY_SLOT_BIAS=1`, `VICTORY_WC_NO_BACK=1`, `VICTORY_TEXBACK_ASYNC=1`, `VICTORY_TABLE_NAMED_ONLY=1`, батчинг `CopyBatch`, `INPLACE=1`, `ASYNC_SUBMIT=1`, `VICTORY_MESH_DYN_COUNTS=1`, безопасная маска `SHADER_OPT=447` и `1280x720 x0.80 + gamescope FSR 4` дают запас по процессору **`33-42 FPS`**, так что итоговая частота кадров напрямую масштабируется от видеокарты.

---

## Измеренные результаты (RTX 2060 SUPER 8 ГБ, Linux)

**Тестовый стенд (`26-27 ноября 2026`):**
- **ОС и ядро:** Fedora 45 KDE Plasma (Wayland), Linux `7.3.3`
- **CPU и ОЗУ:** Intel Core i5-11400F (6 ядер / 12 потоков Rocket Lake, `WINE_CPU_TOPOLOGY`), 32 ГБ DDR4
- **GPU и драйвер:** NVIDIA GeForce RTX 2060 SUPER 8 ГБ (`0x10de:0x1f06`, PCIe 3.0 x16, BAR1 256 МиБ), драйвер `620.70.06`
- **Монитор:** `2560x1440 @ 180 Гц`
- **Стек:** `Proton-CachyOS` (`11.0-20261125-base-242-g284a5cc3-x86_64_v3`, `ntsync`), `vkd3d-proton master` (`71cae091`, 3.2.0), `gamescope 3.16.29` (FSR sharpness 4 -> `2560x1440@180`), `gamemode`

### Эволюция конвейера CPU и GPU (`База #0` -> `v0.1.0` -> `v0.2.0`)

| Метрика | База #0 (`fast`, 720p x0.67) | `v0.1.0` (`c3ebb79`, 936p x0.67) | **`v0.2.0` (`balanced`, 720p x0.80-0.85 -> 1440p FSR 4)** | Прогресс к базе |
|---|---|---|---|---|
| **Подготовка CPU (`preparing`)** | `76.7 мс` | `34.8 мс` | **`20.0-24.0 мс`** (открытый мир) / **`26-29 мс`** (4k-6k draws) | **`-70%`** |
| **Синхронизация дескрипторов** | `35.1 мс` | `15.1 мс` (`asking 9.5 мс`) | **`3.4-3.5 мс`** (`asking 0.1 мс`, `0.00 missed`) | **`-90%`** |
| **Обратное копирование (`copyback`)** | `26.4 мс` | `24.7 мс` | **`6.1-8.2 мс`** (открытый мир) / **`12.3 мс`** (интерьер) | **`-53% .. -77%`** |
| **Поток `behind` (`ASYNC_SUBMIT`)** | нет | `43-53 мс` | **`23.5-31.7 мс`** (запас CPU **`33-42 FPS`**) | **`~2x` по CPU** |
| **Копий off-element view / кадр** | `~2 000+` | `1 984` | **`1.3`** (`VICTORY_SLOT_BIAS=1`) | **`-99.94%`** |
| **GPU-проходов hash / compare** | `187 / 363` | `187 / 363` | **`12 / 56`** | **`-87%`** |
| **`WAIT_RESIDENT` / `no-room`** | `52.2 с` / `75 500+` | `0.0 с` / `0` | **`0.0 с` / `0`** (`0` отказов по буферам) | Устранено |
| **Средний / пиковый 3D FPS** | `6.47 ср.` (`0.31` 1% low) | `15.61 ср.` (`21.7 макс`, ~900 dropped) | **`14.1-16.0 ср.` / `21.6-25.6 макс`** (открытый мир), **`13.56 ср.` / `23.4 макс`** (плотные интерьеры `4k-6k` draws) | **`2.2x-2.5x`, полная сцена** |
| **`vkd3d_wave64` / `Xid 109` / Краши** | `2` / есть / зависания | `0` / `0` / `0` | **`0` / `0` / `0`** (проверено в 6.2+ мин движении и интерьерах) | Стабильно |

> **О качестве картинки:** профиль `balanced` (`1280x720 x0.80` + `gamescope -F fsr --sharpness 4`) рендерит внутренний кадр в `1024x576` и срезает на `-41%` нагрузку полноэкранного TAA2/пост-обработки по сравнению с `1664x936`. На мониторе `1440p` текст, HUD, вода и кожа выглядят чётко, без пересветов и без потери текстур.

### Эталонный тест на выносливость (10.7 минут, `v0.1.0`, `c3ebb79`)

Непрерывная сессия: **110 стабильных 3D-окон**, до `7 764` вызовов отрисовки на кадр, **11.0 ГБ** подгруженных текстур:

| Время | Темп. GPU | Мощность | Занято VRAM | Занято / свободно ОЗУ | Примечание |
|---|---|---|---|---|---|
| `T+105с` | `54.8°C` | `79.9 Вт` | `7 136 МиБ` | `27.6 ГиБ` / `4.3 ГиБ` | Загрузка |
| `T+200с` | `60.5°C` | `82.0 Вт` | `7 747 МиБ` | - | Активное движение и камера |
| `T+445с` | `62.5°C` | `79.3 Вт` | `7 797 МиБ` | - | Пик геометрии (`7 764 draws/frame`) |
| `T+645с` | `63.0°C` | `81.8 Вт` | **`7 791 МиБ`** (плато) | `30.5 ГиБ` / `1.5 ГиБ` | P0 `1800 МГц`, `0` крашей, `0` DeviceLost |

*(В `v0.2.0` выборочный mip-drop для `2048px+` и `MIN_KB=256` дополнительно опускают рабочее плато VRAM до `~7 232 МиБ` без сброса в системную ОЗУ и с `0` `Xid` в открытом мире.)*

---

## Что входит в сборку (`v0.2.0`)

- **Рендер-порт 2 под Wine (`VICTORY_PORT_DESCRIPTORS=1`):** перехват `memcpy`/`memmove`/`memcpy_s`/`RtlCopyMemory` из `ucrtbase` и динамического `GetProcAddress` снижает `desc heap sync` на **-77%** (`15.1 -> 3.4 мс`, `0.00 missed/frame`).
- **Исправленный `VICTORY_SLOT_BIAS=1` (v3) и `VICTORY_TABLE_NAMED_ONLY=1`:** покрывает raw-обращения `tbuffer_load_format_*` и цепочки `Fetched`/`Phi`/`Select`/`Lanes`/`LanePhi` без HDR NaN, сокращая копии off-element view на **-99.94%** и пропуская `~82k` слотов таблиц на кадр.
- **Быстрый readback и WC-буферы (`VICTORY_WC_NO_BACK=1`, `VICTORY_TEXBACK_ASYNC=1`, патчи `Vice-Tay`):** кэш тайлинга `TilingCache`, переиспользование буферов асинхронного писателя, zero-alloc `land_card` и lock-free батчинг `CopyBatch` снижают `copying back` до **`6.1-12.3 мс`**.
- **Чистый свет и приоритет текстур:** мягкое сжатие солнечных бликов без саморазгона блума, граничный кламп depth/SSAO в `ambient.rs`, 3-уровневая `TextureQueue`, выборочный `2048px+` mip-drop для 8 ГБ карт, узкий аппаратный `VICTORY_SKIP_RT=1` и точные счётчики `dropped`.
- **База без `Xid 109` (`c3ebb79`+):** безопасное планирование `wide_last` Wave32, динамический меш-пайплайн (`VICTORY_MESH_DYN_COUNTS=1`), `SHADER_OPT=447`, `INPLACE=1`, `ASYNC_SUBMIT=1`, порты `1/6/7`, `AVX2` и `mimalloc`.
- **Универсальный Linux-инструментарий (`linux/`, `tools/`):**
  - [linux/play.sh](linux/play.sh): автоопределение видеокарты (NVIDIA `8 / 12 / 16+ ГБ` и AMD RADV), физических ядер CPU и SMT-топологии, дисплея (или headless `gamescope` FSR 4), бэкап 5 последних сохранений и запуск `gamemoderun` строго **после** `gamescope --`.
  - [linux/build.sh](linux/build.sh): кросс-компиляция `release` (ThinLTO + `x86-64-v3`) или `diag` через `cargo-xwin` или `mingw-w64-gcc` с автоматической загрузкой BCPack-таблиц.
  - [tools/bench_parse.py](tools/bench_parse.py) и [tools/test_helper.py](tools/test_helper.py): парсер логов с A/B сравнением и утилита воспроизводимых замеров.

---

## Быстрый старт

### 1. Зависимости

- `rustup` (версия описана в `rust-toolchain.toml`)
- `cargo-xwin` (рекомендуется) или `mingw-w64-gcc` (`x86_64-w64-mingw32-gcc`)
- `curl`, `python3`, `gamescope`, `gamemode`, `winetricks`
- **Proton-CachyOS (`x86_64_v3`)** (даёт `ntsync`, патченный `wineserver` с деревом `rbtree` и AVX2) или `GE-Proton10-34` с патченным `wineserver`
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
3. Один раз подготовьте нативную **`d3dcompiler_47.dll`**: положите её в `./runtime/bin/d3dcompiler_47.dll` или установите в префикс Wine через `winetricks` (иначе заставки и часть шейдеров не работают):
   ```bash
   WINEPREFIX=./runtime/pfx winetricks -q d3dcompiler_47
   ```

### 4. Запуск

```bash
# Рекомендуемый режим по умолчанию (balanced: 1280x720 x0.80 + авто gamescope FSR 4)
./linux/play.sh balanced --game-dir=/путь/к/дампу

# Максимум FPS в открытом мире с чётким FSR (1280x720 x0.70 + FSR 4)
./linux/play.sh perf720 --game-dir=/путь/к/дампу

# Повышенное базовое разрешение для карт с 12+ ГБ VRAM (1664x936 x0.67 + FSR 4)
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
| **NVIDIA 8 ГБ** (`RTX 2060S`, `3060 Ti`, `3070`, `4060`) | `nvidia-8gb` | `balanced` или `perf720` | `MIN_KB=256`, `CARD_BUFFERS=1024M`, `MIP_DROP=1 (2048)`, `TEX_ROOM=92%`, `SPLIT_LDS_OPT=1`, `SKIP_RT=1`, `nodxr` |
| **NVIDIA 12 ГБ** (`RTX 3060 12GB`, `4070`, `4070S`) | `nvidia-12gb` | `sharp` или `1440p-fsr` | `MIN_KB=256`, `CARD_BUFFERS=1536M`, `MIP_DROP=0`, `TEX_ROOM=94%`, `STAGE=256M`, `SPLIT_LDS_OPT=1` |
| **NVIDIA 16 ГБ+** (`RTX 4080`, `4090`, `5080`, `5090`) | `nvidia-16gb` | `sharp` или `1440p-fsr` | `MIN_KB=256`, `CARD_BUFFERS=2048M`, `MIP_DROP=0`, `TEX_ROOM=94%`, `STAGE=384M`, `SPLIT_LDS_OPT=1` |
| **AMD RADV <= 8 ГБ** (`RX 6600`, `7600`) | `amd` | `balanced` или `perf720` | `MIN_KB=256`, `CARD_BUFFERS=1024M`, `MIP_DROP=1 (2048)`, `TEX_ROOM=92%`, `STAGE=192M`, `SPLIT_LDS_OPT=0` |
| **AMD RADV 12-24 ГБ** (`RX 6800`, `7800 XT`, `7900 XT/XTX`) | `amd` | `sharp` / `1440p-fsr` (опционально `--rt`) | `MIN_KB=256`, `CARD_BUFFERS=2048M`, `MIP_DROP=0`, `TEX_ROOM=94%`, `STAGE=384M`, `SPLIT_LDS_OPT=0` |

## Частые вопросы и диагностика

<details>
<summary>Решение типовых проблем (чёрные ролики, INPLACE=1, gamescope + gamemode, отправка замеров)</summary>

- **Чёрный экран на видеороликах или ошибки компиляции части шейдеров:** встроенный в Wine `d3dcompiler_47` здесь не подходит. Положите нативную `d3dcompiler_47.dll` в `./runtime/bin/d3dcompiler_47.dll` или установите её через `WINEPREFIX=./runtime/pfx winetricks -q d3dcompiler_47`.
- **Сообщение ядра `NVRM: intermapRegisterDmaMapping` при `INPLACE=1`:** на драйвере `620.70.06` иногда появляется разовое нефатальное уведомление без влияния на рендер. Если на вашей системе возникают фризы или ошибки DMA, запускайте с `VICTORY_INPLACE=0` или используйте профиль `./linux/play.sh safe`.
- **`gamemoderun` не подхватывается вместе с `gamescope`:** во многих дистрибутивах у `gamescope` стоит бит `cap_sys_nice=ep`, из-за чего ядро сбрасывает `LD_PRELOAD` до `--`. Скрипт `linux/play.sh` автоматически ставит `gamemoderun` строго **после** `gamescope --`.
- **Как поделиться замером FPS:** прогоните лог через `./tools/bench_parse.py runtime/logs/run-*.log` и откройте Issue по шаблону **[Hardware & FPS Benchmark Report](https://github.com/itzwayago/VIctory-Tux/issues/new?template=benchmark-report.yml)** (без файлов игр и скриншотов).

</details>

---

## Документация и дополнительные материалы

- **[docs/LINUX_GUIDE.md](docs/LINUX_GUIDE.md):** подробный технический разбор нюансов Linux, NVIDIA `620.x`, `Proton-CachyOS v3` vs `v4-llvm`, `PORT_DESCRIPTORS` / `SLOT_BIAS` / `WC_NO_BACK`, `gamescope` `cap_sys_nice`, `gamemode`, headless-режима и потоков CPU.
- **[docs/REJECTED.md](docs/REJECTED.md):** полный список из **28 проверенных и отклонённых параметров** с объяснением причин, просадок FPS, артефактов и GPU-ошибок.
- **[docs/asset-policy.md](docs/asset-policy.md):** правила чистоты репозитория (`cargo xtask policy`).
- **[CREDITS.md](CREDITS.md):** благодарности авторам апстрима, форков и ключевых патчей.

## Лицензия

Проект распространяется под лицензией **GPL-3.0-or-later** ([LICENSE](LICENSE)), как и оригинальный [VIctory](https://github.com/Marvisak/VIctory). Внешние таблицы BCPack не включены в репозиторий и загружаются отдельно через [linux/fetch-tables.sh](linux/fetch-tables.sh).
