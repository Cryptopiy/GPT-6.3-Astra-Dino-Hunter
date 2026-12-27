// Builds the game map and the assets of the ground that the importer cannot make.
//
//   -run=DinoMap [-World=<folder with world.json and height.r16>] [-Map=/Game/Maps/Reserve] [-Material=/Game/World/M_Ground]
//                [-Split=2] [-NaniteLod=0]
//   -run=DinoTexArray -Manifest=Assets/ground/arrays.json [-Only=a,b]
//
// arrays.json: {"arrays": [{"path": "/Game/World/TA_GroundColor", "slices": ["a.png", ...], "kind": "color|masks|gray"}],
//               "targets": [{"path": "/Game/World/RT_Tracks", "size": 2048}]}
#pragma once

#include "Commandlets/Commandlet.h"
#include "DinoMapCommandlet.generated.h"

UCLASS()
class UDinoMapCommandlet : public UCommandlet
{
	GENERATED_BODY()
public:
	UDinoMapCommandlet();
	virtual int32 Main(const FString& Params) override;
};

UCLASS()
class UDinoTexArrayCommandlet : public UCommandlet
{
	GENERATED_BODY()
public:
	UDinoTexArrayCommandlet();
	virtual int32 Main(const FString& Params) override;
};
