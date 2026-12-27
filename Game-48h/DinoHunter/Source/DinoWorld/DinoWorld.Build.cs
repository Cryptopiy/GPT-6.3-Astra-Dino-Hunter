using UnrealBuildTool;

public class DinoWorld : ModuleRules
{
	public DinoWorld(ReadOnlyTargetRules Target) : base(Target)
	{
		// Water, prints and particles (own lines: other workers change the lists below).
		PublicDependencyModuleNames.Add("DinoGpu");
		PrivateDependencyModuleNames.AddRange(new string[] { "MeshDescription", "StaticMeshDescription" });

		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
		PublicDependencyModuleNames.AddRange(new string[] { "Core", "CoreUObject", "Engine", "DinoCore" });
		PrivateDependencyModuleNames.AddRange(new string[] { "RenderCore", "RHI", "Renderer", "Landscape", "PhysicsCore", "Projects", "Json", "DynamicWind" });
		// DynamicWindSubsystem.h is public but includes a header from the plugin's Internal folder.
		PrivateIncludePaths.Add(System.IO.Path.Combine(EngineDirectory, "Plugins/Experimental/DynamicWind/Source/DynamicWind/Internal"));
	}
}
