# VIctory-Tux (Русская версия)

**Linux-редакция [VIctory](https://github.com/trustno1-coder/VIctory-NVIDIA) для Wine / Proton + `vkd3d-proton`, синхронизированная с `VIctory-NVIDIA v2026.11.29.05` и оптимизированная под видеокарты NVIDIA 8+ ГБ и AMD RADV.**

> [English README](README.md) · [Руководство по Linux](docs/LINUX_GUIDE.md) · [История изменений](CHANGELOG.md) · [Отброшенные флаги](docs/REJECTED.md) · [Благодарности](CREDITS.md)

> **Важно:** в репозитории нет игровых файлов, ассетов, ключей дешифрования и проприетарных DLL. Используйте только собственный легально полученный образ.

---

## Что нового в `v0.7.0`

Релиз `v0.7.0` переведён на **`VIctory-NVIDIA v2026.11.29.05`** (без изменений в `victory-shader`, поэтому существующий кэш шейдеров от `v0.6.0` подхватывается сразу без повторной компиляции) и точечно решает две главные проблемы по телеметрии 8 ГБ NVIDIA:

1. **Прирост FPS и разгрузка GPU/CPU (`v2026.11.29.05` + отключение холостых RT-проходов):**
   - По умолчанию включены `VICTORY_RT_SKIP_DEAD=1` и `VICTORY_RT_SKIP_GATHER_COPY=1` (при выключенном `--rt`), убирающие холостой скиннинг BVH, генерацию геометрии волос под BVH, трассировку лучей и `CS_Primary_GatherCopy`. Опция `--skip-probes` дополнительно пропускает 3 вычислительных прохода зондов освещения.
   - Интегрированы 10 апстримных ускорений CPU/write-watch/copy + `VICTORY_DUE_INDEX=1` (быстрая индексация очереди текстур) и `VICTORY_FILL_TITLE=1`.
2. **Борьба с мылом на 8 ГБ (`pool::fits_free()` и настройка лимитов VRAM):**
   - Добавлен `VICTORY_FILL_FREE_PIECES=1`: текстуры допускаются в уже выделенные свободные промежутки занятых блоков памяти без дополнительного расхода VRAM.
   - Сбалансированы пороги для 8 ГБ: `VICTORY_CARD_BUFFERS_MB=800`, `VICTORY_CARD_ROOM_FOR_TARGETS_MB=768`, `VICTORY_TEXTURE_ROOM_PERCENT=93` (при FG остаётся `80`), что убирает ложные блокировки `no room`.
   - Опция `--sharp-1440p` включает чёткое масштабирование `gamescope -F fsr --sharpness 3` для мониторов `1440p`.
3. **Меню настроек `F1` и панель телеметрии `F3` прямо в игре:** настройки сохраняются в `<runtime>/victory-settings.txt` и применяются при каждом запуске через `linux/play.sh`.
4. **Мышь и клавиатура (`--mnk`):** полноценное управление через `bindings.ini` (редактируется прямо из меню `F1`).
5. **AMD FSR 3 Frame Generation 2× (`framegen` / `--fg`) и NVIDIA DLSS:** на **RTX 20 / 30 и AMD** автоматически подключается связка **NVIDIA DLSS Super Resolution** (`quality` `720p -> 1080p`) + **AMD FSR 3.1.6 Frame Generation 2×**, на **RTX 40 / 50** — **DLSS Frame Generation**.
6. **Защита от OOM на Linux (8 ГБ NVIDIA и малый BAR1 256 МиБ):** отключены проблемные на `620.x` расширения Vulkan (`VK_NV_raw_access_chains`, `VK_EXT_descriptor_heap`) + `no_descriptor_heap`, `no_upload_hvv` включается только при `BAR1 > 512 МиБ`, настроены окна буферов (`MIN_KB=256`, `WINDOW_KB=1024`, `DYNAMIC_SLOTS=393216`).

---

## Быстрый старт (Linux)

### 1. Сборка `victory.exe`

Требуются `rustup` (`1.98.1` из `rust-toolchain.toml`), `cargo-xwin`, `curl`, `python3` и **Proton-CachyOS (`x86_64_v3`)**.

```bash
git clone https://github.com/itzwayago/VIctory-Tux.git
cd VIctory-Tux

# Кросс-сборка релизного бинарника через cargo-xwin
./linux/build.sh release --xwin --dest=./runtime/bin
```

### 2. Установка официальных DLL DLSS и AMD FSR 3

```bash
# Скачает подписанные DLL AMD FidelityFX SDK v2.4.0 (с проверкой SHA-256) и NVIDIA Streamline v2.14.16
./linux/fetch-upscalers.sh --all --dest=./runtime/bin
```

Убедитесь также, что в префиксе или `./runtime/bin/` лежит нативный `d3dcompiler_47.dll`:
```bash
WINEPREFIX=./runtime/pfx winetricks -q d3dcompiler_47
```

### 3. Прогрев кэша шейдеров (рекомендуется при первом запуске `v0.6.0`)

В `v0.6.0` обновлён транслятор шейдеров, поэтому **первый запуск заново соберёт кэш**. Чтобы не ждать компиляцию на экране загрузки, можно заранее прогреть кэш командой:

```bash
./linux/play.sh --preload --game-dir=/путь/к/файлам
```

### 4. Запуск и профили

```bash
# Базовый профиль: Series S, вывод 1080p, DLSS Quality (720p -> 1080p), без FG (максимум базового FPS)
./linux/play.sh --game-dir=/путь/к/файлам

# Плавная генерация кадров 2x (FSR 3 FG на RTX 20/30 и AMD, DLSS-G на RTX 40/50)
./linux/play.sh framegen --game-dir=/путь/к/файлам

# Повышенный FPS без перехода в 480p: DLSS Balanced (626p -> 1080p)
./linux/play.sh perf --game-dir=/путь/к/файлам

# Максимальная разгрузка GPU: DLSS Performance (540p -> 1080p)
./linux/play.sh perf720 --game-dir=/путь/к/файлам

# 1440p Series X (рекомендуется для видеокарт 12–24 ГБ)
./linux/play.sh 1440p --game-dir=/путь/к/файлам
```

Полезные опции:
- `--sharp-1440p` — чёткий апскейл `1080p -> 1440p` через `gamescope -F fsr --sharpness 3` для мониторов `1440p`.
- `--skip-probes` — дополнительно пропустить 3 вычислительных прохода зондов освещения (ускоряет GPU при включённом освещении `--lit`).
- `--no-skip-rt-dead` — оставить включёнными холостые RT-проходы (по умолчанию отключены для прироста FPS).
- `--sampled-evict` — опционально включить агрессивную выгрузку неиспользуемых индексных текстур (по умолчанию выключена из-за риска мерцания листвы).
- `--mnk` — включить мышь и клавиатуру (`bindings.ini`).
- `--face-fix` — вернуть вычислительный проход `02384a60fda6f2d0` (улучшает прорисовку деталей/лиц ценой нагрузки на GPU).
- `--dlss=quality|balanced|performance|off`, `--dlss-preset=k|auto` — ручной выбор режима/пресета DLSS.
- `--fg` / `--no-fg` — явное включение или отключение генерации кадров.
- `--dry-run` — показать итоговые пути и переменные окружения без запуска игры.

### Горячие клавиши внутри игры

- **`F1`** — меню настроек (`<runtime>/victory-settings.txt`, включая редактор клавиш).
- **`F3`** — панель FPS, времени кадра GPU/CPU и статистики памяти.
