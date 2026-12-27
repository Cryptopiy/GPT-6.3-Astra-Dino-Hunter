#include "DinoBallistics.h"
#include "DinoAudio.h"
#include "DinoEnv.h"
#include "DinoWorldFx.h"
#include "DinoWorldMap.h"
#include "Engine/Engine.h"
#include "Engine/World.h"

namespace
{
	// Unreal distance units are centimetres, wind and rifle parameters are supplied in m/s.
	FVector FlightStep(FVector& V, const FVector& Wind, double K, double Step)
	{
		const FVector Relative = V - Wind*100.;
		const FVector Next = Relative / (1. + Step*K*Relative.Size()*.01) + Wind*100. - FVector(0.,0.,981.*Step);
		const FVector Delta = (V+Next)*(.5*Step);
		V = Next;
		return Delta;
	}

	bool AcrossWater(const FDinoWorldMap& Map, const FVector& A, const FVector& B, FVector& P)
	{
		auto Wet = [&Map](const FVector& Q)
		{
			const float Level = Map.Water(Q.X,Q.Y);
			return Q.Z<=Level && Level>Map.Height(Q.X,Q.Y);
		};
		if (!Wet(B)) return false;
		double L=0., H=1.;
		for (int I=0; I<12; ++I)
		{
			const double M = (L+H)*.5;
			if (Wet(FMath::Lerp(A,B,M))) H=M;
			else L=M;
		}
		P=FMath::Lerp(A,B,H);
		return true;
	}

	void Contact(UWorld* W, const FDinoShotRecord& Shot, const FVector& N)
	{
		const TCHAR* Cue = TEXT("impact_soil");
		switch (Shot.EndSurface)
		{
		case EDinoSurface::Rock: case EDinoSurface::Gravel: case EDinoSurface::Ice: Cue = TEXT("impact_stone"); break;
		case EDinoSurface::Wood: Cue = TEXT("impact_wood"); break;
		case EDinoSurface::ShallowWater: case EDinoSurface::DeepWater: Cue = TEXT("impact_water"); break;
		case EDinoSurface::Flesh: Cue = TEXT("impact_flesh"); break;
		case EDinoSurface::Bone: Cue = Shot.Hit.bStoppedByArmor ? TEXT("impact_armor") : TEXT("impact_bone"); break;
		default: break;
		}
		if (UDinoAudioSubsystem* Sound=UDinoAudioSubsystem::Get(W)) Sound->PlayAt(FName(Cue),Shot.Pos);
		if (!Shot.bHitAnimal)
			if (UDinoWorldFx* Fx=UDinoWorldFx::Get(W)) Fx->AddImpact(Shot.Pos,N,Shot.EndSurface,Shot.Velocity.GetSafeNormal());
	}
}

UDinoBallisticsSubsystem* UDinoBallisticsSubsystem::Get(const UObject* WorldContext)
{
	const UWorld* W = GEngine ? GEngine->GetWorldFromContextObject(WorldContext, EGetWorldErrorMode::ReturnNull) : nullptr;
	return W ? W->GetSubsystem<UDinoBallisticsSubsystem>() : nullptr;
}

TStatId UDinoBallisticsSubsystem::GetStatId() const { RETURN_QUICK_DECLARE_CYCLE_STAT(UDinoBallisticsSubsystem, STATGROUP_Tickables); }

const FDinoShotRecord* UDinoBallisticsSubsystem::Find(uint32 Id) const
{
	return Shots.FindByPredicate([Id](const FDinoShotRecord& S) { return S.Id==Id; });
}

uint32 UDinoBallisticsSubsystem::Fire(const FVector& Muzzle, const FVector& Dir, float SpeedMS, float MassG, float DragK)
{
	if (Dir.IsNearlyZero() || Dir.ContainsNaN() || Muzzle.ContainsNaN() || SpeedMS<=0.f || MassG<=0.f) return 0;
	if (Shots.Num()>=48)
	{
		const int32 Old = Shots.IndexOfByPredicate([](const FDinoShotRecord& R){ return !R.bFlying; });
		if (Old!=INDEX_NONE) Shots.RemoveAt(Old,1,EAllowShrinking::No);
	}
	FDinoShotRecord& S=Shots.AddDefaulted_GetRef();
	S.FireTime=GetWorld()->GetTimeSeconds();
	S.Id=NextId++;
	if (!NextId) ++NextId;
	S.Pos=S.Muzzle=Muzzle;
	S.Dir=Dir.GetSafeNormal();
	S.Velocity=S.Dir*(SpeedMS*100.);
	S.MassG=MassG; S.DragK=FMath::Max(0.f,DragK);
	S.bFlying=true;
	S.Path.Reserve(128);
	S.Path.Add(Muzzle);
	return S.Id;
}

FVector UDinoBallisticsSubsystem::Predict(const FVector& Muzzle, const FVector& Dir, float SpeedMS, float DragK, float DistanceM) const
{
	const FVector Aim=Dir.GetSafeNormal();
	if (Aim.IsNearlyZero() || SpeedMS<=0.f || DistanceM<=0.f) return Muzzle;
	FVector P=Muzzle, V=Aim*(SpeedMS*100.);
	const UDinoEnvSubsystem* Env=UDinoEnvSubsystem::Get(this);
	const double Now=GetWorld()->GetTimeSeconds();
	constexpr double Step=1./240.;
	for (int32 I=0; I<1440; ++I)
	{
		const FVector Delta=FlightStep(V,Env ? Env->WindAt(P,Now+Step*I) : FVector::ZeroVector,DragK,Step);
		const double Left=DistanceM*100.-FVector::DotProduct(P-Muzzle,Aim);
		const double Along=FVector::DotProduct(Delta,Aim);
		if (Along<=UE_SMALL_NUMBER) break;
		if (Along>=Left) return P+Delta*(Left/Along);
		P+=Delta;
	}
	return P;
}

void UDinoBallisticsSubsystem::Tick(float DeltaTime)
{
	if (Shots.IsEmpty()) return;
	const FDinoWorldMap& Map=FDinoWorldMap::Get();
	const UDinoEnvSubsystem* Env=UDinoEnvSubsystem::Get(this);
	const double Sim=FMath::Clamp((double)DeltaTime*FlightTimeScale,0.,.5);
	TArray<uint32,TInlineAllocator<4>> Ended;
	for (FDinoShotRecord& S : Shots)
	{
		if (!S.bFlying) continue;
		double Remaining=Sim;
		while (Remaining>1.e-8 && S.bFlying)
		{
			const double Step=FMath::Min(1./240.,Remaining);
			Remaining-=Step;
			S.Seconds+=Step;
			const FVector A=S.Pos;
			const FVector Wind=Env ? Env->WindAt(A,S.FireTime+S.Seconds) : FVector::ZeroVector;
			const FVector B=A+FlightStep(S.Velocity,Wind,S.DragK,Step);
			FVector P=B, N=FVector::UpVector, Water;
			EDinoSurface Ground=EDinoSurface::Grass;
			bool bContact=Map.IsLoaded() && Map.Raycast(A,B,P,N,Ground);
			if (Map.IsLoaded() && AcrossWater(Map,A,P,Water))
			{
				P=Water; N=FVector::UpVector;
				Ground=Env && Env->S.Ice>.66f ? EDinoSurface::Ice : EDinoSurface::ShallowWater;
				bContact=true;
			}
			const float Speed=(float)S.Velocity.Size()*.01f;
			const float Energy=.0005f*S.MassG*Speed*Speed;
			FDinoBulletHit Hit;
			if (TraceAnimals && TraceAnimals(A,P,Speed,Energy,Hit))
			{
				bContact=true;
				P=Hit.Entry;
				N=Hit.EntryNormal;
				Hit.DistanceM=S.DistanceM+(float)FVector::Distance(A,P)*.01f;
				Hit.SpeedMS=Speed;
				S.Hit=MoveTemp(Hit);
				S.bHitAnimal=true;
				Ground=S.Hit.bStoppedByArmor || S.Hit.MainZone==EDinoHitZone::Horn ? EDinoSurface::Bone : EDinoSurface::Flesh;
			}
			S.Pos=P;
			S.DistanceM+=(float)FVector::Distance(A,P)*.01f;
			S.Path.Add(P);
			if (bContact || S.DistanceM>=2200.f || S.Seconds>=6. || Speed<12.f)
			{
				S.bFlying=false;
				S.EndSurface=Ground;
				if (bContact)
				{
					Contact(GetWorld(),S,N);
					if (S.bHitAnimal)
						if (IDinoBulletTarget* Target=Cast<IDinoBulletTarget>(S.Hit.Animal.Get())) Target->ApplyBullet(S.Hit,Energy);
				}
				Ended.Add(S.Id);
				UE_LOG(LogDino,Display,TEXT("Flight %u: %.1f m in %.4f s, %s, zone %d, armor %d"),S.Id,S.DistanceM,S.Seconds,
					Dino::ToString(S.EndSurface),(int32)S.Hit.MainZone,S.Hit.bStoppedByArmor);
			}
		}
	}
	// A listener may fire a new shot. Do not iterate the live array during the notification.
	for (uint32 Id : Ended) if (const FDinoShotRecord* Done=Find(Id))
	{
		const FDinoShotRecord Copy=*Done;
		OnShotEnded.Broadcast(Copy);
	}
}
