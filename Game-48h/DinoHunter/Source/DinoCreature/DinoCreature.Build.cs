using UnrealBuildTool;

public class DinoCreature : ModuleRules
{
	public DinoCreature(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
		PublicDependencyModuleNames.AddRange(new string[] { "Core", "CoreUObject", "Engine", "DinoCore", "DinoWorld", "AnimGraphRuntime" });
		PrivateDependencyModuleNames.AddRange(new string[] { "RenderCore", "RHI", "PhysicsCore", "Json", "DinoAudio" });
	}
}
