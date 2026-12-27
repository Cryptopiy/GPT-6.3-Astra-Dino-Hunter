#include "DinoFar.h"
#include "DinoTypes.h"
#include "Components/StaticMeshComponent.h"
#include "Dom/JsonObject.h"
#include "Engine/StaticMesh.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

ADinoFar::ADinoFar()
{
	PrimaryActorTick.bCanEverTick = false;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	RootComponent->SetMobility(EComponentMobility::Static);
}

void ADinoFar::BeginPlay()
{
	Super::BeginPlay();
	FString Text;
	TSharedPtr<FJsonObject> J;
	const FString File = FPaths::ProjectContentDir() / TEXT("WorldData/far.json");
	if (!FFileHelper::LoadFileToString(Text, *File) || !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), J) || !J)
	{
		UE_LOG(LogDino, Warning, TEXT("No far terrain: %s"), *File);
		return;
	}
	for (const TSharedPtr<FJsonValue>& V : J->GetArrayField(TEXT("tiles")))
	{
		const TSharedPtr<FJsonObject> O = V->AsObject();
		const FString Path = O->GetStringField(TEXT("mesh"));
		UStaticMesh* Mesh = LoadObject<UStaticMesh>(nullptr, *Path, nullptr, LOAD_NoWarn | LOAD_Quiet);
		if (!Mesh) { UE_LOG(LogDino, Error, TEXT("Far terrain: no mesh %s"), *Path); continue; }
		FVector Pos = FVector::ZeroVector;
		const TArray<TSharedPtr<FJsonValue>>* P = nullptr;
		if (O->TryGetArrayField(TEXT("pos"), P) && P->Num() == 3) Pos = FVector((*P)[0]->AsNumber(), (*P)[1]->AsNumber(), (*P)[2]->AsNumber());
		UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(this);
		C->SetMobility(EComponentMobility::Static);
		C->SetStaticMesh(Mesh);
		C->SetRelativeLocation(Pos);
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->bAffectDistanceFieldLighting = false;   // kilometres of coarse distance field would only cost memory
		C->SetupAttachment(RootComponent);
		C->RegisterComponent();
		Tiles.Add(C);
	}
	UE_LOG(LogDino, Display, TEXT("Far terrain: %d tiles"), Tiles.Num());
}
