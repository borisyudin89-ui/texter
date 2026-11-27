# TEXTER Studio Pro

Программа для компьютера: перетаскиваете аудио или видео любого формата, она пишет текст. Распознавание идёт на этой машине, запись никуда не отправляется. Основной язык — русский, английский тоже работает.

Скачать:

- [Windows](https://github.com/borisyudin89-ui/texter/releases/latest/download/TEXTER-Studio-Pro-Setup-Windows-x64.exe)
- [Mac Intel](https://github.com/borisyudin89-ui/texter/releases/latest/download/TEXTER-Studio-Pro-macOS-Intel.pkg)
- [Mac Apple Silicon](https://github.com/borisyudin89-ui/texter/releases/latest/download/TEXTER-Studio-Pro-macOS-AppleSilicon.pkg)

Windows, Mac Intel и Mac Apple Silicon. Установщики собирает GitHub Actions.

## Как пользоваться

1. Перетащите файл в окно или нажмите на область и выберите его. Подойдут MP3, WAV, M4A, FLAC, OGG, AAC, WMA, MP4 и другие форматы, которые читает FFmpeg.
2. Язык по умолчанию определяется сам. Можно зафиксировать «Русский» или «English».
3. Модель начинает загружаться сразу при открытии окна. Когда внизу написано, что она готова, нажмите «Распознать». При первом запуске модель скачивается (для «Точно» это около 1,5 ГБ). Дальше интернет не нужен.
4. Текст появляется в большом поле. Его можно править.
5. **Копировать всё** кладёт весь текст поля в буфер обмена.
6. **Сохранить как** открывает окно, где можно вписать имя файла и выбрать формат: TXT, SRT или MD. Окно сразу открывается в папке исходного аудио, имя можно поменять.

В файл попадает текущий текст поля. Если сохранить нетронутый текст как SRT, программа соберёт субтитры сама.

Модель «Точно» — нормальный выбор для русского. «Быстро» заметно быстрее и слабее на длинной речи. «Максимум» точнее и медленнее.

## Запуск из исходников

Нужен Python 3.10+.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

На Mac то же самое через `python3` и `source .venv/bin/activate`.

## Добавить язык

Откройте `texter/languages.py` и допишите пару: код Whisper и подпись, например `("de", "Deutsch")` или `("uk", "Українська")`. Движок уже передаёт этот код в модель.

Новый размер модели добавляется одной строкой в `texter/models.py`.

## Установщики

- Windows: `packaging/build_windows.ps1` → `dist/TEXTER-Studio-Pro-Setup-Windows-x64.exe` (нужен [Inno Setup 6](https://jrsoftware.org/isdl.php)).
- Mac, на самом Mac: поставьте зависимости, затем `python packaging/make_icon.py`, `bash packaging/macos/make_icns.sh`, `python -m PyInstaller packaging/texter.spec --noconfirm`, `bash packaging/macos/make_pkg.sh intel` или `bash packaging/macos/make_pkg.sh apple-silicon`. Получится файл `.pkg`: его открывают, и программа ставится в папку «Программы».
- Все три сразу: отправьте тег вида `v1.0.1` — к релизу приложатся установщики.

Сборки не подписаны. Windows может показать предупреждение SmartScreen. На Mac, если система не открывает установщик, нажмите по файлу `.pkg` правой кнопкой и выберите «Открыть». Установщик кладёт TEXTER Studio Pro в папку «Программы».

Журнал, если распознавание сорвалось: `%APPDATA%\Texter\texter.log` на Windows и `~/Library/Application Support/Texter/texter.log` на Mac.
