// Everything the body needs to know about a species. Read from Content/DinoData/<Species>.json; every number has a default
// that is derived from the skeleton, so a new animal already moves with an almost empty file. Keys: Docs/CREATURE_BODY.md.
#pragma once

#include "CoreMinimal.h"
#include "DinoTypes.h"
#include "DinoBullet.h"
#include "DinoWorldFx.h"

struct FReferenceSkeleton;
class FJsonObject;

/** One column of the gait table; values between two keys are interpolated, so there are no gait switches. */
struct FDinoGaitKey
{
	float Speed = 0.f;          // m/s
	float Stride = 1.f;         // m, distance covered in one full cycle
	float Duty = 0.7f;          // part of the cycle in which a foot is on the ground
	float Off[4] = { 0.f, 0.5f, 0.25f, 0.75f }; // HL, HR, FL, FR: phase of touch-down. FR may be 1.0 = 0.0 (trot)
	float Lift = 20.f;          // cm, foot clearance in the swing
	float Bounce = 0.4f;        // 0 stiff walk .. 1 springy run
	float Sway = 1.f;           // sideways shift over the loaded feet
	float Width = 1.f;          // distance between left and right feet relative to the standing pose
	float Lean = 0.f;           // degrees, trunk pitch, positive nose up
};

struct FDinoOrgan
{
	EDinoHitZone Zone = EDinoHitZone::None;
	int32 Bone = 0;
	FVector A = FVector::ZeroVector, B = FVector::ZeroVector;   // reference pose, component space
	float R = 10.f;
	float BleedSec = 0.f;                     // seconds until all blood is lost through this organ, 0: by zone
	bool bBreaks = false;                     // a bone that carries: the leg is lost
	FName Name;
};

struct FDinoArmor
{
	int32 Slot = -1;            // material slot of the hit mesh, or
	int32 Bone = -1;            // dominant bone
	float StopJ = 0.f;          // energy the plate can absorb
	float Share = 0.f;          // or the part of the energy it takes; above 0.6 nothing passes
	float GrazeDeg = 25.f;      // shallower hits glance off
	EDinoHitZone Zone = EDinoHitZone::Horn;
	FName SlotName;
};

struct FDinoJiggle
{
	int32 Bone = -1;
	float Hz = 3.f, Damp = 0.25f, Gain = 1.f, Max = 8.f;
};

struct FDinoLegRig
{
	int32 Girdle = -1, A = -1, B = -1, C = -1, End = -1, Tip = -1;
	float La = 1, Lb = 1, Lc = 1;
	FVector Hip, Knee, Ankle, Foot, Toe;      // reference pose, component space
	FVector N0;                               // lateral axis of the leg plane in the reference pose
	FVector Pole;                             // direction of the knee or elbow in the reference pose
	float SoleZ = 5.f;                        // height of the End bone above the ground
	float ToeReach = 20.f;                    // from the End bone to the tips of the toes
	bool bTwo = false;                        // the foot hangs directly on the second segment (C == End)
	bool bFront = false, bValid = false;
	float Side = 1.f;                         // -1 left, +1 right
};

struct DINOCREATURE_API FDinoSpeciesData
{
	EDinoSpecies Species = EDinoSpecies::Triceratops;
	FString Name;
	FString Mesh;                             // /Game/Dinos/<Species>/SK_<Species>[_<Variant>]
	bool bLoaded = false;

	// Skeleton (reference pose in component space, unscaled centimetres).
	TArray<FName> BoneNames;
	TArray<int32> Parent;
	TArray<FTransform> Ref;
	int32 Root = 0, Pelvis = -1, Head = -1, Jaw = -1, EyeL = -1, EyeR = -1, LidUpL = -1, LidUpR = -1, LidLoL = -1, LidLoR = -1, Throat = -1, Belly = -1, Chest = -1;
	TArray<int32> Spine, Neck, Tail;
	TArray<int32> FlightFeathers[2];
	FDinoLegRig Leg[4];
	bool HasFront() const { return Leg[2].bValid && Leg[3].bValid; }
	int32 FindBone(FName N) const { return BoneNames.IndexOfByKey(N); }

	// Body.
	float MassKg = 5000.f;
	float ReferenceScale = 1.f; // dimensions of this age mesh relative to the adult
	float HipH = 200.f, ShoulderH = 180.f, TrunkL = 200.f;
	bool bBiped = false;
	float BipedAbove = -1.f;                  // m/s: a four-legged walker that runs on two legs above this speed
	float Pivot = 0.4f;                       // turning point between hips (0) and shoulders (1)
	float WalkSpeed = 1.2f, RunSpeed = 6.f, MaxSpeed = 8.f;
	float Accel = 1.5f, Decel = 2.0f;         // m/s2 at full urgency
	float TurnStand = 30.f, TurnMove = 40.f;  // deg/s at full urgency
	float LatAccel = 3.f;                     // m/s2, limits curves at speed
	float BodyRadius = 90.f;                  // collision
	float BellyClear = 80.f;                  // free height under the trunk: lying down lowers the body by this much
	float WadeMax = 0.55f;                    // deepest water the animal enters, relative to hip height
	float SpringHz = 1.0f;                    // how fast the trunk follows
	TArray<FDinoGaitKey> Gaits;

	// Legs.
	float HeelRoll = 0.7f, FlexShare = 0.5f, ToePeel = 45.f, ScapulaSwing = 0.35f;

	// Head and neck. Angles in degrees, pitch up is positive.
	FVector Muzzle = FVector::ZeroVector;     // reference pose, component space
	FVector HornTip = FVector::ZeroVector;
	float NeckUp = 30.f, NeckDown = -45.f, NeckYaw = 55.f;
	float HeadUp = 25.f, HeadDown = -55.f, HeadYaw = 25.f, HeadRoll = 25.f;
	float GrazePitch = -35.f;                 // head pitch with the muzzle at the ground
	float ForeDropMax = 0.28f;                // how far the chest may sink to reach the ground, share of leg length
	float HeadHz = 0.8f, NodDeg = 2.f;
	float JawDeg = 20.f, LidUpDeg = 45.f, LidLoDeg = 20.f, EyeDeg = 18.f;

	// Tail.
	float TailHz = 1.1f, TailDamp = 0.5f, TailSway = 5.f, TailCarry = 0.f, TailUp = 18.f;

	/** Fine tuning of the solver without a build: "tune": {"sway": 0.3}. Names and defaults stand where they are used. */
	TMap<FName, float> Tune;
	float Tn(const TCHAR* Key, float Def) const { if (!Tune.Num()) return Def; const float* V = Tune.Find(FName(Key)); return V ? *V : Def; }

	// Life.
	float BreathPerMin = 10.f, BreathCm = 2.5f, BlinkEvery = 6.f;
	TArray<FDinoJiggle> Jiggles;

	struct FBulge { int32 Bone; int32 Leg; FVector Dir; float Cm; };
	TArray<FBulge> Bulges;                    // muscle bones: swell with load and bend

	FString Attack = TEXT("gore");            // gore, bite, kick, butt, club
	float AttackSeconds = 1.6f;

	// Wounds.
	TArray<FDinoOrgan> Organs;
	TArray<FDinoArmor> Armor;
	float Toughness = 1.f;

	// Tracks and voice.
	EDinoPrint PrintHind = EDinoPrint::TrikeHind, PrintFront = EDinoPrint::TrikeFront;
	float PrintHindCm = 50.f, PrintFrontCm = 40.f;
	int32 Colors = 4;
	float ScaleMin = 0.9f, ScaleMax = 1.08f;

	/** Interpolated gait at a ground speed in m/s (of a scale-1 animal). */
	FDinoGaitKey Gait(float SpeedMS) const;

	void ReadSkeleton(const FReferenceSkeleton& R);
	/** Fills defaults from the skeleton, then applies the file. */
	bool Setup(EDinoSpecies InSpecies, const FReferenceSkeleton& R, const FString& JsonFile);
	static FString JsonPath(EDinoSpecies S);
	/** Cached per species; loads the mesh. Game thread. Null if there is no mesh. */
	static const FDinoSpeciesData* Get(EDinoSpecies S, const FString& Variant = FString());
	static void Reload();

private:
	void Defaults(const TSharedPtr<FJsonObject>& J);
	void Apply(const TSharedPtr<FJsonObject>& J);
};
