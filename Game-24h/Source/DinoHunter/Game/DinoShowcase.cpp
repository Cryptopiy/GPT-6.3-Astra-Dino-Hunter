#include "Game/DinoShowcase.h"
#include "Game/DinoPlaces.h"
#include "Dino/Dinosaur.h"
#include "Dino/DinoWorld.h"
#include "Dino/Anim/DinoMotion.h"
#include "Core/DinoRandom.h"
#include "Capture/DinoCapture.h"
#include "Capture/DinoEvents.h"
#include "AI/DinoAILinks.h"
#include "Engine/World.h"
#include "Misc/FileHelper.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "Serialization/JsonSerializer.h"
#include "Dom/JsonObject.h"
#include "Camera/PlayerCameraManager.h"
#include "GameFramework/PlayerController.h"

ADinoShowcase::ADinoShowcase() { PrimaryActorTick.bCanEverTick = true; }

/** The programme is data: Content/Data/showcase.json {"TRex": [["idle",4], ["walk",6,1.2], ["sniff_air",5], ...]}: [action, seconds, speed m/s, turn deg/s].
 *  "idle", "walk", "run" and "die" are movement, everything else is an action of Docs/DINO_ANIM.md. */
void ADinoShowcase::Begin(EDinoSpecies Species, const FVector& Feet, float Yaw)
{
	Home = Feet; HomeYaw = Yaw;
	FRandomStream R = FDinoRandom::Stream(TEXT("showcase"));
	FDinoIndividual I = DinoAILinks::MakeIndividual(Species, 1, false, R);
	Star = GetWorld()->SpawnActor<ADinosaur>(ADinosaur::StaticClass(), Feet, FRotator(0, Yaw, 0));
	if (!Star) return;
	Star->Setup(I);
	// In a hunt the mind supplies its own calls, but a showcase animal
	// has no mind. Trigger its actual voice when the jaw first opens.
	Star->OnActionEvent.AddWeakLambda(this, [this](ADinosaur* D, FName Mark)
	{
		if (!Steps.IsValidIndex(At) || D != Star.Get()) return;
		const FName Action = Steps[At].Action;
		if (Mark == TEXT("call"))
		{
			// A contact recording contains both syllables of the double bark.
			if (SpokenStep == At) return;
			SpokenStep = At;
			D->Call(Action == TEXT("trumpet") ? FName("alarm") : FName("contact"));
		}
		else if (Mark == TEXT("alarm_call")) D->Call(TEXT("alarm"));
		else if (Mark == TEXT("snort")) D->Call(TEXT("snort"));
		else if (Mark == TEXT("rumble")) D->Call(TEXT("idle"));
	});
	FString S; TSharedPtr<FJsonObject> J;
	FFileHelper::LoadFileToString(S, *(FPaths::ProjectContentDir() / TEXT("Data/showcase.json")));
	TSharedRef<TJsonReader<>> Rd = TJsonReaderFactory<>::Create(S);
	const TArray<TSharedPtr<FJsonValue>>* A = nullptr;
	if (FJsonSerializer::Deserialize(Rd, J) && J && (J->TryGetArrayField(LexToString(Species), A) || J->TryGetArrayField(TEXT("Any"), A)))
		for (const TSharedPtr<FJsonValue>& V : *A)
		{
			const TArray<TSharedPtr<FJsonValue>>& X = V->AsArray();
			FStep K; K.Action = *X[0]->AsString(); K.Time = X.Num() > 1 ? float(X[1]->AsNumber()) : 4.f; K.Speed = X.Num() > 2 ? float(X[2]->AsNumber()) : 0.f; K.Turn = X.Num() > 3 ? float(X[3]->AsNumber()) : 0.f;
			Steps.Add(K);
		}
	if (!Steps.Num()) for (const TCHAR* N : { TEXT("idle"), TEXT("walk"), TEXT("sniff_air"), TEXT("call"), TEXT("idle") }) { FStep K; K.Action = N; K.Time = 5.f; K.Speed = FCString::Strcmp(N, TEXT("walk")) == 0 ? 1.3f : 0.f; Steps.Add(K); }
	// Optional single take from this species' actual programme. The default
	// remains the continuous sequence (including movement and the real fall).
	FString Take;
	if (FParse::Value(FCommandLine::Get(),TEXT("-ShowAction="),Take) && !Take.IsEmpty())
	{
		const FName Requested(*Take);
		const FStep* Found = Steps.FindByPredicate([&](const FStep& S0){return S0.Action == Requested;});
		if (Found)
		{
			const FStep Action = *Found;
			Steps.Reset();
			Steps.Add(Action);
		}
		else UE_LOG(LogTemp, Warning, TEXT("[Showcase] No action %s for %s, showing full programme"), *Take, LexToString(Species));
	}
}

bool ADinoShowcase::BeginSet(const TSharedPtr<FJsonObject>& J, int32 Index)
{
	FString Name; const TArray<TSharedPtr<FJsonValue>>* A = nullptr;
	if (!J || !J->TryGetStringField(TEXT("species"), Name) || !J->TryGetArrayField(TEXT("pos"), A) || A->Num() < 2) return false;
	int32 Kind = -1; for (int32 i = 0; i < DinoNumAnimals; ++i) if (Name.Equals(LexToString(EDinoSpecies(i)), ESearchCase::IgnoreCase)) Kind = i;
	if (Kind < 0) { UE_LOG(LogTemp, Warning, TEXT("[Set] unknown species %s"), *Name); return false; }
	const FVector2D At0((*A)[0]->AsNumber() * 100.0, (*A)[1]->AsNumber() * 100.0);
	double V = 0; int32 Id = Index + 1; J->TryGetNumberField(TEXT("id"), Id);
	HomeYaw = J->TryGetNumberField(TEXT("yaw"), V) ? float(V) : 0.f; Home = FVector(At0.X, At0.Y, FDinoPlaces::GroundZ(this, At0)); bSet = true;
	FString Age(TEXT("adult")); J->TryGetStringField(TEXT("age"), Age);
	FDinoIndividual I = DinoIndividuals::Make(EDinoSpecies(Kind), Id, Age == TEXT("calf") ? EDinoAgeClass::Calf : Age == TEXT("subadult") ? EDinoAgeClass::Subadult : Age == TEXT("old") ? EDinoAgeClass::Old : EDinoAgeClass::Adult);
	if (J->TryGetNumberField(TEXT("coat"), V)) I.Coat = int32(V);
	if (J->TryGetNumberField(TEXT("size"), V)) I.Size = float(V); if (J->TryGetNumberField(TEXT("scars"), V)) I.Scars = float(V);
	J->TryGetBoolField(TEXT("gaze"), bSetGaze);
	if (J->TryGetArrayField(TEXT("to"), A) && A->Num() > 1) { bSetTo = true; SetTo = FVector((*A)[0]->AsNumber() * 100.0, (*A)[1]->AsNumber() * 100.0, 0); }
	Star = GetWorld()->SpawnActor<ADinosaur>(ADinosaur::StaticClass(), Home, FRotator(0, HomeYaw, 0));
	if (!Star) return false;
	Star->Setup(I);
	if (J->TryGetArrayField(TEXT("do"), A))
		for (const TSharedPtr<FJsonValue>& S : *A)
		{
			const TArray<TSharedPtr<FJsonValue>>& X = S->AsArray(); if (!X.Num()) continue;
			FStep K; K.Action = *X[0]->AsString(); K.Time = X.Num() > 1 ? float(X[1]->AsNumber()) : 4.f; K.Speed = X.Num() > 2 ? float(X[2]->AsNumber()) : 0.f; K.Turn = 0.f; Steps.Add(K);
		}
	if (!Steps.Num()) { FStep K; K.Action = TEXT("idle"); K.Time = 6.f; K.Speed = 0.f; K.Turn = 0.f; Steps.Add(K); }
	return true;
}

void ADinoShowcase::EndPlay(const EEndPlayReason::Type Reason) { if (Star) Star->Destroy(); Super::EndPlay(Reason); }

void ADinoShowcase::Next()
{
	if (At >= 0 && Steps.IsValidIndex(At)) Star->StopAction(Steps[At].Action);
	++At; T = 0.f;
	if (bSet && !Steps.IsValidIndex(At)) At = 0;
	if (!Steps.IsValidIndex(At)) { FDinoCapture::Finish(1.f); return; }
	const FStep& K = Steps[At];
	Len = K.Time;
	const bool bMove = K.Action == TEXT("idle") || K.Action == TEXT("walk") || K.Action == TEXT("run");
	// Showcase requests the actual fall directly. A blunt impact at the chest
	// can be survived and must keep its normal physiological outcome in the wild.
	if (K.Action == TEXT("die")) Star->Die(Star->GetActorRightVector(),false);
	else if (!bMove) { FDinoActionParams P; P.Time = K.Time * 0.8f; if (!Star->PlayAction(K.Action, P)) Len = 0.05f; }
	FDinoEvents::Add(TEXT("showcase"), Star.Get(), Star->GetActorLocation(), FString::Printf(
		TEXT("{\"action\":\"%s\",\"yaw\":%.3f,\"size\":%.4f,\"coat\":%d,\"age\":%.3f,\"mass_kg\":%.1f}"),
		*K.Action.ToString(), Star->GetActorRotation().Yaw, Star->Who.Size, int32(Star->Who.Coat), Star->Who.Age, Star->Who.MassKg));
}

void ADinoShowcase::Tick(float Dt)
{
	Super::Tick(Dt);
	if (!Star || (!bSet && FDinoCapture::IsCapturing() && FDinoCapture::Frame()<0)) return;   // a staged scene is already alive during the warm-up
	if (bSet)
	{	// near the eye the feet feel the real ground, and what lies on it. Logs become solid a moment after the animal is there: then it is put on them.
		DinoWorld::ViewPoint(GetWorld()); SetAge += Dt;
		if (!bStood && SetAge > 0.3f)
		{
			bStood = true; const FVector P = Star->GetActorLocation(); const double Z = DinoWorld::HeightAnyThread(GetWorld(), P.X, P.Y);
			if (UDinoMotion* M = Star->Motion(); M && FMath::Abs(Z - Home.Z) > 6.0) { M->Teleport(FVector(P.X, P.Y, Z), Star->GetActorRotation().Yaw); UE_LOG(LogTemp, Display, TEXT("[Set] %s stands %.0f cm above the ground"), LexToString(Star->Who.Species), Z - Home.Z); }
		}
	}
	if (!Steps.IsValidIndex(At) && At>=0) return;
	T += Dt;
	if (At < 0 || T >= Len) Next();
	if (!Steps.IsValidIndex(At)) return;
	const FStep& K = Steps[At];
	FDinoCommand& C = Star->Command;
	C = FDinoCommand();
	if (K.Speed > 0.f)
	{
		// a wide circle round the stage, so it stays near
		const FVector To = Star->GetActorLocation() - Home;
		const float R = FMath::Max(900.f, float(To.Size2D()));
		const FVector Tangent = FVector(-To.Y, To.X, 0).GetSafeNormal2D();
		FVector Dir = To.Size2D() < 300.f ? Star->GetActorForwardVector() : (Tangent - To.GetSafeNormal2D() * ((R - 1400.f) / 1400.f)).GetSafeNormal2D();
		if (bSet) Dir = bSetTo ? (SetTo - Star->GetActorLocation()).GetSafeNormal2D() : FRotator(0, HomeYaw, 0).Vector();
		C.Velocity = bSet && bSetTo && FVector::Dist2D(SetTo, Star->GetActorLocation()) < 150.0 ? FVector::ZeroVector : Dir * K.Speed * 100.f;
	}
	else if (bSet) { C.bFace = true; C.FaceYaw = HomeYaw; if (bSetTo) C.bFace = false; }
	if (const APlayerController* PC = GetWorld()->GetFirstPlayerController(); PC && PC->PlayerCameraManager && (bSet ? bSetGaze : (At % 3) == 1))
	{
		C.bGaze = true; C.GazePoint = PC->PlayerCameraManager->GetCameraLocation(); C.GazeWeight = 0.7f;
	}
}
