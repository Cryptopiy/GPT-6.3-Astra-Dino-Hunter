# Dino Hunter · Windows

[Назад / Back](../README.md) · [SHA-256](SHA256SUMS.txt)

<a id="ru"></a>
## Помощь при распаковке

- Для 24h нужны два файла, для 48h три. Скачайте все части своей игры из [таблицы](../README.md). Не смешивайте две версии и не переименовывайте части. Windows может скрывать расширения файлов. Включите их отображение в Проводнике.
- В [7-Zip](https://www.7-zip.org/) откройте только `.001`. Если видите «Неожиданный конец архива» или ошибку данных, сравните размеры и SHA-256 всех частей. Заново скачайте только неполную или отличающуюся часть.
- Извлеките файлы в новую папку. На одном уровне должны лежать `DinoHunter.exe`, `Engine`, `DinoHunter` и `START-RU-EN.txt`. Не запускайте игру внутри архива.
- Когда Windows сообщает об отсутствии VCRUNTIME140 или MSVCP140, установите [Microsoft Visual C++ Redistributable x64](https://aka.ms/vs/17/release/vc_redist.x64.exe). Если средство защиты выдало предупреждение, остановитесь, проверьте источник и сообщите имя файла и срабатывание автору. Не отключайте защиту.

<a id="en"></a>
## Extraction help

- Download both volumes for 24h or all three volumes for 48h from the [table](../README.md). Keep the original file names. Do not mix the two games. Turn on file name extensions in Windows Explorer.
- Open only `.001` in [7-Zip](https://www.7-zip.org/). If the archive reports an unexpected end or a data error, compare sizes and SHA-256 for each part. Download any mismatched or incomplete part again.
- Extract to a new folder. It should contain `DinoHunter.exe`, `Engine`, `DinoHunter` and `START-RU-EN.txt` side by side. Start the extracted game outside the archive.
- If Windows reports missing VCRUNTIME140 or MSVCP140, install [Microsoft Visual C++ Redistributable x64](https://aka.ms/vs/17/release/vc_redist.x64.exe). If security software raises an alert, stop and check the source. Report the file name and detection to the author. Leave your protection enabled.

## SHA-256

Выполните в PowerShell в папке загрузки и сравните с [контрольными суммами](SHA256SUMS.txt).

Run this in PowerShell in your downloads folder and compare with the [checksum list](SHA256SUMS.txt).

```powershell
Get-FileHash -Algorithm SHA256 .\DinoHunter-*.7z.*
```

| Файл / File | Байт / Bytes |
|---|---:|
| `DinoHunter-24h.7z.001` | 1887436800 |
| `DinoHunter-24h.7z.002` | 1432580955 |
