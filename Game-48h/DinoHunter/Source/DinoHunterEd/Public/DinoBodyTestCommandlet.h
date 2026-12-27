// Runs the body solver without a picture and measures it: foot sliding, leg stretch, cost.
//   -run=DinoBodyTest -Bones=x.dmesh [-Json=y.json] [-Tests=walk+turn] [-Fps=60] [-Scale=1] -Out=_scratch/body/t
#pragma once

#include "Commandlets/Commandlet.h"
#include "DinoBodyTestCommandlet.generated.h"

UCLASS()
class UDinoBodyTestCommandlet : public UCommandlet
{
	GENERATED_BODY()
public:
	virtual int32 Main(const FString& Params) override;
};
