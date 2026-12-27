using UnrealBuildTool;

public class DinoHunterEditorTarget : TargetRules
{
	public DinoHunterEditorTarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Editor;
		DefaultBuildSettings = BuildSettingsVersion.V7;
		IncludeOrderVersion = EngineIncludeOrderVersion.Unreal5_8;
		ExtraModuleNames.AddRange(new string[] { "DinoCore", "DinoWorld", "DinoCreature", "DinoWeapon", "DinoAudio", "DinoHunter", "DinoHunterEd" });
	}
}
