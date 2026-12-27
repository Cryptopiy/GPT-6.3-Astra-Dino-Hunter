> Архивная заметка. Машинный перевод для чтения. Сверяйте термины и команды с [оригиналом](NATURE.md).

# Небо, свет, погода, сезоны, время (Source/DinoHunter/Nature)

`UNatureSubsystem` (Мировая подсистема, государство и правила) + `ANatureDirector` (актер с каждым светом, небом, облаком, туманом, пост-процессом и компонентом частиц).
В игровом мире режиссёр появляется сам по себе, если карта не содержит DirectionalLight или `-NoNature` Не ставьте собственные огни, туман, небо или несвязанный почтовый процесс на наружные карты.
Значения старта из командной строки: `-Hour= -Weather= -Season= -Seed=`.

## C++
```cpp
#include "Nature/NatureSubsystem.h"
UNatureSubsystem* N = UNatureSubsystem::Get(this);
N->SetHour(17.5f); N->SetWeather(EDinoWeather::Rain, 90.f /*blend s, 0 = at once and the ground is already wet*/); N->SetSeason(2.4f); N->SetSeasonType(EDinoSeason::Autumn);
N->SetWeatherMix(EDinoWeather::Rain, EDinoWeather::Clear, 0.45f);            // frozen in between: sun through the last rain (Style/06)
N->StartTimelapse(6.f, EDinoWeather::Fog, -1.f /*keep season*/, 12.f /*seconds*/, 0 /*extra days*/); N->IsTimelapse();
N->SetTimeScale(12.f);  N->SetAutoWeather(true);  N->TriggerLightning(yaw, metres);
FVector Wind = N->GetWindAt(P);          // m/s, blows TO, gust fronts travel, calmer and swirling under crowns
float   L = N->GetLightLevelAt(P);       // 0 black .. 0.12 full moon .. 0.35 dusk .. 1 day
N->GetVisibility() /*m*/, GetRainNoise(), GetWindNoise() /*0..1*/, GetBackgroundDb(P), GetTemperature() /*C*/, GetCanopy(P), GetMistAmount(), GetSurface().SnowCover, GetFlash()
N->OnLightning (at the flash), N->OnThunder (when the sound arrives, 340 m/s; Strike.Distance, .Strength, .Ground)
```
`UDinoStimulusSubsystem::WindProvider` устанавливается `GetWindAt` В начале игры.
Консоль: `dino.Hour 17.5`, `dino.Weather Storm [blend s]`, `dino.WeatherMix Rain Clear 0.45`, `dino.Season Autumn|2.4`, `dino.TimeScale 12`, `dino.Timelapse 6 Fog -1 12`, `dino.Lightning [yaw] [m]`, `dino.EV +0.5`, `dino.FxDensity 0..1`, `dino.LightningShadows 0|1`.

`dino.Stage Mist 0.6 Fog 0.0006 SunTurn 4 Warm -2900 SnowCover 0.5 Wind 0.5`: Воздух постановочной сцены (C++ `SetStage`, Работа в судоходстве: любое поле FNatureLook, SunTurn = градусы, добавленные к азимуту солнца и луны, тепло = кельвин на белом балансе (минус = синий)), SnowCover, IceCover, Мороз, влажность. Ценности заменяют те, что от погоды, до следующего звонка; `dino.Stage` Одинокое - нормальное. Спокойное озеро, которое отражает лес: `Wind 0.5 Gusts 0.1`.

## Время и сезоны
- Часы: 12 игровых секунд в секунду. Один игровой час = 5 минут, 20 минут охоты = 4 часа света, день = 2 часа; используйте костер лагеря, чтобы пропустить.
- Солнце восходит в 110 йоу, 12,4 ч в 180 йоуг (45 градус лета, 28 зимы), заходит в 250 йо. Rise/set: весна 6.25/18.55, лето 4.85/19.95, осень 6.15/18.65, зимняя зима 7.45/17.35. Луна почти полная и не спит всю ночь.
- `Spring` = 0.45, `Summer` = 1.45, `Autumn` = 2.5 (пиковый цвет)), `Winter` = 3.5 Ранняя зима, как и в Style/04 = 3.2.
- Наземное состояние следует за игровыми часами: дождь мочится за 5 игровых минут, лужи за 1-2 ч, сушка 2-8 ч, снег +0,55 в час снегопада, тает по температуре. Прыжки (смесь 0), SetSeason) Положите землю в состояние, которое погода оставляет позади.
- Одно и то же семя + один и тот же шаг с фиксированным временем = один и тотже ветер, молния, автопогода.

## Взгляд на свет (25 декабря))
- `python Scripts/nature/tour.py tour.json Work/lit/out --sb lit`: ONE Начало игры, 20 картинок в ~100 с. Каждый кадр имеет свой собственный `place` (or `pos` [m, m, m над землей] + `rot` + `fov`), `hour`, `season`, `weather` и консольные команды `cmd`.
  Принты GPU ms, процентили яркости, доля черно-белых пикселей, средний цвет оттенка на картинку и делает `sheet.png`. В игре это `-LookTour=<json>` с `-Shot -ShotEvery` (Nature/NatureTour.cpp, Не в судоходстве).
- `dino.Tune <Name> <Value>` Меняет ручку без компиляции (`dino.Tune` Одиноко = все назад. Имена в списке `NT("...", default)` призывы NatureDirector.cpp; `dino.Tune Look.Cover 0.6` Переопределяет поле FNatureLook. Когда значение правильно, запишите его в код.
- `dino.CompFlag SM_Fir df 0`: переключает поле расстояния / gi / тень группы сеток, чтобы узнать, кто блокирует свет.

## Как работает свет сейчас
- **Shade.** Две причины сделали лес черным: короны закрыты твердыми телами в лесу Lumen'поля расстояний (небо блокируется ~5) EV), Нижний предел экспозиции автомобиля составил 5 EV выше того, что измеряет лес.
  Теперь часть небесного света проходит мимо коронок (Lumen протекающий световой люк, окрашенный как свет через листья, полная прочность с 4 м, поэтому контакты остаются темными) и `Shade` = навес над камерой (nature_map, сглаженный 1,6 с) открывает диапазон экспозиции, нагревает баланс белого подобно «теневой» настройке камеры и добавляет немного насыщенности.
- **Ясное небо меняется с течением времени**: тонкое утреннее небо, куча вокруг полудня, плоские сломанные поля и цветные альтокумулы вечером (`WeatherLook(.., Hour)`). Объемные кучи = `NfxCloudColumn/Density`; Высокие облака = `NfxHighCloud`, один лист в небесном куполе освещается собственной толщиной (почти бесплатно)). `Look.Alto` 0 волокон .. 1 альтокумулус. Офлайновый предварительный просмотр листа: `Scripts/nature/cloud_proto.py`.
- **Сумерки** Это было пурпурно, потому что озоновые значения двигателя для узких спектральных линий; наши для первичных sRGB.
- **валы**: `VolumetricFogExtinctionScale` Растет под кронами и на рассвете. Действует только в районе около 140 м, расстояние остается ясным.
- **ветер и TSR**: Сборник параметров материала не имеет предыдущего кадра, поэтому все качающиеся листья имели нулевые векторы движения и размазывались `WindPhase` должен отнять у `Scripts/ue/windphase.py` (matlib, plants_lib, trees_lib do: `Scripts/ue/nature_windfix.py`.

`dino.Stage` Также известно `Warm` (kelvin), `Tint` (+ пурпурный, - зеленый; .1 много в зеленом лесу), `LumenTrace`, `LumenView` (см, 20000 - нормально. После прыжка часа или погоды (>0,35) EV) Экспозиция после 20 EV/s для 3-х с (`bHurry`), Клип не начинается с белого или черного.
Зеркало неподвижной воды: белые дыры рядом с животными - это лучи, которые проходят за ним. `r.Lumen.Reflections.HierarchicalScreenTraces.RelativeDepthThickness 20` Закрывает их (обычно .005; используется только по стилю 10: рядом трава отражается слишком далеко, когда она стоит перед водой)).
