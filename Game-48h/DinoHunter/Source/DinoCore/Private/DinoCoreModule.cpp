#include "Modules/ModuleManager.h"
#include "Misc/App.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "ShaderCore.h"

class FDinoCoreModule : public IModuleInterface
{
public:
	virtual void StartupModule() override
	{
		if (!IsRunningCommandlet())
		{
			// "-Seconds=" is also an engine switch that quits after N seconds including loading: hide ours from the engine.
			FString Cmd(FCommandLine::Get());
			bool bChanged = Cmd.ReplaceInline(TEXT("-Seconds="), TEXT("-ClipSeconds="), ESearchCase::IgnoreCase) > 0;
			FString Record;
			if (FParse::Value(*Cmd, TEXT("-Record="), Record, false) && !Record.IsEmpty() && !Cmd.Contains(TEXT("-DeterministicAudio")))
			{
				// The recorder needs offline sound and an exact window before Slate and audio start (Docs/engine/recording.md).
				Cmd += TEXT(" -DeterministicAudio -AudioCallbackBufferFrameSize=800 -AudioNumBuffersToEnqueue=2 -ForceRes -Windowed -Unattended");
				if (!FParse::Param(*Cmd, TEXT("OnScreen"))) Cmd += TEXT(" -RenderOffScreen");
				int32 X = 0, Y = 0;
				const bool bX = FParse::Value(*Cmd, TEXT("-ResX="), X), bY = FParse::Value(*Cmd, TEXT("-ResY="), Y);
				if (!bX) Cmd += FString::Printf(TEXT(" -ResX=%d"), bY ? (Y * 16 / 9 + 2) / 4 * 4 : 2560);
				if (!bY) Cmd += FString::Printf(TEXT(" -ResY=%d"), bX ? (X * 9 / 16 + 1) / 2 * 2 : 1440);
				FApp::SetUseFixedTimeStep(true);
				FApp::SetFixedDeltaTime(1.0 / 60.0);
				FApp::SetDeltaTime(1.0 / 60.0);          // the offline audio device remembers this value when it starts
				FApp::SetUnfocusedVolumeMultiplier(1.f);
				bChanged = true;
			}
			if (bChanged) FCommandLine::Set(*Cmd);
		}
		// HLSL shared by materials and global shaders lives in <project>/Shaders and is included as "/DinoHunter/...".
		const FString ShaderDir = FPaths::ConvertRelativePathToFull(FPaths::Combine(FPaths::ProjectDir(), TEXT("Shaders")));
		if (FPaths::DirectoryExists(ShaderDir)) AddShaderSourceDirectoryMapping(TEXT("/DinoHunter"), ShaderDir);
	}
};

IMPLEMENT_MODULE(FDinoCoreModule, DinoCore)
