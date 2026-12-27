using UnrealBuildTool;

public class DinoHunterTarget : TargetRules
{
	public DinoHunterTarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Game;
		DefaultBuildSettings = BuildSettingsVersion.V7;
		IncludeOrderVersion = EngineIncludeOrderVersion.Unreal5_8;
		ExtraModuleNames.AddRange(new string[] { "DinoCore", "DinoWorld", "DinoCreature", "DinoWeapon", "DinoAudio", "DinoHunter" });
	}
}
