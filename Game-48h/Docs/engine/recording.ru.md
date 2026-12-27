> Архивная заметка. Машинный перевод для чтения. Сверяйте термины и команды с [оригиналом](recording.md).

# Встроенный диктофон: 2560x1440, точно 60 кадров в секунду, синхронный звук, `-RenderOffScreen` (UE 5.8.2)

Статус: факты о двигателе считываются из источника C++ ниже был **не составленный**. Командные строки ffmpeg и цифры, помеченные *измеренные *, были запущены на этом PC (RTX 5070, ffmpeg 9.0.2). `[U]` = непроверенный.
Пути относительно `C:/Program Files/Epic Games/UE_5.8/Engine/Source/Runtime` Если только они не начинаются с `Plugins/`. Компоновка модуля и его `-Seconds=` Название: см `packaging.md`.

## 0. Решение

| часть | Делай | Обсуждение Fallback |
|---|---|---|
| Время | `FApp::SetUseFixedTimeStep(true)` + `FApp::SetFixedDeltaTime(1.0/60.0)` | не нужный |
| окно | Добавить `-RenderOffScreen -ResX=2560 -ResY=1440 -ForceRes -Windowed` В командной строке мы сами, в `PostConfigInit` модуль | Видимое окно (`-OnScreen`, Наш флаг). Windows может ограничивать ограничительное окно 2560x1440 на мониторе 1440p `[U]`; Проверка размера в 9 сек. затем останавливает клип |
| Изображение | `FSlateRenderer::OnBackBufferReadyToPresent` -> Кольцо 4 `FRHIGPUTextureReadback` -> Писательская нить -> трубка ffmpeg | `FFrameGrabber` (8 бит; расширение просмотра сцены, если HUD должны быть исключены |
| Кодер | `ffmpeg.exe`, `hevc_nvenc` main10 из 10-битного бэк-буфера (`x2bgr10le`), или `h264_nvenc` 8 бит | Автор статьи для Media Foundation (раздел 6)) |
| Звучит | Двигатель не в реальном времени: `-DeterministicAudio`, 800-образные буферы, `RenderAudio(1/60)` один раз на клеща, нажмите с `ISubmixBufferListener` | Оффлайн-микс из `events.json` (сек. 5.6) |
| Присоединяйся | видео на фрагментированный MP4, аудио на необработанный f32, затем быстро `-c:v copy` слизь | - |

Результат: видеокадры F и аудиообразцы [F*800, (F+1)*800) поступают от одного и того же тика двигателя.

**Семь ловушек, которые бесшумно портят клип**
1. `-benchmark` **выключает звук**: `CanEverRenderAudio()` Ложь при тестировании (Core/Public/Misc/App.h:437) Никогда не используйте его для записи. (`packaging.md` 12 предлагает его для быстрых испытаний; там хорошо без звука.)
2. с `-DeterministicAudio` В одиночку звук бежит в **Двойная скорость**: Устройство хранит `TickDelta = FApp::GetDeltaTime()` в начале (AudioMixerPlatformNonRealtime.cpp:119), который по-прежнему является по умолчанию 1/30 (Core/Public/Misc/AppTime.h:83), и делает так много каждый клещ (:297-303)).
3. `UnfocusedVolumeMultiplier=0.0`: Внеэкранная игра не имеет фокуса, поэтому клип молчит.
4. `-RenderOffScreen` без `-ForceRes` Нулевой "дисплей" берет свой размер от `r.SetRes` (Null/NullApplication.cpp:97-112), и запрос выше дисплея уменьшается (GameEngine.cpp:413-417).
5. `r.PSOPrecache.ProxyCreationStrategy=1` (Дефолт: объект является **не нарисованный** до тех пор, пока PSO компилируется (Engine/Private/PSOPrecache.cpp:34. Животные всплывают. Используйте 0 для записи.
6. `-Seconds=30` является переключателем двигателя: он выходит после 30 секунд тиканья, включая загрузку (LaunchEngineLoop.cpp:4709, 5692; не в судоходстве. Переименуйте его раньше `FEngineLoop::Init`.
7. NVENC преобразователи RGB Ввод с использованием **BT.601** Матрица (*измеряется*: поток помечается) `bt470bg`). Цвета меняются у игроков, которые считают BT.709. Обратиться с `scale=...:out_color_matrix=bt709` first.

## 1.Время

- `UEngine::UpdateTimeAndHandleMaxTickRate` (UnrealEngine.cpp:В фиксированной ветке (3015-3022) он устанавливает дельту на `GetFixedDeltaTime()` и продвигают часы, не спите, нет `t.MaxFPS`, Нет сглаживания, нет `MaxDeltaTime` clamp.
- Сеттеры: `static void FApp::SetUseFixedTimeStep(bool)` (App.h:673), `SetFixedDeltaTime(double)` (:662), `SetDeltaTime(double)` (:702. Можно позвонить в любое время.
- Работы в судоходстве: `bWithFixedTimeStepSupport = true` (UnrealBuildTool/Configuration/Rules/TargetRules.cs:1605). `-FPS=` и `-benchmark` не (LaunchEngineLoop.cpp:2449, 4708).
- Не использовать `bUseFixedFrameRate`/`FixedFrameRate`: это **Ждать реального времени** Когда рендеринг быстрее (UnrealEngine.cpp:3059-3105).
- Возьмите временные коды из целочисленного счетчика кадров (`t = F/60.0`), Не из накопленных поплавков.

### Что следует за фиксированным шагом, а что нет

| Система | Источник времени | Меры |
|---|---|---|
| Мир, физика, анимация, таймеры | дельта клещей | none. `MaxPhysicsDeltaTime` 1/30 выше, чем 1/60 (PhysicsSettings.cpp:22) |
| Время просмотра, автоэкспозиция, TSR, движение размыто | `World->GetTime()` (SceneView.cpp:3047), который суммирует дельту клеща (LevelTick.cpp:1584). Используется в PostProcessEyeAdaptation.cpp:750, TemporalSuperResolution.cpp:1929, SceneVisibility.cpp:5629 | ни одного |
| Слейт / UMG | **Настенные часы**, `FPlatformTime::Seconds()` (SlateApplication.cpp:1679) | `Slate.UseFixedDeltaTime 1` (По умолчанию 0) + `FSlateApplication::SetFixedDeltaTime(1.0/60.0)`. Обхватывающий виджет Tick and UMG animations. `FCurveSequence` Настенные часы: не используйте их в HUD |
| Звук на обычном устройстве | **Настенные часы** | сек. 5 |
| текстура, Nanite, VT, асинхронный пакет IO | **Настенные часы** (рабочие нити) | сек. 7 |
| Async load/level добавляет бюджеты (`s.AsyncLoadingTimeLimit`, `s.LevelStreamingActorsUpdateTimeLimit`) | мс на раму, **Настенные часы** | Загрузить все перед первым кадром |
| Пейзажная трава | `grass.MaxCreatePerFrame` 1 (LandscapeGrass.cpp:181, асинхронные задачи | Установить фазу; поднять до 16 |
| FX бюджеты (`fx.Budget.*`), динамическое разрешение | измеренный CPU/GPU время | держать `fx.Budget.Enabled` 0 и `r.DynamicRes.OperationMode` 0 |
| Оптимизация скорости обновления анимации | Количество кадров и размер экрана | `a.URO.Enable 0` |
| Видеофайлы в игре | Часы медиа | Избегайте во время записи `[U]` |

## 2. где находится окончательная картина

- `DECLARE_TS_MULTICAST_DELEGATE_TwoParams(FOnBackBufferReadyToPresent, SWindow&, ISlateViewportProvider&)`, геттер `FSlateRenderer::OnBackBufferReadyToPresent()` (SlateCore/Public/Rendering/SlateRenderer.h:329). **В 5.8 второй параметр - провайдер, а не текстура**: звонить `ViewportProvider.GetBackBufferResource()` (`#include "Slate/SlateViewportProvider.h"`, модульный двигатель).
- Трансляция на нити рендеринга после того, как Слейт нарисовал окно и до настоящего времени (SlateRHIRenderer.cpp:1288). Картина включает HUD. Для каждого окна слайд: сравните `SWindow*`.
- **`-RenderOffScreen` Имеет задний буфер.** Об этом сообщает NULL OWINK `IsRenderingOffScreen()` (Null/NullWindow.cpp:251, и Slate создает простую текстуру `SlateOffScreenViewportTexture` Вместо своп-цепи (SlateRHIRenderer.cpp:321-324, 340-356). Делегат стреляет таким же образом. PixelStreaming2 Использует этот путь (Plugins/Media/PixelStreaming2/.../VideoProducerBackBuffer.cpp:29-47).
- Формат: `r.DefaultBackBufferPixelFormat`, по умолчанию **4 = `PF_A2B10G10R10`**, 10 бит, только для чтения (SceneTextures.cpp:71). 0 = `PF_B8G8R8A8`. То же самое для цепочки свопов и текстуры вне экрана (SlateRHIRenderer.cpp:758-781). HDR Выход дает другой формат: не выключайте его.
- Название ffmpeg `PF_A2B10G10R10` (Красный в низких битах): **`x2bgr10le`** (*Измеренный*: цвета возвращаются направо `PF_B8G8R8A8`: `bgr0`.
- Государство после сланца `ERHIAccess::Present`. Верните текстуру на него.
- Один подарок на тик двигателя: Slate ticks at LaunchEngineLoop.cpp:5991, дополнительно `FSlateApplication::Tick` Звонки существуют во время загрузки, поэтому «задействуйте» каждый кадр из игровой нити (см. 4)).

### Альтернативы

| Путь | выносить приговор |
|---|---|
| `FFrameGrabber` (module **MovieSceneCapture**, `FrameGrabber.h`) | Тот же делегат, готовое кольцо. Работает, но выход есть `FColor`, 8 бит; он добавляет полноэкранный рисунок и `TArray` копия в кадре. Обратная связь |
| Расширение поля зрения, `SubscribeToPostProcessingPass(EPostProcessingPass::Tonemap, const FSceneView&, FPostProcessingPassDelegateArray&, bool)` (SceneViewExtension.h:222) | Только для исключения HUD. Для `-HUD=0` Проще скрыть виджет |
| `-dumpmovie` | Медленно: `ReadSurfaceData` + `FlushRenderingCommands()` каждый кадр (UnrealClient.cpp:71-76), затем перпиксельная альфа-петля и PNG Сжатие на игровой нити (GameViewportClient.cpp:2302, 2362). Он также вынуждает к отдельной цели рендеринга (GameEngine.cpp:215) Без звука |
| Кино Render Queue в игре | Нужна последовательность уровней и ее плагин; не подходит для жизни AI сцены |

## 3. GPU обратная связь

- `FRHIGPUTextureReadback` (RHI/Public/RHIGPUReadback.h): `EnqueueCopy`, `bool IsReady()`, `void* Lock(int32& OutRowPitchInPixels, int32* OutBufferHeight = nullptr)`, `Unlock()`. Lock/Unlock только на рендерной нити. `Lock` на `FRHIGPUMemoryReadback` Базовый класс обесценивается в 5.8.
- **`EnqueueCopy` не переключается на источник.** Используйте графический помощник `AddEnqueueCopyPass(FRDGBuilder&, FRHIGPUTextureReadback*, FRDGTextureRef, FResolveRect = {}, uint32 = 0)` (RenderGraphUtils.h:844).
- `Lock` на раме, которая не готова, безопасна: она смывает RHI Ждать и ждать забора (RHICommandList.cpp:2432, D3D12RenderTarget.cpp:850. Полное кольцо только блокирует, оно никогда не теряет кадр.
- Текстура сцены создается один раз, для первого размера (RHIGPUReadback.cpp). Изменение разрешения при записи разрывает кольцо: остановка с ошибкой.
- 2560x1440x4 = 14,7 MB на кадр. Размах шага 10240 байтов кратен 256, поэтому обычно нет набивки `Pitch != Width`.

## 4. Трубка для ffmpeg

- `FPlatformProcess::CreatePipe(void*& Read, void*& Write, bool bWritePipeLocal)` (WindowsPlatformProcess.cpp:1979). **Пассажир `true`** Для трубы к струну ребенка; в противном случае неправильный конец наследуется.
- Труба имеет размер системы по умолчанию (:1983). Достаточно. *Измеренный *, сырые кадры 1440p в `ffmpeg -f null`: 110-190 fps с трубой по умолчанию, 70-130 fps с 64 MB Сырая Win32 или названная труба ничего не дает.
- `FPlatformProcess::WritePipe(void*, const uint8*, int32, int32* OutWritten)` (:2068) является блокировкой `WriteFile`. Петля до тех пор, пока все не будет написано `FString` Перегрузка: добавляется новая линия.
- `CreateProc(URL, Parms, bLaunchDetached, bLaunchHidden, bLaunchReallyHidden, uint32* Pid, int32 Prio, WorkDir, PipeWriteChild, PipeReadChild, PipeStdErrChild)` (:521). `true, true, true` дарить `CREATE_NO_WINDOW`. Наследуются только данные ручки (:624-664)). URL Без кавычек `ffmpeg.exe` Обнаружены через PATH.
- **Закройте нашу копию прочитанного ребенка после `CreateProc`.** Иначе `WriteFile` Вечно висит, если ffmpeg умирает.
- Отправить ffmpeg сообщения Stderr `-loglevel error -nostats` и читать их вместе с `FPlatformProcess::ReadPipe`. Непрочитанные, полные блоки трубы Stderr ffmpeg.

*Измеренная скорость кодирования *, включая запуск процесса, 240 гладких кадров: HEVC main10 p5 с привязкой BT.709 преобразование 56-58 fps; HEVC с NVENC'собственный (BT.601) конверсия 68 fps; H.264 nv12 69 fps. Только конверсия около 90 fps. Трубка не является узким местом, когда кадр стоит более 18 мс; когда игра быстрее, кольцо блокируется и ничего не теряется.

Видеокоманда (установленный ffmpeg найден по имени)):
```
ffmpeg -hide_banner -loglevel error -nostats -y -f rawvideo -pixel_format x2bgr10le -video_size 2560x1440 -framerate 60 -i pipe:0
 -vf "scale=in_range=pc:out_range=tv:out_color_matrix=bt709:flags=accurate_rnd+full_chroma_int,format=p010le,setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709"
 -c:v hevc_nvenc -preset p5 -tune hq -rc vbr -cq 17 -b:v 0 -profile:v main10 -g 120 -bf 2
 -movflags +frag_keyframe+empty_moov+default_base_moof -video_track_timescale 60000 NAME.video.mp4
```
- 8-битный H.264 для старых редакторов: `format=nv12`, `-c:v h264_nvenc -profile:v high`, нет `main10`.
- `setparams` Необходимы: с выходными опциями `-color_primaries/-color_trc` Только бирки остались `unknown` (*measured*).
- **Не использовать MKV как промежуточный файл.** Его временные метки - миллисекунды; после музы `avg_frame_rate` был 120000/1999 (*С фрагментированным MP4 над каждым шагом точно 1/60 s (*измеряется*), а сбой все еще оставляет воспроизводимый файл.

Командование мксом:
```
ffmpeg -hide_banner -loglevel error -nostats -y -i NAME.video.mp4 -f f32le -ar 48000 -ac 2 -i NAME.f32 -map 0:v -map 1:a
 -af "atrim=start_sample=LAT,asetpts=PTS-STARTPTS,alimiter=limit=0.95:level=false:latency=true"
 -c:v copy -tag:v hvc1 -c:a aac -b:a 320k -movflags +faststart -video_track_timescale 60000 NAME.mp4
```
*Измеряется* с помощью синтетического клика: положение после слизи точное до 1 образца, видео 120 кадров = 2.000 с, аудио 2.000. `latency=true` требуется, или ограничитель сдвигает звук. Ограничитель нужен, потому что кран видит смесь до того, как двигатель зажимает ее до +-1 (AudioMixerCore/Private/AudioMixer.cpp:291).

Оригинальное название: The ffmpeg on This PC является GPL Не помещайте его в игровой пакет; найдите его во время выполнения (`-FFmpeg=` Путь, затем PATH).

## 5.Звук

### 5.1 Как работает двигатель
- `-DeterministicAudio` делать `FAudioDeviceManager::LoadDefaultAudioDeviceModule` груз `NonRealtimeAudioRenderer` вместо того, чтобы WASAPI (AudioDeviceManager.cpp:509, 528-532). Не ограничивается редактором или непокупкой. Не требует звуковой карты.
- Модуль есть в каждой упакованной игре: `AudioMixer` зависит от него (AudioMixer.Build.cs:27), и установленный двигатель имеет его предварительно скомпилированный для UnrealGame Развитие и судоходство.
- `Audio::FMixerPlatformNonRealtime` не имеет нити рендеринга (`RunInternal` возвращает 0, .cpp:316). Звук вычисляется только `NONREALTIMEAUDIORENDERER_API void RenderAudio(double NumSecondsToRender)` (заголовок:19, .cpp:55: целые буферы до тех пор, пока не будет достигнута запрошенная сумма.
- `OpenFileToWriteAudioTo` Не экспортируется (заголовок:20): не использовать его. `au.nrt.RenderFrameSize` иметь **никакого эффекта** (Его использование комментируется, .cpp:198).
- Movie Render Graph делает то, что нужно: `au.nrt.RenderEveryTick 0`, `Update(true)`, `RenderAudio(1/fps)` (Plugins/MovieScene/MovieRenderPipeline/.../Graph/MovieGraphDefaultAudioRenderer.cpp:226-259).

### 5.2 Буфер = один видеокадр
`-AudioCallbackBufferFrameSize=800 -AudioNumBuffersToEnqueue=2` (Engine/Private/AudioDevice.cpp:449-455; должно быть кратно 4). 800/48000 = 1/60 Точно, так что один звонок дает один буфер. Объем и расстояние рампы проходят через один буфер (AudioMixerSourceManager.cpp:3157, 3469), поэтому 800 дает плавный пандус от клеща к клещам. MRQ's 32 выборки будут давать шаги при 60 Гц.

### 5.3 Нити и порядок
- В упакованной игре аудио нить включена (`[Audio] UseAudioThread=true`, BaseEngine.ini:1772). `FAudioDevice::Update` Очередь в конце `UGameEngine::Tick` (GameEngine.cpp:2096).
- очередь `RenderAudio` через `FAudioThread::RunCommandOnAudioThread` из `FCoreDelegates::OnEndFrame` (LaunchEngineLoop.cpp:6127), затем `FAudioCommandFence::BeginFence()` + `Wait()`. Он бежит после этого клеща `Update` И не может с ним соревноваться `RenderAudio` на игровом поле, как MRQ Да, это гонка здесь.
- **Звони `RenderAudio` На каждом шагу от стартапа**, также при загрузке и выбрасывании образцов. В противном случае очередь команд источника растет без ограничений (AudioMixerSourceManager.cpp:4240).

### 5.4 Нажатие
`ISubmixBufferListener` (Engine/Public/ISubmixBufferListener.h) На главном субмиксе: `FAudioDevice::RegisterSubmixBufferListener(TSharedRef<ISubmixBufferListener, ESPMode::ThreadSafe>, USoundSubmix&)` (AudioDevice.h:988) вместе с `GetMainSubmixObject()` (:977. Он также получает тихие буферы (AudioMixerSubmix.cpp:1447), поэтому поток не имеет пробелов. Субмиксы с собственной конечной точкой не включены.

### 5.5 Настройки и смещения
| квар | по умолчанию | Запись | Почему |
|---|---|---|---|
| `au.nrt.RenderEveryTick` | 1 | **0** | Мы ездим |
| `au.ForceSyncAudioDecodes` | 0 | **1** | Звуковой старт не зависит от скорости работы (AudioMixerSourceDecode.cpp:13) |
| `au.streamcaching.ForceBlockForLoad` | 0 | **1** | Нет отверстий, пока кусок загружается |
| `au.MetaSound.EnableAsyncGeneratorBuilder` | 1 | **0** | если MetaSounds используются |
| `au.NeverDisableSubmixes` | 0 | 1 | Постоянное время воздействия |
| `au.NeverMuteNonRealtimeAudioDevices` | 0 | 1 | как бы MRQ |

Ожидаемое смещение: звук, первый блок которого не кэширован, нуждается в еще одном клеще, потому что первый декод всегда отвечает "не готов"" (AudioMixerSource.cpp:1026-1062. Так что 0-1 кадр, плюс внешний вид перед мастер-эффектами. MRQ снимает 7 кадров по умолчанию в режиме отдельного процесса, "эмпирически измеренном" (MovieGraphDefaultAudioRenderer.cpp:29).
**калибровать один раз:** `-RecordSyncTest`: на кадрах 60, 120, 180 нарисуйте белую полноэкранную коробку и позвоните `PlaySound2D` Сравните первый белый кадр с первым громким образцом, поместите разницу в `LAT`. Повторять после изменений мастер-эффектов.

### 5.6 Альтернатива: собственный офлайн-миксер
Пишите за кадр, трансформируемый слушателем, и за звук: id, start frame, position, gain, pitch Python (задержка = distance/343, Дистанционный фильтр, сковородка. Независимо от смесителя двигателя, но все должно быть написано дважды. Только в случае выхода из строя 5.1-5.5.

## 6. Кодер без ffmpeg

- **Автор статьи для Media Foundation (рекомендуемый запасной вариант)).** Порт `Plugins/MovieScene/MovieRenderPipeline/Source/MovieRenderPipelineMP4Encoder/Private/Windows/MoviePipelineMP4Encoder.cpp`. Класс является частным и не экспортируется, поэтому возьмите образец: `MFCreateSinkWriterFromURL` с `MF_READWRITE_ENABLE_HARDWARE_TRANSFORMS` (:806-815), ARGB32 in, H.264 + AAC MP4, написанный автором Windows. Ссылка `mfplat.lib mfreadwrite.lib mfuuid.lib`. Только 8 бит: преобразуйте 10->8 в строку автора `MF_MT_DEFAULT_STRIDE`, Или картинка может быть перевернута.
- `Plugins/Experimental/AVCodecs/NVCodecs` (NVENC из одного RHI текстура: экспериментальная, предустановленная для потоковой передачи, возвращает пакеты без контейнера; потребности `MP4Utilities/MP4Muxer` Больше работы, не рекомендуется.
- `GameplayMediaEncoder`: Уменьшается с 5,4.
- Последнее средство: запишите необработанный поток на диск (0,9) GB за секунду видео) и кодировать позже. Всего на несколько секунд.

## 7. Успокойся до кадра 0, а затем оставайся блокирующим

Установка = все верно для 30 клещей подряд, затем еще 120 клещей и не менее 3 с в реальном времени с камерой в ее начальной позе (TSR История, экспозиция, Lumen, Nanite, Ограничьте 90 с, затем зарегистрируйте то, чего не хватает, и запишите все равно.
- `GetNumAsyncPackages() == 0` (UObjectGlobals.h:1141).
- `FShaderPipelineCache::NumPrecompilesRemaining() == 0` (уже включает активные запросы precache, ShaderPipelineCache.cpp:884).
- `IStreamingManager::Get().StreamAllResources(0.f) == 0` Каждый 10-й клещ смывает рендеринг и ждет до конца `LoadMapTimeLimit`, 5 s (ContentStreaming.cpp:872).
- Мировой раздел, если используется: `UWorldPartitionSubsystem::IsAllStreamingCompleted()`.
- Трава: `ALandscapeProxy::UpdateGrass(const TArray<FVector>& Cameras, bool bForceSync = false)` с `true` один раз (LandscapeProxy.h:1174).
- Nanite иметь **Общественный призыв «все страницы загружены»** (NaniteStreamingManager.h). Отсюда фиксированные кадры плюс реальные секунды IO Запускается в реальном времени, поэтому медленная игра дает ему больше времени на кадр, а не меньше.

Во время записи один раз на клеща как MRQ делать (MoviePipelineRendering.cpp:659-663): `UpdateResourceStreaming(1/60, true)`, затем `BlockTillAllRequestsFinished(2.f)`, с `r.Streaming.SyncStatesWhenBlocking 1`.

The AI не должен начинаться до первого записанного кадра: держите сценарий до тех пор, пока не `OnRoll`.
Для повторяемых клипов также сеют наши собственные случайные потоки из `-Seed=`; `-FixedSeed` только покрытие `FMath::Rand`. Bit-идентичное видео невозможно (GPU, асинхронный IO).

## 8. Качественные лаки для записи

Настроить `ECVF_SetByCode` (выше масштабируемости, профиля устройства и командной строки; IConsoleManager.h:150-187). `Set` Из кода также работает на только для чтения cvars.

| квар | по умолчанию | Запись | Замечание |
|---|---|---|---|
| `r.ScreenPercentage` | 0 = автоматический размер дисплея | **100** | Без него 1440p становится ниже родного (LegacyScreenPercentageDriver.cpp:18, 38) |
| `r.DynamicRes.OperationMode` | 0 | 0 | |
| `r.AntiAliasingMethod` | 4 (TSR) | 4 | держать TSR в 100 % |
| `r.TSR.History.ScreenPercentage` | 100; Эпические и кинематографические 200 | **200** | Основная настройка резкости (BaseScalability.ii: 85-105; расходы VRAM |
| `r.TSR.History.R11G11B10` | 1 | 0 | как кинематографический |
| `r.Tonemapper.Sharpen` | -1) Последующий процесс) | 0.3-0.5 | вкус; больше дает гало на иголки |
| `r.MotionBlur.TargetFPS` | -1, значение постпроцесса **30** (Scene.cpp:648) | **60** | с 30 размытие в два раза длиннее при 60 fps (SceneVisibility.cpp:5659) |
| `r.MotionBlur.Amount` | -1 (пост-процесс, 0,5)) | 0.35-0.5 | 0,5 = полукадровый затвор; меньше для быстрых поворотов камеры |
| `r.MotionBlur.HalfResGather` | 1 | 0 | |
| `r.LUT.Size` | 32 | 64 | Меньше бросков, как MRQ |
| `r.SkyLight.RealTimeReflectionCapture.TimeSlice` | 1 | 0 | как MRQ |
| `r.VolumetricRenderTarget.Mode` | 0 | 3 | перпиксельные облака как MRQ, Дорого: тест первый |
| `r.PSOPrecache.ProxyCreationStrategy` | 1 | **0** | ждать, а не прятаться; установить перед картой нагрузки |
| `r.Streaming.PoolSize` | 1000 (Эпический), 3000 (Кинематический)) | 3000 | Смотреть 12 GB |
| `r.Streaming.FramesForFullUpdate` | 5 | 0 | |
| `r.Nanite.Streaming.StreamingPoolSize` | 512 | 1024 | |
| `r.Nanite.Streaming.QualityScale.MinQuality` | 0.3 | 1.0 | Отсутствие скрытой потери деталей, когда бассейн полон |
| `r.VSync` | 0 | 0 | Вопрос только в окне |
| `a.URO.Enable` | 1 | 0 | Далекие животные оживляют каждый кадр |
| `grass.MaxCreatePerFrame` | 1 | 16 | |
| `Slate.UseFixedDeltaTime`, `Slate.bAllowThrottling` | 0, 1 | 1, 0 | |

Также `GAreScreenMessagesEnabled = false`. Не звоните `UGameUserSettings::SaveSettings()` в этом режиме.

## 9.Рецепт кода

Игровой модуль Build.cs, частный: `"Slate","SlateCore","RHI","RenderCore","ApplicationCore","AudioMixer","AudioMixerCore","SignalProcessing","NonRealtimeAudioRenderer"` рядом с `Core, CoreUObject, Engine`. Никаких плагинов.

**A. `DinoHunterCore`, `LoadingPhase: PostConfigInit`.** Эта фаза проходит внутри `AppInit` (LaunchEngineLoop.cpp:2779 -> 6809, ранее `FSlateApplication::Create` (:3119) и перед звуковым входом, так что добавленные здесь переключатели работают как набранные `Default` фазовый модуль `-RenderOffScreen` Придёт слишком поздно.
```cpp
void DinoRecEarlyInit()   // call from FDinoHunterCoreModule::StartupModule()
{
	const TCHAR* Cmd = FCommandLine::Get();
	FString Rec;
	if (!FParse::Value(Cmd, TEXT("Record="), Rec, false)) { return; }
	// -Seconds= is renamed to -ClipSeconds= in this module as well, see packaging.md
	FString Extra = TEXT(" -DeterministicAudio -AudioCallbackBufferFrameSize=800 -AudioNumBuffersToEnqueue=2")
	                TEXT(" -ResX=2560 -ResY=1440 -ForceRes -Windowed -Unattended");
	if (!FParse::Param(Cmd, TEXT("OnScreen"))) { Extra += TEXT(" -RenderOffScreen"); }
	FCommandLine::Append(*Extra);
	FApp::SetUseFixedTimeStep(true);
	FApp::SetFixedDeltaTime(1.0 / 60.0);
	FApp::SetDeltaTime(1.0 / 60.0);            // read by the audio device at init (trap 2)
	FApp::SetUnfocusedVolumeMultiplier(1.f);
}
```

**B. Регистратор, игровой модуль.**
```cpp
// DinoRecorder.h
#pragma once
#include "CoreMinimal.h"
class UWorld;
namespace DinoRec
{
	void Start(UWorld* World);     // from GameMode::BeginPlay, does nothing without -Record=
	bool IsActive();               // hold the scenario while IsActive() && !IsRolling()
	bool IsRolling();
	void Event(const TCHAR* Type, const FString& ExtraJson = FString()); // ExtraJson: "\"species\":\"TRex\",\"dist\":61.5"
	void RequestStop();            // also stops by itself after -ClipSeconds=
	extern FSimpleMulticastDelegate OnRoll;
}
```
```cpp
// DinoRecorder.cpp
#include "DinoRecorder.h"
#include "AudioDevice.h"
#include "AudioDeviceManager.h"
#include "AudioMixerDevice.h"
#include "AudioMixerPlatformNonRealtime.h"
#include "AudioThread.h"
#include "Containers/SpscQueue.h"
#include "ContentStreaming.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "Framework/Application/SlateApplication.h"
#include "HAL/FileManager.h"
#include "HAL/PlatformProcess.h"
#include "HAL/Runnable.h"
#include "HAL/RunnableThread.h"
#include "ISubmixBufferListener.h"
#include "Misc/CommandLine.h"
#include "Misc/CoreDelegates.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "RenderGraphUtils.h"
#include "RenderingThread.h"
#include "RHIGPUReadback.h"
#include "ShaderPipelineCache.h"
#include "Slate/SlateViewportProvider.h"
#include "Sound/SoundSubmix.h"
#include "Widgets/SWindow.h"

DEFINE_LOG_CATEGORY_STATIC(LogDinoRec, Log, All);

namespace DinoRec
{
FSimpleMulticastDelegate OnRoll;
static constexpr int32 Fps = 60, Width = 2560, Height = 1440, FrameBytes = Width * Height * 4;
static constexpr int32 RingSize = 4, PoolSize = 6;

class FAudioTap final : public ISubmixBufferListener
{
public:
	FCriticalSection CS; TArray<float> Samples; std::atomic<bool> bCapture{ false };
	virtual void OnNewSubmixBuffer(const USoundSubmix*, float* Data, int32 Num, int32, const int32, double) override
	{
		if (bCapture) { FScopeLock L(&CS); Samples.Append(Data, Num); }
	}
	virtual const FString& GetListenerName() const override { static const FString N(TEXT("DinoRecorder")); return N; }
};

// Owns the ffmpeg process. Producer = render thread, consumer = this thread.
class FVideoWriter final : public FRunnable
{
public:
	bool Open(const FString& Exe, const FString& Args)
	{
		void *InR = nullptr, *InW = nullptr, *ErrW = nullptr;
		if (!FPlatformProcess::CreatePipe(InR, InW, true) || !FPlatformProcess::CreatePipe(ErrR, ErrW, false)) { return false; }
		uint32 Pid = 0;
		Proc = FPlatformProcess::CreateProc(*Exe, *Args, true, true, true, &Pid, 0, nullptr, nullptr, InR, ErrW);
		FPlatformProcess::ClosePipe(InR, ErrW);          // our copies of the child's ends
		PipeW = InW;
		if (!Proc.IsValid()) { return false; }
		FreeEv = FPlatformProcess::GetSynchEventFromPool(false);
		FullEv = FPlatformProcess::GetSynchEventFromPool(false);
		Pool.SetNum(PoolSize);
		for (int32 i = 0; i < PoolSize; ++i) { Pool[i].SetNumUninitialized(FrameBytes); FreeQ.Enqueue(i); }
		Thread = FRunnableThread::Create(this, TEXT("DinoRecWriter"), 0, TPri_AboveNormal);
		return Thread != nullptr;
	}
	uint8* Acquire(int32& Index)                          // render thread; blocks = back pressure
	{
		while (true)
		{
			if (TOptional<int32> I = FreeQ.Dequeue()) { Index = *I; return Pool[Index].GetData(); }
			FreeEv->Wait(100);
		}
	}
	void Submit(int32 Index) { FullQ.Enqueue(Index); FullEv->Trigger(); }
	virtual uint32 Run() override
	{
		while (true)
		{
			TOptional<int32> I = FullQ.Dequeue();
			if (!I) { if (bEnd && FullQ.IsEmpty()) { break; } FullEv->Wait(50); continue; }
			for (int32 Off = 0; !bFailed && Off < FrameBytes;)
			{
				int32 N = 0;
				if (!FPlatformProcess::WritePipe(PipeW, Pool[*I].GetData() + Off, FrameBytes - Off, &N) || N <= 0) { bFailed = true; }
				Off += N;
			}
			FreeQ.Enqueue(*I); FreeEv->Trigger();         // recycle also after a failure, or the render thread hangs
			const FString Err = FPlatformProcess::ReadPipe(ErrR);
			if (!Err.IsEmpty()) { UE_LOG(LogDinoRec, Warning, TEXT("ffmpeg: %s"), *Err); }
		}
		return 0;
	}
	int32 Close()
	{
		bEnd = true; FullEv->Trigger();
		Thread->WaitForCompletion(); delete Thread; Thread = nullptr;
		FPlatformProcess::ClosePipe(nullptr, PipeW);      // EOF for ffmpeg
		FPlatformProcess::WaitForProc(Proc);
		const FString Err = FPlatformProcess::ReadPipe(ErrR);
		if (!Err.IsEmpty()) { UE_LOG(LogDinoRec, Warning, TEXT("ffmpeg: %s"), *Err); }
		int32 Code = -1; FPlatformProcess::GetProcReturnCode(Proc, &Code); FPlatformProcess::CloseProc(Proc);
		FPlatformProcess::ClosePipe(ErrR, nullptr);
		FPlatformProcess::ReturnSynchEventToPool(FreeEv); FPlatformProcess::ReturnSynchEventToPool(FullEv);
		return bFailed ? -1 : Code;
	}
	std::atomic<bool> bFailed{ false }, bEnd{ false };
private:
	FProcHandle Proc; void* PipeW = nullptr; void* ErrR = nullptr;
	FRunnableThread* Thread = nullptr; FEvent* FreeEv = nullptr; FEvent* FullEv = nullptr;
	TArray<TArray64<uint8>> Pool; TSpscQueue<int32> FreeQ, FullQ;
};

enum class EState : uint8 { Off, Settling, Rolling, Done };
struct FRec
{
	EState State = EState::Off;
	FString Base, FFmpeg = TEXT("ffmpeg.exe");
	TWeakObjectPtr<UWorld> World;
	int64 Frame = 0, MaxFrames = 0; int32 GoodTicks = 0, WarmTicks = 0, Ticks = 0; double T0 = 0, TSettled = 0;
	TSharedPtr<FAudioTap, ESPMode::ThreadSafe> Tap;
	Audio::FMixerPlatformNonRealtime* Nrt = nullptr;
	FAudioCommandFence Fence; TUniquePtr<FArchive> Pcm; int64 PcmSamples = 0;
	FVideoWriter Video; TArray<FString> Events; bool bStop = false;
	const SWindow* Window = nullptr;
	// render thread only
	TUniquePtr<FRHIGPUTextureReadback> Ring[RingSize]; int32 Head = 0, Count = 0; bool bArmed = false; int64 Captured = 0;
};
static FRec* R = nullptr;                                 // never freed: static destruction order

static void Harvest_RT()                                  // oldest slot -> writer
{
	FRHIGPUTextureReadback& RB = *R->Ring[R->Head];
	int32 Pitch = 0, H = 0, Index = 0;
	const uint8* Src = static_cast<const uint8*>(RB.Lock(Pitch, &H));   // waits for the GPU when needed
	uint8* Dst = R->Video.Acquire(Index);
	if (Pitch == Width) { FMemory::Memcpy(Dst, Src, FrameBytes); }
	else { for (int32 Y = 0; Y < Height; ++Y) { FMemory::Memcpy(Dst + int64(Y) * Width * 4, Src + int64(Y) * Pitch * 4, Width * 4); } }
	RB.Unlock();
	R->Video.Submit(Index);
	R->Head = (R->Head + 1) % RingSize; --R->Count;
}

static void OnBackBuffer_RT(SWindow& Win, ISlateViewportProvider& Provider)
{
	if (&Win != R->Window || !R->bArmed) { return; }
	R->bArmed = false;
	FRHITexture* Tex = Provider.GetBackBufferResource();
	if (!Tex || Tex->GetDesc().Extent != FIntPoint(Width, Height) || Tex->GetDesc().Format != PF_A2B10G10R10)
	{
		UE_LOG(LogDinoRec, Fatal, TEXT("Back buffer is not 2560x1440 PF_A2B10G10R10"));
		return;
	}
	if (R->Count == RingSize) { Harvest_RT(); }
	const int32 Slot = (R->Head + R->Count) % RingSize;
	if (!R->Ring[Slot]) { R->Ring[Slot] = MakeUnique<FRHIGPUTextureReadback>(TEXT("DinoRecReadback")); }
	{
		FRDGBuilder GraphBuilder(FRHICommandListImmediate::Get());
		FRDGTextureRef Src = RegisterExternalTexture(GraphBuilder, Tex, TEXT("DinoRecBackBuffer"));
		AddEnqueueCopyPass(GraphBuilder, R->Ring[Slot].Get(), Src);
		GraphBuilder.SetTextureAccessFinal(Src, ERHIAccess::Present);
		GraphBuilder.Execute();
	}
	++R->Count; ++R->Captured;
	while (R->Count > 0 && R->Ring[R->Head]->IsReady()) { Harvest_RT(); }
}

static void SetCVar(const TCHAR* Name, const TCHAR* Value)
{
	if (IConsoleVariable* V = IConsoleManager::Get().FindConsoleVariable(Name)) { V->Set(Value, ECVF_SetByCode); }
	else { UE_LOG(LogDinoRec, Warning, TEXT("cvar %s not found"), Name); }
}

static bool IsSettled()
{
	if (GetNumAsyncPackages() > 0 || FShaderPipelineCache::NumPrecompilesRemaining() > 0) { return false; }
	return R->Ticks % 10 != 0 || IStreamingManager::Get().StreamAllResources(0.f) == 0;
}

static void Finish()
{
	FlushRenderingCommands();
	ENQUEUE_RENDER_COMMAND(DinoRecDrain)([](FRHICommandListImmediate&)
	{
		while (R->Count > 0) { Harvest_RT(); }
		for (TUniquePtr<FRHIGPUTextureReadback>& Slot : R->Ring) { Slot.Reset(); }
	});
	FlushRenderingCommands();
	R->Tap->bCapture = false; R->Pcm->Close(); R->Pcm.Reset();
	const int32 VideoCode = R->Video.Close();
	FString Json = FString::Printf(TEXT("{\"fps\":60,\"width\":2560,\"height\":1440,\"frames\":%lld,\"events\":[\n"), R->Frame);
	Json += FString::Join(R->Events, TEXT(",\n")) + TEXT("\n]}\n");
	FFileHelper::SaveStringToFile(Json, *(R->Base / TEXT("events.json")), FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
	int32 Lat = 0; FParse::Value(FCommandLine::Get(), TEXT("RecordAudioOffset="), Lat);   // samples, from the sync test
	const FString Args = FString::Printf(TEXT("-hide_banner -loglevel error -nostats -y -i \"%s\" -f f32le -ar 48000 -ac 2 -i \"%s\" -map 0:v -map 1:a ")
		TEXT("-af \"atrim=start_sample=%d,asetpts=PTS-STARTPTS,alimiter=limit=0.95:level=false:latency=true\" -c:v copy -tag:v hvc1 ")
		TEXT("-c:a aac -b:a 320k -movflags +faststart -video_track_timescale 60000 \"%s\""),
		*(R->Base / TEXT("video.mp4")), *(R->Base / TEXT("audio.f32")), Lat, *(R->Base + TEXT(".mp4")));
	uint32 Pid = 0; int32 MuxCode = -1;
	FProcHandle P = FPlatformProcess::CreateProc(*R->FFmpeg, *Args, true, true, true, &Pid, 0, nullptr, nullptr);
	if (P.IsValid()) { FPlatformProcess::WaitForProc(P); FPlatformProcess::GetProcReturnCode(P, &MuxCode); FPlatformProcess::CloseProc(P); }
	// Self-check: these three must agree, otherwise the clip is not in sync.
	const bool bOk = VideoCode == 0 && MuxCode == 0 && R->Captured == R->Frame && R->PcmSamples == R->Frame * 1600;
	UE_LOG(LogDinoRec, Display, TEXT("RECORD %s frames=%lld captured=%lld audio=%lld ffmpeg=%d mux=%d"),
		bOk ? TEXT("OK") : TEXT("FAILED"), R->Frame, R->Captured, R->PcmSamples / 1600, VideoCode, MuxCode);
	R->State = EState::Done;
	FPlatformMisc::RequestExitWithStatus(false, bOk ? 0 : 3);
}

static void OnBeginFrame()
{
	if (R->State == EState::Rolling)
	{
		ENQUEUE_RENDER_COMMAND(DinoRecArm)([](FRHICommandListImmediate&) { R->bArmed = true; });
	}
}

static void OnEndFrame()
{
	if (R->State == EState::Done) { return; }
	++R->Ticks;
	if (Audio::FMixerPlatformNonRealtime* Nrt = R->Nrt)
	{
		FAudioThread::RunCommandOnAudioThread([Nrt]() { Nrt->RenderAudio(1.0 / Fps); });
		R->Fence.BeginFence(); R->Fence.Wait();
	}
	if (R->State == EState::Settling)
	{
		const double Now = FPlatformTime::Seconds();
		const bool bTimeout = Now - R->T0 > 90.0;
		if (R->WarmTicks == 0) { R->GoodTicks = IsSettled() ? R->GoodTicks + 1 : 0; }
		if (R->GoodTicks >= 30 || bTimeout) { if (R->WarmTicks++ == 0) { R->TSettled = Now; } }
		if (R->WarmTicks > 120 && Now - R->TSettled > 3.0)
		{
			if (bTimeout) { UE_LOG(LogDinoRec, Warning, TEXT("Not settled after 90 s, recording anyway")); }
			R->Tap->bCapture = true; R->State = EState::Rolling;   // the next tick is frame 0
			OnRoll.Broadcast();
		}
		return;
	}
	if (R->State != EState::Rolling) { return; }
	{
		TArray<float> S; { FScopeLock L(&R->Tap->CS); S = MoveTemp(R->Tap->Samples); R->Tap->Samples.Reset(); }
		R->Pcm->Serialize(S.GetData(), S.Num() * sizeof(float)); R->PcmSamples += S.Num();
	}
	++R->Frame;
	if (R->bStop || (R->MaxFrames > 0 && R->Frame >= R->MaxFrames) || R->Video.bFailed) { Finish(); return; }
	IStreamingManager::Get().UpdateResourceStreaming(1.f / Fps, true);
	IStreamingManager::Get().BlockTillAllRequestsFinished(2.f);
}

void Start(UWorld* World)
{
	FString Rec;
	if (R || !World || !FParse::Value(FCommandLine::Get(), TEXT("Record="), Rec, false)) { return; }
	R = new FRec; R->World = World;
	R->Base = FPaths::IsRelative(Rec) ? FPaths::ConvertRelativePathToFull(FPaths::LaunchDir(), Rec) : Rec;
	FParse::Value(FCommandLine::Get(), TEXT("FFmpeg="), R->FFmpeg, false);
	float Seconds = 0.f; FParse::Value(FCommandLine::Get(), TEXT("ClipSeconds="), Seconds); R->MaxFrames = FMath::RoundToInt64(Seconds * Fps);
	IFileManager::Get().MakeDirectory(*R->Base, true);

	const TCHAR* CVars[][2] = {
		{ TEXT("au.nrt.RenderEveryTick"), TEXT("0") }, { TEXT("au.ForceSyncAudioDecodes"), TEXT("1") },
		{ TEXT("au.streamcaching.ForceBlockForLoad"), TEXT("1") }, { TEXT("r.ScreenPercentage"), TEXT("100") } /* ... rest of 5.5, 7, 8 */ };
	for (const auto& C : CVars) { SetCVar(C[0], C[1]); }
	FSlateApplication::SetFixedDeltaTime(1.0 / Fps);
	GAreScreenMessagesEnabled = false;

	R->Tap = MakeShared<FAudioTap, ESPMode::ThreadSafe>();
	if (FAudioDevice* Dev = GEngine->GetMainAudioDeviceRaw())
	{
		Audio::IAudioMixerPlatformInterface* Plat = static_cast<Audio::FMixerDevice*>(Dev)->GetAudioMixerPlatform();
		if (Plat && Plat->IsNonRealtime()) { R->Nrt = static_cast<Audio::FMixerPlatformNonRealtime*>(Plat); }
		Dev->RegisterSubmixBufferListener(R->Tap.ToSharedRef(), Dev->GetMainSubmixObject());
	}
	if (!R->Nrt) { UE_LOG(LogDinoRec, Error, TEXT("No non-realtime audio device: check -DeterministicAudio, -benchmark, -nosound")); }

	R->Pcm.Reset(IFileManager::Get().CreateFileWriter(*(R->Base / TEXT("audio.f32"))));
	const FString Args = FString::Printf(TEXT("<video command of sec. 4> \"%s\""), *(R->Base / TEXT("video.mp4")));
	if (!R->Pcm || !R->Video.Open(R->FFmpeg, Args)) { UE_LOG(LogDinoRec, Fatal, TEXT("Cannot start %s"), *R->FFmpeg); }

	R->Window = GEngine->GameViewport->GetWindow().Get();
	R->T0 = FPlatformTime::Seconds(); R->State = EState::Settling;
	FSlateApplication::Get().GetRenderer()->OnBackBufferReadyToPresent().AddStatic(&OnBackBuffer_RT);
	FCoreDelegates::OnBeginFrame.AddStatic(&OnBeginFrame);
	FCoreDelegates::OnEndFrame.AddStatic(&OnEndFrame);
}
bool IsActive()  { return R != nullptr; }
bool IsRolling() { return R && R->State == EState::Rolling; }
void RequestStop() { if (R) { R->bStop = true; } }
void Event(const TCHAR* Type, const FString& ExtraJson)
{
	if (!IsRolling()) { return; }
	R->Events.Add(FString::Printf(TEXT("{\"t\":%.4f,\"frame\":%lld,\"type\":\"%s\"%s%s}"), double(R->Frame) / Fps, R->Frame, Type,
		ExtraJson.IsEmpty() ? TEXT("") : TEXT(","), *ExtraJson));
}
}
```

Примечания к коду
- `r.PSOPrecache.ProxyCreationStrategy`, `r.TSR.*`, размеры бассейнов и `au.nrt.RenderEveryTick` должен быть установлен **Прежде чем карта загрузится**: Вызовите тот же список из `FCoreDelegates::GetOnPostEngineInit()` И обработчик тоже `Start()` запускает движок рендеринга самого звука, с правильной скоростью благодаря `SetDeltaTime`.
- Событие, поднятое во время клеща, относится к кадру, нарисованному в конце этого клеща `t = Frame/60` правильно без коррекции. Поднять события на игровую нить.
- `t` Если звук пули задерживается на расстоянии в игре, звук приходит позже, чем в игре `shot` или `hit` Событие: это правильно.
- Результат для `-Record=Clips/trex_night`: `Clips/trex_night.mp4`, `Clips/trex_night/events.json`, плюс `video.mp4` и `audio.f32`, которые могут быть удалены после `RECORD OK`.
- Код выхода 0 только тогда, когда кадры изображений, аудиокадры и счетчик клещей согласны.

## 10. Порядок проведения испытаний
1. 5-секундный клип пустой сцены: лог говорит `RECORD OK`; `ffprobe -show_entries stream=nb_frames,avg_frame_rate,color_space,duration`; Ожидаем 300, 60/1, bt709, 5.0.
2. `-RecordSyncTest`: Найдите аудио смещение и сохраните его как по умолчанию `-RecordAudioOffset=`.
3. Питч: играть 1 кГц тон и измерить его. 2 кГц или 500 Гц означает ловушка 2.
4. То же самое `-Seed=` при 60 и при 15 визуализированных fps (повышение нагрузки): события должны иметь одинаковые кадры.
5. Быстрый поворот на 180 градусов после кадра 0: ищите выскакивающие деревья и размытые текстуры, затем поднимите бассейны сек. 8.
6. Убить ffmpeg в диспетчере задач во время клипа: игра должна закончиться выходным кодом 3, а не висеть.
