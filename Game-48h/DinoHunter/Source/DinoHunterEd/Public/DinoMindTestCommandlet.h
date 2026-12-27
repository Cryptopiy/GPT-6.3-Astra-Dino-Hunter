// Headless trials of the animal minds. See DinoMindTestCommandlet.cpp and Docs/status/mind.md.
#pragma once

#include "CoreMinimal.h"
#include "Commandlets/Commandlet.h"
#include "DinoMindTestCommandlet.generated.h"

UCLASS()
class UDinoMindTestCommandlet : public UCommandlet
{
	GENERATED_BODY()
public:
	UDinoMindTestCommandlet();
	virtual int32 Main(const FString& Params) override;
};
