#include "DinoWorldFx.h"
#include "DinoEnv.h"
#include "DinoFxImpl.h"
#include "DinoWorldMap.h"
#include "Engine/Engine.h"
#include "Engine/World.h"

UDinoWorldFx* UDinoWorldFx::Get(const UObject* WorldContext)
{
	const UWorld* W = GEngine ? GEngine->GetWorldFromContextObject(WorldContext, EGetWorldErrorMode::ReturnNull) : nullptr;
	return W ? W->GetSubsystem<UDinoWorldFx>() : nullptr;
}

TStatId UDinoWorldFx::GetStatId() const { RETURN_QUICK_DECLARE_CYCLE_STAT(UDinoWorldFx, STATGROUP_Tickables); }

void UDinoWorldFx::Initialize(FSubsystemCollectionBase& Collection)
{
	Super::Initialize(Collection);
	Impl = MakeShared<FDinoFxImpl>(this);
}

void UDinoWorldFx::Deinitialize()
{
	Impl.Reset();
	Super::Deinitialize();
}

void UDinoWorldFx::OnWorldBeginPlay(UWorld& W)
{
	Super::OnWorldBeginPlay(W);
	Impl->Begin(&W, Keep);
}

void UDinoWorldFx::AddTrack(const FDinoTrack& Track)
{
	FDinoTrack& T = TrackList.Add_GetRef(Track);
	T.Time = GetWorld()->GetTimeSeconds();
	if (TrackList.Num() > 6000)
	{
		TrackList.RemoveAt(0, 1000);
		Impl->TrackAux.RemoveAt(0, 1000);
	}
	Impl->NoteTrack(TrackList.Last());
}

void UDinoWorldFx::AddBlood(const FVector& Pos, const FVector& Velocity, float SizeCm, uint32 SourceId, bool bTrail)
{
	auto Land = [&](const FVector& P, float Size)
	{
		FDinoBloodDrop& B = BloodList.AddDefaulted_GetRef();
		B.Pos = P;
		B.SizeCm = Size;
		B.SourceId = SourceId;
		B.Time = GetWorld()->GetTimeSeconds();
		if (BloodList.Num() > 3000)
		{
			BloodList.RemoveAt(0, 500);
			Impl->BloodAux.RemoveAt(0, 500);
		}
		Impl->NoteBlood(BloodList.Last(), !bTrail);
	};
	const FDinoWorldMap& M = FDinoWorldMap::Get();
	// Where the drop lands: a parabola to the ground.
	auto Fall = [&](const FVector& P, const FVector& V)
	{
		const float H = FMath::Max(0.f, (float)P.Z - M.Height(P.X, P.Y));
		const float T = (V.Z + FMath::Sqrt(FMath::Max(0.0, V.Z * V.Z + 2.0 * 981.0 * H))) / 981.0;
		FVector L = P + V * T;
		L.Z = M.Height(L.X, L.Y);
		return L;
	};
	if (bTrail) Land(Fall(Pos, Velocity), SizeCm);
	else
	{
		Impl->BloodAirborne(Pos, Velocity, SizeCm);
		const int32 N = FMath::Clamp(FMath::RoundToInt(SizeCm * 0.6f), 3, 9);
		for (int32 i = 0; i < N; ++i) Land(Fall(Pos, Impl->Cone(Velocity, 24.f) * Velocity.Size() * Impl->R(0.3f, 1.f)), Impl->R(0.8f, 3.2f));
	}
}

void UDinoWorldFx::AddTrample(const FVector& Pos, float RadiusCm, float Strength) { Impl->NoteTrample(Pos, RadiusCm, Strength); }
void UDinoWorldFx::AddRipple(const FVector& Pos, float RadiusCm, float Strength) { Impl->Ripple(Pos, RadiusCm, Strength, 0.f, 0.55f); }
void UDinoWorldFx::AddSplash(const FVector& Pos, const FVector& Velocity, float SizeCm) { Impl->Splash(Pos, Velocity, SizeCm); }
void UDinoWorldFx::AddDust(const FVector& Pos, EDinoSurface Surface, float SizeCm, const FVector& Velocity) { Impl->Dust(Pos, Surface, SizeCm, Velocity); }
void UDinoWorldFx::AddImpact(const FVector& Pos, const FVector& Normal, EDinoSurface Surface, const FVector& BulletDir) { Impl->Impact(Pos, Normal, Surface, BulletDir); }
void UDinoWorldFx::AddMuzzleSmoke(const FVector& Pos, const FVector& Dir) { Impl->Smoke(Pos, Dir); }
void UDinoWorldFx::AddGroundThump(const FVector& Pos, float MassT) { Impl->Thump(Pos, MassT); }
void UDinoWorldFx::AddWade(const FVector& Pos, const FVector& Velocity, float RadiusCm) { Impl->Wade(Pos, Velocity, RadiusCm); }

void UDinoWorldFx::Tick(float DeltaTime)
{
	RainAcc += UDinoEnvSubsystem::State(this).Rain * DeltaTime;
	Impl->Tick(DeltaTime);
}
