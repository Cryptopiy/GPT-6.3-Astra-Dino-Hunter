using UnrealBuildTool;

public class DinoWeapon : ModuleRules
{
	public DinoWeapon(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
		PublicDependencyModuleNames.AddRange(new string[] { "Core", "CoreUObject", "Engine", "DinoCore" });
		PrivateDependencyModuleNames.AddRange(new string[] { "RenderCore", "RHI", "PhysicsCore", "Json", "DinoWorld", "DinoAudio" });
	}
}
