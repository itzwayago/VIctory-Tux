# VIctory-Tux (Русская версия)

**Linux-редакция [VIctory](https://github.com/trustno1-coder/VIctory-NVIDIA) для Wine / Proton + `vkd3d-proton` — установка одной командой, графический лаунчер на Linux, обход холостых RT-проходов GPU, `pool::fits_free()`, FSR 3.1 Frame Gen и DLSS.**

> [English README](README.md) · [Обсуждения (Discussions)](https://github.com/itzwayago/VIctory-Tux/discussions) · [Руководство по Linux](docs/LINUX_GUIDE.md) · [История изменений](CHANGELOG.md) · [Отброшенные флаги](docs/REJECTED.md) · [Благодарности](CREDITS.md)

> **Важно:** в репозитории нет игровых файлов, ассетов, ключей дешифрования и проприетарных DLL. Используйте только собственный легально полученный образ.

---

## Установка одной командой (без компиляции Rust)

```bash
curl -fsSL https://raw.githubusercontent.com/itzwayago/VIctory-Tux/main/linux/install.sh | bash
```

Или из локальной копии репозитория:

```bash
git clone https://github.com/itzwayago/VIctory-Tux.git
cd VIctory-Tux
./linux/install.sh
```

Скрипт [`linux/install.sh`](linux/install.sh) автоматически:
1. Скачает свежий релизный `victory.exe` с [GitHub Releases](https://github.com/itzwayago/VIctory-Tux/releases) в `<runtime>/bin/victory.exe`.
2. Загрузит и проверит по SHA-256 официальные DLL **AMD FidelityFX SDK v2.4.0** (FSR 3.1.6 FG / Upscaler) и **NVIDIA Streamline v2.14.16** (DLSS) через [`linux/fetch-upscalers.sh`](linux/fetch-upscalers.sh).
3. Найдёт установленный Proton (`Proton-CachyOS`, `GE-Proton` или Steam `Proton - Experimental`) и проверит/поставит `d3dcompiler_47.dll`.
4. Создаст ярлык **`VIctory-Tux Launcher`** в меню приложений (`~/.local/share/applications/victory-tux.desktop`).

---

## Графический лаунчер для Linux

Запускайте **`VIctory-Tux Launcher`** из меню приложений или из терминала:

```bash
./linux/launcher.sh
```

Интерфейс на PySide6 (с резервным вариантом на PyQt6 / tkinter):
- **Автоопределение железа:** показывает GPU, объём VRAM, размер PCIe `BAR1`, число потоков CPU, RAM и активный Proton.
- **5 карточек профилей:** `framegen` (рекомендуется для 8 ГБ), `perf`, `balanced`, `1440p` и `safe`.
- **Удобная настройка флагов:** выбор апскейлера (`DLSS` / `FSR 2` / `FSR 3` / `Native`), генератора кадров (`auto` / `fsr` / `dlss`), `--skip-probes`, `--sharp-1440p`, `--mnk`, `--rt`, MangoHud, Gamescope и пользовательских аргументов.
- **Проверка готовности и обслуживание:** индикаторы для `victory.exe`, `Game EXE`, `FSR 3.1 FG`, `DLSS DLLs`, `d3dcompiler_47` и `Proton`, кнопки обновления `victory.exe`, загрузки SDK, прогрева шейдеров (`--preload`), встроенного редактора `bindings.ini`, открытия логов, `--dry-run`, остановки процесса и живой консоли лога.

---

## Подтверждённые замеры (RTX 2060 SUPER 8 ГБ, Linux)

Снято вживую на Linux (драйвер NVIDIA `620.70.06`, `BAR1 = 256 МиБ`, вывод `1920x1080`, кодовая база синхронизирована с `VIctory-NVIDIA v2026.11.29.05`, без сброса кэша шейдеров с `v0.6.0`):

| Версия и профиль | Апскейлинг и Frame Gen | Базовый FPS (мед / макс) | Итоговый FPS (с FG) | Время GPU | Паузы `WAIT_RESIDENT` | Допуск в `fits_free` | События `no_room` | Вылеты / Xid |
|---|---|---|---|---|---|---|---|---|
| **`v0.6.0` `balanced`** | DLSS Quality `720p -> 1080p`, без FG | `10.9` мед. | — | `~72–85 мс` | `22.1 с` (`28,800x`) | `0` | `293,500` | `0 / 0` |
| **`v0.8.0` `balanced`** | DLSS Quality `720p -> 1080p`, без FG | **`9.56`** / `14.14` | — | `80.5 мс` | **`1.5 с`** (`5,600x`) | **`36,000`** | **`11,000`** | `0 / 0` |
| **`v0.8.0` `framegen`** | DLSS Quality `720p -> 1080p` + FSR 3.1 FG 2x | **`9.58`** / `13.65` | **~19–20 FPS** | `80.6 мс` | **`0.9 с`** (`5,600x`) | **`40,000`** | **`10,000`** | `0 / 0` |
| **`v0.8.0` `framegen --skip-probes`** *(Оптимум)* | DLSS Quality `720p -> 1080p` + FSR 3.1 FG 2x | **`9.79`** / `14.09` | **~20–21 FPS** (`FG: 20.8–21.0`) | **`73.6 мс`** (`-7.0 мс`) | **`0.7 с`** (`5,600x`) | **`38,500`** | **`9,500`** | `0 / 0` |
| **`v0.8.0` `perf --fg --skip-probes`** | DLSS Balanced `626p -> 1080p` + FSR 3.1 FG 2x | **`9.45`** / `14.32` | **~19–22 FPS** (`FG: 21.6`) | `75.5 мс` | **`1.0 с`** (`5,800x`) | **`39,500`** | **`10,000`** | `0 / 0` |

Что дали изменения на практике:
- **Паузы `WAIT_RESIDENT` сократились в 15–30 раз (`22.1 с -> 0.7–1.5 с`):** [`pool::fits_free()`](crates/victory-gpu/src/pool.rs) + `VICTORY_FILL_FREE_PIECES=1` и точные лимиты 8 ГБ (`800 МБ` буферы карты, `768 МБ` резерв рендер-таргетов, `93%` лимит текстур без FG / `80%` с FG) сразу размещают **`36,000–40,000`** текстур в свободных окнах без ожидания новой памяти.
- **Пропуск зондов (`--skip-probes`) + обход холостых RT-проходов:** снимает ещё **`-7.0 мс`** времени GPU (`80.6 -> 73.6 мс`) с чистой картинкой, освещением и детализацией персонажей.
- **AMD FSR 3.1.6 FG на RTX 20/30:** работает стабильно под Proton + `vkd3d-proton` без единого сбойного кадра (`0` ошибок подготовки, `0` Xid).

---

<details>
<summary>Ручная сборка из исходников (для разработчиков — Rust 1.98.1 + cargo-xwin)</summary>

Требуются `rustup` (`1.98.1` из `rust-toolchain.toml`), `cargo-xwin`, `curl`, `python3` и Proton (`Proton-CachyOS`, `GE-Proton` или `Proton - Experimental`).

```bash
git clone https://github.com/itzwayago/VIctory-Tux.git
cd VIctory-Tux

# Кросс-сборка релизного бинарника через cargo-xwin
./linux/build.sh release --xwin --dest=./runtime/bin

# Скачать подписанные DLL AMD FidelityFX SDK v2.4.0 и NVIDIA Streamline v2.14.16
./linux/fetch-upscalers.sh --all --dest=./runtime/bin

# Опциональный прогрев кэша шейдеров перед запуском
./linux/play.sh --preload --game-dir=/путь/к/файлам
```

</details>

---

## Консольный запуск, профили и клавиши

```bash
# Рекомендуемый для 8 ГБ: DLSS Quality (720p -> 1080p) + FSR 3.1 FG 2x + ускорение GPU
./linux/play.sh framegen --skip-probes --mnk --game-dir=/путь/к/файлам

# Базовый профиль без FG (минимальная задержка ввода)
./linux/play.sh --game-dir=/путь/к/файлам

# Повышенный масштаб GPU без мыла: DLSS Balanced (626p -> 1080p)
./linux/play.sh perf --game-dir=/путь/к/файлам

# 1440p Series X (для видеокарт 12–24 ГБ) или с чётким масштабированием на 1440p-монитор
./linux/play.sh 1440p --game-dir=/путь/к/файлам
./linux/play.sh framegen --sharp-1440p --game-dir=/путь/к/файлам
```

### Горячие клавиши внутри игры

- **`F1`** — меню настроек (`<runtime>/victory-settings.txt`, включая редактор клавиш `bindings.ini`).
- **`F3`** — панель FPS, времени кадра GPU/CPU и статистики памяти.
