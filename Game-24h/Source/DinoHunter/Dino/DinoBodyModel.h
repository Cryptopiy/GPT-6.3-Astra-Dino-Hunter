#pragma once
// Everything about the body of a species that does not change: skin for exact hits, organs, armour, weapons, voice, proportions.
// Files: Content/Data/dinos/<species>.json (by hand), <species>_organs.json and <species>_hit.bin (Scripts/dino/body_data.py).
#include "CoreMinimal.h"
#include "Core/DinoTypes.h"

/** Tissue as a bullet feels it. */
struct FDinoTissue { float Density = 1060.f; float Sigma = 1.f; }; // kg/m3, MPa

struct FDinoOrgan
{
	enum class EShape : uint8 { Ellipsoid, Capsule, Ribs };
	FName Name; EDinoOrgan Organ = EDinoOrgan::Muscle; int32 Bone = 0; EShape Shape = EShape::Ellipsoid;
	FVector3f Center = FVector3f::ZeroVector, Axes = FVector3f(1), B = FVector3f::ZeroVector;   // bind space, cm; capsule from Center to B
	FQuat4f Rot = FQuat4f::Identity; float R = 1.f;
	float Thickness = 0.f, Pitch = 1.f, Width = 0.5f, Slant = 0.f;                                 // ribs
	/** Ray P + D*t in bind space (D need not be unit). Up to two intervals. Inflate in cm. */
	int32 Intersect(const FVector3f& P, const FVector3f& D, FVector2f Out[2], float Inflate = 0.f) const;
	bool IsRib(const FVector3f& Bind) const;
};

struct FDinoArmour { TSet<int32> Bones; float MinNormalZ = -1.f, MinZ = -1e9f, Thickness = 3.f, Sigma = 600.f, Coverage = 1.f, DeflectDeg = 50.f, Cell = 14.f; };

struct FDinoWeaponDef
{
	FName Name; TArray<TPair<int32, FVector3f>> Points;   // bone, bind position
	float Radius = 20.f, Severity = 0.5f, MinSpeed = 100.f; bool bFrontOnly = false;
};

struct FDinoVoice { FName Sound; float Db = 80.f; };
struct FDinoCoat { float Hue = 0.f, Saturation = 1.f, Value = 1.f, Contrast = 1.f, Pattern = 0.06f; FLinearColor Tint = FLinearColor::White; float TintAmount = 0.f; };

struct DINOHUNTER_API FDinoBodyModel
{
	EDinoSpecies Species = EDinoSpecies::Triceratops; FString Key; // folder name, lower case
	float MassKg = 1000.f, LengthM = 5.f, HipM = 2.f, TopSpeed = 1000.f /*cm/s*/, FleeSeconds = 45.f;
	float MaleSize = 1.03f, FemaleSize = 0.97f, SizeSpread = 0.05f, CalfSize = 0.35f, RareCoat = 0.03f;
	// Bounds refer to fully grown animals. A juvenile may be much smaller.
	float MinAdultKg = 0.f, MaxAdultKg = 0.f, MinAdultM = 0.f, MaxAdultM = 0.f;
	float AgeMix[4] = {0.2f, 0.2f, 0.45f, 0.15f};
	TMap<FName, float> CalfBones;       // proportion of parts of a newborn against the adult, by bone; children keep their place
	float HideCm = 1.f, HideSigma = 10.f; float MeatShare = 0.55f;
	FString WeightClass = TEXT("large"); float FootFore = 40.f, FootHind = 50.f; bool bQuadruped = true;
	TMap<int32, TPair<EDinoOrgan, FDinoTissue>> Fills;   // solid parts of the body: frill, dome
	bool bSculptedArmour = false;
	TArray<FDinoArmour> Armour; TArray<FDinoWeaponDef> Weapons; TMap<FName, FDinoVoice> Voices; TArray<FDinoCoat> Coats;
	TArray<FDinoOrgan> Organs;

	// skeleton in bind pose (identity rotations), Unreal space cm
	TArray<FName> BoneNames; TArray<int32> Parents; TArray<FVector3f> Bind;
	TMap<FName, FVector3f> Markers; TMap<FName, FName> MarkerBones;
	int32 Bone(FName N) const { for (int32 i = 0; i < BoneNames.Num(); ++i) if (BoneNames[i] == N) return i; return INDEX_NONE; }

	// skin
	TArray<FVector3f> P; TArray<FIntVector> T; TArray<uint8> Kind; TArray<uint8> BI; TArray<uint16> BW;   // Kind: 0 skin 1 horn/claw 2 eye 3 mouth 4 feather 5 armour
	TArray<FSphere3f> BoneSpheres;      // bind space, around the skin each bone moves

	const FDinoOrgan* FindOrgan(FName N) const { return Organs.FindByPredicate([N](const FDinoOrgan& O) { return O.Name == N; }); }
	/** bCalf: the model with the proportions of a young one (<species>_calf_*), the adult when there is none. */
	static TSharedPtr<const FDinoBodyModel> Get(EDinoSpecies Species, bool bCalf = false);
	static void Forget();               // tests: read the files again
	static FString DataDir();

private:
	bool Load(EDinoSpecies Species, bool bCalf);
	bool LoadSkin(const FString& File);
	bool LoadOrgans(const FString& File);
	bool LoadSpecies(const FString& File);
};

/** The skin at one moment. */
struct FDinoPosedSkin
{
	TArray<FVector3f> P;
	void Pose(const FDinoBodyModel& M, const TArray<FMatrix44f>& Skin);
	static bool MayTouch(const FDinoBodyModel& M, const TArray<FMatrix44f>& Skin, const FVector3f& A, const FVector3f& Dir, float Length);
};
