using UnrealBuildTool;

public class DinoHunterEditor : ModuleRules
{
	public DinoHunterEditor(ReadOnlyTargetRules Target) : base(Target)
	{
		// Only the ten importer units use UnrealEd. Avoid its 2.4 GiB shared
		// precompiled header in the local build. The runtime keeps its PCH.
		PCHUsage = PCHUsageMode.NoPCHs;
		bUseUnity = false;
		PublicIncludePaths.Add(ModuleDirectory);
		PublicDependencyModuleNames.AddRange(new string[] {
			"Core", "CoreUObject", "Engine", "InputCore", "DinoHunter", "UnrealEd", "Landscape", "LandscapeEditor",
			"Foliage", "Json", "JsonUtilities", "AssetTools", "AssetRegistry", "MaterialEditor", "PhysicsCore",
			"MeshDescription", "StaticMeshDescription", "SkeletalMeshDescription", "ImageCore", "ImageWrapper", "PhysicsUtilities",
			"RenderCore", "RHI", "EditorScriptingUtilities", "DynamicWind", "Slate", "SlateCore"
		});
	}
}
