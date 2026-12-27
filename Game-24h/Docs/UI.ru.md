> Архивная заметка. Машинный перевод для чтения. Сверяйте термины и команды с [оригиналом](UI.md).

# Интерфейс, журнал, трофейный вид, лагерь

Код: `Source/DinoHunter/UI`, `Source/DinoHunter/Camp`. Активы: `/Game/UI`, `/Game/Camp`. Сценарии: `Scripts/ui`, `Scripts/camp`, `Scripts/ue/ui_build.py`, `Scripts/ue/camp_build.py`.
Никаких виджетов акций, никаких чертежей: один холст Slate (`SDinoRoot`) Над смотровой площадкой, все, что нарисовано `FDinoPen` (DinoUIStyle.h) в конструкторских единицах: экран всегда 1440.

## Для другого кода: `UDinoUISubsystem::Get(this)->`
| Звони | Что |
|---|---|
| `ShowTitle()` | Главное меню над лагерем (пешки) `ADinoCamp` На якоре у WORLD.md Если карта не имеет) |
| `StartHunt(bOpening)` | оставляет все экраны, дает вид и ключи от пешки; `true` = 20 s открывают первым |
| `OnStartHunt`, `OnQuitToTitle` | bind to do more than that on "Охота" / "Выйти в меню"; unbound = the UI делает сам |
| `BlocksInput()` | Экран имеет мышь и клавиатуру. `ADinoHunterPawn::SetControl` Называется он The UI |
| `ShowLoading(bool)`, `Fade(to, seconds)` | Загрузка изображения с подсказкой, черный экран |
| `Say(text, s)`, `HintOnce(id, s)` | тихая линия на нижнем краю; ключевой подсказка один раз за игру сохранения |
| `ExamineTrophy(animal)`, `AddTrophy(trophy, bShowPage)` | трофейный вид, или прямо в книгу |
| `Text("key", {args})` | струнный стол на современном языке |

The UI Привязывает себя к `ADinoHunterPawn` (OnJournal, OnMenu, OnHints, OnExamine, OnWindTest, OnWoke, `Looking()` Для быстрого, `CampFeet/CampYaw`), то `UNatureSubsystem` (отдых, час, сезон, ветер и `ADinosaur::MakeTrophy()`. Все они являются необязательными во время компиляции (`__has_include`).
с `-HUD=0` ничего не окрашено, кроме выцветания и загрузочной картины; путь пули в виде трофея является частью 3D-картины и остается.

## Тексты
`Scripts/ui/make_strings.py` -> `Content/Data/strings.json`: `"key": ["русский", "English"]`. Edit the script, run it. Numbers, weights, clock, compass words, "5 минут" forms, reason of the score: `FDinoText`.

## Шрифты (нарисованные нами, кириллица + латынь))
- `Content/Data/Fonts/DinoHand.ttf` (`Scripts/ui/handfont.py`): ручка дорожки + стальная крольчатая модель, три варианта каждой буквы в приватной области, выбранные в свою очередь `FDinoPen`.
- `Content/Data/Fonts/DinoPrint.ttf` и `DinoText.ttf` (`Scripts/ui/printfont.py`): книжное лицо с засечками из скелетов, автоматический интервал и стол из ядра. `DinoText` Это стрижка с более сильными волосами;
  `FDinoUIStyle::Font` Он принимает его сам за каждого `EDinoFont::Print` - под 64 единицами и для ключевых колпаков. - Отсутствующий файл возвращается в Roboto.
- Заглавная картина `T_UI_Title` Поставлено на одном и том же лице: `Scripts/ui/title.py`.

## Правила внешнего вида
- Интерфейс говорит в книжном личике, почерк живет только в журнале (`Head`: 84-104 единицы, теплый ход ручки ниже), левый край 172, правые панели заканчиваются 172 перед краем.
- Текст по всему миру всегда имеет что-то темное за ним: `Pen.Side(X1, X2, A)` = полная прочность до X1, мягкий конец на X2 (меню .55-.82)), `Pen.Patch` = мягкий пластырь без краев (скорость, подсказка, заметка, ветер, патроны .70-.86)).
  Ничего, что должно быть прочитано, не должно быть ниже 36 единиц (27 px при 1080p) или ниже 0,84 непрозрачности; исключения: нижний колонтитул журнала 30.
- Сланцевое размытие (`Pen.Blur`) рисуется под паузой, контролем и плоской книгой, но не показывается на заэкранных тестовых снимках: внешний вид никогда не зависит от него, темная сторона делает работу.
- `FString::ToUpper/ToLower` Не прикасайтесь к кириллице: использование `FDinoText::Upper/Lower`.
- Сообщения двигателя на экране выключаются UI (`GAreScreenMessagesEnabled`).

## Журналист
`UDinoJournal`: Сохранить слот `DinoJournal` (Лучший трофей на вид, число взято, намеки видны, открытие видно). `-ResetJournal` При записи или фотографировании книга не сохраняется (`-SaveJournal` вынуждает его).
Спред 0 = содержимое с семью силуэтами, 1,7 вида. Спред окрашен в 2560 x 1600 рендер-мишень (`Render(spread, fill, slot)`), показана на 3D-книге, когда охотник находится в пределах 3,2 м от стола, в противном случае полный экран.
Рисунок: `T_Plate_<Species>_C` (цвет мойки в соотношении к бумаге, линии A = чернилам и `_M` (R порядок чернил, G порядок стирки, B контур карандаша, выполненный `Scripts/ui/ui_tex.py plates` из `References/journal/page_*.png`; материал `M_UI_Plate` с `Ink`, `WashT`, `Pencil`.
Слабый карандашный рисунок пустой страницы выполнен `sketch()` в `ui_tex.py` Вне готовой страницы (`THR` = Темнота на вид, который все еще считается животным, а не земная тень).
Страницы на столе зажигаются для чтения: `Read` (0,60) в `M_BookPage`/`M_BookLeaf` Яркость привязана к экспозиции, одна треть — к реальному свету, поэтому яблоки остаются видимыми, но не скрывают текст, и книгу можно читать ночью.
Заполнение занимает 11,5 с: чернила 0,4-3,4, промывка 2,4-6,6, значения от 5 с один за другим, счет кольца последний.

## Трофейный вид
`ADinoTrophyView`: органы являются сетками от `Scripts/ui/organs.py` (reads `Content/Data/dinos/<species>_organs.json`, И снова, когда он меняется `ui_build.py` часть `organs`), один на кость, перечисленные в `Content/Data/organ_meshes.json`. Сцена захвата рисует только их и линию; `M_TrophyPost` накладывает картинку на кожу (обычная глубина тела, поэтому трава впереди остается впереди)).

## лагерь
`ADinoCamp`, +X смотрит на озеро. План в метрах на вершине `DinoCamp.cpp` (`DinoCampPlan`). Куски оседают на земле следами на старте и еще раз после 0,7 с.
Актеры с тегом `Examine`: Журнал, огонь. `WakeSpot()`, `TitleView/FireView/BookView/OpeningView`, `SetFire(0..1)`; Огонь следует за светом дня сам по себе.
Модели: `Scripts/camp/props.py` (Тяжелые вещи, ерунда), `Scripts/camp/cloth.py` (палатка, кровать: Blender cloth), `Scripts/camp/drape.py` (пиджак над столом: собственная ткань в numpy, 2 мин), `Scripts/camp/textures.py` (Astra Фотографии -> C, N, ORM; Все 15 из них сделаны на реальных фотографиях, `logends` один диск, вырезанный из листа, затем `Scripts/ue/camp_build.py`. Look-dev без Unreal: `bash Scripts/camp/pv.sh '<json>'` (Циклы или в считанные секунды без слота `python Scripts/camp/splat.py out.png '<json>'` (numpy, показывает отверстия и неправильные стороны, как игра).
Янтарь — это настоящая яркость в гнидах (`Embers` 80-170 в `SL` из camp_build.py): Невидимый днем, светящийся ночью. `camp_build.py` кончается с `save_dirty()`: `matlib` не замечает, когда другой редактор или запущенная игра содержит файл актива, и сейв бесшумно выходит из строя.
Вертексный цвет: r = сажа и грязь, g = случайный на кусок, b = янтарное свечение, a = мх или изношенный край.

## отдыхать
Час, погода, сезон на одной панели, затем камера садится у огня и `UNatureSubsystem::StartTimelapse(..., 14 s)` бежит в поле зрения.

## Тесты без рук
`-UiScript="title;wait 3;shot Work/ui/title.png;key Down;key Enter;wait 1;shot Work/ui/x.png;quit"` (or `@file`, Один шаг за линию: `cam x,y,z,tx,ty,tz,fov` (Бесплатная камера в лагерных метрах), `hour h, weather 0-4, season 0-3, hurt` (Смерть и пробуждение), `title, open <settings|controls|pause|journal|rest|loading>, back, start [opening], page n, fill <species 0-6>, examine, rest h,w,s, note, prompt <key>, hint <id>, wind, ammo n, keys, key <UE key>, click x,y, hover x,y, lang en|ru, exec <console>, wait s, shot file, quit`.
`-UiTrophies=N` заполняет первые N-страницы значениями выборки (никогда не сохраняется)). `-Lang=en`. Варианты хранятся в `Saved/dino_options.json`.

## Нужны в файлах других
- `Config/DefaultGame.ini`: `+DirectoriesToAlwaysCook=(Path="/Game/UI")` и `(Path="/Game/Camp")` (Все активы загружаются по имени).
