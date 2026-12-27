> Архивная заметка. Машинный перевод для чтения. Сверяйте термины и команды с [оригиналом](sky_light.md).

# Небо, свет, погода, экспозиция, пост (UE 5.8.2)

Читайте только из установленного источника; здесь ничего не было собрано или профилировано. "UNVERIFIED" = оценка или оценка, измеряемые в проекте.
Префиксы пути: `R/` = Engine/Source/Runtime/Renderer/Private, `E/` = Engine/Source/Runtime/Engine, `S/` = Engine/Shaders/Private, `SCAL` = Engine/Config/BaseScalability.ini.
Уровень качества: @0 Low, @1 Medium, @2 High, @3 Epic, @Cine.

## 1.Решение

| Система | Использовать | Обсуждение Fallback |
|---|---|---|
| GI / отражения | Lumen, **Отслеживание программного обеспечения, Global SDF** (`r.Lumen.TraceMeshSDFs=0`), GI масштабируемость **Высокое (@2))** + Выбранные Epic Foliage Cvars | `r.Lumen.FinalGatherMethod=0` (Irradiance Field Gather - Средний путь, SCAL:332) |
| Sun/moon тени | Виртуальные карты теней, все Nanite, WPO разрезанный на расстояние | Нижняя плотность страниц (`ResolutionLodBiasDirectional`), затем CSM |
| MegaLights | выключено (один затененный направленный свет плюс костер; направленная поддержка отключена по умолчанию, и она нуждается) HWRT) | - |
| Небо | SkyAtmosphere + собственный `bIsSky` купол (звезды, луна) + захват неба в реальном времени | Бросай купол, давай SkyAtmosphere Нарисуй небо |
| облака | VolumetricCloud Собственный материал (таможенный узел)) | отгруженный `m_SimpleVolumetricCloud_Inst` с помощью MID |
| туман | ExponentialHeightFog (2 слоя) + объемный туман, LocalFogVolume Озерный туман | Нет объемного тумана в Низком |
| экспозиция | lux/nits везде, расширенный диапазон, гистограмма в узком окне C++ движение | `AEM_Manual` с предвзятостью = -EV |
| тон | Кино, более мягкая кривая, `BlueCorrection`/`ExpandGamut` пониженный, сортировочный в C++ | `ETonemappingMethod::StandardACES` для сравнения |
| Rain/snow | прикрепленный к камере ISM объем, WPO материал, запеченная маска для навеса | - |

Один актер (`ADinoSkyController`) Владеет всеми компонентами и имеет одну точку входа `Apply(TimeOfDay, Weather, Season)`, На каждой рамке.

Плагин не является обязательным: `CelestialVault` (Бета-версия зависит от экспериментальной `DaySequence`) только для ночных текстур. Build.cs: `Engine`, `Core`, `CoreUObject`, `RenderCore`; Модуль командной строки редактора: `UnrealEd`, `MaterialEditor`, `AssetRegistry`.

## 2. DefaultEngine.ini

```ini
[/Script/Engine.RendererSettings]
r.DynamicGlobalIlluminationMethod=1
r.ReflectionMethod=1
r.GenerateMeshDistanceFields=True
r.Lumen.TraceMeshSDFs=0
r.Shadow.Virtual.Enable=1
r.AllowStaticLighting=False
r.SkinCache.CompileShaders=True
r.AntiAliasingMethod=4
r.DefaultFeature.AutoExposure.ExtendDefaultLuminanceRange=1
r.DefaultFeature.AutoExposure.Bias=0
r.DefaultFeature.LensFlare=0
r.DefaultFeature.LocalExposure.HighlightContrastScale=0.8
r.DefaultFeature.LocalExposure.ShadowContrastScale=0.85
r.EyeAdaptation.CachedLightingPreExposure=8
r.SupportExpFogMatchesVolumetricFog=1
r.VolumetricCloud.Support=1
; only if Record uses hardware ray tracing (more shader permutations, VRAM, BLAS builds):
;r.RayTracing=1
;r.Lumen.HardwareRayTracing=0

[/Script/WindowsTargetPlatform.WindowsTargetSettings]
DefaultGraphicsRHI=DefaultGraphicsRHI_DX12
-D3D12TargetedShaderFormats=PCD3D_SM5
+D3D12TargetedShaderFormats=PCD3D_SM6
```
SM6 - это то, как настроен собственный шаблон Epic (Templates/TP_Blank/Config/DefaultEngine.ini). Код по умолчанию, что рукописный проект должен отменять: `r.Shadow.Virtual.Enable=0` (R/VirtualShadowMaps/VirtualShadowMapArray.cpp:161), `r.GenerateMeshDistanceFields=0` (E/Private/DistanceFieldAtlas.cpp:55), `r.DynamicGlobalIlluminationMethod=0` (R/IndirectLightRendering.cpp:93), `...ExtendDefaultLuminanceRange=0` (E/Private/SceneView.cpp:202), `r.DefaultFeature.AutoExposure.Bias=1.0` (:197). `r.ReflectionMethod` Дефолт 2 (:104)).

**Две линии, которые, скорее всего, будут пропущены:**
- `ExtendDefaultLuminanceRange=1`: без него Min/MaxBrightness имеют яркую яркость, ограниченную 8, и освещение в люкс-масштабе выдувается (E/Private/Scene.cpp:398ff).
- `CachedLightingPreExposure=8` (По умолчанию 4): Lumen's кэш и захват неба в реальном времени хранятся пополам вокруг этого EV. Безопасный диапазон = [значение-12, значение +8]] (R/PostProcess/PostProcessEyeAdaptation.cpp:По умолчанию 4 дает [8, 12], так что солнечно EV 15 Сцена **клипы**. 8 дает [-4, 16], который охватывает полдень до полнолуния. Двигатель печатает "Кэшированное освещение в Lumen ... «На экране будет отсечено», если его нарушат.

## 3. Уровни освещенности и экспозиция

Математика двигателей (PostProcessEyeAdaptation.cpp:590-812: адаптированное среднее значение зажимается до `0.18 * 2^EV`, экспозиция = `0.18 / average * 2^Bias`. Серая карта (18%), освещенная E-lux, попадает на середину серого цвета, когда

**EV = log2(E/pi))**, с биас = 0.

| Положение | Наземный люкс (цель)) | EV | Смотри |
|---|---|---|---|
| Чистый полдень | 100-120k | 15.0-15.2 | Закат солнца `Intensity` = 120000 (вне атмосферы)) |
| Солнце в 20-30 град | 40-50k | 13.6-14 | |
| Полдень в захолустье | 10-20k | 11.6-12.6 | |
| гроза | 1-3k | 8.3-9.9 | рендер 0,7-1 EV под |
| Под навесом, ясно | 1-3k + солнечные пятна | 8.3-9.9 | |
| Под навесом, пасмурно | 300-700 | 6.6-7.8 | |
| Солнце на горизонте | 400-800 | 7-8 | |
| Конец гражданских сумерек | ~3 | 0 | |
| Полная луна | 0.25-0.3 | -3.6 | Никогда не подвергайтесь воздействию серого: используйте EV -1.5...-2 |

Цифры Lux являются стандартными фотографическими ссылками, а не данными двигателя. `SkyAtmosphere` Умножает свет посредством пропускания (E/Private/Components/DirectionalLightComponent.cpp: `GetSunIlluminanceOnGroundPostTransmittance`), так `Intensity` является ценность **выше** Атмосфера. Уходите `SkyLight.Intensity = 1` с захватом в реальном времени: захваченное небо уже в гнидах.

**Рекомендуемый счетчик: гистограмма в окне, принадлежащем игре.**
```cpp
P.bOverride_AutoExposureMethod = 1;        P.AutoExposureMethod = AEM_Histogram;
P.bOverride_AutoExposureBias = 1;          P.AutoExposureBias = W.ArtBiasEV;      // 0 .. -1
P.bOverride_AutoExposureMinBrightness = 1; P.AutoExposureMinBrightness = EVOpen - 3.5f; // canopy floor
P.bOverride_AutoExposureMaxBrightness = 1; P.AutoExposureMaxBrightness = EVOpen + 0.5f;
P.bOverride_AutoExposureLowPercent = 1;    P.AutoExposureLowPercent = 40.f;       // engine default 10
P.bOverride_AutoExposureHighPercent = 1;   P.AutoExposureHighPercent = 85.f;      // engine default 90
P.bOverride_AutoExposureSpeedUp = 1;       P.AutoExposureSpeedUp = 2.5f;
P.bOverride_AutoExposureSpeedDown = 1;     P.AutoExposureSpeedDown = 1.2f;
```
- `EVOpen` = лог 2(E/pi) от своего собственного weather/sun Узкий пол (EVOpen-2.5) сохраняет лес похожим на лес вместо поднятого серого.
- Темный лес: не гоняйтесь за ним с экспозицией в одиночку. Используйте местную экспозицию 0.8/0.85 (диапазон 0.6-1.0 является документированным полезным, E/Classes/Engine/Scene.h:2031 г., и самое большее `LumenSkylightLeaking` 0.005-0.02 (Scene.h:1823 г., документированный как нефизический).
- `Min == Max` отключает адаптацию и ломает сразу (`ForceTarget`): Используйте это для записи.
- `AEM_Manual`: Экспозиция = 2^Bias / 2^EVcamera `AutoExposureApplyPhysicalCameraExposure=0` и предубеждения = -EV. В противном случае изменения `DepthOfFieldFstop` Для области также изменяется яркость (CalculateManualAutoExposure, PostProcessEyeAdaptation.cpp:519).
- Локальная экспозиция активна только тогда, когда контрастная шкала отличается от 1 или деталь отличается от 1 (R/PostProcess/PostProcessing.cpp:801). `Bilateral` является дефолтом; `Fusion` Отмечено экспериментальным.
- маска измерителя: `AutoExposureMeterMask` (Scene.h:1966) - мягкая текстура с центральным весом, которая падает на верхнюю треть (небо) стабилизирует лесные края.

## 4 Солнце, луна, время суток

Два подвижных `UDirectionalLightComponent`s: солнце `AtmosphereSunLightIndex=0`, Лунный индекс 1.

Факты:
- `SetIntensity` 0 удаляет свет со сцены; 0 добавляет его обратно (E/Private/Components/LightComponent.cpp:1455) Используйте его как on/off переключатель без жонглирования видимостью.
- Включается текущий индикатор-1 `SECOND_ATMOSPHERE_LIGHT_ENABLED` шейдер (R/ScenePrivate.h:2335); заголовок называет это дорогостоящей функцией для облаков. Сохраняйте интенсивность Луны 0 днем `CloudScatteredLuminanceScale` Черный цвет не позволяет ему отслеживать облака (2342)).
- `bCastShadowsOnClouds` Не учитывается индекс 1 (DirectionalLightComponent.h:184).
- Только **один** направленный свет питает объемный туман, прозрачность и воду: самый высокий `ForwardShadingPriority`, тогда ярчайший (R/LightGridInjection.cpp:1500-1520 гг. Переключите приоритет с доминирующим светом, или лунный туман станет черным.
- Держите солнце в сцене, пока оно не будет около 14 градусов ниже горизонта: оно освещает сумеречное небо. Выключите его тени ниже -0,5 градусов (`SetCastShadows(false)`), Тогда включи луну. Никогда не было и того, и другого.

```cpp
// Local solar time t (0-24), latitude Lat, declination Dec (winter -23.4, spring/autumn 0, summer +23.4). X=north, Y=east, Z=up.
static FVector DirToSun(double T, double LatDeg, double DecDeg)
{
    const double H = FMath::DegreesToRadians((T - 12.0) * 15.0), L = FMath::DegreesToRadians(LatDeg), D = FMath::DegreesToRadians(DecDeg);
    return FVector(FMath::Sin(D)*FMath::Cos(L) - FMath::Cos(D)*FMath::Cos(H)*FMath::Sin(L),
                  -FMath::Cos(D)*FMath::Sin(H),
                   FMath::Sin(D)*FMath::Sin(L) + FMath::Cos(D)*FMath::Cos(H)*FMath::Cos(L)).GetSafeNormal();
}
// light forward points away from the sun:
Sun->SetWorldRotation((-DirToSun(T, 46.0, Dec)).Rotation());
```
(Альтернатива: plugin SunPosition, `USunPositionFunctionLibrary::GetSunPosition`, Plugins/Runtime/SunPosition/.../SunPosition.h:54, не требуется.)
Луна: та же функция с углом смещения в час (полная луна = T+12, отклонение отрицается). Интенсивность 0,25-0,3 люкса вне атмосферы, `SetUseTemperature(true)` с ~4100 К физически прав; синий ночной вид относится к классификации. Для читаемого геймплея поднимите лунный люкс до 1-2, а не поднимайте экспозицию (UNVERIFIED выбор искусства).

Делай **не** согревайте солнце вручную: атмосфера покраснеет. Оставьте светлый цвет белым, температуру отключите. `LightSourceAngle` 0,5357 ясно; под тонким облаком расширяет его (2-5) для более мягких теней.

Молния: 2-4 импульса свыше ~0,4 с, каждый 30-80 мс с экспоненциальным распадом. На импульс: (1) излучающий облачный материал вокруг удара (собственный параметр, вектор) `FlashPosRadius`, скалярный `FlashNits`); (2) третий короткоживущий направленный свет с **нет** Атмосферный флаг (`bAtmosphereSunLight` по умолчанию верно: выключите его), 5-20k люкс, отбрасывайте тени только для пульса героя, так как новое направление тени означает полный VSM перерисовка; (3) удерживайте окно экспозиции неподвижно во время вспышки. `r.VolumetricCloud.EnableLocalLightsSampling` (по умолчанию 0) освещает облака локальными огнями, но имеет маркировку experimental/expensive: Только рекорды.

## 5. Виртуальные карты теней

- **Любое изменение направления света делает недействительным весь клипмап**: Ключ кэша представляет собой точное сравнение `LightDirection` (VirtualShadowMapCacheManager.h:135; Обновление в .cpp ~:362. Постоянно движущийся свет автоматически использует некэшированный путь. Свет, который движется «иногда», получает чередующиеся дешевые и дорогие кадры; комментарий двигателя там рекомендует `r.Shadow.Virtual.Cache.ForceInvalidateDirectional=1` для согласованной стоимости.
  - Бюджетные рамки **нетронутый**. Профиль с `ForceInvalidateDirectional 1`.
  - Если игровые часы медленные (в реальном времени или до ~x4), нажмите на солнце на 0,1 градуса и примите редкий скачок; если часы быстрые или с истекающим временем, перемещайте их каждый кадр.
- Ветер: каждый WPO экземпляр лишает законной силы его страницы. Набор всех компонентов растительности: `SetWorldPositionOffsetDisableDistance(cm)` (StaticMeshComponent.h:489): трава 2500-3500, кусты 5000, деревья 12000-15000 `r.Shadow.Virtual.Clipmap.WPODisableDistance=1`, анимированный для `LodBias` (по умолчанию 3) дополнительные уровни клипов; используйте 2 в Play `ShadowCacheInvalidationBehavior = EShadowCacheInvalidationBehavior::Rigid` (E/Public/SceneTypes.h:222 Подавление WPO недействительность; тень затем отстает, невидимая в травяном масштабе.
- Уровни Clipmap составляют 2^(n+1) см радиуса: FirstLevel 6 (1,3 м) до LastLevel 22 (84 км). Диапазон не проблема; подсчет страниц. Нет необходимости в дальних каскадах.
- Пакет страниц: SCAL 2048 @2, 4096 @3, 8192 @Cine. Страница 128x128x32 бит = 64 KB, 4096 страниц — это около 256 страниц MB Если показатель превышает 85%, разрешение падает само по себе (`DynamicRes.MaxPagePoolLoadFactor`).
- **Тень дистанционного поля здесь избыточна**: с VSM и направленный свет, DF тени проскальзывать Nanite сетка (R/DistanceFieldShadowing.cpp:654, потому что VSM Полный ассортимент. Набор `bUseRayTracedDistanceFieldShadows=false` на обоих светильниках, если все Nanite. Держите сами поля расстояния сетки: Lumen Программное обеспечение для отслеживания требует их.
- Грубые страницы для fog/translucency: `FirstCoarseLevel=15`; опускание до 14 точечных валов рядом с камерой при стоимости страницы.
- Держите всю листву Nanite; Несколько не--Nanite Кожаные динозавры должны быть доступными (UNVERIFIED).
- 5,8 баллов, экспериментальный: `r.Shadow.Virtual.DynamicRes.TimeBudgetMs` (бюджетное время), `r.Shadow.Virtual.PrefilteredDistant` (needs `.ProjectEnable`, только для чтения).

Контактные тени: `ContactShadowLength` 0,02-0,03 экранное пространство на солнце (по умолчанию 0)), `ContactShadowNonCastingIntensity`=0. Восстановление needle/grass Заземление потеряно для разрешения страницы. `r.ContactShadows.Standalone.Method=1` метод Бенда (по умолчанию 0, стохастик). Они темнеют листву: если листья испортятся, установите `bCastContactShadow=false` компоненты травы.

## 6. Lumen с плотным Nanite лес

- HWRT Предупреждение от Epic в помощь cvar: "значительные затраты на обновление сцены для сцен с более чем 100 000 экземпляров" (R/Lumen/LumenHardwareRayTracingCommon.cpp:17). По умолчанию это прослеживается Nanite сетки с откидным верхом (`r.RayTracing.Nanite.Mode=0`), поэтому листья не соответствуют растровой геометрии; маскированные листья также нуждаются в затенении с любым ударом (стоимость) UNVERIFIED). Так HWRT В лучшем случае для записи.
- Стоимость отслеживания деталей (mesh SDF) растет с перекрывающимися экземплярами (tooltip), E/Classes/Engine/RendererSettings.h:268: лес - это худший случай. Глобальное отслеживание - это. Масштабируемость @2 уже запрещает это (`TraceMeshSDFs.Allow=0`), @3 позволяет это, поэтому настройка проекта остается 0.
- Что GI @2 проигрывает @3 и стоит восстанавливать для листвы: `TwoSidedFoliageBackfaceDiffuse` 0>1 (свет сквозь листья)), `ShortRangeAO.DownsampleFactor` 2->1, `ShortRangeAO.BentNormal` 0->1 (спекулярная окклюзия). Что оставить на @2: зонд `DownsampleFactor=32`, сияющий кэш 16/100, `IrradianceFormat=1`, `StochasticInterpolation=1`.
- `ShortRangeAO.FoliageOcclusionStrength` 0,7 - это по умолчанию для пикселей листвы; 0,8-0,9 дает более глубокий подрост, выше которого папоротники становятся черными.
- Закрытие под пологом происходит от Глобального SDF. Сетки оползней должны генерировать поле расстояния как двухстороннее (статическая настройка сборки сетки) `bGenerateDistanceFieldAsIfTwoSided`) Короны становятся частично прозрачными, а не твердыми; короны, которые все еще слишком много блокируют: `bAffectDistanceFieldLighting=false` на листовой составляющей, ствол держит его. Трава: дистанционное поле освещения **и** динамический косвенный.
- Ожидайте плохое покрытие поверхности кэша листьев, поэтому цвет отскока вблизи коронок приблизителен (UNVERIFIED Для наших сеток; проверьте с `r.Lumen.Visualize`).
- `LumenSceneViewDistance`/`LumenMaxTraceDistance` по умолчанию 20000 см (200 м). Для долин установлены виды 40000/60000; Следы экрана покрывают все остальное. Далекие склоны получают простой свет неба.
- Молния и быстрые часы отстают: поднятие `LumenSceneLightingUpdateSpeed` и `LumenFinalGatherLightingUpdateSpeed` 2-4 только после этого.
- Размышления: @2 следы при полуразрешении и листва только ниже шероховатости 0.2. Вода зеркальная и нуждается `DownsampleFactor=1` в рекорд.

## 7. Атмосфера, туман, туман, валы

**SkyAtmosphere**: По умолчанию это Земля. Погодный контроль `SetMieScatteringScale` (0,003996 ясно; 0,01-0,02 дымка), `SetMieAnisotropy` 0.8, `SetHeightFogContribution`, `SetAerialPespectiveViewDistanceScale` (sic, орфография как в источнике: 1.5-2.5 заставляет горы отступать на карте шириной в несколько километров (`r.SkyAtmosphere.StateVersioning=1`).

**ExponentialHeightFog единицы**: пропускная способность = 2^(-FogDensity/1000 * см) на исходной высоте (S/HeightFogCommon.ush:394, R/SceneCore.cpp:404).

| FogDensity | Полурасстояние | видимость (2)%) |
|---|---|---|
| 0.002 | 5 км | 28 км, чисто |
| 0.01 | 1 км | 5,6 км, влажный |
| 0,02 (по умолчанию)) | 500 m | 2,8 км |
| 0.05 | 200 m | 1,1 км, туман |
| 0.1 | 100 m | 560 м, плотный |

- Уровень 1: воздух, плотность 0,001-0,004, `FogHeightFalloff` 0,05-0.1 Слой 2: слой долины `SetSecondFogData({Density, Falloff, HeightOffset})`, падение 0,5-1,5, смещение относительно уровня озера актера Z = (E/Public/Rendering/ExponentialHeightFogData.h).
- Цвет: уходить `FogInscatteringLuminance` и `DirectionalInscatteringLuminance` **черный** (Выбранный вручную цвет тумана является основным источником молочного «нереального» вида и неправильный ночью.
- объемный: `SetVolumetricFog(true)`, `SetVolumetricFogDistance(9000-15000)` (По умолчанию 6000), `SetVolumetricFogScatteringDistribution(0.6-0.75)` (по умолчанию 0,2; выше = свечение к солнцу, видимые валы, альбедо (240 244 250)), `SetVolumetricFogExtinctionScale` 1-3. Валам нужна плотность, а не интенсивность.
- Качество: сетка 16 px x 64 на @2, 8 x 128 на @3, 4 x 128 @Cine: 8/96 Разумная середина с 67% экрана. `r.VolumetricFog.HistoryWeight` 0,9 -> 0,95 для более спокойных валов, 0,8, если туман мазет позади движущихся динозавров. `r.VolumetricFog.Filtering.Quality` 1 (бикубик) скрывает клетки.
- Облачная тень уже входит в объемный туман, когда свет отбрасывает облачные тени (R/VolumetricFog.cpp:1668) Функция света не требуется.
- Скриншоты Space Shafts (`SetEnableLightShaftBloom`): выключать или `BloomScale` <= 0,05; это аркадный вид.
- Скриншоты игры Space Scattering, `bEnableFSSS` (экспериментальный, по умолчанию выключен: размывает сцену в тумане, настоящий фотографический сигнал `MarkRenderStateDirty()`. Активно только тогда, когда `r.Fog.SeparateComposition` @2 эффект сила 0, @3 это -1. Попробуйте это для тумана погода и рекорд.

**LocalFogVolume (озеро туман)**: `ULocalFogVolumeComponent`, Сфера в 500 см шкалы компонентов (GetBaseVolumeSize, LocalFogVolumeComponent.h:74. Шкала должна быть однородной. Для озера 6-15 объемов, шкала 20-60, `RadialFogExtinction` 0.1-0.3, `HeightFogExtinction` 0.5-1.5, `HeightFogFalloff` ~1000-3000, центр чуть ниже уровня воды, `FogPhaseG` 0.5 Они начинаются в 10 метрах от камеры (`r.LocalFogVolume.GlobalStartDistance=1000`), max 32 на плитку, вокселизируются в объемный туман и не влияют на прозрачность по умолчанию.

## 8. Объемные облака

Компоненты по умолчанию: дно 5 км, высота 10 км, материал `/Engine/EngineSky/VolumetricClouds/m_SimpleVolumetricCloud_Inst`. Для горной погоды: дно 2-2,5 км (выше вершин), высота 3-5 км.

**Материальный контракт** (S/VolumetricCloud.usf:108-156): домен `MD_Volume`, смесь `BLEND_Additive` (Все остальное — это ошибка компиляции, E/Private/Materials/MaterialShared.cpp:6398), **DefaultLit** (Unlit: нулевое вымирание), `bUsedWithVolumetricCloud=true`.
- Подповерхностный цвет = **Вымирание, на метр** (dt - в метрах, :713). Ядро кумуля 0,04-0,08; страт 0,01-0,03.
- Базовый цвет = альбедо, Эмиссивный = яркость, Затмение окружающей среды = затмение неба.
- `UMaterialExpressionVolumetricAdvancedMaterialOutput`: фазовые, многосекторные октавы, наземный вклад, `ConservativeDensity` (X<=0 пропускает весь материал; это основная оптимизация).
- **Ловушка фазового знака**: Наконечник инструмента говорит, что вперед - g<0 (VolumetricCloud.usf:332 с примесью ParticipatingMediaCommon.ush:91) дает яркую долю к солнцу для **g>0**. Используйте G=0.6, G2=-0.2, смесь 0.4.
- `bRayMarchVolumeShadow=false` использует облачную карту тени вместо вторичного марша: намного дешевле, мелочь с земли, потребности `bCastCloudShadows`. Играй фальшиво, записывай правду.
- `UMaterialExpressionCloudSampleAttribute` Производитель: Altitude, AltitudeInLayer, NormAltitudeInLayer, ShadowSampleDistance (cm).
- Использовать WorldPosition с `WPT_Default` (or CameraRelative). The "NoOffsets" Варианты не заполняются для облаков (S/VolumetricCloudMaterialPixelCommon.ush:53).
- Ветер прогоняет а C++ `WindOffset` параметр, а не узел времени, поэтому записи детерминированы.

Шумовые активы в `/Engine/EngineSky/VolumetricClouds/`: `VT_PerlinWorley_Balanced` (volume, HDR), `T_VolumeNoiseShape128`, `T_VolumeNoiseErosion32` (объемов, несмотря на T_ prefix), `CloudWeatherTexture`, `T_CloudPattern`, `T_CloudMask`, `VT_Lightning`. Планировка канала UNVERIFIED: Посмотреть их или создать собственный шум.

```cpp
// Editor commandlet. Link MaterialEditor + UnrealEd.
#include "MaterialEditingLibrary.h"
#include "Materials/Material.h"
#include "Materials/MaterialExpressionCustom.h"
#include "Materials/MaterialExpressionWorldPosition.h"
#include "Materials/MaterialExpressionCloudLayer.h"
#include "Materials/MaterialExpressionScalarParameter.h"
#include "Materials/MaterialExpressionVectorParameter.h"
#include "Materials/MaterialExpressionTextureObjectParameter.h"
#include "Materials/MaterialExpressionVolumetricAdvancedMaterialOutput.h"
#include "Engine/VolumeTexture.h"

static void BuildCloudMaterial(UMaterial* M)   // M = new asset created by the commandlet
{
    using L = UMaterialEditingLibrary;
    M->MaterialDomain = MD_Volume;  M->BlendMode = BLEND_Additive;  M->bUsedWithVolumetricCloud = true;

    auto* WP   = CastChecked<UMaterialExpressionWorldPosition>(L::CreateMaterialExpression(M, UMaterialExpressionWorldPosition::StaticClass()));
    auto* Attr = L::CreateMaterialExpression(M, UMaterialExpressionCloudSampleAttribute::StaticClass());
    auto* Tex  = CastChecked<UMaterialExpressionTextureObjectParameter>(L::CreateMaterialExpression(M, UMaterialExpressionTextureObjectParameter::StaticClass()));
    Tex->ParameterName = "Noise";
    Tex->Texture = LoadObject<UTexture>(nullptr, TEXT("/Engine/EngineSky/VolumetricClouds/VT_PerlinWorley_Balanced.VT_PerlinWorley_Balanced"));
    Tex->SamplerType = SAMPLERTYPE_LinearColor;

    auto Scalar = [&](FName N, float V){ auto* P = CastChecked<UMaterialExpressionScalarParameter>(L::CreateMaterialExpression(M, UMaterialExpressionScalarParameter::StaticClass())); P->ParameterName = N; P->DefaultValue = V; return P; };
    auto* Cover = Scalar("Coverage", 0.45f);  auto* Dens = Scalar("Density", 0.05f);  auto* Type = Scalar("CloudType", 0.5f);
    auto* Wind = CastChecked<UMaterialExpressionVectorParameter>(L::CreateMaterialExpression(M, UMaterialExpressionVectorParameter::StaticClass()));
    Wind->ParameterName = "WindOffsetKm";  Wind->DefaultValue = FLinearColor(0,0,0,0);

    auto MakeCustom = [&](const TCHAR* Code, bool bFull) {
        auto* C = CastChecked<UMaterialExpressionCustom>(L::CreateMaterialExpression(M, UMaterialExpressionCustom::StaticClass()));
        C->OutputType = CMOT_Float1;  C->Code = Code;  C->Inputs.Reset();
        auto In = [&](FName N, UMaterialExpression* E, int32 Out = 0){ FCustomInput I; I.InputName = N; I.Input.Connect(Out, E); C->Inputs.Add(I); };
        In("P", WP); In("H", Attr, 2); In("Noise", Tex); In("Cov", Cover); In("Type", Type); In("Wind", Wind);
        if (bFull) In("Dens", Dens);
        return C; };

    // P arrives as float3 in cm (HLSLMaterialTranslator.cpp:14184). Sampler name = input name + "Sampler".
    const TCHAR* Shape = TEXT(
        "float3 k = P*1e-5 + Wind.xyz;\n"                                     // km
        "float w = Texture3DSampleLevel(Noise, NoiseSampler, float3(k.xy/22.0, 0.37), 0).r;\n"
        "float top = lerp(0.25, 0.95, Type);\n"                               // stratus .. cumulus
        "float prof = saturate(H/0.08) * saturate((top-H)/max(top*0.6,0.05));\n"
        "return saturate((w - (1.0-Cov)) / max(Cov,0.05)) * prof;");
    const TCHAR* Full = TEXT(
        "float3 k = P*1e-5 + Wind.xyz;\n"
        "float w = Texture3DSampleLevel(Noise, NoiseSampler, float3(k.xy/22.0, 0.37), 0).r;\n"
        "float top = lerp(0.25, 0.95, Type);\n"
        "float prof = saturate(H/0.08) * saturate((top-H)/max(top*0.6,0.05));\n"
        "float s = saturate((w - (1.0-Cov)) / max(Cov,0.05)) * prof;\n"
        "if (s <= 0.001) return 0;\n"
        "float b = Texture3DSampleLevel(Noise, NoiseSampler, k/3.1, 0).r;\n"
        "float d = Texture3DSampleLevel(Noise, NoiseSampler, k/0.71, 0).r;\n"
        "s = saturate((s - (1.0-b)*0.45) / 0.55);\n"
        "s = saturate((s - (1.0-d)*0.22*(1.0-s)) / 0.78);\n"
        "return s * Dens;");
    auto* CShape = MakeCustom(Shape, false);
    auto* CFull  = MakeCustom(Full, true);
    auto* Alb = Scalar("Albedo", 0.98f);

    L::ConnectMaterialProperty(CFull, "", MP_SubsurfaceColor);   // extinction, 1/m
    L::ConnectMaterialProperty(Alb,   "", MP_BaseColor);

    auto* Adv = CastChecked<UMaterialExpressionVolumetricAdvancedMaterialOutput>(L::CreateMaterialExpression(M, UMaterialExpressionVolumetricAdvancedMaterialOutput::StaticClass()));
    Adv->ConstPhaseG = 0.6f; Adv->ConstPhaseG2 = -0.2f; Adv->ConstPhaseBlend = 0.4f;
    Adv->MultiScatteringApproximationOctaveCount = 1;
    Adv->ConstMultiScatteringContribution = 0.6f; Adv->ConstMultiScatteringOcclusion = 0.35f; Adv->ConstMultiScatteringEccentricity = 0.5f;
    Adv->bGrayScaleMaterial = true; Adv->bRayMarchVolumeShadow = false; Adv->bGroundContribution = false;
    Adv->ConservativeDensity.Connect(0, CShape);
    L::RecompileMaterial(M);
}
```
Поплавок1 в `ConservativeDensity` Хорошо: компиляция() форс-кастингов для плавания4 (MaterialExpressions.cpp ~:21425). UNVERIFIED: Выбор канала шума и пороги (настройка на глаз); рецепт не составлен: MID -> `Cloud->SetMaterial(MID)` Один раз, потом только `SetScalarParameterValue`. Не звоните `SetMaterial` или каждый из них, или каждый из его обитателей.

Ярлык: имена параметров, найденные в отгруженном материале, включают `Cloud_GlobalCoverage`, `Cloud_GlobalDensity`, `Cloud_AlbedoColor`, `CloudWind`, `StormClouds`, `Storm_LightningColor`, `Layout_CloudGlobalScale` (types UNVERIFIED; свалка `GetAllScalarParameterInfo`).

**Стоимость ручек**: Облачный квар не входит BaseScalability, Так что поставьте себя.
- `r.VolumetricRenderTarget.Mode`: 0 (по умолчанию) четверть res трасса, половина res реконструкция; 1 половина res трассы; 2 четверть трасса, полная реконструкация, не может пересекаться непрозрачные сетки: **Не используйте горы в облаке**; 3 Полный Res Cinematic.
- Просмотр образцов = 96 x `ViewSampleCountScale` (колпачок 768, образцы теней = 10 x `ShadowViewSampleCountScale` (крышка 80) (VolumetricCloudComponent.h:235, VolumetricCloudRendering.cpp:1773). Играть 0.6-0.8, Запись 2-3.
- `TracingMaxDistance` 50 км - 35 игр; `TracingMaxDistanceMode`=DistanceFromCloudLayerEntryPoint является дефолтом.

**Облачные тени на местности**: `bCastCloudShadows=true` На солнце (по умолчанию)), `CloudShadowExtent` 150 км -> **10-15 км**, 512 базовая карта составляет около 600 м на тексель. `CloudShadowMapResolutionScale` 2, `r.VolumetricCloud.ShadowMap.SnapLength` 20 км -> 1-2 с `SnapToPixelGrid=1`. Эти свойства не имеют сеттеров: напишите их перед регистрацией или звоните `MarkRenderStateDirty()`. Lumen'Поверхностный кэш также читает их (`r.LumenScene.DirectLighting.CloudTransmittance=1`).
`SkyLight.bCloudAmbientOcclusion=true`, степень 15 для более темной земли под штормовыми ячейками.

**пасмурная энергия**: Тень облака удаляет солнце, но приближение октавы возвращает слишком мало света под толстым облаком `SkyLight->SetIntensity(1.0-1.8)` заданная погода, пока измеренный наземный свет не совпадет с разделом 3.

## 9. Захват небесного света

`SetMobility(Movable)` **перед** Регистрация (строительный дефолт является стационарным)), `bRealTimeCapture=true`, `CubemapResolution=128` (Нарезка времени на: 12 состояний, с небом и облаком, каждое из которых распространяется по лицам (`TimeSlice.SkyCloudCubeFacePerFrame=2` дает по 3 кадра каждый, поэтому полное обновление занимает около 16 кадров (ReflectionEnvironmentRealTimeCapture.cpp:1302-1364. Облака захватываются при половине оборотов. Хорошо при 60 кадрах в секунду; для временного интервала Запись установлена `TimeSlice=0`, В противном случае лица приходят с разных позиций солнца.
Нижнее полушарие: `bLowerHemisphereIsBlack=true` + `SetLowerHemisphereColor` ближний отскок земли; бело-белый в снежный сезон.
Снег, дождь ISM Небо над головой (небо над головой) `bVisibleInRealTimeSkyCaptures` умышленно (купол да, дождь нет)).

## 10. Ночное небо

Сетка с а `bIsSky` Материал заменяет пиксели неба SkyAtmosphere (SkyAtmosphereRendering.cpp:2214), так что материал купола должен выводить все:
`Emissive = SkyAtmosphereViewLuminance + SkyAtmosphereLightDiskLuminance(0) + (Stars + MilkyWay + MoonTexture) * Transmittance * NightFade`.
Материал: Поверхность, Несвет, Непрозрачность, Двусторонний, `bIsSky=true`; сетка `/Engine/EngineSky/SM_SkySphere` Выброшенный за пределы карты, `CastShadow=false`, Нет поля расстояния, нет трассировки лучей, следует за камерой.
- Световой диск не рисуется в захватах по дизайну (MaterialTemplate.ush:2348), и `DiskAngularDiameterOverride` Изменяет размер видимого диска независимо от мягкости тени.
- Звезды: процедурные в пользовательском узле (клетки кубического лица, одна звезда на клетку, величина по силовому закону), вращающиеся под сидерическим углом. Пиковые гниды должны быть крошечными: небо ночью EV ~0,001-0,01; звезды 0,02-0,5 выглядят правильно (UNVERIFIED).
- `/CelestialVault/Textures/T_MilkyWay` (equirect), `T_Moon_EquirectangularHalf` и `_N`, звездный каталог `DT_HYGCatalog_10K` (row `FCelestialStarInputData`: RA часы, DEC Магнитуда, магнитуда, ColorIndex). Хорошие реальные данные; включение плагина перетаскивает в экспериментальном режиме DaySequence. Альтернатива: собственный Млечный Путь и лунные текстуры.
- Ниже облака: облака, композитные над куполом самостоятельно.

## 11. Пост-процесс, вдали от "Нереального взгляда""

Причины: высококонтрастный кинематографический палец, который сокрушает тени, насыщенные блики через `ExpandGamut=1`, `BlueCorrection=0.6`, цветение 0.675, виньетка 0.4, цветной туман, компенсация экспозиции +1.

Кривая пленки, оцениваемая S/TonemapCommon.ush:110-222 (вывод RGB 0-255 при остановках вокруг среднего серого)):

| Slope/Toe/Shoulder/Black/White | -5 | -4 | -3 | -2 | -1 | 0 | +1 | +2 | +3 | +4 |
|---|---|---|---|---|---|---|---|---|---|---|
| по умолчанию .88/.55/.26/0/.04 | 2 | 7 | 19 | 40 | 72 | 118 | 170 | 209 | 232 | 245 |
| **A .80/.50/.30/0/.04** | 6 | 15 | 29 | 49 | 79 | 118 | 163 | 201 | 226 | 241 |
| B .76/.45/.33/0/.04 | 11 | 21 | 36 | 56 | 83 | 118 | 158 | 196 | 222 | 239 |

Начните с A (день), B для fog/overcast. Средний серый не двигается, поэтому значения экспозиции остаются действительными.

```cpp
FPostProcessSettings& P = Post->Settings;      // UPostProcessComponent, bUnbound = true; plain struct, safe to edit each frame
#define PP(Name, V) P.bOverride_##Name = 1; P.Name = V
PP(FilmSlope, .80f); PP(FilmToe, .50f); PP(FilmShoulder, .30f); PP(FilmBlackClip, 0.f); PP(FilmWhiteClip, .04f);
PP(BlueCorrection, .3f); PP(ExpandGamut, .2f);
PP(ColorSaturation, FVector4(.92,.92,.92,1)); PP(ColorContrast, FVector4(1,1,1,1));
PP(BloomIntensity, .25f); PP(BloomThreshold, -1.f);
PP(LensFlareIntensity, 0.f); PP(SceneFringeIntensity, 0.f); PP(VignetteIntensity, .15f); PP(FilmGrainIntensity, .08f);
PP(LocalExposureHighlightContrastScale, .8f); PP(LocalExposureShadowContrastScale, .85f);
PP(LumenSceneViewDistance, 40000.f); PP(LumenMaxTraceDistance, 60000.f);
PP(MotionBlurAmount, .35f); PP(MotionBlurMax, 3.f); PP(MotionBlurTargetFPS, 0);
#undef PP
```
- Баланс белого: `WhiteTemp` 6500 нейтральных. 5800-6200 холодных snow/overcast, 7000 согревает осень. Зелень: тянет насыщение полутонов через `ColorSaturationMidtones` (G 0,85. Нереальные зеленые плюс GI быстро идите неоновым; сначала почините альбедо листьев.
- `TonemappingMethod` = `ETonemappingMethod::StandardACES` Игнорирование настроек Film* (Scene.h:74).
- Блум: `BM_FFT` Только в записи (слишком дорого для игр)", Scene.h:55).
- `MotionBlurTargetFPS` по умолчанию 30 преувеличивает размытие при 60 fps; 0 следует фактической частоте кадров (Scene.h:2406). `MotionBlurAmount` 0.5 - это затвор на 180 градусов (UNVERIFIED эквивалентность: 0,35 Play, 0,5 Record.

## 12. TSR

- выход 1440p, `r.ScreenPercentage` 67 (1715x965) в качестве начала; 58 - пол для игл.
- `r.TSR.History.ScreenPercentage` 100 in Play, 200 in Record (то есть @2 vs @3)).
- **5.8 имеет специфический пропуск для листвы**: `r.TSR.ThinGeometryDetection=1` (по умолчанию 0; авто-на только с установкой проекта `r.Nanite.Foliage`), TemporalSuperResolution.cpp:332. Это расслабляет историю отторжения на частично покрытой листвой: меньше сверкающих веток, немного больше призраков: `r.TSR.Visualize 15`. Если появляются тропы, ниже `Coverage.MaxRelaxationWeight` (0.037).
- `r.TSR.ShadingRejection.Flickering=1` Сохраняет спокойствие игл, но текст справки предупреждает, что неправильные векторы движения делают его призраком WPO Должна написать скорость: `r.Velocity.EnableVertexDeformation=2` (По умолчанию) Хорошо.
- Птицы, дождь: дождь идет `MTP_AfterDOF` или `AfterMotionBlur` транслютенция такова TSR не мазать его `TemporalResponsiveness` Материальная продукция существует (экспериментальная), но нуждается `r.Velocity.TemporalResponsiveness.Supported=1`, только для чтения.
- `r.Tonemapper.Sharpen` 0.3-0.5 при 67%.

Глубина поля (`r.DepthOfFieldQuality` 2 Play, 4 Record: активен, когда `DepthOfFieldFocalDistance>0`.
- Сфера охвата: фокусное расстояние = сглаженный диапазон до цели, `DepthOfFieldFstop` 4-5.6, `DepthOfFieldSensorWidth` 36. хип: DOF выключено (фокальное расстояние 0). Запомните ловушку ручного воздействия выше.
- Витрина: 36-миллиметровый сенсор, f/2.8-4 узкий FOV (8-15 град = 150-280 мм), `DepthOfFieldBladeCount` 9.
- Листья и замаскированные края ломаются DOF на низком уровне `r.DOF.Gather.RingCount`; Рекорд 5.

## 13. Дождь и снег без Ниагары

Один `UInstancedStaticMeshComponent` Сетка: один квадроцикл (дождь) или маленький квадрокоптер (снег). 6-10к случайный дождь, 8-12к снег, случайные преобразования внутри коробки 24x24x16 м, один звонок, нет CPU update.

Вертексная логика (Custom node into World Position Offset)), `C` = Снятое положение камеры из MPC, `Box` = размер, `T` = Игровые часы Rain Watch:
```hlsl
// I = instance pivot (PerInstance position), V = fall velocity cm/s (wind + gravity), Seed = per instance random
float3 p = I + V * (T * (0.85 + 0.3*Seed));
float3 q = frac((p - C)/Box + 0.5) - 0.5;       // wrap around the camera
float3 centre = C + q*Box;
float3 axis = normalize(V), side = normalize(cross(axis, centre - C));
return centre + side*(UV.x-0.5)*Width + axis*(UV.y-0.5)*Length - WorldPos;
```
Дождь: ширина 0,15-0,3 см, длина = |V| * 1/60 s * 0,5 (~ 7-9 см при 900) cm/s), непрозрачность 0,05-0,15. Снег: V 80-150 cm/s плюс синусовый дрейф, размер 0,4-1,2 см, камера.
- компонент: `SetBoundsScale(50)` или фиксированные границы, `CastShadow=false`, `bAffectDistanceFieldLighting=false`, `SetVisibleInRayTracing(false)`, `bVisibleInRealTimeSkyCaptures=false`. Материал: Прозрачный, `bUsedWithInstancedStaticMeshes=true`.
- Освещение: Не освещенный с излучающим = окружающие гниды от MPC (земля люкс * 0,3 / пи, плюс солнцестояние термин, самый дешевый и стабильный; или `TLM_VolumetricPerVertexNonDirectional`. Неподвижным излучающим является обычный баг: белый ночью, невидимый в полдень.
- Отстаивает в первые 60 см, поэтому капли никогда не пересекают винтовку.
- Дальний дождь: дополнительная плотность тумана (0,01-0,03) и более низкая контрастность делают большую часть работы.

**Закрытие под деревьями**: деревья помещаются кодом, поэтому испечь сверху вниз текстуру на карте сборки: R = верхняя высота навеса, G = плотность кроны (2048-4096, 1-2 м на тексель, R16G16) `centre.z < height` по плотности (оставляют 15-25% в виде капель). Та же текстура приводит к накоплению снега, влажности, сухости земли под елками и звуку дождя. Нет затрат на время выполнения. Обратная сторона: орфографика `USceneCaptureComponent2D`, `SCS_SceneDepth`, `bCaptureEveryFrame=false`, `CaptureScene()` когда игрок перемещается на 10 м. Глобальный узел поля расстояния (`DistanceToNearestSurface`) Слишком грубый для короны.

Splashes: ground material ripple normals (флипбук в пользовательском узле по ссылке) MPC `Rain`) плюс секунда ISM 500 крошечных квадроциклов, прикрепленных к высоте ландшафта.

**MPC `MPC_Env`** (one `UMaterialParameterCollection`, Используется всеми материалами, написанными с `World->GetParameterCollectionInstance(MPC)->SetScalarParameterValue(...)` (MaterialParameterCollectionInstance.h:39. Изменение значений является дешевым; добавление параметра перекомпилирует все материалы, использующие его, поэтому зафиксируйте список заранее:
`Wetness, Puddles, Rain, RainClock, SnowAmount, SnowLine(cm), Frost, SeasonPhase(0-4), LeafDrop, Wind(xyz,strength), WindClock, AmbientNits(rgb), CamPos, FlashNits`.
- Влажная: шероховатость lerp до 0,25-0,4 (листает 0,3), цвет основания x 0,55-0,75 по пористости; почва и кора темнеют больше всего, влажный гранит умеренно, оставляет мало. лужи: маска роста < лужи -> шерохотные 0,05, плоский нормальный, цвет основания х 0,4.
- динамика: `Wetness += dt*Rain/45s`, высыхает за 6-15 минут от солнца; никогда не привязывайте его непосредственно к текущему дождю.
- Снег: `saturate((N.z - lerp(0.8,0.35,Snow))*4) * (1-canopy*0.7) * saturate((Z-SnowLine)/3000 + Snow)`. Альбедо 0,8-0,85, не 1,0; шероховатость 0,75. Высокое альбедо повышает среднее: использование EV +0,7,1 по серому (Биас +0,5)).

## 14 Скелет контроллера

```cpp
USTRUCT(BlueprintType) struct FWeatherState { GENERATED_BODY()
  float Coverage=.35f, CloudDensity=.05f, CloudType=.6f, Mie=.004f, Fog1=.002f, Fog2=.0f, Mist=.0f, Rain=.0f, Snow=.0f, Wind=.3f, SkyBoost=1.f, LuxScale=1.f, ArtBiasEV=0.f; };

ADinoSkyController::ADinoSkyController()
{
  PrimaryActorTick.bCanEverTick = true; PrimaryActorTick.TickGroup = TG_PrePhysics;
  RootComponent = CreateDefaultSubobject<USceneComponent>("Root");
  Sun  = CreateDefaultSubobject<UDirectionalLightComponent>("Sun");   Moon  = CreateDefaultSubobject<UDirectionalLightComponent>("Moon");
  Sky  = CreateDefaultSubobject<USkyLightComponent>("SkyLight");      Atmo  = CreateDefaultSubobject<USkyAtmosphereComponent>("Atmo");
  Cloud= CreateDefaultSubobject<UVolumetricCloudComponent>("Cloud");  Fog   = CreateDefaultSubobject<UExponentialHeightFogComponent>("Fog");
  Post = CreateDefaultSubobject<UPostProcessComponent>("Post");
  for (USceneComponent* C : TArray<USceneComponent*>{Sun,Moon,Sky,Atmo,Cloud,Fog,Post}) C->SetupAttachment(RootComponent);
  Sun->SetMobility(EComponentMobility::Movable); Moon->SetMobility(EComponentMobility::Movable); Sky->SetMobility(EComponentMobility::Movable);

  Sun->Intensity = 120000.f;   Sun->bAtmosphereSunLight = true;  Sun->AtmosphereSunLightIndex = 0;
  Sun->bCastCloudShadows = true; Sun->CloudShadowExtent = 12.f;  Sun->CloudShadowMapResolutionScale = 2.f;
  Sun->bUseRayTracedDistanceFieldShadows = false; Sun->ContactShadowLength = 0.025f; Sun->ForwardShadingPriority = 1;
  Moon->Intensity = 0.f;       Moon->AtmosphereSunLightIndex = 1; Moon->bUseRayTracedDistanceFieldShadows = false;
  Moon->CloudScatteredLuminanceScale = FLinearColor::Black;
  Sky->bRealTimeCapture = true; Sky->bCloudAmbientOcclusion = true; Sky->CloudAmbientOcclusionExtent = 15.f;
  Cloud->LayerBottomAltitude = 2.3f; Cloud->LayerHeight = 4.f; Cloud->ViewSampleCountScale = .7f;
  Fog->bEnableVolumetricFog = true; Fog->VolumetricFogDistance = 12000.f; Fog->VolumetricFogScatteringDistribution = .7f;
  Post->bUnbound = true;
}

void ADinoSkyController::Apply(double T, const FWeatherState& W, float DecDeg)
{
  const FVector S = DirToSun(T, 46.0, DecDeg), Mo = DirToSun(T + 12.0, 46.0, -DecDeg);
  const double Alt = FMath::RadiansToDegrees(FMath::Asin(S.Z));
  Sun->SetWorldRotation((-S).Rotation());  Moon->SetWorldRotation((-Mo).Rotation());
  Sun->SetIntensity(Alt > -14.0 ? 120000.f : 0.f);
  Moon->SetIntensity(0.3f * FMath::SmoothStep(4.f, 10.f, float(-Alt)) * FMath::SmoothStep(0.f, .1f, float(Mo.Z)));
  const bool bDay = Alt > -0.5;
  Sun->SetCastShadows(bDay); Moon->SetCastShadows(!bDay);
  Sun->SetForwardShadingPriority(bDay ? 1 : 0); Moon->SetForwardShadingPriority(bDay ? 0 : 1);

  Atmo->SetMieScatteringScale(W.Mie);
  Fog->SetFogDensity(W.Fog1);  FExponentialHeightFogData F2; F2.FogDensity = W.Fog2; F2.FogHeightFalloff = .9f; F2.FogHeightOffset = 0.f; Fog->SetSecondFogData(F2);
  Sky->SetIntensity(W.SkyBoost);
  CloudMID->SetScalarParameterValue("Coverage", W.Coverage); CloudMID->SetScalarParameterValue("Density", W.CloudDensity); CloudMID->SetScalarParameterValue("CloudType", W.CloudType);

  const float Lux = GroundLux(Alt) * W.LuxScale;                 // own curve through the section 3 table
  const float EVOpen = FMath::Max(FMath::Log2(FMath::Max(Lux, .01f) / PI), -1.8f);
  // ... section 3 exposure block, section 11 grading, MPC_Env
}
```
Все сеттеры сравнивают первое и пропускают равные значения; атмосфера, облака и туманы в противном случае воссоздают рендер-прокси (`MarkRenderStateDirty`). Допустимо для одного из каждого кадра в то время как погода смешивается; круглые смешанные значения (например, до 1e-4), поэтому статическое состояние ничего не стоит. Погода смешивается: 60-180 с, туманные отстающие облака, влажность интеграции.

Погода начинается с (UNVERIFIED, Настройка против стиля/ссылки):

| | Охват | плотность | Тип | Миша | Туман1 | Туман2 | Rain/Snow | SkyBoost | LuxScale | несчастье |
|---|---|---|---|---|---|---|---|---|---|---|
| Ясно | .30 | .06 | .8 | .004 | .0015 | .00-.02 (рассвет)) | 0 | 1 | 1 | 0 |
| Разбитый | .50 | .06 | .7 | .005 | .002 | 0 | 0 | 1.1 | .6 | 0 |
| опрокидывание | .85 | .03 | .25 | .008 | .004 | .01 | 0 | 1.4 | .14 | -.2 |
| туман | .80 | .02 | .2 | .01 | .03 | .08 | 0 | 1.3 | .12 | +.2 |
| Дождь | .90 | .05 | .4 | .01 | .010 | .02 | 1 | 1.5 | .08 | -.4 |
| Шторм | .97 | .08 | .9 | .012 | .012 | .03 | 1 | 1.5 | .03 | -.8 |
| снегопад | .90 | .03 | .3 | .01 | .015 | .03 | 1 | 1.4 | .12 | +.4 |

## 15. Стол для закусок

Основная статья: Play = `sg.*` 2 с текстурой 3, эффектами 3; запись = `sg.*` Сосна (4) Тогда:

| квар | Двигатель по умолчанию / SCAL | Играть | рекорд |
|---|---|---|---|
| r.ScreenPercentage | авто | 67 | 100 |
| r.TSR.History.ScreenPercentage | 100 @2, 200 @3 | 100 | 200 |
| r.TSR.ThinGeometryDetection | 0 | 1 | 1 |
| r.Lumen.TraceMeshSDFs | 0 | 0 | 0 (1) Стабильно) |
| r.Lumen.ScreenProbeGather.DownsampleFactor | 32 @2, 16 @3, 8 Cine | 32 | 8 |
| r.Lumen.ScreenProbeGather.TwoSidedFoliageBackfaceDiffuse | 0 @2, 1 @3 | 1 | 1 |
| r.Lumen.ScreenProbeGather.ShortRangeAO.DownsampleFactor | 2 @2, 1 @3 | 1 | 1 |
| r.Lumen.ScreenProbeGather.ShortRangeAO.BentNormal | 0 @2, 1 @3 | 1 | 1 |
| r.Lumen.Reflections.DownsampleFactor | 2 @2, 1 @3 | 2 | 1 |
| r.Shadow.Virtual.MaxPhysicalPages | 2048 @2, 4096 @3, 8192 Cine | 4096 | 8192 |
| r.Shadow.Virtual.ResolutionLodBiasDirectional | 0 @2, -1.5 @3 | -0.5 | -1.5 |
| r.Shadow.Virtual.ResolutionLodBiasDirectionalMoving | 0 @2, -1.5 @3 | 0.5 | -1.5 |
| r.Shadow.Virtual.SMRT.RayCountDirectional | 8 @2/@3, 16 Cine | 6 | 16 |
| r.Shadow.Virtual.SMRT.SamplesPerRayDirectional | 4, 8 Cine | 4 | 8 |
| r.Shadow.Virtual.Clipmap.WPODisableDistance.LodBias | 3 | 2 | 4 |
| r.VolumetricFog.GridPixelSize / GridSizeZ | 16/64 @2, 8/128 @3 | 8 / 96 | 4 / 128 |
| r.VolumetricFog.HistoryWeight | 0.9 | 0.93 | 0.95 |
| r.VolumetricFog.Filtering.Quality | 0 | 1 | 2 |
| r.VolumetricRenderTarget.Mode | 0 | 0 | 3 (1) если VRAM/time) |
| r.VolumetricCloud.ViewRaySampleMaxCount | 768 | 96 | 768 |
| r.VolumetricCloud.ShadowMap.SnapLength | 20 | 1 | 1 |
| r.SkyLight.RealTimeReflectionCapture.TimeSlice | 1 | 1 | 0 |
| r.SkyAtmosphere.FastSkyLUT | 1 0 сосновый | 1 | 0 |
| r.SkyAtmosphere.AerialPerspectiveLUT.FastApplyOnOpaque | 1 0 сосновый | 1 | 0 |
| r.DepthOfFieldQuality | 2, 4 Cine | 2 | 4 |
| r.MotionBlurQuality | 3-4 | 3 | 4 |
| r.MegaLights.EnableForProject | 0 | 0 | 0 |

Применение: группы масштабируемости пишут с `ECVF_SetByScalability` (0x02), который является **ниже** чем проект ини (0x04)) (Core/Public/HAL/IConsoleManager.h:155-187). Уголок, помещенный в `[/Script/Engine.RendererSettings]` Таким образом, он больше не может быть изменен `sg.*`. Держите квары качества подальше от DefaultEngine.Ini; внесите переопределения в проект `DefaultScalability.ini` под теми же названиями разделов или от C++ после `Scalability::SetQualityLevels(...)` с `CVar->Set(V, ECVF_SetByCode)`. Cvar, заданный кодом, также игнорируется позже `sg.*` изменения, поэтому примените весь список Play или Record на каждом переключателе.

Грубый бюджет в 1440p/67%, 16,6 мс (UNVERIFIED Расщепление цели, измерение с `stat gpu`): Nanite+основание 4.5, VSM 3.0, Lumen 3.5, облака 1.0, туман 0.8, water/translucency 1.0, TSR 1.2, пост 0.8. Если больше: проба остается, то процент экрана 60, VSM смещения +0.5, масштаб выборки облака 0,5, `FinalGatherMethod=0` last.

Запись: фиксированный шаг `FApp::SetUseFixedTimeStep(true); FApp::SetFixedDeltaTime(1.0/60)` (Core/Public/Misc/App.h:662) Облака, дождь, ветер, Lumen и TSR все накапливается на кадр, поэтому разогрейте 60-120 кадров после каждого разреза и проведите все часы с игрового времени.

## Ловушки, короткий список

1. `CachedLightingPreExposure` 4 с реальным люксом: GI и небо клип в EV > 12.
2. `ExtendDefaultLuminanceRange` 0: Min/Max Что-то другое означает.
3. Смещение экспозиции по умолчанию составляет +1 EV.
4. SkyLight Стационарный по умолчанию.
5. `bAtmosphereSunLight` Это правда на **каждый** новый направленный свет; побеждает самый яркий с тем же индексом (R/RendererScene.cpp:4708. Выключите его flash/fill lights.
6. Облачная тень протяженностью 150 км дает кашу.
7. Облачный материал Unlit or not Additive: невидимый или ошибочный.
8. Знак фазы g: инструмент перевернут.
9. Fog/translucency Следуйте только одному направленному свету.
10. Каждое изменение направления движения солнца является полным VSM redraw.
11. Серый туман от обычного рассеивающего цвета; черный ночью, если луна не имеет приоритета.
12. `VolumetricRenderTarget.Mode=2` Не могут пересекать горы.
13. A `bIsSky` Купол, который опускает `SkyAtmosphereViewLuminance` Дает черное небо.
14. Уголок в DefaultEngine.ini переопределяет масштабируемость молча.
