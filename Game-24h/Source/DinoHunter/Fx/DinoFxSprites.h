#pragma once
// Soft lit camera facing sprites (dust, smoke, steam, flames, sparks), simulated on the CPU, sorted, drawn in one batch.
#include "CoreMinimal.h"
#include "Components/PrimitiveComponent.h"
#include "DinoFxSprites.generated.h"

enum class EDinoSheet : uint8 { Burst = 0, Puff = 1, Breath = 2, Muzzle = 3, Flame = 4, Dot = 5, Streak = 6 };

struct FDinoSprite
{
	FVector P = FVector::ZeroVector;
	FVector3f V = FVector3f::ZeroVector;     // cm/s
	FVector3f Axis = FVector3f::ZeroVector;  // Burst/Flame: up axis, Breath/Muzzle: jet direction. zero = screen aligned
	float Age = 0.f, Life = 1.f, Delay = 0.f;
	float Size0 = 50.f, Size1 = 100.f;       // full width in cm at birth and at the end
	float GrowPow = 0.5f;
	float Rot = 0.f, RotV = 0.f;
	float Alpha = 1.f, FadeIn = 0.05f, FadeOut = 0.5f;  // shares of life
	float Drag = 1.f, Lift = 0.f, WindK = 1.f;          // 1/s, cm/s2, how much of the wind it takes
	float Turb = 0.f;                                    // cm/s random wander
	float Soft = 20.f;                                   // cm depth fade
	float Heat = 0.f;                                    // own light (flames, sparks)
	float Seed = 0.f;
	float FrameRate = 0.f;                               // 0: the sheet runs once over the life; else frames per second, looped
	float GroundZ = -1.e9f;
	FLinearColor Tint = FLinearColor(0.4f, 0.4f, 0.4f);  // albedo, linear
	EDinoSheet Sheet = EDinoSheet::Puff;
	uint8 Variant = 0;
	uint8 Group = 0;                                     // owner tag, see RemoveGroup
};

UCLASS()
class DINOHUNTER_API UDinoSpriteComponent : public UPrimitiveComponent
{
	GENERATED_BODY()
public:
	UDinoSpriteComponent();
	virtual FPrimitiveSceneProxy* CreateSceneProxy() override;
	virtual FBoxSphereBounds CalcBounds(const FTransform& LocalToWorld) const override;
	virtual void SendRenderDynamicData_Concurrent() override;
	virtual int32 GetNumMaterials() const override { return 1; }
	virtual UMaterialInterface* GetMaterial(int32) const override { return Material; }
	virtual void GetUsedMaterials(TArray<UMaterialInterface*>& Out, bool = false) const override { if (Material) Out.Add(Material); }

	void Add(const FDinoSprite& S);
	/** WindAt: cm/s at a point */
	void Simulate(float Dt, const TFunctionRef<FVector(const FVector&)>& WindAt);
	void RemoveAll() { Items.Reset(); Push(); }
	int32 Num() const { return Items.Num(); }

	UPROPERTY() TObjectPtr<UMaterialInterface> Material;
	static constexpr int32 MaxSprites = 4000;

private:
	void Push();
	TArray<FDinoSprite> Items;
	FBox WorldBox = FBox(ForceInit);
	bool bWasEmpty = true;
};
