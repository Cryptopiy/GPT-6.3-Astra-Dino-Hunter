#include "Capture/DinoCaptureTest.h"
#include "Capture/DinoCapture.h"
#include "Capture/DinoEvents.h"
#include "Capture/DinoSceneParams.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/Canvas.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/GameplayStatics.h"
#include "Sound/SoundBase.h"

ADinoCaptureTest::ADinoCaptureTest()
{
	PrimaryActorTick.bCanEverTick = true;
	Root = CreateDefaultSubobject<USceneComponent>(TEXT("Root")); SetRootComponent(Root);
	Bar = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Bar")); Bar->SetupAttachment(Root);
	Panel = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Panel")); Panel->SetupAttachment(Root);
	Bar->SetMobility(EComponentMobility::Movable); Panel->SetMobility(EComponentMobility::Movable);
}

void ADinoCaptureTest::BeginPlay()
{
	Super::BeginPlay();
	if (APlayerController* PC = GetWorld()->GetFirstPlayerController())
	{
		PC->ClientSetHUD(ADinoCaptureTestHUD::StaticClass());
		if (ViewFrom && FDinoSceneParams::Get().Camera == EDinoCamera::Player) PC->SetViewTarget(ViewFrom);
	}
}

void ADinoCaptureTest::Tick(float Dt)
{
	Super::Tick(Dt);
	const int32 FPS = FDinoSceneParams::Get().FPS;
	const int64 F = FDinoCapture::Frame();
	const double T = GetWorld()->GetTimeSeconds();
	Bar->SetRelativeLocation(FVector(0, -400.0 + FMath::Fmod(T * 200.0, 800.0), 0));
	const int64 K = ((F % FPS) + FPS) % FPS;
	Panel->SetVisibility(K >= FPS / 2 && K < FPS / 2 + 3);
	if (F >= 0 && K == FPS / 2)
	{
		if (Click) UGameplayStatics::PlaySound2D(this, Click);
		FDinoEvents::Add(TEXT("test_flash"), this, GetActorLocation(), FString::Printf(TEXT("{\"n\":%lld}"), F / FPS));
	}
	if (Walker)
	{
		const double A = T * 0.35;
		const FVector C(2500, 0, 0);
		const FVector Old = Walker->GetActorLocation();
		const FVector New = FVector(C.X + 900 * FMath::Cos(A), C.Y + 900 * FMath::Sin(A), Old.Z);
		Walker->SetActorLocationAndRotation(New, FRotator(0, FMath::RadiansToDegrees(A) + 90, 0));
	}
}

void ADinoCaptureTestHUD::DrawHUD()
{
	Super::DrawHUD();
	if (!FDinoSceneParams::Get().bHUD) return;
	const float S = Canvas->SizeX / 80.f;
	const int64 F = FMath::Max<int64>(0, FDinoCapture::Frame());
	for (int32 b = 0; b < 16; ++b) DrawRect((F >> b) & 1 ? FLinearColor::White : FLinearColor::Black, S * (1 + b * 1.25f), S, S, S);
	// colour patches for the gamma check, sRGB 16 48 96 128 160 208 240 and pure colours
	const FColor P[] = { FColor(16,16,16), FColor(48,48,48), FColor(96,96,96), FColor(128,128,128), FColor(160,160,160), FColor(208,208,208), FColor(240,240,240), FColor(255,0,0), FColor(0,255,0), FColor(0,0,255), FColor(200,120,60) };
	for (int32 i = 0; i < UE_ARRAY_COUNT(P); ++i) DrawRect(FLinearColor(P[i]), S * (1 + i * 1.5f), Canvas->SizeY - 3 * S, S * 1.5f, S * 1.5f);
}
