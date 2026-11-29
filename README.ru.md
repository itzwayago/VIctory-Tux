# VIctory-Tux (Русская версия)

**Linux-редакция [VIctory](https://github.com/trustno1-coder/VIctory-NVIDIA) для Wine / Proton + `vkd3d-proton`, синхронизированная с `VIctory-NVIDIA v2026.11.29.03` (`490+` PR) и оптимизированная под видеокарты NVIDIA 8+ ГБ и AMD RADV.**

> [English README](README.md) · [Руководство по Linux](docs/LINUX_GUIDE.md) · [История изменений](CHANGELOG.md) · [Отброшенные флаги](docs/REJECTED.md) · [Благодарности](CREDITS.md)

> **Важно:** в репозитории нет игровых файлов, ассетов, ключей дешифрования и проприетарных DLL. Используйте только собственный легально полученный образ.

---

## Что нового в `v0.6.0`

Релиз `v0.6.0` полностью переведён на актуальную кодовую базу **`VIctory-NVIDIA v2026.11.29.03`** (свыше 490 принятых улучшений от 170+ контрибьюторов) с сохранением всех проверенных Linux-исправлений:

1. **Меню настроек `F1` и панель телеметрии `F3` прямо в игре:** настройки сохраняются в `<runtime>/victory-settings.txt` и применяются при каждом запуске через `linux/play.sh`.
2. **Мышь и клавиатура (`--mnk`):** полноценное управление через `bindings.ini` (редактируется прямо из меню `F1`).
3. **AMD FSR 3 Frame Generation 2× (`framegen` / `--fg`) и NVIDIA DLSS:**
   - На **RTX 20 / 30 и AMD** автоматически подключается связка **NVIDIA DLSS Super Resolution** (`quality` `720p -> 1080p`) + **AMD FSR 3.1.6 Frame Generation 2×** (`VICTORY_FSR_FRAMEGEN=1`, `VICTORY_FRAMEGEN_X=2`).
   - На **RTX 40 / 50** автоматически включается **DLSS Frame Generation** (`VICTORY_FRAMEGEN=1`), если в `<runtime>/bin/dlss/` есть `sl.dlss_g.dll`.
4. **Чистая графика без мыла, мерцаний и зависаний:**
   - Гибридный `VICTORY_WAVE_FOLDED` из `v2026.11.29.03` не забивает 8 ГБ видеопамяти лишними регистрами.
   - `VICTORY_SOFT_VIEWS=copies`, `VICTORY_WC_NO_BACK=1`, `VICTORY_BVH_MISS=1`, `VICTORY_NAN_SCRUB=1`, `VICTORY_EARLY_DEPTH=1` и `VICTORY_STREAMLINE_PRESENT=1` убирают фиолетовые засветы, чёрные пятна, мерцание листвы и вылеты.
   - Убрана устаревшая заглушка `VICTORY_MEMORY_CARD_MB=2048` — текстурный пул теперь управляется динамическим пакером бюджета (`VICTORY_ALLOCATOR_TRIM=1`, `VICTORY_BUDGET_PACK=1`, `VICTORY_SLOT_EVICT=1`) без бесконечного мыла и очередей `no room`.
5. **Защита от OOM на Linux (8 ГБ NVIDIA и малый BAR1 256 МиБ):**
   - Отключены проблемные на `620.x` расширения Vulkan (`VK_NV_raw_access_chains`, `VK_EXT_descriptor_heap`) + включён `no_descriptor_heap`.
   - `no_upload_hvv` включается только при ReBAR (`BAR1 > 512 МиБ`), не переполняя системную память на RTX 2060 SUPER.
   - Настроен лимит буферов и окон копирования (`VICTORY_CARD_BUFFERS_MIN_KB=256`, `VICTORY_CARD_BUFFERS_MB=1024`, `VICTORY_WINDOW_KB=1024`, `VICTORY_DYNAMIC_SLOTS=393216`).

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
- `--mnk` — включить мышь и клавиатуру (`bindings.ini`).
- `--face-fix` — вернуть вычислительный проход `02384a60fda6f2d0` (улучшает прорисовку деталей/лиц ценой нагрузки на GPU).
- `--dlss=quality|balanced|performance|off`, `--dlss-preset=k|auto` — ручной выбор режима/пресета DLSS.
- `--fg` / `--no-fg` — явное включение или отключение генерации кадров.
- `--dry-run` — показать итоговые пути и переменные окружения без запуска игры.

### Горячие клавиши внутри игры

- **`F1`** — меню настроек (`<runtime>/victory-settings.txt`, включая редактор клавиш).
- **`F3`** — панель FPS, времени кадра GPU/CPU и статистики памяти.
