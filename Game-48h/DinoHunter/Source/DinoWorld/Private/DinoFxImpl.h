// Working parts of UDinoWorldFx.
#pragma once

#include "CoreMinimal.h"
#include "DinoGpu.h"
#include "DinoTypes.h"
#include "DinoView.h"
#include "DinoWorldFx.h"

class AActor;
class UDecalComponent;
class UMaterialInstanceDynamic;
class UMaterialParameterCollection;
class UStaticMeshComponent;
class UTexture2D;
class UTextureRenderTarget2D;
struct FDinoEnvState;

/** One particle: ballistic motion with drag is evaluated in the vertex shader (Shaders/DinoFx.ush), nothing is updated here. */
struct FDinoParticle
{
	FVector3f Pos = FVector3f::ZeroVector;
	float Time = -1000.f;
	FVector3f Vel = FVector3f::ZeroVector;
	float Life = 1.f;
	float Size0 = 1.f, Size1 = 1.f;     // cm, half size
	float Gravity = 1.f;                // 1 = falls like a stone
	float Drag = 0.5f;                  // 1/s
	float Cell = 0.f;                   // picture of the sheet
	float Rot = 0.f;                    // radians
	float Spin = 0.f;                   // radians/s
	float Alpha = 1.f;
	float FloorZ = -1.e6f;              // comes to rest here (debris) or dies here (water)
	float Tint = 0.f;                   // see DF_Tint
	FVector2f Wind = FVector2f(0, 0);   // cm/s, the air it moves in
};
static_assert(sizeof(FDinoParticle) == 80, "five texels per particle");

enum class EDinoLayer : uint8 { Spray, Puff, Debris, Count };

class FDinoFxImpl : public TSharedFromThis<FDinoFxImpl>
{
public:
	explicit FDinoFxImpl(UDinoWorldFx* InOwner) : Owner(InOwner), Rng(4711) {}
	void Begin(UWorld* W, TArray<TObjectPtr<UObject>>& Keep);
	void Tick(float Dt);

	// --- prints, trample, blood on the ground
	struct FTrackAux { double Rain0; float SnowCm; float Depth; float Rim; };
	struct FTrample { FVector2f Pos; float Radius; float Strength; double Time; };
	struct FBloodAux { double Rain0; float Yaw; uint8 Cell; bool bAir; };
	TArray<FTrackAux> TrackAux;
	TArray<FBloodAux> BloodAux;
	TArray<FTrample> Trample;
	void NoteTrack(const FDinoTrack& T);
	void NoteTrample(const FVector& Pos, float Radius, float Strength);
	void NoteBlood(const FDinoBloodDrop& B, bool bAir);

	// --- ripples
	struct FSource
	{
		FVector2D Pos, Prev, Vel = FVector2D::ZeroVector;
		float Radius = 10.f, Strength = 0.f, Freq = 3.f, Phase = 0.f, Age = 0.f, Life = 0.5f, Foam = 0.f, Since = 0.f;
		bool bWade = false;
	};
	TArray<FSource> Sources;
	void Ripple(const FVector& Pos, float Radius, float Strength, float Foam, float Life);
	void Wade(const FVector& Pos, const FVector& Vel, float Radius);

	// --- particles
	void Spawn(EDinoLayer Layer, FDinoParticle P);
	void Splash(const FVector& Pos, const FVector& Vel, float Size);
	void Dust(const FVector& Pos, EDinoSurface S, float Size, const FVector& Vel);
	void Impact(const FVector& Pos, const FVector& N, EDinoSurface S, const FVector& Dir);
	void BloodAirborne(const FVector& Pos, const FVector& Vel, float Size);
	void Smoke(const FVector& Pos, const FVector& Dir);
	void Thump(const FVector& Pos, float MassT);

	FRandomStream Rng;
	float R(float A, float B) { return Rng.FRandRange(A, B); }
	FVector Cone(const FVector& Dir, float Deg) { return Rng.VRandCone(Dir.GetSafeNormal(1e-4, FVector::UpVector), FMath::DegreesToRadians(Deg)); }
	const FDinoEnvState& Env() const;
	double Now() const;

private:
	struct FLayer
	{
		TArray<FDinoParticle> Pool;
		int32 Next = 0;
		TSet<int32> DirtyRows;
		UTexture2D* Tex = nullptr;
		UStaticMeshComponent* Comp = nullptr;
	};
	void TickTracks(float Dt, const FDinoView& V);
	void TickRipples(float Dt, const FDinoView& V);
	void TickBloodDecals(float Dt, const FDinoView& V);
	void UploadParticles();
	bool MakePrint(int32 Index, FDinoStamp& Out) const;
	bool MakeTrample(const FTrample& T, FDinoStamp& Out) const;
	bool MakeBlood(int32 Index, FDinoStamp& Out) const;
	void PushWindow(const TCHAR* Name, const FVector2D& Origin, float Size) const;

	UDinoWorldFx* Owner = nullptr;
	UWorld* World = nullptr;
	AActor* Holder = nullptr;
	UMaterialParameterCollection* Mpc = nullptr;
	UTextureRenderTarget2D* TrackRT = nullptr;
	UTextureRenderTarget2D* RippleRT = nullptr;
	UTexture2D* Atlas = nullptr;

	FVector2D TrackOrigin = FVector2D(1e12);
	float SinceRedraw = 1e9f;
	int32 DrawnTracks = 0, DrawnTrample = 0, DrawnBlood = 0;
	TArray<int32> NewTracks, NewTrample, NewBlood;

	TSharedPtr<FDinoRippleState, ESPMode::ThreadSafe> RippleState;
	FIntPoint RippleCell = FIntPoint(MAX_int32, 0);
	FVector2D RippleDrift = FVector2D::ZeroVector;
	FVector2D RippleFocus = FVector2D::ZeroVector;
	float StepAcc = 0.f;
	float RippleQuiet = 1e9f;
	bool bRippleClean = false;

	FLayer Layers[(int32)EDinoLayer::Count];

	struct FDecalSlot { UDecalComponent* Comp = nullptr; int32 Blood = -1; double Stamp = -1.0; };
	TArray<FDecalSlot> BloodDecals;
	float SinceDecals = 0.f;
};
