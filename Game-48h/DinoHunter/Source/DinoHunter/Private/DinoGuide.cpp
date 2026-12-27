#include "DinoGuide.h"
#include "DinoLanguage.h"
#include "DinoAnimal.h"
#include "DinoDirector.h"
#include "DinoEnv.h"
#include "DinoEvents.h"
#include "DinoGameUtil.h"
#include "DinoHunterCharacter.h"
#include "DinoPopulation.h"
#include "DinoRifle.h"
#include "DinoSettings.h"
#include "DinoWorldMap.h"
#include "Engine/World.h"

UDinoGuide* UDinoGuide::Get(const UObject* C)
{
	const UWorld* W = C ? C->GetWorld() : nullptr;
	return W ? W->GetSubsystem<UDinoGuide>() : nullptr;
}

TStatId UDinoGuide::GetStatId() const { RETURN_QUICK_DECLARE_CYCLE_STAT(UDinoGuide, STATGROUP_Tickables); }

void UDinoGuide::OnWorldBeginPlay(UWorld& W)
{
	Super::OnWorldBeginPlay(W);
	if (UDinoEventSubsystem* Ev = UDinoEventSubsystem::Get(this)) NoiseHandle = Ev->OnNoise.AddUObject(this, &UDinoGuide::Heard);
}

void UDinoGuide::Begin(bool bNew)
{
	bOn = true;
	bFirst = bNew;
	if (bNew) Said.Empty();
	T = Shown = Length = 0.f;
	Line.Empty();
	NextLine.Empty();
	LastLife = GetWorld()->GetTimeSeconds();
	LastVoice = LastDread = LastDown = LastDry = LastDeep = LastAsk = -1000.0;
	const UDinoDirector* D = UDinoDirector::Get(this);
	if (D && D->Hunter()) From = D->Hunter()->Feet();
	if (const UDinoEventSubsystem* Ev = UDinoEventSubsystem::Get(this)) EventsRead = Ev->Events().Num();
}

void UDinoGuide::Stop() { bOn = false; Line.Empty(); NextLine.Empty(); Length = 0.f; }

bool UDinoGuide::Once(const TCHAR* Key)
{
	bool bWas = false;
	Said.Add(FName(Key), &bWas);
	return !bWas;
}

float UDinoGuide::Alpha() const
{
	return FMath::Min(FMath::Clamp(Shown / 0.4f, 0.f, 1.f), FMath::Clamp((Length - Shown) / 0.7f, 0.f, 1.f));
}

void UDinoGuide::Say(const FString& Text, float Seconds)
{
	if (Text == Line && Shown < Length) return;
	UE_LOG(LogDino, Display, TEXT("guide: %s"), *Text);
	// A line that has just appeared may be read to its end; the newest one waits behind it.
	if (Shown < Length - 0.7f && Shown < 3.2f && !Line.IsEmpty()) { NextLine = Text; NextLength = Seconds; return; }
	Line = Text;
	Length = Seconds;
	Shown = 0.f;
}

FString UDinoGuide::Bearing(const ADinoHunterCharacter& H, const FVector& To, bool bDistance)
{
	const FVector V = To - H.Feet();
	const float A = (float)FRotator::NormalizeAxis(V.Rotation().Yaw - H.Look().Yaw), B = FMath::Abs(A);
	const TCHAR* Side = A > 0.f ? DINO_LABEL(TEXT("справа"), TEXT("on your right")) : DINO_LABEL(TEXT("слева"), TEXT("on your left"));
	const FString Where = B < 22.f ? FString(DINO_LABEL(TEXT("прямо перед вами"), TEXT("straight ahead"))) : B < 65.f ? DINO_MESSAGE(TEXT("впереди %s"), TEXT("ahead, %s"), Side) : B < 115.f ? FString(Side) : B < 155.f ? DINO_MESSAGE(TEXT("сзади %s"), TEXT("behind you, %s"), Side) : FString(DINO_LABEL(TEXT("за спиной"), TEXT("behind you")));
	if (!bDistance) return Where;
	const double M = V.Size2D() * 0.01;
	const TCHAR* Far = M < 60.0 ? DINO_LABEL(TEXT("совсем близко"), TEXT("very close")) : M < 140.0 ? DINO_LABEL(TEXT("метрах в ста"), TEXT("about 100 m away")) : M < 250.0 ? DINO_LABEL(TEXT("метрах в двухстах"), TEXT("about 200 m away")) : M < 350.0 ? DINO_LABEL(TEXT("метрах в трёхстах"), TEXT("about 300 m away")) : M < 500.0 ? DINO_LABEL(TEXT("метрах в четырёхстах"), TEXT("about 400 m away")) : DINO_LABEL(TEXT("далеко"), TEXT("far away"));
	return Where + TEXT(", ") + Far;
}

void UDinoGuide::Heard(const FDinoNoise& N)
{
	if (!bOn || N.Species == EDinoSpecies::None || (N.Kind != EDinoNoise::Call && N.Kind != EDinoNoise::AlarmCall)) return;
	const UDinoDirector* D = UDinoDirector::Get(this);
	const ADinoHunterCharacter* H = D ? D->Hunter() : nullptr;
	if (!H || H->BodyState() != EDinoBody::Free) return;
	const double M = FVector::Dist2D(N.Pos, H->Feet()) * 0.01, Now = GetWorld()->GetTimeSeconds();
	if (M > (N.Kind == EDinoNoise::AlarmCall ? 600.0 : 420.0)) return;
	const bool bKnown = Now - LastLife < 25.0;       // he is watching animals already
	if (N.Kind == EDinoNoise::Call) LastLife = Now;
	if (bKnown || H->IsAiming() || Now - LastVoice < 24.0) return;
	LastVoice = Now;
	Say(FString::Printf(TEXT("%s: %s, %s"), N.Kind == EDinoNoise::AlarmCall ? DINO_LABEL(TEXT("Тревожный крик"), TEXT("Alarm call")) : DINO_LABEL(TEXT("Голос"), TEXT("Call")), *DinoGame::Lower(DinoGame::NameRu(N.Species)), *Bearing(*H, N.Pos)), 6.f);
}

/** The first animal in view. */
void UDinoGuide::Look(ADinoHunterCharacter& H)
{
	const FVector E = H.Eye(), D = H.Look().Vector();
	const FDinoWorldMap& M = FDinoWorldMap::Get();
	TArray<ADinoAnimal*> L;
	DinoGame::Animals(GetWorld(), L);
	const double Now = GetWorld()->GetTimeSeconds();
	for (const ADinoAnimal* A : L)
	{
		if (A->IsDead()) continue;
		const FVector C = DinoGame::Center(A);
		const double R = FVector::Dist(C, E) * 0.01;
		if (R > 260.0 || FVector::DotProduct((C - E).GetSafeNormal(), D) < 0.82) continue;
		if (M.IsLoaded() && M.SightBlock(E, C) > 0.55f) continue;
		LastLife = Now;
		if (Once(TEXT("seen"))) Say(DINO_MESSAGE(TEXT("Впереди %s. [C] пригнуться: зверь слышит шаги и чует запах по ветру"), TEXT("A %s is ahead. [C] crouch. Watch your noise and the wind"), *DinoGame::Lower(DinoGame::NameRu(A->Species))), 7.f);
		else if (R > 90.0 && T > 25.f && !H.BinocularsUp() && !H.IsAiming() && Once(TEXT("glass"))) Say(DINO_LABEL(TEXT("[Tab] бинокль     [ПКМ] прицел"), TEXT("[Tab] binoculars     [RMB] aim")), 5.f);
		return;
	}
}

void UDinoGuide::Moments(ADinoHunterCharacter& H)
{
	UDinoPopulationSubsystem* Pop = UDinoPopulationSubsystem::Get(this);
	const UDinoEventSubsystem* Ev = UDinoEventSubsystem::Get(this);
	const FDinoWorldMap& M = FDinoWorldMap::Get();
	const double Now = GetWorld()->GetTimeSeconds();
	const FVector Camp = M.IsLoaded() ? M.PlaceCenter(EDinoPlace::Camp) : FVector::ZeroVector;

	// Danger first.
	if (Ev)
	{
		const TArray<FDinoLogEvent>& L = Ev->Events();
		EventsRead = FMath::Min(EventsRead, L.Num());
		for (; EventsRead < L.Num(); ++EventsRead)
		{
			const FDinoLogEvent& E = L[EventsRead];
			EDinoSpecies S;
			if (!Dino::Parse(E.Species, S) || FVector::Dist2D(E.Pos, H.Feet()) > 12000.0) continue;
			const FString Name = DinoGame::NameRu(S);
			if (E.Type == TEXT("charge")) Say(DINO_MESSAGE(TEXT("%s нападает, %s! За ствол или в сторону"), TEXT("%s charging, %s! Dodge or get behind a tree"), *Name, *Bearing(H, E.Pos, false)), 4.f);
			else if (E.Type == TEXT("bluff") || E.Type == TEXT("face_off")) { if (Now - LastDread > 25.0) { LastDread = Now; Say(DINO_MESSAGE(TEXT("%s угрожает, %s. Медленно отойдите"), TEXT("%s is warning you, %s. Back away slowly"), *Name, *Bearing(H, E.Pos, false)), 5.f); } }
			else if ((E.Type == TEXT("stalk") || E.Type == TEXT("follow") || E.Type == TEXT("circle")) && Now - LastDread > 60.0) { LastDread = Now; Say(DINO_LABEL(TEXT("За вами кто-то идёт. Оглянитесь"), TEXT("Something is following you. Look behind")), 5.f); }
		}
	}
	if (Pop && Now - LastDread > 100.0 && Pop->Dread(H.Feet()) > 0.45f) { LastDread = Now; Say(DINO_LABEL(TEXT("Лес затих. Рядом крупный хищник"), TEXT("The forest went quiet. A large predator is nearby")), 6.f); }
	if (H.Health() < WasLife - 0.05f && H.Health() > 0.f) Say(DINO_LABEL(TEXT("Вы ранены. Отойдите и переждите, силы вернутся"), TEXT("You are hurt. Get clear and rest to recover")), 6.f);
	WasLife = H.Health();

	// Deep water: where the nearest bank is.
	Swimming = H.IsSwimming() ? Swimming + 0.5f : 0.f;
	if (Swimming > 2.f && Now - LastDeep > 25.0 && M.IsLoaded())
	{
		LastDeep = Now;
		for (float R = 300.f; R < 15000.f; R += 300.f)
		{
			bool bFound = false;
			for (int32 i = 0; i < 24 && !bFound; ++i)
			{
				const FVector P = H.Feet() + FRotator(0.f, H.Look().Yaw + 15.f * (i % 2 ? -(i + 1) / 2 : i / 2), 0.f).Vector() * R;
				if (M.InsidePlayable(P.X, P.Y) && M.WaterDepth(P.X, P.Y) < 60.f) { Say(DINO_MESSAGE(TEXT("Ближний берег %s"), TEXT("Nearest shore %s"), *Bearing(H, P, false)), 5.f); bFound = true; }
			}
			if (bFound) break;
		}
	}

	// The shot and what follows.
	if (H.IsAiming() && H.Rifle->View().ScopeAlpha > 0.8f && Once(TEXT("aim"))) Say(DINO_LABEL(TEXT("[Shift] задержать дыхание     [Колесо] кратность     [ЛКМ] выстрел"), TEXT("[Shift] hold breath     [Wheel] zoom     [LMB] fire")), 6.f);
	if (H.IsAiming() && H.Rifle->IsBlocked()) { if (++Blocked == 2) Say(DINO_LABEL(TEXT("Ствол упирается. Отойдите на шаг, потом цельтесь"), TEXT("Barrel obstructed. Step back before aiming")), 3.5f); }
	else Blocked = 0;
	const int32 In = H.Rifle->RoundsInMagazine() + (H.Rifle->ChamberLoaded() ? 1 : 0);
	if (In <= 1 && H.Rifle->RoundsCarried() > 0 && !H.Rifle->IsBusy() && Now - LastDry > (In ? 60.0 : 12.0)) { LastDry = Now; Say(In ? DINO_LABEL(TEXT("Остался один патрон. [R] дозарядить"), TEXT("One round left. [R] reload")) : DINO_LABEL(TEXT("Магазин пуст. [R] зарядить"), TEXT("Magazine empty. [R] reload")), 4.f); }
	if (H.Rifle->RoundsCarried() == 0 && FVector::Dist2D(H.Feet(), Camp) < 1400.0)
	{
		H.Rifle->Restock();
		Say(DINO_LABEL(TEXT("Патроны пополнены"), TEXT("Ammunition replenished")), 4.f);
	}
	else if (In == 0 && H.Rifle->RoundsCarried() == 0 && Now - LastDry > 30.0) { LastDry = Now; Say(DINO_MESSAGE(TEXT("Патроны кончились. Запас в лагере: %s"), TEXT("Out of rounds. Resupply at camp, %s"), *Bearing(H, Camp)), 6.f); }
	const FDinoKill* Down = nullptr;
	const FDinoKill* Hurt = nullptr;
	for (const FDinoKill& K : H.Kills())
	{
		const ADinoAnimal* A = K.Animal.Get();
		if (!A || K.bInspected || !K.Hits) continue;
		if (A->IsDead()) Down = &K; else Hurt = &K;
	}
	if (Down)
	{
		LastLife = Now;
		const ADinoAnimal* A = Down->Animal.Get();
		const double R = FVector::Dist2D(DinoGame::Center(A), H.Feet()) * 0.01;
		if (!H.IsAiming() && R > 9.0 && Now - LastDown > (LastDown < 0. ? 0. : 40.0) && Now - Down->Time > 3.5) { LastDown = Now; Say(DINO_MESSAGE(TEXT("%s лежит: %s. Подойдите, [E] осмотреть"), TEXT("%s down, %s. Get closer and press [E] to inspect"), *DinoGame::NameRu(A->Species), *Bearing(H, DinoGame::Center(A))), 7.f); }
	}
	else
	{
		LastDown = -1000.0;
		if (Hurt && Now - Hurt->Time > 4.0 && Now - Hurt->Time < 60.0 && !H.IsAiming())
		{
			LastLife = Now;
			if (Once(TEXT("blood"))) Say(DINO_MESSAGE(TEXT("Попадание. Ищите кровь на месте, где стоял зверь: %s. [E] рассмотреть след"), TEXT("Hit. Look for blood where it stood, %s. [E] inspect tracks"), *Bearing(H, Hurt->FirstHitPos)), 8.f);
		}
	}
	if (UDinoEnvSubsystem::State(this).DayLight < 0.12f && !H.TorchOn() && Once(TEXT("torch"))) Say(DINO_LABEL(TEXT("[F] фонарь. Свет виден зверям"), TEXT("[F] flashlight. Animals can see the light")), 5.f);

	// Nothing seen, nothing heard: one of the nearest herd calls, or he is told where they went.
	if (Now - LastLife > (bFirst && Said.Num() < 5 ? 22.0 : 60.0) && Now - LastAsk > 30.0 && Pop && T > 20.f && !H.IsAiming())
	{
		LastAsk = Now;
		FVector At;
		if (const ADinoAnimal* A = Pop->AskVoice(H.Feet(), 380.f, At)) { UE_LOG(LogDino, Display, TEXT("guide: %s answers at %.0f m"), Dino::ToString(A->Species), FVector::Dist2D(At, H.Feet()) * .01); }
		else if (At != FVector::ZeroVector) Say(DINO_MESSAGE(TEXT("Здесь тихо. Стадо паслось дальше: %s"), TEXT("All quiet here. The herd grazed further on, %s"), *Bearing(H, At)), 7.f);
	}
}

void UDinoGuide::Tick(float Dt)
{
	Super::Tick(Dt);
	if (!bOn) return;
	UDinoDirector* D = UDinoDirector::Get(this);
	ADinoHunterCharacter* H = D ? D->Hunter() : nullptr;
	if (!H || D->Flow() != EDinoFlow::Play) { Stop(); return; }
	if (D->Panel() != EDinoPanel::None || D->IsTrophyView() || D->IsBulletView() || D->Black() > 0.3f) return;
	T += Dt;
	Shown += Dt;
	if (!NextLine.IsEmpty() && (Shown >= 3.2f || Shown >= Length)) { const FString N = NextLine; NextLine.Empty(); Say(N, NextLength); }
	// Refilling belongs to the camp, not to the advice.
	if (!UDinoGameSettings::Get()->bHints)
	{
		Line.Empty();
		Length = 0.f;
	}
	if ((LookIn -= Dt) > 0.f) return;
	LookIn = 0.5f;
	const EDinoBody B = H->BodyState();
	if (B != EDinoBody::Free && B != EDinoBody::Kneel) { WasLife = H->Health(); return; }
	if (bFirst)
	{
		if (T > 1.5f && Once(TEXT("goal"))) Say(DINO_LABEL(TEXT("В долине семь видов. Добудьте трофей каждого, записи ведёт журнал [J]"), TEXT("Collect a trophy from each of the seven species. [J] journal")), 6.5f);
		if (T > 8.5f && Once(TEXT("walk"))) { if (FVector::Dist2D(H->Feet(), From) < 1500.0) Say(DINO_LABEL(TEXT("[W][A][S][D] идти     [Shift] бежать     [C] пригнуться     [H] все клавиши"), TEXT("[W][A][S][D] move     [Shift] run     [C] crouch     [H] controls")), 7.f); }
	}
	Look(*H);
	Moments(*H);
}
