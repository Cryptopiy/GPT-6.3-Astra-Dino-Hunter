#include "Game/DinoPlaces.h"
#include "World/WorldMap.h"
#include "Engine/World.h"
#include "Engine/Engine.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/JsonSerializer.h"
#include "Dom/JsonObject.h"

float FDinoPlaces::GroundZ(const UObject* Ctx, const FVector2D& P)
{
	const UWorldMapSubsystem* M = UWorldMapSubsystem::Get();
	float Z = M && M->IsLoaded() ? M->HeightAt(P) : 0.f;
	if (const UWorld* W = Ctx ? Ctx->GetWorld() : nullptr)
	{
		FHitResult H;
		FCollisionObjectQueryParams O(ECC_WorldStatic);
		if (W->LineTraceSingleByObjectType(H, FVector(P.X, P.Y, Z + 400.f), FVector(P.X, P.Y, Z - 2000.f), O)) Z = H.ImpactPoint.Z;
	}
	return Z;
}

static TSharedPtr<FJsonObject> PlacesJson()
{
	static TSharedPtr<FJsonObject> J;
	if (!J)
	{
		FString S;
		FFileHelper::LoadFileToString(S, *(FPaths::ProjectContentDir() / TEXT("Data/places.json")));
		TSharedRef<TJsonReader<>> R = TJsonReaderFactory<>::Create(S);
		if (!FJsonSerializer::Deserialize(R, J) || !J) J = MakeShared<FJsonObject>();
	}
	return J;
}

static FDinoPlaceSpot Read(const TCHAR* Group, EDinoPlace Place, const FDinoPlaceSpot& Default)
{
	const TSharedPtr<FJsonObject>* G = nullptr; const TArray<TSharedPtr<FJsonValue>>* A = nullptr;
	FDinoPlaceSpot S = Default;
	if (PlacesJson()->TryGetObjectField(Group, G) && (*G)->TryGetArrayField(LexToString(Place), A) && A->Num() >= 3)
	{
		S.Feet = FVector((*A)[0]->AsNumber() * 100.0, (*A)[1]->AsNumber() * 100.0, 0); S.Yaw = float((*A)[2]->AsNumber());
		if (A->Num() > 3) S.Pitch = FMath::Clamp(float((*A)[3]->AsNumber()), -85.f, 85.f);
		if (A->Num() > 4) S.ViewFov = FMath::Clamp(float((*A)[4]->AsNumber()), 20.f, 110.f);
	}
	return S;
}

FDinoPlaceSpot FDinoPlaces::Spot(EDinoPlace Place)
{
	auto P = [](float X, float Y, float Yaw) { FDinoPlaceSpot S; S.Feet = FVector(X * 100, Y * 100, 0); S.Yaw = Yaw; return S; };
	switch (Place)
	{
	case EDinoPlace::Lake:       return Read(TEXT("spots"), Place, P(-165, -260, 197));
	case EDinoPlace::River:      return Read(TEXT("spots"), Place, P(760, 760, 228));
	case EDinoPlace::OldForest:  return Read(TEXT("spots"), Place, P(150, -950, 120));
	case EDinoPlace::AspenSlope: return Read(TEXT("spots"), Place, P(850, -50, 140));
	case EDinoPlace::Meadow:     return Read(TEXT("spots"), Place, P(250, 900, 200));
	case EDinoPlace::Stream:     return Read(TEXT("spots"), Place, P(-4, -934, 293));
	case EDinoPlace::Ledges:     return Read(TEXT("spots"), Place, P(-650, 650, 300));
	default:                     return Read(TEXT("spots"), EDinoPlace::Camp, P(-118, -466, 200));
	}
}

FDinoPlaceSpot FDinoPlaces::Stage(EDinoPlace Place)
{
	if (Place == EDinoPlace::None) Place = EDinoPlace::Meadow;
	return Read(TEXT("stages"), Place, Spot(Place));
}
