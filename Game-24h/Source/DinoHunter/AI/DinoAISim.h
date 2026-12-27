#pragma once
// Fast simulation without rendering: the real minds on points with mass, an invented hunter, any number of runs in one process.
//   UnrealEditor-Cmd.exe <project> -run=DinoAISim -nullrhi -Out=<folder> -Mode=Hunt|Day ...     use Scripts/ai/sim.py
#include "CoreMinimal.h"
#include "Commandlets/Commandlet.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "DinoAISim.generated.h"

UCLASS()
class UDinoAISimCommandlet : public UCommandlet
{
	GENERATED_BODY()
public:
	virtual int32 Main(const FString& Params) override;
};

UCLASS()
class DINOHUNTER_API UDinoAISimLibrary : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()
public:
	/** Same parameters as the commandlet. Returns a short report. */
	UFUNCTION(BlueprintCallable, Category = "Dino") static FString RunAISim(const FString& Params);
};
