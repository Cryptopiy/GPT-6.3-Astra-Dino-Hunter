// The forest: trees, shrubs, ferns, logs, rocks and far trees from binary instance lists (.dfor). How to use: Docs/FOLIAGE_TECH.md
#pragma once
#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "DinoForest.generated.h"

class UInstancedStaticMeshComponent;
class UStaticMesh;
class UStaticMeshComponent;
class UCapsuleComponent;

/** One solid thing (trunk, log, boulder) as answered by the queries. */
USTRUCT(BlueprintType)
struct FDinoTrunk
{
	GENERATED_BODY()
	UPROPERTY(BlueprintReadOnly, Category = Dino) FVector Base = FVector::ZeroVector;   // foot of the trunk, world cm
	UPROPERTY(BlueprintReadOnly, Category = Dino) FVector Top = FVector::ZeroVector;
	UPROPERTY(BlueprintReadOnly, Category = Dino) float Radius = 0;                      // cm at breast height
	UPROPERTY(BlueprintReadOnly, Category = Dino) FName Type;
	UPROPERTY(BlueprintReadOnly, Category = Dino) int32 Instance = -1;                   // index in the forest, stable while it is loaded
	UPROPERTY(BlueprintReadOnly, Category = Dino) FVector Hit = FVector::ZeroVector;     // only for FirstTrunkHit
	UPROPERTY(BlueprintReadOnly, Category = Dino) FVector Normal = FVector::ZeroVector;
	UPROPERTY(BlueprintReadOnly, Category = Dino) float Distance = 0;
};

UCLASS()
class DINOHUNTER_API ADinoForest : public AActor
{
	GENERATED_BODY()
public:
	ADinoForest();

	/** .dfor files, relative to the project Content folder or absolute. Loaded in BeginPlay. */
	UPROPERTY(EditAnywhere, Category = Dino) TArray<FString> Files;
	/** Distance around registered actors inside which trunks and boulders are solid, cm. */
	UPROPERTY(EditAnywhere, Category = Dino) float CollisionRadius = 1200;
	/** Scales the draw distance and count of small things (1 = Epic). */
	UPROPERTY(EditAnywhere, Category = Dino) float DetailScale = 1;

	static ADinoForest* Get(const UObject* WorldContext);

	/** Loads a list now (adds to what is loaded). */
	UFUNCTION(BlueprintCallable, Category = Dino) bool LoadList(const FString& File);
	UFUNCTION(BlueprintCallable, Category = Dino) void Clear();

	/** Season look: every type shows its mesh for this state ("leaf", "bare", "snow", any name used in the file), or "leaf" if it has none, or nothing if the file says "".
	 *  ComponentsPerFrame 0 = everything at once, otherwise the swap is spread over frames, near cells first. */
	UFUNCTION(BlueprintCallable, Category = Dino) void SetState(FName State, int32 ComponentsPerFrame = 0);
	UFUNCTION(BlueprintCallable, Category = Dino) void SetTypeHidden(FName Type, bool bHide);
	/** Takes everything whose type name contains Text (empty = all) out of the circle, picture and collision, until the level is loaded again. Staged scenes (Content/Data/sets.json "clear"). */
	/** Makes trunks and logs solid round the movers now, not at the next look. */
	void SolidNow() { UpdateCollision(); }
	int32 RemoveIn(const FVector2D& Center, float Radius, const FString& Text = FString());
	/** Moving sun flecks: the wind also goes into the shadow map near the camera. Costs about 3-6 ms GPU, meant for recording. Off by default. */
	UFUNCTION(BlueprintCallable, Category = Dino) void SetWindInShadows(bool bOn);
	UFUNCTION(BlueprintCallable, Category = Dino) FName GetState() const { return CurState; }

	/** Actors that need solid trunks around them: the player, every dinosaur, ragdolls. Dead weak pointers drop out alone. */
	UFUNCTION(BlueprintCallable, Category = Dino) void RegisterMover(AActor* Actor, float Radius = 0);
	UFUNCTION(BlueprintCallable, Category = Dino) void UnregisterMover(AActor* Actor);

	// Queries: cheap, read only, safe from any thread once the forest is loaded. World cm.
	/** Trunks whose axis passes the circle of this radius (2D), nearest first. */
	void TrunksInRadius(const FVector& Center, float Radius, TArray<FDinoTrunk>& Out, float MinTrunkRadius = 0) const;
	/** First trunk, log or boulder touched by the segment (inflated by Inflate). */
	bool FirstTrunkHit(const FVector& A, const FVector& B, FDinoTrunk& Out, float Inflate = 0) const;
	/** Optical depth of leaves, bushes, ferns and trunks along the line: 0 = free view, 1 = 37 % seen, 3 = 5 %. Uses the current season. */
	float CoverAlong(const FVector& A, const FVector& B) const;
	/** Optical depth per metre around a point: how well a standing (Z above ground) animal is hidden there. */
	float CoverAt(const FVector& P, float Radius = 200) const;

	UFUNCTION(BlueprintCallable, Category = Dino, meta = (DisplayName = "Trunks In Radius")) TArray<FDinoTrunk> K2_TrunksInRadius(FVector Center, float Radius) const { TArray<FDinoTrunk> R; TrunksInRadius(Center, Radius, R); return R; }
	UFUNCTION(BlueprintCallable, Category = Dino, meta = (DisplayName = "First Trunk Hit")) bool K2_FirstTrunkHit(FVector A, FVector B, FDinoTrunk& Hit, float Inflate = 0) const { return FirstTrunkHit(A, B, Hit, Inflate); }
	UFUNCTION(BlueprintCallable, Category = Dino, meta = (DisplayName = "Cover Along")) float K2_CoverAlong(FVector A, FVector B) const { return CoverAlong(A, B); }

	UFUNCTION(BlueprintCallable, Category = Dino) int32 NumInstances() const { return Inst.Num(); }
	UFUNCTION(BlueprintCallable, Category = Dino) FString Describe() const;
	bool IsLoaded() const { return Inst.Num() > 0; }

	virtual void Tick(float Dt) override;
	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type Reason) override;

private:
	struct FCapsule { FVector3f A, B; float R; };
	struct FCover { float Radius = 0, Z0 = 0, Z1 = 0, Density = 0, Bare = 1; };   // cylinder, cm, optical depth per metre, factor without leaves
	struct FType
	{
		FName Name; TMap<FName, TSoftObjectPtr<UStaticMesh>> Meshes; TMap<FName, UStaticMesh*> Loaded;
		TMap<FName, TSoftObjectPtr<UStaticMesh>> NearMeshes; TMap<FName, UStaticMesh*> NearLoaded;
		TArray<FCapsule> Capsules; FCover Cover; bool bMeshCollision = false; bool bHidden = false;
		float MaxReach = 0;       // cm at scale 1, horizontal
		int32 First = 0, Num = 0;
		TArray<TWeakObjectPtr<UInstancedStaticMeshComponent>> Comps, NearComps;   // same cells, same order
	};
	struct FInst { FVector3f P; FQuat4f Q; float S; int32 Type; };
	/** Uniform 2D grid with sorted instance indices. */
	struct FGrid
	{
		float Cell = 800; FVector2f Min = FVector2f::ZeroVector; int32 NX = 0, NY = 0; TArray<int32> Start, Items; float Reach = 0;
		void Build(const TArray<FInst>& I, const TArray<int32>& Use, float InCell);
		template <class F> void ForBox(const FVector2f& Lo, const FVector2f& Hi, F&& Fn) const;
	};
	TArray<FType> Types; TArray<FInst> Inst; FGrid Solid, Soft;
	FName CurState = "leaf";
	TArray<TPair<int32, int32>> Pending; int32 PendingPerFrame = 0;    // type, component index still to swap

	struct FMover { TWeakObjectPtr<AActor> Actor; float Radius; };
	TArray<FMover> Movers;
	struct FBody { UPrimitiveComponent* Comp = nullptr; int32 Inst = -1; int32 Part = 0; };
	UPROPERTY(Transient) TArray<TObjectPtr<UCapsuleComponent>> CapPool;
	UPROPERTY(Transient) TArray<TObjectPtr<UStaticMeshComponent>> MeshPool;
	TArray<int32> FreeCaps, FreeMeshes; TMap<uint64, int32> ActiveCaps, ActiveMeshes;
	float CollTimer = 0;
	UPROPERTY(Transient) TArray<TObjectPtr<UStaticMesh>> KeepAlive;

	UStaticMesh* MeshFor(FType& T, FName State, bool bNear = false);
	void SwapOne(int32 Type, int32 Comp);
	void UpdateCollision();
	void Rebuild();
	FDinoTrunk MakeTrunk(int32 I, const FCapsule& C) const;
	static FVector3f ToWorld(const FInst& I, const FVector3f& L) { return I.P + I.Q.RotateVector(L * I.S); }
	float CoverOne(const FInst& I, const FVector3f& A, const FVector3f& B) const;
};
