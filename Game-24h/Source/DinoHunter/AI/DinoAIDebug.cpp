// dino.AI.Debug 1: what every animal does, believes and wants; dino.AI.Reload reads the json files again.
#include "AI/DinoEcosystem.h"
#include "DrawDebugHelpers.h"
#include "HAL/IConsoleManager.h"

TAutoConsoleVariable<int32> CVarAIDebug(TEXT("dino.AI.Debug"), 0, TEXT("1 = draw minds: task, needs, suspicion, beliefs, paths, danger places"));
static FAutoConsoleCommand GAIReload(TEXT("dino.AI.Reload"), TEXT("Read Content/Data/ai/*.json again"), FConsoleCommandDelegate::CreateLambda([]() { DinoAI::Reload(); }));

void UDinoEcosystem::DebugDraw() const
{
#if ENABLE_DRAW_DEBUG
	const UWorld* W = GetWorld(); static const FColor Cl[5] = { FColor(120, 220, 120), FColor(240, 230, 90), FColor(255, 150, 40), FColor(90, 180, 255), FColor(255, 50, 40) };
	auto Up = [&](const FVector2D& P, double H) { return FVector(P, Map.HeightAt(P) + H); };
	for (const auto& Mp : Minds)
	{
		const FDinoMind& M = *Mp; const FVector H = M.Body->Pos + FVector(0, 0, M.P->Height * 110.0 * M.Who.Size); const FColor C = M.bAlive ? Cl[int32(M.Alarm)] : FColor(90, 90, 90);
		DrawDebugString(W, H, FString::Printf(TEXT("%s %d%s\n%s%s  %.1f m/s\nS %.2f  food %.1f water %.1f rest %.1f"), DinoAI::SpeciesName(M.Who.Species), M.Who.Id, M.bCalf ? TEXT(" calf") : TEXT(""), FDinoMind::TaskName(M.Task), M.Why.IsEmpty() ? TEXT("") : *(TEXT(": ") + M.Why), M.Body->SpeedMs(), M.Suspicion, M.Hunger, M.Thirst, M.Tired), nullptr, C, 0.f, true);
		DrawDebugDirectionalArrow(W, H, H + FVector(M.Body->Vel.X, M.Body->Vel.Y, 0) * 100.0, 60, C, false, -1, 0, 4);
		if (M.Wish.bGaze) DrawDebugLine(W, M.Body->Eye(), M.Wish.Gaze, FColor(200, 200, 255), false, -1, 0, 1);
		if (M.Path) for (int32 i = 1; i < M.Path->P.Num(); ++i) DrawDebugLine(W, Up(M.Path->P[i - 1], 40), Up(M.Path->P[i], 40), C, false, -1, 0, 5);
		for (const FDinoBelief& B : M.Beliefs) { const FColor Bc = B.What == EDinoWhat::Man ? FColor::Red : B.What == EDinoWhat::Predator ? FColor::Magenta : B.What == EDinoWhat::Prey ? FColor::Green : FColor::White; DrawDebugCircle(W, Up(B.Where, 60), FMath::Max(1.f, B.Err) * 100.f, 24, Bc.WithAlpha(uint8(255 * B.Sure)), false, -1, 0, 6 * B.Sure, FVector(1, 0, 0), FVector(0, 1, 0), false); DrawDebugLine(W, H, Up(B.Where, 100), Bc, false, -1, 0, 3 * B.Sure); }
	}
	for (const FDinoGroup& G : Groups)
	{
		DrawDebugCircle(W, Up(G.Anchor, 30), G.AnchorR * 100, 32, FColor(80, 160, 80), false, -1, 0, 5, FVector(1, 0, 0), FVector(0, 1, 0), false);
		if (G.Plan.bOn && G.Plan.Path) for (int32 i = 1; i < G.Plan.Path->P.Num(); ++i) DrawDebugLine(W, Up(G.Plan.Path->P[i - 1], 50), Up(G.Plan.Path->P[i], 50), FColor::Cyan, false, -1, 0, 8);
		for (const FDinoDangerSpot& D : G.Danger) DrawDebugCircle(W, Up(D.P, 50), D.R * 2, 40, FColor::Orange, false, -1, 0, 8 * FMath::Min(1.f, D.W), FVector(1, 0, 0), FVector(0, 1, 0), false);
	}
#endif
}
