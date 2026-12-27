> Архивная заметка. Машинный перевод для чтения. Сверяйте термины и команды с [оригиналом](water.md).

# Вода в воде UE 5.8.2 (озеро, река, ручьи, лужи, рябь, лед, брызги))

Источники гласили: только источник двигателя, ничего не запускалось и не компилировалось `C:/Program Files/Epic Games/UE_5.8/Engine/`.
Короткие имена: `SLWR` = `Source/Runtime/Renderer/Private/SingleLayerWaterRendering.cpp`, `SLWS` = `Shaders/Private/SingleLayerWaterShading.ush`, `SLWC` = `Shaders/Private/SingleLayerWaterComposite.usf`, `BPPS` = `Shaders/Private/BasePassPixelShader.usf`.
**[U]** = непроверенная (память, оценка или начальная стоимость искусства). Все остальное было замечено в источнике.

## 1.Решение

1. **Собственные статические сетки + собственная однослойная вода (SLW) материал** для озера, реки и ручьев. Высота и поток воды исходят из нашей собственной карты высоты и карты потока, которую AI, звуко- и аудиозапись также читается на CPU.
2. **Собственное рябь поле**: уравнение волн высотного поля 512x512 в RDG глобальный вычислительный шейдер, окно 20,48 м, которое следует за игроком, один `UTextureRenderTarget2D` читать по воде, местности и материалам животного происхождения.
3. **Лужи, влажный берег, едкость и дождь на суше идут в материале местности.** Нет SLW: он исчезает при рефракции, отражении и едкости в тонкой воде (раздел 3)).
4. **лед** представляет собой отдельную непрозрачную сетку, с тонким переходом через SLW `Opacity` input.
5. **брызги**: бассейн ISM Квадроциклы с баллистическими WPO База. Ниагарские системы CAN быть построенным из C++ 5.8 (раздел 10), но это API отмечен экспериментальным.
6. Не используйте воду, WaterAdvanced или WaterExtras Плагины. Обратная связь: `AWaterBodyCustom` или lake/river тела из командной строки редактора (раздел 11)).

Почему нет плагина: генерация тела защищена `GIsEditor || IsBodyDynamic()`; он добавляет пропуск для рендеринга водной информации, квадроциклы, зависимости от Landmass и Niagara; и его материалы по умолчанию трудно настроить без головы SLW Затенение, так что поверхность выглядит не лучше.

## 2.Как SLW Рендеры (отложенные, SM6))

Порядок: непрозрачный + освещение -> (камера под водой: туман, облака, подводная прозрачность) -> копия сцены colour/depth -> SLW базовый проход -> SLW Отражения и композитная -> основная глубина заменена глубиной, которая включает в себя воду -> туман -> прозрачность `DeferredShadingRenderer.cpp:3865-3910`, `SLWR:1853`.

| Факт | Где | Последствия |
|---|---|---|
| Должна быть непрозрачная или маскированная, и единственная затеняющая модель | `Engine/Private/Materials/MaterialShared.cpp:6432-6448` | Один материал на воду смотреть, не смешиваясь с DefaultLit |
| Путь наследства требует `SingleLayerWaterMaterialOutput` узел | то же самое | Ошибка компиляции без нее |
| **Nanite не поддерживает SLW** | `NaniteResources.cpp:3407` `IsSupportedShadingModel` | Постройте водяные сетки с `NaniteSettings.bEnabled = false` |
| Только CustomDepth/CustomStencil читается через `SceneTexture` | `HLSLMaterialTranslator.cpp:8163` | Использовать `UMaterialExpressionSceneDepthWithoutWater` для нижней глубины, только пиксельный шейдер |
| Никаких наклеек DBuffer SLW | `BPPS:1109` | Кровь и пена на воде проходят через рябь поля, а не наклейки |
| Исключены из сетчатых дистанционных полей и из Lumen сцена | `StaticMeshSceneProxy.cpp:340, 479` | Вода никогда не появляется в программном обеспечении Lumen следы |
| Прозрачность рисуется после воды, против глубины, которая включает воду | `DeferredShadingRenderer.cpp:3880-3886` | Погруженные полупрозрачные предметы исчезают. Рыба, сорняки и пузырьки под поверхностью должны быть непрозрачными или замаскированными |
| Свет, оцененный вперед на пиксель (солнце + световая сетка), VSM sampled) | `BPPS:1401-1485` | Солнечный блеск и фонарик работают. Многие местные огни стоят дороже воды |
| `CameraIsUnderWater` жёстко закодированный `false` | `BPPS:1698`, `SLWC:68` | Двигатель не имеет реального подводного затенения: нам нужен почтовый процесс (раздел 9)) |

### Вводимые данные

`UMaterialExpressionSingleLayerWaterMaterialOutput` (`Engine/Public/Materials/MaterialExpressionSingleLayerWaterMaterialOutput.h`): `ScatteringCoefficients`, `AbsorptionCoefficients` (**единица 1/cm**), `PhaseG` [-1,1], `ColorScaleBehindWater` (По умолчанию 1).

Используемые контакты главных узлов: BaseColor, Металлический, спектральный, грубый, нормальный, эмиссивный, **непроходимость**, преломление, WPO.
- `Opacity` = покрытие обычного диффузного слоя, лежащего на воде (пена, водоросли, тонкий лед)); `WaterVisibility = 1 - Opacity` (`BPPS:1140`). Это не прозрачность.
- `Specular` определяет IOR (`DielectricSpecularToF0`). Вода F0 = 0,0204 -> **Угловой = 0,255**.
- `RefractionMethod` (`Material.h:1188`): использовать `RM_IndexOfRefractionFromF0` (`EngineTypes.h:395`), Который берет IOR Спекулярная. Она искажает из полного пространства обзора норму; если плоское озеро показывает постоянный сдвиг изображения, переключитесь на `RM_PixelNormalOffset`, который использует только отклонение от нормальной вершины (`DistortionCommon.ush:16-39`).

### Математика, которую стоит знать
```
transmittance = exp(-(S+A) * viewDepthThroughWater)          // SLWS:221
bottom also  *= exp(-(S+A) * verticalDepthOfScenePixel)      // SLWS:206  (absorbed twice: view path + light path)
refraction   *= saturate(thickness_cm / 30)                  // SLWS:120
colorScale    = lerp(1, ColorScaleBehindWater, saturate(thickness_cm * 0.02)) // SLWS:171,177
reflection   *= saturate(thickness_cm * 0.02)                // SLWC:250
```
Толщина измеряется **Глубина обзора**, не вертикально. Ниже 50 см отражение тускнеет: безвредно при пасущихся углах, очевидно при взгляде прямо в 5-20 см ручей или лужу.

Коэффициенты старта [U, настроить против Astra справка], написанная на метр, разделить на 100 для булавки:

| Вода | Поглощение RGB 1/m | рассеяние RGB 1/m | PhaseG |
|---|---|---|---|
| Ледниковое озеро, бирюзовое | 0.45, 0.09, 0.06 | 0.05, 0.12, 0.13 | 0.6 |
| река | 0.45, 0.12, 0.10 | 0.03, 0.05, 0.05 | 0.6 |
| Лесной поток (таннин)) | 0.35, 0.60, 1.20 | 0.02, 0.02, 0.015 | 0.5 |

Грубость 0,02-0,05 для спокойной воды. Добавить волновую нормальную дисперсию к шероховатости с расстоянием, или далекое озеро сверкает.

### Substrate включать или выключать
- `r.Substrate` По умолчанию 0 (`RenderUtils.cpp:2069`), только для чтения.
- Наследный узел продолжает работать с Substrate В: преобразовано в `SubstrateLegacyConversion.ush:189-206`. **Напишите узел наследия; он охватывает оба режима.**
- Ловушка: это преобразование `Albedo = S / (S + A)` Без эпсилона `S + A > 1e-6` В каждом канале.
- Родной узел: `UMaterialExpressionSubstrateSingleLayerWaterBSDF` (`MaterialExpressionSubstrate.h:740`): BaseColor, Металлический, спектральный, грубый, нормальный, EmissiveColor, TopMaterialOpacity, **WaterAlbedo** (= S/(S+A))), **WaterExtinction** (= S+A, 1/cm), WaterPhaseG, ColorScaleBehindWater; идти в `FrontMaterial`. Не может использоваться при смешивании параметров (`MaterialExpressionSubstrate.cpp:2368`).

## 3. Консольные переменные

| квар | по умолчанию | Использовать |
|---|---|---|
| `r.Water.SingleLayer.Reflection` | 1 | 1 = то же, что и сцена (Lumen), 2 = захват + небо, 3 = SSR. Держите 1 |
| `r.Water.SingleLayer.Reflection.DownsampleFactor` | 1 | 1..2 Играть: 1; первое, что нужно установить на 2, если бюджет превышен, вместе с Denoising 1 |
| `r.Water.SingleLayer.Reflection.DownsampleCheckerboard` | 0 | С коэффициентом 2, только половина X |
| `r.Water.SingleLayer.Reflection.Denoising` | 0 | 0 для зеркальной воды, 1 при шуме или пробе. **Справочный текст о DownsampleFactor имена `.Denoiser`; Настоящее имя — это `.Denoising`** (`SLWR:92`) |
| `r.Water.SingleLayer.Reflection.ScreenSpaceReconstruction` | 0 | Держите 0 |
| `r.Water.SingleLayer.RefractionDownsampleFactor` | 1 | 1..2; 2 экономит полосу пропускания, смягчает русло реки |
| `r.Water.SingleLayer.DepthPrepass` | 1, только для чтения | Хранить: корма VSM Активен только в том случае, если платформа поддерживает VSM (`RenderUtils.cpp:1573`) |
| `r.Water.SingleLayer.VelocityOutputPass` | 1 | 0 нет, 1 препасс, 2 базовый пропуск `ForceVelocity` |
| `r.Water.SingleLayer.TiledComposite`, `.TiledSceneColorCopy` | 1 | Держите |
| `r.Water.SingleLayer.DistanceFieldShadow` / `.ShadersSupportDistanceFieldShadow` (RO) | 1 / 1 | Установить RO Один к 0, если использовать только VSM: Сброшена одна цель R11G11B10 |
| `r.Water.SingleLayer.ShadersSupportVSMFiltering` (RO) / `.VSMFiltering` | 0 / 0 | 1/1 Только если тени деревьев на воде выглядят шумными |
| `r.Water.SingleLayerWater.SupportCloudShadow` (RO; Название действительно удваивается) | 0 | 1 если облака отбрасывают тени, то озеро остается освещенным под облаком |
| `r.SingleLayerWater.UsesLightFunctionAtlas` (RO) | 0 | Оставить |
| `r.Water.SingleLayer.UnderwaterFogWhenCameraIsAboveWater` | ложный | Оставить |
| `r.Water.SingleLayer.Refraction.Culling` + `.DistanceCulling`, `.FresnelCulling`, `.DepthCulling` | 0, -1, -1, -1 | Необязательно: пропустить сцену работы за глубокой или дальней водой |
| `r.Velocity.TemporalResponsiveness.Supported` (RO) | 0 | 1 позволяет `TemporalResponsivenessOutput` материальный узел: меньше TSR размазывание ряби, пены и дождевых колец |
| `r.Velocity.PixelShaderMotionVectorWorldOffset.Supported` (RO) | 0 | 1 Позволяет `MotionVectorWorldOffsetOutput`: исправлять TSR - движение для прокрутки карты потока. Необязательно; оба узла отмечены экспериментально |

(RO) = `ECVF_ReadOnly`: поместить его в `DefaultEngine.ini` `[/Script/Engine.RendererSettings]` перед тем, как шейдеры будут собраны; изменяя его, перекомпилируйте шейдеров.

```ini
[/Script/Engine.RendererSettings]
r.GenerateMeshDistanceFields=True
r.Water.SingleLayerWater.SupportCloudShadow=1
r.Velocity.TemporalResponsiveness.Supported=1
```

## 4. Отражая вершины-близнецы (основной выстрел))

с Lumen активный, SLW звонки `RenderLumenReflections(... ELumenReflectionPass::SingleLayerWater ...)` (`SLWR:1702`). Цепочка: след экрана -> Lumen отследить `LumenMaxTraceDistance` (Пост-процесс, дефолт **20000 см = 200 м**, `Scene.cpp:597`) -> дальнее поле или дальний след экрана -> свет неба.

Пик находится в нескольких километрах, поэтому:
- **`r.Lumen.Reflections.DistantScreenTraces`** (по умолчанию 1) покрывает экранные пики, когда далекое поле выключено `.MaxTraceDistance` это **200000 см = 2 км**: поднимать `1000000` (10 км) или истинное расстояние.
- Ловушка: `UseDistantScreenTraces` Также требуется включить функцию трассировки лучей (`LumenReflectionTracing.cpp:260-266`). Не устанавливайте `r.RayTracing.Culling=0`.
- **Дальнее поле**: `r.LumenScene.FarField=1` (По умолчанию 0), `r.LumenScene.FarField.MaxTraceDistance` 1.0e6 см. Только аппаратное отслеживание лучей; оно отслеживает отдельный слой трассировки лучей дальнего поля, который сетки входят в этот слой (HLOD [U] находится здесь: проверьте Lumen Примечание: с включенным дальним полем, следы удаленного экрана выключаются, если Cvar не 2.
- **Пик вне экрана** (Игрок смотрит вниз на озеро: промахивается следами экрана и используется небесный куб. В режиме реального времени захват неба отображает только материалы неба, атмосферу и облака, никогда горы (`ReflectionEnvironmentRealTimeCapture.cpp:740-800`), Так что пики исчезают из отражения. Варианты, лучше сначала:
  1. Дальнее поле с горными сетками в нем.
  2. Захваченный в нереальном времени свет неба: геометрия за пределами `SkyDistanceThreshold` (`SkyLightComponent.h:131`) включенный; `RecaptureSky()` Когда погода, час или сезон меняются.
  3. Предварительно представленная панорама озера-центра за сезон, смешанная с вектором отражения в водном материале Emissive Lumen, Нужна маска, последнее средство.
- Планарное отражение: нет ссылки на него в SLW композитный, поэтому добавление планарного отражения актеру не поможет SLW.
- Если прибрежные деревья выглядят пузырчатыми, используйте ударное освещение для отражений: `r.Lumen.HardwareRayTracing.LightingMode=2` (2 = только отражения; по умолчанию 0. Запись задается только до измерения.
- Звони `Comp->SetVisibleInRayTracing(false)` на воде (`PrimitiveComponent.h:1961`) Поэтому лучи, покидающие поверхность, не могут поразить саму воду.
- Спокойное ледниковое озеро нуждается в нормальной силе около 0, плюс ветровые пятна (маска с низким уровнем шума, 20-80 м, движущаяся с ветром), где сила повышается. Этот контраст - то, что читается как "настоящее озеро"".

## 5. Meshes (построен в импортной коммандос))

- **озеро**: многоугольник из контура карты высоты `H < LakeZ`, протяженностью 1-2 м *под* местностью так рельеф перерезает береговую линию. Плоские квадроциклы 4-8 м, куски около 128 м для отбраковки. No WPO needed.
- **Река / Потоки**: лента вдоль резной сплины, 0,5-1 м ячеек, Z, следуя водному профилю, также вытянута в берег. Цвет вертекса = направление потока XY (0,5 смещение, скорость, пенопласт. UV0 = along/across в метрах.
- Повсюду: Nanite выключать, `CastShadow=false`, нет столкновения (собственный запрос воды), поле расстояния не имеет значения.
- Река в озеро: перекрываются 2-3 м и исчезают с маскировочной смесью + дитеринг, или лучше делят краевые вершины при одинаковом Z. Два SLW При этом не видно, что один из них ближе к другому, а другой – нет).
- CPU Запрос, разделяемый всем геймплеем: `bool GetWater(FVector2D XY, float& SurfaceZ, float& Depth, FVector2D& Flow)` Из тех же массивов, что и сетки.

## 6. Рецепт материала (редакторный модуль), C++)

Build.cs модуля редактора: `UnrealEd`, `MaterialEditor`, `AssetRegistry`. API: `UMaterialEditingLibrary` (`Source/Editor/MaterialEditor/Public/MaterialEditingLibrary.h:168, 232, 242, 267`).

```cpp
#include "MaterialEditingLibrary.h"
#include "Materials/Material.h"
#include "Materials/MaterialExpressionCustom.h"
#include "Materials/MaterialExpressionScalarParameter.h"
#include "Materials/MaterialExpressionVectorParameter.h"
#include "Materials/MaterialExpressionSingleLayerWaterMaterialOutput.h"

void SetupWaterMaterial(UMaterial* M)          // M already created in a package
{
    M->SetShadingModel(MSM_SingleLayerWater);
    M->BlendMode = BLEND_Opaque;
    M->TwoSided = true;                        // surface seen from below
    M->RefractionMethod = RM_IndexOfRefractionFromF0;
    M->bTangentSpaceNormal = false;            // we output a world-space normal

    auto Make = [M](TSubclassOf<UMaterialExpression> C){ return UMaterialEditingLibrary::CreateMaterialExpression(M, C); };

    auto* Spec = CastChecked<UMaterialExpressionScalarParameter>(Make(UMaterialExpressionScalarParameter::StaticClass()));
    Spec->ParameterName = TEXT("WaterSpecular"); Spec->DefaultValue = 0.255f;
    UMaterialEditingLibrary::ConnectMaterialProperty(Spec, TEXT(""), MP_Specular);

    auto Vec = [&](FName N, FLinearColor V){
        auto* P = CastChecked<UMaterialExpressionVectorParameter>(Make(UMaterialExpressionVectorParameter::StaticClass()));
        P->ParameterName = N; P->DefaultValue = V; return P; };
    auto* S = Vec(TEXT("Scattering"), FLinearColor(0.0005f, 0.0012f, 0.0013f));   // 1/cm
    auto* A = Vec(TEXT("Absorption"), FLinearColor(0.0045f, 0.0009f, 0.0006f));   // 1/cm

    auto* Out = CastChecked<UMaterialExpressionSingleLayerWaterMaterialOutput>(
        Make(UMaterialExpressionSingleLayerWaterMaterialOutput::StaticClass()));
    Out->ScatteringCoefficients.Connect(0, S);      // FExpressionInput::Connect, MaterialExpressionIO.h:81
    Out->AbsorptionCoefficients.Connect(0, A);
    // PhaseG, Roughness, Normal (Custom node, below), Opacity the same way

    UMaterialEditingLibrary::RecompileMaterial(M);  // returns compile errors: log them and fail the commandlet
}
```
Подключите выводные штифты через C++ члены, как выше: булавки простые `UPROPERTY()` и их названия для обозначения `ConnectMaterialExpressions` Не проверено. Из Python, просить `get_material_expression_input_names` first.

Пользовательский узел: `UMaterialExpressionCustom` с `Code`, `OutputType`, `Inputs` (`FCustomInput{InputName, Input}`), `IncludeFilePaths` (`MaterialExpressionCustom.h:27-97`). Держите математику в a `.ush` в нашем каталоге шейдеров и включить его в качестве `/DinoWater/WaterSurface.ush`. Вернуть один флоат4, чтобы избежать `AdditionalOutputs` бухгалтерия. Пустите дефолт `Inputs` перед заполнением, перед заполнением.

Слои в порядке:
1. **База нормальная**: 3 черепичные обычные карты (8 м, 2,3 м, 0,6 м), движущиеся в разных направлениях, прочность x маска ветрового пятна. Цель озера 0,02-0,08 [U].
2. **Потоковая карта** (река), двухфазный:
```hlsl
float2 Flow; // m/s, from vertex colour or flow texture
float  T  = Time / Period + Noise;             // Period 1.2-2 s; Noise breaks the global pulse
float  p0 = frac(T), p1 = frac(T + 0.5);
float  w  = abs(2 * p0 - 1);                   // weight of phase 1
float2 uv0 = UVm - Flow * (p0 - 0.5) * Period; // UVm in metres
float2 uv1 = UVm - Flow * (p1 - 0.5) * Period + 0.37;
float3 n   = lerp(UnpackN(uv0), UnpackN(uv1), w);
```
3. **Поле Риппла**: Добавить наклон (раздел 7)).
4. **Кольца дождя**: Раздел 8.
5. **пенопласт** -> `Opacity` и `BaseColor`, Грубость до 0,6.
   Источники: Берег = `1 - saturate((SceneDepthWithoutWater - PixelDepth) / d)`, лучше запеченная вертикальная карта глубины (не изменяется с углом обзора); пороги = наклон кровати x скорость; препятствия = запеченное расстояние до скал; ноги = рябь `foam` канал. Умножение на текстуру пенопласта с адвентированием потока и пороговое значение `smoothstep`, Так пена раскалывается вместо затухания. У спокойного озера почти не получается береговой пены: только на 2-5 см яркая мокрая контактная линия.
6. **Нормальный**: космическое пространство, `normalize(float3(-slope.x, -slope.y, 1))`; Двигатель переворачивает его на нижнюю сторону двусторонней SLW материалы (`MaterialTemplate.ush:4328`).

Сезонные параметры через один `UMaterialParameterCollection`: `UKismetMaterialLibrary::SetScalarParameterValue / SetVectorParameterValue` (`KismetMaterialLibrary.h:30,34`).

## 7. Интерактивное поле ряби

Вычислительный шейдер бьет материал ничьей: нет холста или PSO накладные расходы за шаг, несколько подэтапов в одном графе, точная прокрутка текселя. Обратная связь без собственных шейдеров: `UKismetRenderingLibrary::DrawMaterialToRenderTarget` (`KismetRenderingLibrary.h:82`) с неосвещенным излучающим материалом и двумя РТ.

Параметры: N = 512, ячейка 4 см, окно 20,48 м, фиксированный подэтап 1/60 Стабильность в 2D: `c*dt/dx <= 0.707`. С = 100 cm/s: 0.417, безопасно. При 30 кадров в секунду пройдите два подэтапа, никогда один длинный.

**Модуль**: Плагин или игровой модуль `DinoWater` с `"LoadingPhase": "PostConfigInit"`. В противном случае двигатель утверждает, что "тип затвора был загружен слишком поздно" (`RenderCore/Private/Shader.cpp:315`). Держите этот модуль маленьким (без классов геймплея) и экспортируйте его `RunRipple` и `FRippleState` с `DINOWATER_API`. Build.cs: `Core, CoreUObject, Engine, RenderCore, RHI, Projects`.

```cpp
void FDinoWaterModule::StartupModule()
{   // ShaderCore.h:1654
    const FString Dir = FPaths::Combine(IPluginManager::Get().FindPlugin(TEXT("DinoWater"))->GetBaseDir(), TEXT("Shaders"));
    AddShaderSourceDirectoryMapping(TEXT("/DinoWater"), Dir);
}
```

`Shaders/RippleSim.usf`
```hlsl
#include "/Engine/Private/Common.ush"
Texture2D<float4>   PrevState;     // r height cm, g velocity cm/s, b foam, a blood
RWTexture2D<float4> OutState;
RWTexture2D<float4> OutShade;      // rg slope, b foam, a blood
int2   Scroll;                     // cells the window moved since last step (first substep only)
int    GridSize; int NumSplats;
float  Dt, WaveK, Damp, FoamDecay, InvTwoCell;   // WaveK = (c/dx)^2
float4 SplatA[64];                 // xy centre in cells, z radius in cells, w height impulse
float4 SplatB[64];                 // x foam, y blood

float4 Fetch(int2 p)
{
    p += Scroll;
    return (any(p < 0) || any(p >= GridSize)) ? 0 : PrevState.Load(int3(p, 0));
}

[numthreads(8,8,1)]
void StepCS(uint2 Id : SV_DispatchThreadID)
{
    int2 p = Id;
    float4 s = Fetch(p);
    float lap = Fetch(p+int2(1,0)).r + Fetch(p-int2(1,0)).r + Fetch(p+int2(0,1)).r + Fetch(p-int2(0,1)).r - 4*s.r;
    s.g = (s.g + WaveK * lap * Dt) * Damp;
    s.r += s.g * Dt;
    for (int i = 0; i < NumSplats; ++i)
    {
        float2 d = (p + 0.5 - SplatA[i].xy) / max(SplatA[i].z, 1.0);
        float r2 = dot(d, d);
        if (r2 < 9)
        {
            float g = exp(-r2);
            s.r += SplatA[i].w * (1 - r2) * g;   // zero mean: adds no water, no DC drift
            s.b = max(s.b, SplatB[i].x * g);
            s.a = max(s.a, SplatB[i].y * g);
        }
    }
    s.b *= FoamDecay;
    float2 e = min(p + 0.5, GridSize - p - 0.5); // absorbing border, 32 cells
    float edge = saturate(min(e.x, e.y) / 32);
    s.rg *= lerp(0.9, 1, edge);
    OutState[Id] = clamp(s, -50, 50);
}

[numthreads(8,8,1)]
void ShadeCS(uint2 Id : SV_DispatchThreadID)     // Scroll = 0 here
{
    int2 p = Id;
    float2 e = min(p + 0.5, GridSize - p - 0.5);
    float edge = saturate(min(e.x, e.y) / 32);
    float2 slope = float2(Fetch(p+int2(1,0)).r - Fetch(p-int2(1,0)).r,
                          Fetch(p+int2(0,1)).r - Fetch(p-int2(0,1)).r) * InvTwoCell;
    float4 s = Fetch(p);
    OutShade[Id] = float4(slope, s.ba) * edge;
}
```

C++ (отдавать)
```cpp
#include "GlobalShader.h"
#include "ShaderParameterStruct.h"
#include "RenderGraphBuilder.h"
#include "RenderGraphUtils.h"
#include "TextureResource.h"

class FRippleStepCS : public FGlobalShader
{
public:
    DECLARE_GLOBAL_SHADER(FRippleStepCS);
    SHADER_USE_PARAMETER_STRUCT(FRippleStepCS, FGlobalShader);
    BEGIN_SHADER_PARAMETER_STRUCT(FParameters, )
        SHADER_PARAMETER_RDG_TEXTURE(Texture2D<float4>, PrevState)
        SHADER_PARAMETER_RDG_TEXTURE_UAV(RWTexture2D<float4>, OutState)
        SHADER_PARAMETER(FIntPoint, Scroll)
        SHADER_PARAMETER(int32, GridSize)
        SHADER_PARAMETER(int32, NumSplats)
        SHADER_PARAMETER(float, Dt)
        SHADER_PARAMETER(float, WaveK)
        SHADER_PARAMETER(float, Damp)
        SHADER_PARAMETER(float, FoamDecay)
        SHADER_PARAMETER_ARRAY(FVector4f, SplatA, [64])
        SHADER_PARAMETER_ARRAY(FVector4f, SplatB, [64])
    END_SHADER_PARAMETER_STRUCT()
    static bool ShouldCompilePermutation(const FGlobalShaderPermutationParameters& P)
    { return IsFeatureLevelSupported(P.Platform, ERHIFeatureLevel::SM5); }
};
IMPLEMENT_GLOBAL_SHADER(FRippleStepCS, "/DinoWater/RippleSim.usf", "StepCS", SF_Compute);

class FRippleShadeCS : public FGlobalShader
{
public:
    DECLARE_GLOBAL_SHADER(FRippleShadeCS);
    SHADER_USE_PARAMETER_STRUCT(FRippleShadeCS, FGlobalShader);
    BEGIN_SHADER_PARAMETER_STRUCT(FParameters, )
        SHADER_PARAMETER_RDG_TEXTURE(Texture2D<float4>, PrevState)
        SHADER_PARAMETER_RDG_TEXTURE_UAV(RWTexture2D<float4>, OutShade)
        SHADER_PARAMETER(FIntPoint, Scroll)
        SHADER_PARAMETER(int32, GridSize)
        SHADER_PARAMETER(float, InvTwoCell)
    END_SHADER_PARAMETER_STRUCT()
    static bool ShouldCompilePermutation(const FGlobalShaderPermutationParameters& P)
    { return IsFeatureLevelSupported(P.Platform, ERHIFeatureLevel::SM5); }
};
IMPLEMENT_GLOBAL_SHADER(FRippleShadeCS, "/DinoWater/RippleSim.usf", "ShadeCS", SF_Compute);

struct FRippleState { TRefCountPtr<IPooledRenderTarget> State; };    // render thread only; hold by TSharedPtr, thread safe
struct FRippleFrame { int32 Steps = 0; FIntPoint Scroll = FIntPoint::ZeroValue; TArray<FVector4f> A, B; float C = 100.f, Dx = 4.f, Dt = 1.f/60.f; };

static void RunRipple(FRHICommandListImmediate& RHICmdList, FRippleState& St, FTextureRenderTargetResource* Out, const FRippleFrame& F)
{
    constexpr int32 N = 512;
    FRDGBuilder GB(RHICmdList, RDG_EVENT_NAME("DinoRipples"));
    const FRDGTextureDesc Desc = FRDGTextureDesc::Create2D(FIntPoint(N, N), PF_FloatRGBA, FClearValueBinding::Black,
        TexCreate_ShaderResource | TexCreate_UAV);
    FRDGTextureRef Cur;
    if (St.State.IsValid()) { Cur = GB.RegisterExternalTexture(St.State); }
    else { Cur = GB.CreateTexture(Desc, TEXT("Dino.Ripple.Init")); AddClearUAVPass(GB, GB.CreateUAV(Cur), FLinearColor(0,0,0,0)); }

    FGlobalShaderMap* Map = GetGlobalShaderMap(GMaxRHIFeatureLevel);
    TShaderMapRef<FRippleStepCS> StepCS(Map);
    for (int32 i = 0; i < F.Steps; ++i)
    {
        FRDGTextureRef Next = GB.CreateTexture(Desc, TEXT("Dino.Ripple.State"));
        auto* P = GB.AllocParameters<FRippleStepCS::FParameters>();
        P->PrevState = Cur;  P->OutState = GB.CreateUAV(Next);
        P->Scroll = i == 0 ? F.Scroll : FIntPoint::ZeroValue;
        P->GridSize = N;     P->Dt = F.Dt;
        P->NumSplats = i == 0 ? FMath::Min(F.A.Num(), 64) : 0;
        P->WaveK = FMath::Square(F.C / F.Dx);
        P->Damp = FMath::Exp(-0.8f * F.Dt);  P->FoamDecay = FMath::Exp(-0.6f * F.Dt);
        for (int32 k = 0; k < P->NumSplats; ++k) { P->SplatA[k] = F.A[k]; P->SplatB[k] = F.B[k]; }
        FComputeShaderUtils::AddPass(GB, RDG_EVENT_NAME("RippleStep"), StepCS, P, FComputeShaderUtils::GetGroupCount(FIntPoint(N, N), 8));
        Cur = Next;
    }
    TShaderMapRef<FRippleShadeCS> ShadeCS(Map);
    auto* Q = GB.AllocParameters<FRippleShadeCS::FParameters>();
    Q->PrevState = Cur;  Q->OutShade = GB.CreateUAV(Out->GetRenderTargetTexture(GB));     // UnrealClient.h:59
    Q->Scroll = FIntPoint::ZeroValue;  Q->GridSize = N;  Q->InvTwoCell = 0.5f / F.Dx;
    FComputeShaderUtils::AddPass(GB, RDG_EVENT_NAME("RippleShade"), ShadeCS, Q, FComputeShaderUtils::GetGroupCount(FIntPoint(N, N), 8));
    GB.QueueTextureExtraction(Cur, &St.State);
    GB.Execute();
}
```
Внешние текстуры возвращаются `ERHIAccess::SRVMask` в конце графа по умолчанию (`RenderGraphResources.h:361`), Таким образом, материалы могут отбирать RT без ручного перехода.

Игровая нить (a) `UTickableWorldSubsystem` в игровом модуле, или актер)
```cpp
RT = NewObject<UTextureRenderTarget2D>(this);
RT->bCanCreateUAV = true;                 // TextureRenderTarget.h:33, BEFORE Init
RT->AddressX = RT->AddressY = TA_Clamp;
RT->ClearColor = FLinearColor::Transparent;
RT->InitCustomFormat(512, 512, PF_FloatRGBA, /*bInForceLinearGamma*/ true);
RT->UpdateResourceImmediate(true);

// Tick
Acc = FMath::Min(Acc + DeltaTime, 4.f / 60.f);
Frame.Steps = FMath::FloorToInt32(Acc * 60.f + 1e-3f);  Acc -= Frame.Steps / 60.f;
if (Frame.Steps > 0)                      // on 0-step frames keep splats queued and do NOT move the origin
{
    const FIntPoint NewCell(FMath::FloorToInt32(Player.X / 4.0) - 256, FMath::FloorToInt32(Player.Y / 4.0) - 256);
    Frame.Scroll = NewCell - OriginCell;  OriginCell = NewCell;
    // queue splats in WORLD units; convert here, after OriginCell moved: centre = World.XY / 4 - OriginCell, radius = cm / 4
    UKismetMaterialLibrary::SetVectorParameterValue(World, MPC, TEXT("RippleOrigin"),
        FLinearColor(OriginCell.X * 4.f, OriginCell.Y * 4.f, 1.f / 2048.f, 0.f));
    FTextureRenderTargetResource* Res = RT->GameThread_GetRenderTargetResource();
    ENQUEUE_RENDER_COMMAND(DinoRipple)([St = State, Res, F = MoveTemp(Frame)](FRHICommandListImmediate& RHICmdList)
        { RunRipple(RHICmdList, *St, Res, F); });
}
```
Материал: `uv = (WorldPos.xy - RippleOrigin.xy) * RippleOrigin.z`, образец, `slope += rg`, пена и кровь из `ba`, действительный только для `uv` в 0,1 (шейдер уже затухает на границе)). RippleOrigin и тот RT Изменить одну и ту же рамку, чтобы ничего не плавало `TextureSampleParameter2D` и установить его один раз с `UMaterialInstanceDynamic::SetTextureParameterValue`.

Водители:
- **Ноги**: на ногу и голени в воде, сплит при движении кости: радиус = радиус конечности, импульс = `clamp(speed * 0.02, 0, 3)` cm [U], пена от скорости. Эмитируйте вдоль сегмента prev->current каждый радиус ~половина, чтобы быстрая нога не оставляла зазоров.
- **Стоящее животное в реке**: небольшие постоянные сплеты с чередующимся знаком вверх по течению, плюс печеная V-образная пена.
- **Пуля**: радиус 3 ячейки, импульс 6-10 плюс всплеск. **Тяжелые шаги** (T. rex: небольшие шлепанцы на лужах и берегу, то есть сигнал «дрожащей лужи» от задачи; материал лужи местности должен читать то же самое RT.
- **Дождь**: Не имитируйте; используйте процедурные кольца.
- Более одной группы животных: моделируется только окно вокруг плеера.Дальние животные получают в материале декальную маску или просто спрайты пены.

Береговое отражение (факультативно): скрепить запеченную маску и вернуть центральную высоту соседям по суше.

## 8. Дождевые кольца, лужи, влажный берег, едкость, лед

**Кольца дождя** (shared `.ush`, Используется вода и местность):
```hlsl
float2 RainSlope(float2 Pm, float T, float Amount)   // Pm world XY in metres
{
    float2 sum = 0;
    [unroll] for (int L = 0; L < 3; ++L)
    {
        float2 q = Pm * (3.0 + L * 1.7) + L * 17.3, c = floor(q), f = frac(q) - 0.5;
        float3 h = frac(sin(float3(dot(c, float2(127.1,311.7)), dot(c, float2(269.5,183.3)), dot(c, float2(419.2,371.9)))) * 43758.5);
        float  t = frac(T * (0.9 + 0.4 * h.z) + h.z);
        float2 d = f - (h.xy - 0.5) * 0.4;
        float  r = length(d) + 1e-4, w = (r - t * 0.35) * 40;
        sum += d / r * sin(w) * exp(-w * w * 0.15) * (1 - t) * (1 - t) * step(h.x, Amount);
    }
    return sum;                                       // scale 0.1-0.3, fade out by 25 m
}
```
Обертывающий мир XY (Например, модуль 1024 м) до `sin` хеширование, или прецизионность разрывается далеко от начала.

**лужи** (материал для местности): `wet = saturate((PuddleLevel - Height01) * k)`, Высота 01 = микровысота + текстура глубины трека: BaseColor x 0,35, Грубость 0,03, Спекулярный 0,255, плоский нормальный + дождь + рябь. Lumen Отражает его, как любую непрозрачную поверхность. Следы заполняются первыми, потому что они ниже.

**Мокрый берег**: `w = 1 - smoothstep(0, 25 cm, PixelZ - WaterZ + noise)`; BaseColor x lerp(1, 0,45, w), грубость -> 0,25, плюс погруженное затемнение и оттенок водорослей под поверхностью. WaterZ с печеной карты поверхности реки, постоянной для озера.

**Причинность**: Поместите их в **рельеф и горные материалы**, не входить `ColorScaleBehindWater`: этот вход исчезает до 50 см, именно там, где каустика наиболее сильна BaseColor (Не скрой их, и тень скроет их `1 + k * caustic * exp(-depth/2m) * sunVisibleFactor`, Два образца свитков в сочетании с `min`. Уменьшить k в облаке и дожде.

**Лед на краю (зима))**: непрозрачный DefaultLit сетка = запеченная контурная полоса, где глубина воды < 40-80 см (масштабируется по контуру) `IceAmount` порог на расстоянии до берега текстура, Маскированный с шумным краем), 1-2 см над водой, трещины, морозная шероховатость 0,15-0,5, снег на берегу борта: `Opacity` 0.1-0.4 в SLW материал с бледным BaseColor Рипплы должны быть замаскированы льдом. Геймплей читает тот же порог (ходячие или разрывы)).

## 9. Погружённые животные, винтовка, камера под водой

- **Ноги**: любая непрозрачная сетка преломляется и поглощается бесплатно. Двусторонний образец отбрасывает пиксели переднего плана, поэтому ноги над поверхностью не кровоточат в преломление (`SingleLayerWaterCommon.ush:112-160`). Добавить в skin/feather материал: темная, гладкая влажная полоса до `MaxWetZ` (параметр на животное, высыхает в течение 1-3 минут, и капельки в виде спрайтов из линии живота.
- **Тонкие меховые или перьевые карты** Маскировка должна быть маскированной, а не прозрачной (правило порядка в разделе 2)).
- **Винтовка и оружие**: обыкновенная непрозрачная глубина, поэтому они правильно пересекают поверхность, если нарисованы в истинном положении мира. Если путь от первого лица масштабируется или сдвигается на глубину, контакт неправильный. Простейшее правило: при высоте глаз над водой < 60 см или глубине > грудь, lower/raise Оружие и блокирование стрельбы.
- **Под водой**: Двигатель меняет только порядок прозрачности и тумана `FSceneView::UnderwaterDepth` (>0 означает под водой; `SceneView.h:1793, 2045`) и `WaterIntersection` (`SceneView.h:1455`). Плагин «Вода» заполняет их (`WaterSubsystem.cpp:999`); Без этого мы делаем:
```cpp
class FDinoUnderwaterExt : public FWorldSceneViewExtension     // SceneViewExtension.h:292
{
public:
    FDinoUnderwaterExt(const FAutoRegister& R, UWorld* W) : FWorldSceneViewExtension(R, W) {}
    virtual void SetupView(FSceneViewFamily&, FSceneView& V) override
    {   // game thread, called from LocalPlayer.cpp:1011
        const FVector Eye = V.ViewMatrices.GetViewOrigin();
        const float Depth = QueryWaterZ(Eye) - Eye.Z;                         // our function
        V.UnderwaterDepth = Depth > 0 ? Depth : -1.f;
        V.WaterIntersection = FMath::Abs(Depth) < 30.f ? EViewWaterIntersection::PossiblyIntersectingWater
            : (Depth > 0 ? EViewWaterIntersection::InsideWater : EViewWaterIntersection::OutsideWater);
    }
};
// Ext = FSceneViewExtensions::NewExtension<FDinoUnderwaterExt>(World);
```
- **Смотри**: Материалы для постпроцессуального материала, `BL_SceneColorBeforeDOF` (`BlendableInterface.h:23`), Добавляется только тогда, когда |глубина| < 1 м. На пиксель: восстановить положение в мире на ближней плоскости; если оно ниже WaterZ, применять `exp(-(S+A)*min(sceneDepth, distance to surface along the ray))` + рассеянность, легкое размытие и UV колебание; нарисуйте на линии 1–2 см яркий мениск. PostProcess домен также может читать `SceneDepthWithoutWater`.
- Процесс записи на мокром объективе в течение 2 с после появления.

## 10. Брызги

### База: ISM Бассейн, без авторства (рекомендуется))
Один `UInstancedStaticMeshComponent` с четырехъядерной сеткой, маскированной (или полупрозрачной для тумана), `SetNumCustomDataFloats(8)`: Время нереста, скорость XYZ, размер, жизнь, семена, тип WPO: `v*t + 0.5*g*t*t`, Расширение, обращенное к камере, растягивается по скорости; непрозрачность по жизни; убивает, разрушаясь до нуля после жизни или ниже WaterZ. Настройка `bUsedWithInstancedStaticMeshes`.
- Кольцевой буфер 2048 года; на нерест: `BatchUpdateInstancesTransforms` (`InstancedStaticMeshComponent.h:388`) + `SetCustomData(Index, Floats, true)` (`:330`).
- предварительный кадр WPO генерируется автоматически (`HLSLMaterialTranslator.cpp:1664`), так TSR Получает векторы движения.
- Расширение границ компонентов (`SetBoundsScale` или большие статические границы, или брызги отбрасываются: границы не знают о WPO.
- Используйте одни и те же часы с обеих сторон: запишите время нереста в базу времени материала `Time` Узел использует; проверьте, когда он равен `World->GetTimeSeconds()` фиксированная запись [U]].
- Рецепты [U]: шаг 12-20 капель 0,5-2 см при 1-3 m/s + 1 коронная карточка + рябь; пуля 30-60 капель, узкая 6-10 m/s столбец, туманная затяжка; T. rex шаг x3 шкала плюс пена 1,5 м.

### Ниагара из C++: Возможно в 5.8
`UNiagaraExternalEditUtilities` в модуль **NiagaraEditor** (`Plugins/FX/Niagara/Source/NiagaraEditor/Public/NiagaraExternalSystemEditorUtilities.h:1237`), обозначенный заголовок "EXPERIMENTAL! DO NOT USE EXCEPT FOR TESTING". Экспортная статика: `CreateNiagaraSystem(Name, Path, TemplateSystem, Context)`, `AddEmitter(TemplateEmitter, Name, OutTopology, Context)`, `AddModule`, `AddRenderer`, `AddSetParametersModule`, `AddUserVariable`, `SetStackInputData`, `SetEmitterData`, `SetRendererData`, `GetEmitterTopology`, `GetSystemCompileState`, `GetStackIssues`.
```cpp
#include "NiagaraExternalSystemEditorUtilities.h"   // Build.cs (editor): Niagara, NiagaraCore, NiagaraEditor
FNiagaraExternalEditContext Ctx;
UNiagaraSystem* Tmpl = LoadObject<UNiagaraSystem>(nullptr, TEXT("/Niagara/DefaultAssets/Templates/Systems/DirectionalBurst.DirectionalBurst"));
UNiagaraSystem* Sys  = UNiagaraExternalEditUtilities::CreateNiagaraSystem(TEXT("NS_Splash"), TEXT("/Game/FX"), Tmpl, Ctx);
FNiagaraExternalEditContext Edit(Sys);              // a context is bound to one system
// GetSystemSummary/GetEmitterTopology -> real emitter, script, module and input names -> SetStackInputData(...)
for (const FText& E : Edit.Errors) { UE_LOG(LogTemp, Error, TEXT("%s"), *E.ToString()); }
```
- `AddEmitter` Требуется ненулевой шаблон (`NiagaraExternalSystemEditorUtilities.cpp:2110`); использовать `/Niagara/DefaultAssets/Templates/Emitters/` (Минимум, фонтан, DirectionalBurst, OmnidirectionalBurst, SimpleSpriteBurst...).
- `SetSystemData / SetEmitterData / SetRendererData` взять JSON Строка свойств. Поставщик недвижимости по умолчанию встроен в (`.cpp:416-431`), Поэтому регистрация не нужна.
- Те же функции обернуты как `unreal.NiagaraToolset_System` с помощью плагина `Experimental/Toolsets/NiagaraToolsets` (только редактора, зависит от ToolsetRegistry). Python видимость в командной строке [U]].
- Редактирование контекста создает модели просмотра Ниагары; выживает ли это `-run=` Если же он не уверяет, то он убегает от него `UnrealEditor-Cmd` с `-ExecutePythonScript` Полный редактор с `-ExecCmds`.
- Самый дешевый полезный маршрут: дублируйте шаблонную систему и управляйте ею с помощью пользовательских переменных и нашего материала.

**План**: корабль ISM сначала бассейн; провести один короткий тест на маршруте Ниагара; принять его, только если он работает в первый вечер.

## 11.Что предлагают плагины

| Плагин | многоразовый | Не стоит / Ловушки |
|---|---|---|
| **Вода** (Экспериментальный, выключен по умолчанию, PostConfigInit, Нужна территория, Ниагара, GeometryProcessing) | `AWaterBodyLake/River/Custom`, `AWaterZone`, `UBuoyancyComponent`, подводный PP; текстуры (`/Water/Textures/Foam`, `/Normals`, `/Caustics`) Быстрые заполнители | `UpdateAll` Работает только если `GIsEditor` Тело является динамичным (`WaterBodyComponent.cpp:1564-1577`): создавать тела в командной строке и сохранять карту, а не в игре `bUsedWithWater`. Нет глубины без наземных актеров: пейзаж или `UWaterTerrainComponent` на мешанине; в противном случае `r.Water.FallbackDepth` 3000 |
| **WaterAdvanced** | `UShallowWaterSubsystem`: Ниагарская сетка вокруг пешки игрока, по умолчанию 2000 см/512 ячеек (`ShallowWaterCommon.h:18-20`), `RegisterImpact(Position, Velocity, Radius)` | Потребности в водоемах + a WaterZone + физические активы; по умолчанию 6 активных пешек; абстрактный базовый класс; `UseDefaultShallowWaterSubsystem=false` по умолчанию. `AShallowWaterRiver` Пекарские функции являются `WITH_EDITOR`. Слишком много связи для того, что дают 100 строк вычислений |
| **WaterExtras** | Только тестовые карты и образцы, описанные как не предназначенные для доставки | Скип |

Если нужен запасной вариант (редактор коммандлет), копируйте то, что делает актерская фабрика (`WaterBodyActorFactory.cpp:30-66`); голый `SpawnActor` оставляет материалы пустыми:
```cpp
AWaterZone* Zone = World->SpawnActor<AWaterZone>();  Zone->SetZoneExtent(FVector2D(400000, 400000));
AWaterBodyLake* Lake = World->SpawnActor<AWaterBodyLake>(LakePos, FRotator::ZeroRotator);
UWaterBodyComponent* C = Lake->GetWaterBodyComponent();
C->SetWaterMaterial(OurSLW);                         // WaterBodyComponent.h:229
C->SetWaterStaticMeshMaterial(OurSLW);
C->SetWaterInfoMaterial(GetDefault<UWaterRuntimeSettings>()->GetDefaultWaterInfoMaterial());
Lake->GetWaterSpline()->ResetSpline(ShorePointsLocal);          // WaterSplineComponent.h:70
FOnWaterBodyChangedParams P; P.bShapeOrPositionChanged = true; P.bUserTriggered = true; // user-triggered also assigns the zone
C->OnWaterBodyChanged(P);
```
Ширина реки, глубина и скорость: `UWaterSplineMetadata::RiverWidth / Depth / WaterVelocityScalar` (`FInterpCurveFloat`). Водная плитка 2400 см, коэффициент тесселлации 6, максимум 256 плиток сбоку: негабаритная зона бесшумно грубеет.

**плавучий**: Для бревен не нужны прогулочные животные. Для брёвна: 4 балла, сила `rho*g*submergedVolume` + тяга к течению, от нашего `GetWater()`.

## 12. Стоимость 2560x1440

Никаких официальных миллисекундных цифр не было найдено (документы Epic и нити форумов не дают). Вычисленная память при полном внутреннем разрешении 1440p:

| Источник | Размер |
|---|---|
| Цветная копия сцены (RGBA16F)) | 29.5 MB |
| Глубина без воды (R32F)) | 14.7 MB |
| Отдельный солнечный свет (R11G11B10)) | 14.7 MB |
| Состояние ipple x2 + тень RT (5122 RGBA16F) | 6 MB |

TSR 67% делят первые три примерно на 2,25.

Бюджетные цели, все [U], должны быть измерены с помощью `ProfileGPU` / `stat gpu` область применения (`SingleLayerWaterDepthPrepass`, `SingleLayerWater`, `SLW::LumenReflections`, `DinoRipples`): озеро заполняет половину экрана <= 2,5 мс, отражения составляют большую его часть; рябь <= 0,1 мс на подэтап.
Порядок сокращения: `Reflection.DownsampleFactor=2` + `Denoising=1` -> меньше образцов нормальной карты, превышающих 50 м (динамическая ветвь)) -> `RefractionDownsampleFactor=2` -> капелька DF Теневая поддержка.
Запись предустановленной: коэффициент 1, ударная подсветка для отражений, очернение судимо глазом. Сохраняйте симуляцию на фиксированном 1/60 Substeps So Play и запись матча.

## 13. Список ловушек

1. SLW + Nanite Mesh = unsupported Nanite На каждой водяной сетке.
2. Коэффициенты являются per **сантиметр**. Значения на один метр дают чернила.
3. Тонкая вода теряет отражение, преломление и едкость (<50/<30/<50 см)).
4. `Opacity` означает сплошной слой сверху, а не прозрачность.
5. Нулевое вымирание в канале + Substrate = деление на ноль.
6. Пики исчезают из отражения при выходе за экран; 200 м Lumen и 2 км границы удаленной трассы.
7. Погружённая прозрачность невидима; никаких наклеек на воде.
8. Подводного затенения в двигателе не существует: необходим пост-процесс.
9. Шадерный модуль должен загружаться в PostConfigInit.
10. `bCanCreateUAV` перед `InitCustomFormat`; прокручивать только целые ячейки; перемещать происхождение только на кадрах, которые шагают.
11. Read-only cvars относятся к ini перед первым шейдером компиляции.
12. WPO брызги нуждаются в увеличенных границах.
13. Два перекрывающихся SLW Поверхности не смешиваются в устье реки.

## 14. Порядок работы

1. Высота воды, глубина и массивы потока с карты высоты + `GetWater()`; озеро и речные сетки.
2. SLW материал: цвет, норма, отражения пиков. Скриншот по ссылке; фиксировать расстояния здесь.
3. Терренс: влажный берег, каустика, лужи.
4. Модуль Ripple; ноги, пули, шаги.
5. Пена, дождевые кольца, ISM брызги. 6. Лед и сезоны. 7. Подводный вид.
Сначала компилируйте риски для проверки: модуль ряби (фаза загрузки, путь шейдера), затем `RecompileMaterial` errors.
