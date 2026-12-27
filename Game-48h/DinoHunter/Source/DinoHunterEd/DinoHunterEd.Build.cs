using UnrealBuildTool;

public class DinoHunterEd : ModuleRules
{
	public DinoHunterEd(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
		PublicDependencyModuleNames.AddRange(new string[] { "Core", "CoreUObject", "Engine", "UnrealEd", "DinoCore", "DinoWorld", "DinoCreature", "DinoWeapon", "DinoAudio", "DinoHunter" });
		PrivateDependencyModuleNames.AddRange(new string[] { "Landscape", "MeshDescription", "StaticMeshDescription", "SkeletalMeshDescription", "MeshConversion", "AnimationCore", "SkeletalMeshUtilitiesCommon", "MeshUtilities", "PhysicsUtilities", "MaterialEditor", "AssetRegistry", "AssetTools", "RenderCore", "RHI", "PhysicsCore", "Json", "ImageCore", "AudioEditor", "Projects", "TargetPlatform", "DeveloperSettings", "DynamicWind" });
	}
}
