#include "Water/DinoWaterActor.h"
#include "Water/DinoWater.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "Materials/MaterialInterface.h"

ADinoWater::ADinoWater()
{
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	RootComponent->SetMobility(EComponentMobility::Static);
}

void ADinoWater::Rebuild()
{
	for (UStaticMeshComponent* C : Surfaces) if (C) C->DestroyComponent();
	Surfaces.Reset();
	for (UStaticMesh* M : Meshes)
	{
		if (!M) continue;
		UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(this, NAME_None, RF_Transient);
		C->SetMobility(EComponentMobility::Static);
		C->SetStaticMesh(M);
		if (Material) C->SetMaterial(0, Material);
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetCastShadow(false);
		C->bAffectDistanceFieldLighting = false;
		C->bAffectDynamicIndirectLighting = false;
		C->bVisibleInRayTracing = false;
		C->SetupAttachment(RootComponent);
		C->RegisterComponent();
		Surfaces.Add(C);
	}
	if (UDinoWaterSubsystem* W = UDinoWaterSubsystem::Get(this)) W->LoadData(DataFile);
}

void ADinoWater::PostRegisterAllComponents()
{
	Super::PostRegisterAllComponents();
	if (!IsTemplate() && GetWorld() && Surfaces.Num() == 0 && Meshes.Num()) Rebuild();
}
