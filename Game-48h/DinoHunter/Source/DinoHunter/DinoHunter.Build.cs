using UnrealBuildTool;

public class DinoHunter : ModuleRules
{
	public DinoHunter(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
		PublicDependencyModuleNames.AddRange(new string[] { "Core", "CoreUObject", "Engine", "InputCore", "EnhancedInput", "UMG", "Slate", "SlateCore", "DinoCore", "DinoWorld", "DinoCreature", "DinoWeapon", "DinoAudio" });
		PrivateDependencyModuleNames.AddRange(new string[] { "RenderCore", "RHI", "Renderer", "PhysicsCore", "Json", "ApplicationCore", "AudioMixer", "AudioMixerCore", "SignalProcessing", "NonRealtimeAudioRenderer" });
	}
}
