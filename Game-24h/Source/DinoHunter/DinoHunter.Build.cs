using UnrealBuildTool;

public class DinoHunter : ModuleRules
{
	public DinoHunter(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.NoSharedPCHs;
		PrivatePCHHeaderFile = "DinoPCH.h";
		bUseUnity = false; // many authors: no name clashes, small rebuilds
		PublicIncludePaths.Add(ModuleDirectory);
		PublicDependencyModuleNames.AddRange(new string[] {
			"Core", "CoreUObject", "Engine", "InputCore", "Json", "JsonUtilities", "PhysicsCore",
			"RenderCore", "RHI", "Renderer", "Slate", "SlateCore", "Landscape", "Foliage", "Niagara",
			"AnimationCore", "AnimGraphRuntime", "Projects", "AudioMixer", "SignalProcessing", "ImageWrapper",
			"ApplicationCore", "DynamicWind", "MoviePlayer"
		});
	}
}
