[Русский · машинный перевод](sound-runtime.ru.md)

<!-- archive -->

AREA: Sound in the game. Sandbox `snd`. You own Source/DinoHunter/Sound, /Game/Audio, Scripts/ue/audio_import.py, Docs/SOUND_RUNTIME.md. The WAV files come from the synthesis agent (Source_Assets/audio, Docs/AUDIO.md; many exist already, more arrive). Interface fixed in Sound/DinoSound.h.

1. Import script: WAV -> USoundWave in /Game/Audio (compression, loop flags, loudness), table of names, idempotent.
2. Playback: 3D positional with believable distance laws (level at 1 m in dB), air and vegetation low-pass, occlusion by terrain, delay by the speed of sound for far loud events (shots, thunder, calls), echo of the place (closed forest, meadow, lake basin with mountain return) by convolution or a cheap engine reverb with our impulse responses, smooth change between places; voice limits and priorities; ducking for near shots with a short ringing, no clipping; listener follows the active camera.
3. Beds: forest, meadow, shore, night, winter, wind in needles / leaves / grass from the wind vector and the gusts travelling through, rain on leaves / water / ground by intensity and canopy, river and stream sound that comes from the nearest stretches of real water (moving emitters along the shore line), thunder from the Nature callbacks; dawn chorus; many small positional one-shots (rustle, creak, drop, distant call) placed by zone, hour, season, weather with random timing. `Hush` makes small life silent round a predator and after a shot, returning slowly.
4. The hunter: steps by surface and stance, cloth, breath, heartbeat; rifle events by exact animation time marks.
5. Animals: voices per species and situation with individual pitch, steps by mass, breathing near by, bodies in bushes.
6. `BackgroundDb` consistent with what is audible; register it as UDinoStimulusSubsystem::MaskingProvider.
7. Must work with the offline audio device of the recorder (Docs/CAPTURE.md): deterministic, driven by game time. Test by recording WAVs of small scenes through it and analysing them (spectrogram pictures, loudness over time, no drop-outs, distances right).
