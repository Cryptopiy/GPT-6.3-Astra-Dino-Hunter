# Dino Hunter · 24h & 48h

**24h готова к запуску.** [Скачать Play-24h.exe](https://github.com/Cryptopiy/GPT-6.3-Astra-Dino-Hunter/releases/download/v1.0.0/Play-24h.exe). Сборка 48h и данные для редактора ещё загружаются. Дождитесь сообщения о готовности перед их запуском.

**24h is ready to play.** [Download Play-24h.exe](https://github.com/Cryptopiy/GPT-6.3-Astra-Dino-Hunter/releases/download/v1.0.0/Play-24h.exe). The 48h build and editor data are still uploading. Please wait for their availability before launching them.

[Русский](#ru) · [English](#en) · [YouTube · Cryptopiy](https://www.youtube.com/@cryptopiy_) · [Releases](https://github.com/Cryptopiy/GPT-6.3-Astra-Dino-Hunter/releases)

| [24h](Game-24h) · Тираннозавр / T. rex | [48h](Game-48h) · Трицератопс / Triceratops |
|:---:|:---:|
| [![24h](Game-24h/Pairs/trex_ridge_game.png)](Game-24h/Pairs/trex_ridge_game.png) | [![48h](Game-48h/Pairs/triceratops_charge_game.png)](Game-48h/Pairs/triceratops_charge_game.png) |
| [Скачать / Download Play-24h.exe](https://github.com/Cryptopiy/GPT-6.3-Astra-Dino-Hunter/releases/download/v1.0.0/Play-24h.exe) · 3.42 GB | [Скачать / Download Play-48h.exe](https://github.com/Cryptopiy/GPT-6.3-Astra-Dino-Hunter/releases/download/v1.0.0/Play-48h.exe) · 5.27 GB |

<a id="ru"></a>
## Русский

Две самостоятельные игры об охоте на динозавров от первого лица. Один творческий бриф, семь видов животных и два разных заповедника на Unreal Engine 5.8. Метки **24h** и **48h** обозначают заданные бюджеты активной разработки. На снимках выше — кадры из игр.

### Как запустить на Windows

1. Скачайте **один** файл для выбранной игры. Для [24h](https://github.com/Cryptopiy/GPT-6.3-Astra-Dino-Hunter/releases/download/v1.0.0/Play-24h.exe) оставьте 8 ГБ свободного места, для [48h](https://github.com/Cryptopiy/GPT-6.3-Astra-Dino-Hunter/releases/download/v1.0.0/Play-48h.exe) хватит 7 ГБ. Разница связана с распаковкой.
2. Переместите файл в постоянную папку, например `C:\Games\Dino`. Откройте двойным щелчком. Введите `1` для русского или `2` для английского и нажмите **Enter**.
3. При первом запуске оставьте окно открытым. Программа скачает сборку из GitHub Releases, сверит SHA-256, распакует файлы и запустит игру. При обрыве связи откройте тот же файл повторно.
4. В меню выберите **Охота** или **Новая охота**. Ходите клавишами **WASD**, осматривайтесь мышью. Правая кнопка поднимает прицел, левая стреляет. **E** позволяет изучать следы, **J** открывает журнал.

Для следующих запусков открывайте тот же файл. Установленная игра работает без интернета. Папку `Game-24h` или `Game-48h` оставьте рядом с файлом запуска. Если вы уже распаковали весь репозиторий, используйте `Play` внутри папки игры.

Нужна 64-разрядная Windows с поддержкой DirectX 12. Загрузчики используют .NET Framework 4.8. Для готовых игр не требуется редактор Unreal Engine, Git или Python. Файлы запуска без цифровой подписи. [Исходный код загрузчика](Launcher/Program.cs) и [контрольные суммы](https://github.com/Cryptopiy/GPT-6.3-Astra-Dino-Hunter/releases/download/v1.0.0/SHA256SUMS.txt) доступны для проверки.

**Управление и скриншоты** · [Игра 24h](Game-24h/README.md#ru) · [Игра 48h](Game-48h/README.md#ru) · [Помощь при установке](Launcher/README.md#ru)

### Галерея референсов

Распакуйте [ZIP репозитория](https://github.com/Cryptopiy/GPT-6.3-Astra-Dino-Hunter/archive/refs/heads/main.zip) и откройте **Gallery/index.html** двойным щелчком. Поиск по 1 260 записям, десять исходных кадров и две пары сравнений доступны сразу. После восстановления обеих игр через **Get-Projects.exe** в галерее будут доступны все 148 пар. Вкладка «Промпты» показывает оригинал, помеченный машинный перевод и исходные изображения. Переключайте кадры стрелками ← и →.

### Полные проекты и работа с ИИ

1. Скачайте [ZIP репозитория](https://github.com/Cryptopiy/GPT-6.3-Astra-Dino-Hunter/archive/refs/heads/main.zip) и распакуйте в короткий путь, например `C:\Dino`. Можно также сделать `git clone`.
2. Откройте **Get-Projects.exe** в корне, выберите язык и проект. Цифра `3` восстановит оба. Оставьте 40 ГБ под материалы двух проектов и отдельно место для сборки. Готовые игры устанавливаются независимо.
3. Откройте [руководство по сборке](BUILD.ru.md) или передайте ИИ [готовый бриф](AI.ru.md) вместе с [описанием разработки](WORKFLOW.ru.md). В каждой папке есть C++, шейдеры, настройки, генераторы, запросы, исходные ориентиры, тесты и сравнения. Крупные файлы хранятся в релизе того же репозитория. Архив **Code → Download ZIP** содержит код и загрузчик этих материалов.

[Лицензия](LICENSE) разрешает использовать и изменять авторские материалы, в том числе в коммерческих проектах. При публикации укажите **[Cryptopiy](https://www.youtube.com/@cryptopiy_)** и ссылку на канал. При распространении приложите лицензию. Для движка и сторонних материалов действуют [их условия](THIRD_PARTY.md).

---

<a id="en"></a>
## English

Two independent first-person dinosaur hunting games built from one brief. Explore two different reserves with seven species in Unreal Engine 5.8. **24h** and **48h** identify the assigned active development budgets. The pictures above are in-game captures.

### Play on Windows

1. Download **one** file. Allow 8 GB of free space for [24h](https://github.com/Cryptopiy/GPT-6.3-Astra-Dino-Hunter/releases/download/v1.0.0/Play-24h.exe) or 7 GB for [48h](https://github.com/Cryptopiy/GPT-6.3-Astra-Dino-Hunter/releases/download/v1.0.0/Play-48h.exe). The installers use different amounts of temporary space.
2. Put the file in a permanent writable folder such as `C:\Games\Dino`. Double-click it, type `2` for English or `1` for Russian and press **Enter**.
3. Leave the window open on first launch. It downloads the build from GitHub Releases, checks SHA-256, unpacks it and starts the game. If the connection drops, run the same file again.
4. Choose **Hunt** or **New hunt**. Move with **WASD**, look around with the mouse, aim with the right button and fire with the left. Press **E** to examine tracks and **J** to open your journal.

Use the same file next time. Installed games work offline. Keep the `Game-24h` or `Game-48h` directory beside the launcher. If you extracted the repository, use the `Play` file inside the game folder.

Use 64-bit Windows with DirectX 12 support. The launchers use .NET Framework 4.8. Playing a packaged build requires no Unreal Editor, Git or Python. These launchers are unsigned. You can inspect the [source](Launcher/Program.cs) and [checksums](https://github.com/Cryptopiy/GPT-6.3-Astra-Dino-Hunter/releases/download/v1.0.0/SHA256SUMS.txt).

**Controls and screenshots** · [24h](Game-24h/README.md#en) · [48h](Game-48h/README.md#en) · [Installation help](Launcher/README.md#en)

### Reference gallery

Extract the [repository ZIP](https://github.com/Cryptopiy/GPT-6.3-Astra-Dino-Hunter/archive/refs/heads/main.zip) and double-click **Gallery/index.html**. Search all 1,260 records, browse ten initial targets and open two comparison pairs immediately. Restore both projects with **Get-Projects.exe** to see all 148 pairs. The Prompts tab shows the original, a marked machine translation and input images. Use ← and → to browse.

### Full projects and AI workflow

1. Extract the [repository ZIP](https://github.com/Cryptopiy/GPT-6.3-Astra-Dino-Hunter/archive/refs/heads/main.zip) to a short path such as `C:\Dino`, or clone with Git.
2. Run **Get-Projects.exe** at the repository root. Choose a language and a project. Select `3` for both. Allow 40 GB for both projects plus separate build space. Playable builds install independently.
3. Follow the [build guide](BUILD.en.md), or give an AI the [starter brief](AI.en.md) and [development workflow](WORKFLOW.en.md). Each folder includes C++, shaders, settings, generators, prompts, visual targets, tests and comparisons. Large files live in this repository's release. **Code → Download ZIP** includes the code and the program that retrieves those files.

The [license](LICENSE) permits reuse and modification of the author's materials, including commercial use. Credit **[Cryptopiy](https://www.youtube.com/@cryptopiy_)** with the channel link when publishing. Include the license when redistributing. See [third-party terms](THIRD_PARTY.md) for engine and dependency rights.
