using UnrealBuildTool;

public class DinoAudio : ModuleRules
{
	public DinoAudio(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
		PublicDependencyModuleNames.AddRange(new string[] { "Core", "CoreUObject", "Engine", "DinoCore" });
		PrivateDependencyModuleNames.AddRange(new string[] { "AudioMixer", "AudioMixerCore", "SignalProcessing", "NonRealtimeAudioRenderer", "Synthesis", "Json" });
	}
}
