# VIctory-Tux

**Запуск игр Xbox Series в Linux через Wine / Proton и vkd3d-proton.**

[Скачать nightly](https://github.com/itzwayago/VIctory-Tux/releases/tag/v0.9.0-nightly.20261225) · [Стабильная 0.8.0](https://github.com/itzwayago/VIctory-Tux/releases/tag/v0.8.0) · [Прислать результат](https://github.com/itzwayago/VIctory-Tux/issues/new?template=benchmark-report.yml) · [English](README.md)

> **25 декабря · 0.9.0 nightly**
>
> У меня больше нет компьютера с RTX 2060 SUPER и Fedora, на котором я проверял ноябрьские версии. Новую сборку я собрал и проверил по частям. Игру в Linux на ней пока не запускал. Если у вас Radeon или GeForce, помогите проверить запуск и короткую поездку. Если видите чёрный экран или вылет, об этом тоже важно узнать.

## Что проверить

| Изменение | На что смотреть |
| --- | --- |
| Загрузка текстур | Восстанавливается ли плавность после поездки по городу? Успевают ли подгружаться текстуры? |
| Гибридные процессоры | Стало ли меньше рывков на процессорах с разными типами ядер? |
| Определение Radeon | Совпадает ли объём памяти с реальным при `--gpu=amd`? Особенно интересны ПК со встроенной графикой. |
| Обработка текстур на GPU | Повторите поездку с `--gpu-detile`. Проверьте, не пропали ли текстуры и не появились ли артефакты. |
| Запись кадров | Включите **Capture frame times**. После выхода откройте CSV через **View frame report**. |

Основой осталась VIctory-NVIDIA. В неё перенесена часть исправлений Darner. Подробности и переключатели есть в [описании сборки](docs/NIGHTLY.md). [Ноябрьские замеры](https://github.com/itzwayago/VIctory-Tux/tree/v0.8.0) относятся к предыдущей версии.

## Установка рядом со стабильной версией

Нужны Linux, процессор x86-64-v3, драйвер Vulkan, Proton с vkd3d-proton, Bash, Git, curl, Python 3.10+ и собственные файлы игры. Для графического лаунчера подойдут PySide6 или PyQt6. Есть упрощённый интерфейс на Tk. Установщик проверяет наличие `d3dcompiler_47.dll` и может установить её через winetricks.

```bash
git clone --depth 1 --branch v0.9.0-nightly.20261225 https://github.com/itzwayago/VIctory-Tux.git tux-nightly
cd tux-nightly
export VICTORY_RUNTIME_DIR="$PWD/runtime"
bash linux/install.sh --no-desktop
bash linux/launcher.sh
```

Для nightly используйте отдельную папку с собственным префиксом Wine, кешем и сохранениями. Если скачали готовый архив, распакуйте его и выполните в этой папке `bash linux/install.sh --skip-exe --no-desktop`. В архиве нет файлов игры и библиотек AMD или NVIDIA.

Для запуска из терминала укажите свою папку с игрой. Первая команда запуска проверит настройки без старта Wine.

```bash
export VICTORY_GAME_DIR="/путь/к/игре"
bash linux/play.sh balanced --no-fg --dry-run
bash linux/play.sh balanced --no-fg --bench
```

## Как прислать результат

Сначала прогрейте кеш. Затем загрузите сохранение, проедьте знакомый маршрут минимум две минуты и сразу выйдите. Команду для отчёта вы увидите при запуске. Загрузки и паузы тоже попадут в статистику. Если сравниваете настройки, меняйте по одной и повторяйте тот же маршрут.

[Прислать замеры](https://github.com/itzwayago/VIctory-Tux/issues/new?template=benchmark-report.yml) · [Сообщить о проблеме](https://github.com/itzwayago/VIctory-Tux/issues/new?template=bug-report.yml)

Укажите версию, видеокарту, объём видеопамяти, процессор, дистрибутив, драйвер, Proton, разрешение и режим генерации кадров. Проверьте текст перед отправкой. Не прикладывайте личные пути, сохранения и файлы игры. Программа ничего не отправляет сама.

[Сборка и тестирование](docs/NIGHTLY.md) · [История версий](CHANGELOG.md) · [Авторы](CREDITS.md) · [Лицензия](LICENSE)
