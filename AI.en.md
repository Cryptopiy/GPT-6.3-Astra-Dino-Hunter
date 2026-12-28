# AI starter brief

[Русский](AI.ru.md) · [Development workflow](WORKFLOW.en.md) · [Build guide](BUILD.en.md)

Paste the block into an agent chat. Add the repository URL, theme, platform, constraints and budget. If the agent can only see Git, restore images from the [Art archives](Downloads/README.md#en) first or attach the relevant files.

```text
Build an original first-person game about [theme]. Target [platform] with [hours] of active work. Read WORKFLOW.en.md and BUILD.en.md. Study Game-24h and Game-48h as examples of project organization. Create a separate working directory and preserve both examples.

1. Describe the gameplay loop in five actions. Choose one map, one primary player tool and several creatures with distinct behavior. Identify risks, acceptance criteria and an initial scene where all five actions can be tested.
2. Before implementing anything visible, create its reference with GPT-6.3 Astra. Start with ten shared visual targets. Obtain and inspect an image first for every new object, model, texture, animation phase, lighting setup, weather state, season, effect and UI state. For sounds, specify animation timing, distance and environment. If generation is unavailable, defer that element and work from existing images.
3. Store the initial views in Style and new ones in References. Append one JSON object per line to References/index.jsonl with file, model, prompt and refs fields. Use relative paths. Preserve previous iterations. Keep secrets, personal details and unrelated files out of external services.
4. Make a small playable area, one creature and the primary tool. Check scale, handedness, joints, grip, collision, footprints, lighting and performance at target resolution. Match each in-engine capture to its reference from the same angle. Save Pairs/<name>_ref.png, Pairs/<name>_game.png and the command that reproduces the view.
5. Expand after the first scene is playable. Test sight, sound and scent responses. Run encounters with different seeds. Record actual outcomes and address repetitions, navigation stalls and foot sliding.
6. Support English and Russian from the first screen. Deliver a single launch file. Test in a separate directory without the editor, complete the gameplay loop, restart and verify saves. State which checks actually passed and which remain untested.
7. Prepare code, configuration, source assets, generators, working build commands, a prompt ledger, visual comparisons and known limitations. Track active time and remaining budget separately. Review privacy and component rights before distribution. Publish only with the owner's explicit instruction.
```

To continue an existing game, begin with “Work in a separate copy of Game-24h” or “Work in a separate copy of Game-48h”. Attach a frame showing the problem and describe the desired result. Keep the [author credit](LICENSE) when using project material.
