#include "DinoHunterModule.h"
#include "Interfaces/IPluginManager.h"
#include "Misc/Paths.h"
#include "ShaderCore.h"
#include "Modules/ModuleManager.h"

DEFINE_LOG_CATEGORY(LogDino);

class FDinoHunterModule : public FDefaultGameModuleImpl
{
public:
	virtual void StartupModule() override
	{
		const FString ShaderDir = FPaths::Combine(FPaths::ProjectDir(), TEXT("Shaders"));
		if (FPaths::DirectoryExists(ShaderDir))
		{
			AddShaderSourceDirectoryMapping(TEXT("/Dino"), ShaderDir);
		}
	}
};

IMPLEMENT_PRIMARY_GAME_MODULE(FDinoHunterModule, DinoHunter, "DinoHunter");
