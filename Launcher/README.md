# Установка / Installation

[Русский](#ru) · [English](#en) · [↑](../README.md)

<a id="ru"></a>
## Русский

Программы `Play-24h.exe` и `Play-48h.exe` скачивают только сборку выбранной игры. Если файл лежит отдельно, рядом появится `Game-24h` или `Game-48h`. Если он уже в такой папке, используется она сама. Игра лежит в `Build\Windows`. Сохранения и настройки в `Saved` не входят в архивы. Перед переносом копируйте папку целиком.

**Get-Projects.exe** работает из корня распакованного репозитория. Он восстанавливает материалы для разработки. Группы `content`, `assets`, `art` и `clips` содержат соответственно файлы Unreal, исходные ресурсы, изображения и демонстрации. Группа `play` нужна только для игры. Каждый файл `.tsv` перечисляет ZIP-архивы и их содержимое. После имени идут размер в байтах и SHA-256. Знак `+` означает запись внутри архива, `=` обозначает итоговый файл, собранный из частей.

**Если установка прервалась**, проверьте свободное место и доступ к GitHub. Откройте тот же файл ещё раз. При проблеме с длинным путём используйте короткую папку с правом записи. Если система сообщает об отсутствии `VCRUNTIME140` или `MSVCP140`, установите [Microsoft Visual C++ Redistributable x64](https://aka.ms/vs/17/release/vc_redist.x64.exe). Сверяйте источник и контрольные суммы файла перед запуском. Для ручной установки скачайте все части нужной группы из [релиза](https://github.com/Cryptopiy/GPT-6.3-Astra-Dino-Hunter/releases/tag/v1.0.0) и положите рядом с загрузчиком, сохранив имена. Не распаковывайте их вручную. Части большого файла `.ucas` объединятся автоматически.

**Проверка и восстановление.** Ключ `--verify` читает все установленные файлы из списка и сверяет SHA-256. Если вы меняли файлы, сначала сохраните копию своих изменений. Ключ `--repair` заменяет отличающиеся файлы версией из релиза. По умолчанию программа сохраняет обнаруженные изменения. При обычном запуске игры проверяется наличие и размер файлов, а для EXE и DLL также их хеши.

<a id="en"></a>
## English

`Play-24h.exe` and `Play-48h.exe` retrieve just the chosen build. A standalone launcher creates a sibling `Game-24h` or `Game-48h` directory. If already inside that directory, it uses it directly. The game is under `Build\Windows`. Saves and settings in `Saved` are outside the archive manifests. Copy the whole folder when moving a game.

**Get-Projects.exe** runs from the extracted repository root. It restores development data. The `content`, `assets`, `art` and `clips` groups hold Unreal content, source assets, images and demonstrations respectively. Only the player needs `play`. Each `.tsv` lists ZIPs and their contents. Columns are filename, size in bytes and SHA-256. A `+` marks an archive entry and `=` marks a final file joined from parts.

**Interrupted setup.** Check free space and GitHub access. Open the same program again. If paths are too long, choose a short writable directory. If `VCRUNTIME140` or `MSVCP140` is missing, install [Microsoft Visual C++ Redistributable x64](https://aka.ms/vs/17/release/vc_redist.x64.exe). Check the source and file hashes before running executables. For manual downloads, put all parts of the chosen group from the [release](https://github.com/Cryptopiy/GPT-6.3-Astra-Dino-Hunter/releases/tag/v1.0.0) beside the launcher with their original filenames. Leave them zipped. The launcher joins split `.ucas` files automatically.

**Verify and repair.** Use `--verify` to check every listed installed file by SHA-256. Back up your changes first if you intend to use `--repair`. It replaces differing files with release versions. By default the installer preserves detected changes. Regular game startup checks presence and size, plus hashes for EXE and DLL files.

## PowerShell

```powershell
# Проверка сборки / Verify an installed build
.\Game-24h\Play-24h.exe --ru --verify
.\Game-48h\Play-48h.exe --en --verify

# Установить без запуска / Install without starting
.\Game-24h\Play-24h.exe --en --install-only

# Проекты целиком или только ресурсы редактора / Full projects or editor content only
.\Get-Projects.exe --ru --all
.\Get-Projects.exe --en --48 --content-only

# Локальные архивы / Local archives
.\Get-Projects.exe --en --24 --offline "--archives=D:\Dino Archives"

# Собрать все три загрузчика / Build all three launchers
.\Launcher\build.ps1
```

[Program.cs](Program.cs) · [build.ps1](build.ps1) · [SHA256SUMS.txt](https://github.com/Cryptopiy/GPT-6.3-Astra-Dino-Hunter/releases/download/v1.0.0/SHA256SUMS.txt)
