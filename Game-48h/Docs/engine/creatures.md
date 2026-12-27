[Русский · машинный перевод](creatures.ru.md)

<!-- archive -->

# Creatures in UE 5.8.2 (skinned mesh, native animation, ragdoll, wounds, feathers, eyes)

Sources read: engine source only (5.8.2, CL 56702186). Nothing was run, built or measured; the code blocks were written against the headers but NOT compiled.
Paths are relative to `C:/Program Files/Epic Games/UE_5.8/Engine/Source/` unless they start with `Plugins/` or `Shaders/`.
**[U]** = unverified (estimate, memory or art starting value). Everything else was seen in source.

## 1. Decision

| Topic | Use | Fallback |
|---|---|---|
| Mesh + skeleton | Raw arrays from Python/Blender in our own binary file -> editor commandlet -> `FMeshDescription` + `FSkeletalMeshAttributes` -> `USkeletalMesh` | `FStaticToSkeletalMeshConverter`, then FBX through Interchange |
| Rendering | **Nanite skinned mesh**, 0.6-1.5 M opaque triangles, plus our own LOD1..3 for ray tracing and CPU work | `r.SkinnedMesh.RenderNanite 0`, or a non-Nanite LOD0 of 100-150 k triangles |
| Animation | `USkeletalMeshComponent` + native `UAnimInstance` + `FAnimInstanceProxy::Evaluate`. No AnimBlueprint asset | `UPoseableMeshComponent` (game thread, no ragdoll) |
| Face, breathing, jiggle, muscles | **Extra bones**. Morph targets, Deformer Graph and vertex colours do not work with Nanite skinning | small WPO from `PreSkinnedPosition` |
| Death | `UPhysicsAsset` built in the commandlet, Chaos ragdoll in the world, SLERP drives in acceleration mode fading out | PhysicsControl plugin |
| Bullets | Coarse trace on the physics asset, then our own ray test against a CPU-skinned 20-40 k triangle hit mesh | physics asset only |
| Wounds | Ref-pose-space wound list evaluated in the pixel shader (sharp at any zoom) + one mask render target per animal for blood runs, mud, wetness | render target only |
| Skin | Subsurface Profile, small scatter radius, detail normals | Default Lit for the body, profile for mouth/eyelids only |
| Feathers | **Real opaque geometry**, rigid to 1 bone, in a second Nanite skeletal mesh that follows the body pose | alpha cards on a non-Nanite mesh |
| Eyes | Opaque `MSM_Eye` with refraction calculated in the material, tapetum as emissive | separate non-Nanite translucent cornea |

Do not use grooms: they cannot follow a Nanite skeletal mesh (section 8).

## 2. Building USkeleton + USkeletalMesh from arrays

### API facts

| Fact | Where |
|---|---|
| `FMeshDescription* USkeletalMesh::CreateMeshDescription(int32 LOD, FMeshDescription&&)`, `bool CommitMeshDescription(int32 LOD, const FCommitMeshDescriptionParams& = {})` | `Runtime/Engine/Classes/Engine/SkeletalMesh.h:571, 575-622` |
| `CommitMeshDescription` on LOD0 also sets the imported bounds and creates `UMorphTarget` placeholders | `Runtime/Engine/Private/SkeletalMesh.cpp:2909` |
| LOD index must already be valid: call `AddLODInfo()` and `LODModels.Add(new FSkeletalMeshLODModel)` first | same, `ensure(IsValidLODIndex)`; order as in `Plugins/Interchange/Runtime/Source/Import/Private/Mesh/InterchangeSkeletalMeshFactory.cpp:1533-1538, 1624` |
| The render data build reads the mesh description again and rebuilds the LOD model, Nanite and morphs | `Developer/MeshBuilder/Private/SkeletalMeshBuilder.cpp:862` |
| Attributes: `FSkeletalMeshAttributes::Register()`, `GetVertexSkinWeights()`, `CreateBone()`, `GetBoneNames()`, `GetBoneParentIndices()`, `GetBonePoses()`, `RegisterMorphTargetAttribute(Name, bIncludeNormals)`, `GetVertexMorphPositionDelta(Name)` | `Runtime/SkeletalMeshDescription/Public/SkeletalMeshAttributes.h` |
| `FBoneWeights::Create(const FBoneIndexType*, const float*, int32 Num, const FBoneWeightsSettings& = {})` | `Runtime/AnimationCore/Public/BoneWeights.h:640` |
| `FReferenceSkeletonModifier(FReferenceSkeleton&, const USkeleton*)`, `.Add(FMeshBoneInfo, FTransform)`; the destructor rebuilds the skeleton, so it must go out of scope before use | `Runtime/Engine/Public/ReferenceSkeleton.h:64-78`, `Private/Animation/ReferenceSkeleton.cpp:15` |
| `USkeleton::MergeAllBonesToBoneTree(const USkinnedAsset*, bool bShowProgress = true)` fills an empty skeleton from the mesh | `Classes/Animation/Skeleton.h:809` |
| `FSkeletalMeshBuildSettings` defaults: recompute normals **true**, recompute tangents true, MikkT true, `ThresholdPosition` 0.00002, `BoneInfluenceLimit` 0 (= project setting) | `Classes/Engine/EngineTypes.h:3096-3183` |
| Max 4 UV sets, max 12 influences per vertex | `Public/MeshUVChannelInfo.h:8`, `Public/GPUSkinPublicDefs.h:12` |
| Max **256 bones per section** while `r.GPUSkin.Support16BitBoneIndex` = 0 (default) | `Private/GPUSkinVertexFactory.cpp:36, 425-475` |
| Triangle normal = `(V2-V0) x (V1-V0)` | `Runtime/StaticMeshDescription/Private/StaticMeshOperations.cpp:38-48` |

Ready-made alternative: `FStaticToSkeletalMeshConverter::InitializeSkeletalMeshFromMeshDescriptions(USkeletalMesh*, TArrayView<const FMeshDescription*>, const FReferenceSkeleton&, const FInitializationParams&)` (`Developer/SkeletalMeshUtilitiesCommon/Public/StaticToSkeletalMeshConverter.h`; the overload with loose bools is deprecated in 5.8). It works on a mesh that is freshly created and empty, but builds the LOD model once itself and once again in the DDC build, exposes only the normal/tangent flags, and does not set the skeleton. It is the best first smoke test. If used, call `SetNaniteSettings` BEFORE it, because the build starts when its internal scope closes.

### Axes (Blender -> UE)

- Position: `x*100, -y*100, z*100`. Keep the triangle index order unchanged: the mirror and UE's normal convention cancel out. UV: `v = 1 - v`.
- Quaternion (x,y,z,w) -> `(-x, y, -z, w)`. Safer: export bone heads/tails and compute bone frames directly in UE space in numpy.
- Bone poses are parent-relative; component = local * parent. No scale anywhere in the skeleton.
- Keep a `root` bone at the ground (identity), then `pelvis`. Bone X along the bone, one consistent hinge axis for all legs: joint limits and IK both depend on it.

### Recipe

Build.cs of the **editor** module: `Core, CoreUObject, Engine, UnrealEd, AssetRegistry, MeshDescription, StaticMeshDescription, SkeletalMeshDescription, AnimationCore, SkeletalMeshUtilitiesCommon, MeshUtilities, MeshBuilder, PhysicsCore, PhysicsUtilities, RenderCore, RHI`.

```cpp
#include "SkeletalMeshAttributes.h"
#include "Rendering/SkeletalMeshModel.h"
#include "Rendering/SkeletalMeshLODModel.h"
#include "Engine/SkinnedAssetCommon.h"
#include "SkinnedAssetCompiler.h"
#include "BoneWeights.h"

static FMeshDescription MakeDesc(const FDinoLod& L, const FReferenceSkeleton& Ref)   // FDinoLod = our own arrays
{
    FMeshDescription D;
    FSkeletalMeshAttributes A(D);
    A.Register();
    A.GetVertexInstanceUVs().SetNumChannels(L.NumUV);              // 1..4

    auto Pos = A.GetVertexPositions();      auto Nrm = A.GetVertexInstanceNormals();
    auto UVs = A.GetVertexInstanceUVs();    auto Slot = A.GetPolygonGroupMaterialSlotNames();
    FSkinWeightsVertexAttributesRef Skin = A.GetVertexSkinWeights();

    A.ReserveNewBones(Ref.GetRawBoneNum());
    for (int32 b = 0; b < Ref.GetRawBoneNum(); ++b)
    {
        const FBoneID Id = A.CreateBone();
        A.GetBoneNames().Set(Id, Ref.GetRawRefBoneInfo()[b].Name);
        A.GetBoneParentIndices().Set(Id, Ref.GetRawRefBoneInfo()[b].ParentIndex);
        A.GetBonePoses().Set(Id, Ref.GetRawRefBonePose()[b]);
    }
    for (FName S : L.SlotNames) { Slot.Set(D.CreatePolygonGroup(), S); }  // same slots, same order in EVERY LOD

    D.ReserveNewVertices(L.Pos.Num());
    for (int32 v = 0; v < L.Pos.Num(); ++v)
    {
        const FVertexID Id = D.CreateVertex();
        Pos.Set(Id, L.Pos[v]);
        Skin.Set(Id, UE::AnimationCore::FBoneWeights::Create(&L.BoneIdx[v * 4], &L.BoneW[v * 4], 4));
    }
    D.ReserveNewVertexInstances(L.Idx.Num());  D.ReserveNewTriangles(L.Idx.Num() / 3);
    for (int32 t = 0; t < L.Idx.Num(); t += 3)
    {
        FVertexInstanceID C[3];
        for (int32 k = 0; k < 3; ++k)
        {
            C[k] = D.CreateVertexInstance(FVertexID(L.Idx[t + k]));
            Nrm.Set(C[k], L.CornerNormal[t + k]);
            for (int32 u = 0; u < L.NumUV; ++u) { UVs.Set(C[k], u, L.CornerUV[u][t + k]); }
        }
        D.CreateTriangle(FPolygonGroupID(L.TriSlot[t / 3]), MakeArrayView(C, 3));
    }
    return D;
}

USkeletalMesh* BuildDino(UPackage* MeshPkg, FName Name, USkeleton* Skeleton /*new, empty*/, const FReferenceSkeleton& Ref,
                         TConstArrayView<FDinoLod> Lods, const TArray<FSkeletalMaterial>& Mats)
{
    USkeletalMesh* M = NewObject<USkeletalMesh>(MeshPkg, Name, RF_Public | RF_Standalone);
    {
        FScopedSkeletalMeshPostEditChange Scope(M);           // builds the render data when it closes
        M->PreEditChange(nullptr);
        M->SetRefSkeleton(Ref);
        M->CalculateInvRefMatrices();
        M->SetMaterials(Mats);                                // FSkeletalMaterial(MI, SlotName, SlotName)

        FMeshNaniteSettings N;
        N.bEnabled = true;
        N.bExplicitTangents = false;                          // true only if normal maps show seams
        M->SetNaniteSettings(N);
        M->SetSupportRayTracing(true);
        M->SetRayTracingMinLOD(2);                            // section 3, important

        const float Screen[] = { 1.f, 0.35f, 0.15f, 0.06f };  // [U]
        for (int32 i = 0; i < Lods.Num(); ++i)
        {
            FSkeletalMeshLODInfo& Info = M->AddLODInfo();
            Info.ReductionSettings.NumOfTrianglesPercentage = 1.f;
            Info.ReductionSettings.NumOfVertPercentage = 1.f;
            Info.ReductionSettings.MaxDeviationPercentage = 0.f;
            Info.LODHysteresis = 0.02f;
            Info.ScreenSize = FPerPlatformFloat(Screen[FMath::Min(i, 3)]);
            Info.BuildSettings.bRecomputeNormals = false;     // default is true!
            Info.BuildSettings.bRecomputeTangents = true;     // MikkT
            Info.BuildSettings.bUseFullPrecisionUVs = (i == 0);
            Info.BuildSettings.bUseHighPrecisionTangentBasis = (i == 0);
            M->GetImportedModel()->LODModels.Add(new FSkeletalMeshLODModel());
            M->CreateMeshDescription(i, MakeDesc(Lods[i], Ref));
            M->CommitMeshDescription(i);
        }
        M->SetSkeleton(Skeleton);
        Skeleton->MergeAllBonesToBoneTree(M, false);
        Skeleton->SetPreviewMesh(M);
    }
    USkinnedAsset* Assets[] = { M };
    FSkinnedAssetCompilingManager::Get().FinishCompilation(Assets);   // build is async: wait before saving
    // then: FAssetRegistryModule::AssetCreated(M / Skeleton), MarkPackageDirty, UPackage::SavePackage for both packages
    return M;
}
```

The reference skeleton: `FReferenceSkeleton Ref; { FReferenceSkeletonModifier Mod(Ref, nullptr); Mod.Add(FMeshBoneInfo(Name, Name.ToString(), Parent), LocalPose); }`. Parents before children.

After the build, verify in the same commandlet and fail loudly: `HasValidNaniteData()`, `GetNumNaniteTriangles()`, number of `RenderSections` equal in every LOD, bone count, bounds. A failed Nanite build is only a log error.

### Why not import files

- Works headless if ever needed. Interchange (Python): `m = unreal.InterchangeManager.get_interchange_manager_scripted(); src = unreal.InterchangeManager.create_source_data(path); p = unreal.ImportAssetParameters(); p.is_automated = True; m.import_asset('/Game/Dinos', src, p)` (`Runtime/Interchange/Engine/Public/InterchangeManager.h:418-470, 488, 648, 804`). Legacy: `UAssetImportTask` with `bAutomated`, `bSave`, `Factory`, `Options` (`Editor/UnrealEd/Public/AssetImportTask.h`).
- Pipeline settings live in `UInterchangeGenericMeshPipeline` (`Plugins/Interchange/Runtime/Source/Pipelines/Public/InterchangeGenericMeshPipeline.h`): `bImportMorphTargets`, `bCreatePhysicsAsset` (default true, creates a poor automatic asset), `BoneInfluenceLimit`. Nanite on skeletal meshes must still be set afterwards in code (its `bBuildNanite` is in the static mesh group).
- Costs: Blender FBX brings an armature root, unit scale and bone axis changes [U], slow files with 1 M+ triangles, normals round trip. We would still need the commandlet for Nanite, LOD, ray tracing and physics settings. Direct arrays are simpler and deterministic.

## 3. Nanite skinned meshes

On by default: `r.Nanite.AllowSkinnedMeshes` 1 (read-only), `r.SkinnedMesh.RenderNanite` 1. Needed per asset: `NaniteSettings.bEnabled`; per material: `bUsedWithSkeletalMesh` and `bUsedWithNanite` true, set in the commandlet (a cooked game cannot add them).

| Limit | Where | What to do |
|---|---|---|
| **Morph targets are ignored**: the Nanite mesh object takes the weights and drops them | `Runtime/Engine/Private/SkeletalRenderNanite.cpp`, `Update()` | Jaw, eyelids, throat, breathing = bones |
| **Vertex colours are not passed to Nanite** (`//InputMeshData.Vertices.Color`) | `SkeletalMeshBuilder.cpp:707` | Put masks in UV2/UV3 or in textures |
| **No Deformer Graph / mesh deformer path**; the helper code casts the mesh object to the GPU-skin type without a Nanite check | `SkeletalMeshDeformerHelpers.cpp:25, 68, 96` | Never assign a `MeshDeformer` to a Nanite dino |
| Linear blend skinning only; the tangent frame is the weighted sum, no recompute | `Shaders/Private/Nanite/NaniteVertexDeformation.ush:104-150` | Twist bones in limbs and neck, helper bones at hip, knee, shoulder |
| Weights quantised to 8 bits by default (`BoneWeightPrecision` -1) | `Developer/NaniteBuilder/Private/Encode/NaniteEncode.cpp:1487` | Fine. Cost grows with influences: use 4, 8 only at hips/shoulders [U] |
| A cluster touched by **more than 16 different bones** loses its bone bounds and uses the instance bounds (worse culling) | `NaniteEncodeSkinning.cpp:97-190` | Feathers: 1 bone each, sorted by location |
| Shading: every model except Single Layer Water; blend mode opaque or masked only | `Runtime/Engine/Private/Rendering/NaniteResources.cpp:3392-3410` | One translucent slot makes the **whole mesh** fall back to non-Nanite (`HasValidMaterials`, `SkinnedMeshComponent.cpp:1255`) |
| WPO, masked, pixel depth offset and displacement all switch to programmable raster | `Public/NaniteSceneProxy.h:261-280` | Keep the body opaque without WPO |
| Not in mesh distance fields | `NaniteResources.cpp`, `bSupportsDistanceFieldRepresentation = false` | Under software Lumen the dino is only in screen traces. Contact shade comes from VSM |
| Nanite tessellation has skinned permutations | `NaniteCullRaster.cpp:2791, 6399` | Possible for sub-centimetre scales in close-ups. Cost unmeasured, not in the first version |

### LOD0 is the trap

`FSkeletalMeshBuilder::Build` makes a Nanite fallback only for assemblies (`bBuildNaniteFallback = bAssemblyBuild`, `SkeletalMeshBuilder.cpp:880`). So `FallbackPercentTriangles` does nothing for us: the ordinary LOD0 render data stays the **full source mesh**. Consequences:

1. Hardware ray tracing uses that LOD unless told otherwise. The Nanite path reads only `USkeletalMesh::RayTracingMinLOD` (`SkeletalRenderNanite.cpp:75-77`); the cvar `r.RayTracing.Geometry.SkeletalMeshes.LODBias` is **not** read there. Without `SetRayTracingMinLOD(2)`, a 1.5 M triangle BLAS is refitted per animal per frame.
2. The ray tracing LOD must have the **same number and order of sections as LOD0**: `MaterialSections[SectionIndex]` is indexed by the section of the lower LOD (`NaniteResources.cpp:2989-3010`). A dropped or split section gives wrong materials. Keep fewer than 256 bones.
3. LOD0 buffers cost about 60-80 MB per species for 1.5 M triangles [U, calculated], 0.4-0.5 GB for seven. If VRAM gets tight, lower the counts first; stripping LOD0 with `r.SkeletalMesh.StripMinLodDataDuringCooking` is unverified with Nanite.

Ray tracing needs `r.SkinCache.CompileShaders=1`, otherwise a **fatal** error at start (`Runtime/RenderCore/Private/RenderUtils.cpp:1037-1046`). Its geometry is updated through the GPU skin cache; `r.SkeletalMesh.ThrottleNaniteRayTracingUpdates N` limits updates per frame (0 = off).

Call `Mesh->SetForcedLOD(1)` (= LOD0) on hero animals: Nanite still scales triangles by itself, all bones are always evaluated, and the ray tracing LOD stays at `RayTracingMinLOD`. Never set `BonesToRemove`: Nanite skins with LOD0 weights and removed bones are frozen in their ref-pose offset (`SkeletalRender.cpp:587-603`).

### Is 1-2 M triangles practical?

Yes as a design: the raster cost follows screen size, not source count. Average edge = `sqrt(4*Area/(1.73*N))`:

| Animal | Skin area [U] | Triangles | Edge |
|---|---|---|---|
| T. rex, 12 m | 60 m2 | 1.5 M | 1.0 cm |
| Mid-size, 5 m | 12 m2 | 1.0 M | 0.5 cm |
| Deinonychus body | 2 m2 | 0.4 M | 0.35 cm |

So geometry carries folds, large scales, wrinkles; small scales stay in normal maps. Spend triangles unevenly: head, feet and hands at 2-3 mm, flank coarser. LOD1 100 k, LOD2 25 k (ray tracing), LOD3 8 k, decimated in Blender with the slot order kept.

Every moving animal invalidates its Virtual Shadow Map pages each frame; Nanite makes the redraw cheap, not free. Measure early: one T. rex filling the screen, then a herd of 15, with `stat gpu` and `r.Nanite.ShowStats 1`.

## 4. Native C++ animation

Engine precedent: `UControlRigAnimInstance` / `FControlRigAnimInstanceProxy` (`Plugins/Animation/ControlRig/Source/ControlRig/Public/ControlRigAnimInstance.h` + .cpp): a native class with its own `Evaluate`, no blueprint.

### Frame flow

1. Game thread: `UAnimInstance::UpdateAnimation` -> proxy `PreUpdate` (copies the component transform) -> `NativeUpdateAnimation(dt)`.
2. Worker: proxy `Update(dt)` (`AnimInstanceProxy.cpp:1358`), then `Evaluate(FPoseContext&)`. If `Evaluate` returns true the node graph is skipped (`:1430-1452`).
3. Local to component space on the worker, then `PostAnimEvaluation` on the game thread: kinematic bodies and joint targets are updated (`SkeletalMeshComponent.cpp:3325-3345`).

Rules: gather everything that touches UObjects or the world on the game thread and copy it into the proxy. `Update` advances state. **`Evaluate` must be pure**: it can run without an update, and again with dt = 0. `GetProxyOnGameThread<T>()` blocks until a running task finishes, so call it only inside `NativeUpdateAnimation`.

```cpp
USTRUCT()
struct FDinoAnimProxy : public FAnimInstanceProxy
{
    GENERATED_BODY()
    FDinoAnimProxy() {}
    FDinoAnimProxy(UAnimInstance* I) : FAnimInstanceProxy(I) {}
    FDinoAnimInput In;          // plain data: velocity, foot ground hits, look target, wound state, frozen pose
    FDinoGait      Gait;        // plain C++ solver, no UObjects
protected:
    virtual void Update(float Dt) override { Gait.Advance(In, GetComponentTransform(), Dt); }
    virtual void UpdateAnimationNode(const FAnimationUpdateContext&) override { UpdateCounter.Increment(); }
    virtual bool Evaluate(FPoseContext& Out) override
    {
        const FBoneContainer& BC = Out.Pose.GetBoneContainer();
        TArray<FTransform, TInlineAllocator<256>> CS;  Gait.SolveComponentSpace(CS);   // one per mesh bone, parents first
        for (const FCompactPoseBoneIndex C : Out.Pose.ForEachBoneIndex())
        {
            const int32 B = BC.MakeMeshPoseIndex(C).GetInt();
            const FCompactPoseBoneIndex P = BC.GetParentBoneIndex(C);
            FTransform L = (P == INDEX_NONE) ? CS[B] : CS[B].GetRelativeTransform(CS[BC.MakeMeshPoseIndex(P).GetInt()]);
            L.NormalizeRotation();
            Out.Pose[C] = L;
        }
        return true;
    }
};

UCLASS(Transient, NotBlueprintable)
class UDinoAnimInstance : public UAnimInstance
{
    GENERATED_BODY()
public:
    FDinoAnimInput Pending;                                        // filled by the pawn in its Tick
    virtual void NativeUpdateAnimation(float Dt) override { GetProxyOnGameThread<FDinoAnimProxy>().In = Pending; }
protected:
    virtual FAnimInstanceProxy* CreateAnimInstanceProxy() override { return new FDinoAnimProxy(this); }
};
// actor constructor / spawn:
Mesh->SetSkeletalMeshAsset(DinoMesh);
Mesh->SetAnimInstanceClass(UDinoAnimInstance::StaticClass());      // switches AnimationMode by itself
Mesh->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones;
Mesh->AddTickPrerequisiteActor(this);
```
`UpdateCounter.Increment()` matters: the component checks `HasEverBeenUpdated()` before evaluating. Modules: `Core, CoreUObject, Engine, AnimGraphRuntime` (the last only for its IK helpers).

### Traps

- **Nothing makes the mesh tick after its actor automatically.** Without `AddTickPrerequisiteActor` the feet are solved against last frame's body position and slide by one frame of motion.
- The mesh must have a skeleton, otherwise evaluation is silently skipped (`EvaluateAnimation`, `SkeletalMeshComponent.cpp:2452`).
- Do ground traces for feet on the game thread. Trace from the *predicted* footfall, keep the planted foot's world transform fixed, and solve it back into component space with the current component transform.
- With mesh scale 1 everything stays simple. Do not animate scale on bones that own physics bodies.
- Cost: about 100 bones with analytic IK should be tens of microseconds per animal on a worker [U]. Do not enable `bEnableUpdateRateOptimizations` for visible animals: interpolated poses make planted feet slide. For far animals (> 150 m) skip frames ourselves.
- `bPauseAnims` / `bNoSkeletonUpdate` freeze the component for dead, sleeping animals.

### Motion vectors

Nanite skins with current and previous bone matrices (`NaniteVertexDeformation.ush:133`), and the proxy forces velocity when `bPerBoneMotionBlur` is true (default true, `SkinnedMeshComponent.cpp:488`). Correct TSR and motion blur are therefore automatic in both fixed-timestep and live runs, if the pose is refreshed every frame. If more than one bone revision passed between frames, the engine uses the current pose as previous (`SkeletalRenderNanite.cpp:624`). After a teleport or a camera cut to a newly placed animal call `Mesh->ClearMotionVector()`. WPO that uses changing material parameters needs `PreviousFrameSwitch`, one more reason to avoid it.

`UPoseableMeshComponent`: simple (`BoneSpaceTransforms` is public, call `MarkRefreshTransformDirty()`), works with Nanite because it is a `USkinnedMeshComponent`; but it runs on the game thread and has no bodies or ragdoll. Useful for trophies and the showcase only.

## 5. Physics asset and ragdoll

### Building it (editor commandlet, module `PhysicsUtilities`, header `PhysicsAssetUtils.h`)

```cpp
UPhysicsAsset* PA = NewObject<UPhysicsAsset>(PaPkg, PaName, RF_Public | RF_Standalone);
PA->SetPreviewMesh(M);                          // BEFORE joints: SnapTransformsToDefault reads its skeleton
FPhysAssetCreateParams P;                       // bDisableCollisionsByDefault = true
for (const FBodyDef& B : Bodies)
{
    const int32 i = FPhysicsAssetUtils::CreateNewBody(PA, B.Bone, P);
    USkeletalBodySetup* S = PA->SkeletalBodySetups[i];
    S->AggGeom.EmptyElements();
    FKSphylElem C;  C.Center = B.Center;  C.Rotation = B.Rot;  C.Radius = B.R;  C.Length = B.L;   // capsule along local Z, L without caps
    S->AggGeom.SphylElems.Add(C);               // or BoxElems; ConvexElems: fill VertexData, then UpdateElemBox()
    S->DefaultInstance.SetMassOverride(B.MassKg, true);
    S->DefaultInstance.LinearDamping = 0.05f;   S->DefaultInstance.AngularDamping = 0.6f;          // [U]
    S->InvalidatePhysicsData();  S->CreatePhysicsMeshes();
}
for (const FJointDef& J : Joints)
{
    const int32 c = FPhysicsAssetUtils::CreateNewConstraint(PA, J.Child);
    UPhysicsConstraintTemplate* T = PA->ConstraintSetup[c];
    FConstraintInstance& I = T->DefaultInstance;
    I.ConstraintBone1 = J.Child;  I.ConstraintBone2 = J.Parent;                // Bone1 = child
    I.SnapTransformsToDefault(EConstraintTransformComponentFlags::All, PA);
    I.SetAngularTwistLimit (EAngularConstraintMotion::ACM_Limited, J.Twist);
    I.SetAngularSwing1Limit(EAngularConstraintMotion::ACM_Limited, J.Swing1);
    I.SetAngularSwing2Limit(EAngularConstraintMotion::ACM_Limited, J.Swing2);  // hinge: 3-5 degrees, not Locked
    I.SetAngularDriveMode(EAngularDriveMode::SLERP);
    T->SetDefaultProfile(I);                                                   // or the settings are lost at run time
    PA->DisableCollision(PA->FindBodyIndex(J.Child), PA->FindBodyIndex(J.Parent));
}
// then PA->EnableCollision(a, b) only for useful pairs: thigh-thigh, foot-tail, head-foreleg
PA->UpdateBodySetupIndexMap();  PA->UpdateBoundsBodiesArray();
M->SetPhysicsAsset(PA);                         // save both packages
```
Twist is around the joint X axis. `SnapTransformsToDefault` places the joint at the child bone with the child's axes, which is why bone axes must be consistent. Limits are symmetric about the ref pose: to get a knee that bends 0..110 degrees, rotate the parent frame by half the range with `SetRefOrientation(EConstraintFrame::Frame2, ...)`.

Verified gotchas:

- `T->SetDefaultProfile` is needed: in editor builds the default profile is copied over the instance at creation (`SkeletalMeshComponentPhysics.cpp:1094-1130`).
- **Solver iteration counts in the asset are ignored**: they are copied from the component's `BodyInstance` (`InstantiatePhysicsAssetBodies_Internal`, `:1000`), and `bOverrideIterationCounts` is a protected flag, off by default. Set them at run time on every element of `Mesh->Bodies` when the ragdoll starts: `SetOverrideIterationCounts(true)`, `SetPositionSolverIterationCount(16)`, `SetVelocitySolverIterationCount(4)` (`BodyInstance.h:1090-1099`). Defaults are 8 / 2 / 1.
- Collision enabled state also comes from the component, so it needs `QueryAndPhysics` for ragdoll.
- Without a mass override, mass = density x volume **raised to 0.75** (`Runtime/PhysicsCore/Private/PhysicalMaterial.cpp:48`), nonsense at 8 tons.
- `UPhysicsAsset::SolverSettings` affects only the rigid-body anim node, not world ragdolls.

20-26 bodies: pelvis, 2-3 spine, 3-4 neck, head, jaw, 5-7 tail, thigh/shin/metatarsus/foot x2, arms 2-4. Mass ratio of jointed bodies at most about 5:1 [U]. So give feet and tail tip more than real mass.

### Switching to ragdoll with velocity

```cpp
void ADino::BeginRagdoll(const FHitInfo& Hit)
{
    // PrevWorldBones / CurWorldBones: world bone transforms saved by us in the last two frames (component motion included)
    Mesh->SetCollisionProfileName(TEXT("DinoRagdoll"));      // blocks world static and dynamic, still answers bullet traces
    Mesh->bUpdateJointsFromAnimation = true;                 // drive targets = the animation pose, every frame
    Mesh->SetSimulatePhysics(true);                          // all default bodies, sets bBlendPhysics
    for (FBodyInstance* B : Mesh->Bodies)
    {
        const int32 b = B->InstanceBoneIndex;
        const FTransform &T0 = PrevWorldBones[b], &T1 = CurWorldBones[b];
        const FVector Com = B->GetCOMPosition();
        const FVector ComPrev = T0.TransformPosition(T1.InverseTransformPosition(Com));
        FQuat Dq = T1.GetRotation() * T0.GetRotation().Inverse();  Dq.EnforceShortestArcWith(FQuat::Identity);
        B->SetLinearVelocity((Com - ComPrev) / LastDt, false);
        B->SetAngularVelocityInRadians(Dq.ToRotationVector() / LastDt, false);
    }
    if (FBodyInstance* H = Mesh->GetBodyInstance(Hit.Bone)) { H->AddImpulseAtPosition(Hit.Impulse, Hit.Point); }
    RagdollTime = 0;
}
// each tick while dying: muscle tone fades
const float Tone = FMath::Exp(-RagdollTime / 0.35f);
Mesh->SetAllMotorsAngularPositionDrive(Tone > 0.02f, Tone > 0.02f);
Mesh->SetAllMotorsAngularVelocityDrive(true, true);
Mesh->SetAllMotorsAngularDriveParams(160.f * Tone, 25.f * Tone + 3.f, 0.f);
```

- `UpdateRBJointMotors` (`Private/PhysicsEngine/PhysAnim.cpp:787`) writes the animated local rotation into each joint as its target. The proxy keeps running, so the gait solver can play a stagger or a buckling pose while the ragdoll follows with fading strength.
- `bAccelerationMode` is true by default (`ConstraintDrives.h:173`): stiffness is 1/s^2, damping 1/s, **independent of mass**, so the same numbers work for 80 kg and 8 t. For frequency f: stiffness = (2 pi f)^2, critical damping = 4 pi f. 160/25 is about 2 Hz. The engine also multiplies angular drives by 1.5 (`p.Chaos.JointConstraint.AngularDriveStiffnessScale`).
- SLERP drive does not work if any angular axis is Locked (`ConstraintDrives.h:14`). That is why hinges get small limits.
- Drives only hold joints relative to each other. Nothing holds the animal up. For a believable fall, first play 0.3-1.0 s of procedural stagger (one leg gives way, pelvis drops, momentum continues), then switch. For flinches use `SetAllBodiesBelowSimulatePhysics(NeckBone, true)` with drives, blended by `SetAllBodiesBelowPhysicsBlendWeight`.
- **`bBlendPhysics = true` forces weight 1** (`PhysAnim.cpp:300`). For a partial blend use `SetPhysicsBlendWeight(w)`, or `SetAllBodiesSimulatePhysics` + `SetAllBodiesPhysicsBlendWeight`.
- By default the component follows the root body (`PhysicsTransformUpdateMode`). Make the mesh the actor's root component, so actor location, streaming and AI queries stay right.

### Stability for heavy bodies

```ini
[/Script/Engine.PhysicsSettings]
bSubstepping=True            ; default False
MaxSubstepDeltaTime=0.008333 ; default 1/60
MaxSubsteps=4                ; default 6
```
Values recommended here are [U]. Solver iterations 16 / 4 as described above. Keep the defaults `bEnableProjection`, `bEnableMassConditioning`, `bInertiaConditioning`, all already true. Keep `bUseCCD` false except for small fast feet. Physical material: friction 0.9, restitution 0, `RaiseMassToPower` 1. Cap the bad cases with `SetMaxDepenetrationVelocity(200)` and, on initial overlap with the slope, lift the actor by the deepest penetration before switching.

Substepping also applies when recording with a fixed timestep; use the same settings in both modes. Forces added with `bAllowSubstepping = true` are applied in every substep.

Landscape: collision uses the landscape heightfield, not Nanite displacement, so bodies can sink or float by the displacement height. See `landscape.md`.

**Sleep**: default thresholds are 1 cm/s, 0.05 rad/s, 4 ticks (`PhysicalMaterial.cpp:50-52`). Ragdolls on slopes may creep for long. After `!Mesh->IsAnyRigidBodyAwake()`, or 8 s after the fall with pelvis speed under 5 cm/s: copy `Mesh->GetBoneSpaceTransforms()` into the proxy as a frozen pose, `SetSimulatePhysics(false)`, keep the bodies for queries, then `bPauseAnims = true`. A finished carcass costs only rendering. Up to 3 active ragdolls of 25 bodies are cheap for Chaos [U].

### Water

Per body and per frame, with height, depth and flow from the CPU water map (`water.md`):
```
sub   = saturate((WaterZ - (ComZ - r)) / (2 r))
F_up  = rhoW * Volume * sub * 980            // rhoW 0.001 kg/cm3, force in kg cm/s2
F_drag= -0.5 * rhoW * Cd * Area * sub * |v_rel| * v_rel     // v_rel = body velocity - flow
```
Apply with `B->AddForceAtPosition(F, SubmergedCentre, true)`, and raise linear/angular damping to about 1.0/2.0 x `sub`. Use `Volume = Mass / 0.00097`, so a carcass floats very low, then lower the volume factor over a minute to let it settle. Clamp drag so it cannot reverse the relative velocity within one step. The experimental Buoyancy plugin depends on Water plugin bodies: skip it.

## 6. Bullets and exact hits

1. `LineTraceMultiByChannel` on a custom `Bullet` channel gives the animal; `FHitResult::BoneName` is the body's bone (`Private/Collision/CollisionConversions.cpp:168`). To find every body on the path, loop `Mesh->Bodies[i]->LineTrace(Hit, Start, End, false, true)` and test the reversed ray for exits. The physics state lags the pose by up to one physics step.
2. Exact skin point: our own test. Alternatives checked and rejected:
   - `bEnablePerPolyCollision` re-skins all of LOD0 every frame on the CPU and replaces the physics asset (`PhysAnim.cpp:625, 745-775`).
   - New `FKSkinnedTriangleMeshElem` / `FPhysicsAssetUtils::GenerateSkinnedTriangleMesh`: `Chaos::FSkinnedTriangleMesh` has no raycast. It is for cloth.
3. Bake a hit mesh per species (20-40 k triangles from LOD2 or a dedicated decimation) into a `UDataAsset`: ref-pose positions, UV0, 4 bone indices and weights, triangles. On a shot only:

```cpp
TArray<FMatrix44f> R2L;  Mesh->CacheRefToLocalMatrices(R2L);     // ref pose -> component space, this frame's pose
const FTransform W = Mesh->GetComponentTransform();
const FVector3f O(W.InverseTransformPosition(Start)), E(W.InverseTransformPosition(End));
// ParallelFor: skin positions = sum(w * R2L[b].TransformPosition(p)); then Moeller-Trumbore on all triangles.
// Keep: all hits sorted by t (entry, exit), barycentrics -> UV, RefPos = interpolated ref-pose position, dominant bone.
```
Estimated below 1 ms [U], only when a trace already touched the animal. No cooking flags needed, unlike reading render buffers (`FSkeletalMeshLODInfo::bAllowCPUAccess`, default false).

4. Vital organs: capsules/ellipsoids in bone space in the same data asset (heart, lungs, brain, spine, liver, femur). Walk the ray segment between entry and exit through them. This also gives the wound path for the trophy screen.

## 7. Skin, wounds, wetness, secondary motion

### Shading

- `r.Substrate` defaults to 0 for a project without the setting (`RenderUtils.cpp:2069`). The recipe below is for legacy shading models; with Substrate on they are converted. Decide once for the whole project.
- **`MSM_SubsurfaceProfile`** + `USubsurfaceProfile` asset made in the commandlet (`Classes/Engine/SubsurfaceProfile.h`), assigned to `UMaterialInterface::SubsurfaceProfile`. The Opacity pin scales scattering: 0.1-0.2 on scales, 0.6-1.0 on mouth, tongue, eyelids, throat, wattles [U]. The default `ScatterRadius` 1.2 cm is human skin; start at 0.4-0.6. The profile's two specular lobes (`Roughness0` 0.75, `Roughness1` 1.30, `LobeMix` 0.85) give a better wet sheen than Default Lit.
- Two Sided Foliage is for feathers and thin membranes, not skin. Preintegrated Skin is an old approximation with no benefit here.
- Tune with `r.SSS.Quality`, `r.SSS.HalfRes`, `r.SSS.Scale`. Cost is screen-space and only for tiles with profile pixels.
- Texture set per species (8k where possible, or 4k + detail): base colour, normal, packed AO/roughness/cavity, region mask. Three detail normals (large scales, pebble skin, wrinkle), tiled on UV1 with constant texel density, blended by region mask, faded by distance to avoid sparkle under TSR.

### Wounds: two layers

**Layer A, sharp**: `UMaterialExpressionPreSkinnedPosition` is a vertex-shader input (`Config/BaseMaterialExpressions.ini:1074`), so route it through `VertexInterpolator` to the pixel shader. Nanite fills it (`NaniteVertexFactory.ush:244`). The material instance gets up to 8 vectors `Wound0..7` = ref-pose position in cm + radius, and a second set with direction, age and seed. For each wound calculate distance in ref space, add noise, and output hole (dark, normal bent inward), torn rim, wet red ring. It stays stuck to the skin at any pose and needs no UV resolution. Cost is a loop of 8 in a Custom node; use a static switch or `WoundCount` branch so healthy animals skip it.

**Layer B, spreading**: one `UTextureRenderTarget2D` per animal that needs it, `UKismetRenderingLibrary::CreateRenderTarget2D(World, 1024, 1024, RTF_RGBA8)`: R blood, G mud, B wetness, A dirt/dust. About 4 MB each [calculated]; take from a pool of about 6 for near animals. Write with `BeginDrawCanvasToRenderTarget` + `UCanvas::K2_DrawMaterialTriangle(Material, TArray<FCanvasUVTri>)`: draw the hit mesh triangles near the wound into UV space, with ref position passed through vertex colour or a second UV, so splats cross UV seams. Blood runs: walk down the hit mesh in the direction of gravity from the wound and draw small quads over several seconds.

Global wetness (rain, wading line) and snow do not need the target: use custom primitive data (`SetCustomPrimitiveDataFloat`) for rain amount, waterline height, mud height; compare with ref-pose or world height. Wet = base colour x 0.6, roughness towards 0.15-0.25, detail normals reduced, plus drip noise.

Traps: a render target loses content only when resized or released, but mips are off by default, so enable `bAutoGenerateMips` or keep it to near animals. Create dynamic material instances once at spawn, not on the first shot (hitch, and changing materials recreates the proxy).

### Secondary motion

Do it in the proxy with extra bones after the main solve: damped springs in component space (belly, throat, cheek, thigh and calf bulge, tail tip, wattles, crest). Drive muscle bones from joint angles (calf bulge = f(knee, ankle), scapula slide = f(foreleg swing)), then add an impact pulse at each footfall that travels up the leg. 12-20 extra bones per species [U]. Integrate with fixed substeps (for example 120 Hz) so recording at a fixed step equals live play. ML Deformer and Deformer Graph are ruled out by Nanite.

## 8. Feathers and down

| Option | Verdict |
|---|---|
| Groom / HairStrands | **Rejected.** `GroomManager.cpp:683`: "binding on Nanite mesh are not supported". The Nanite groom path `r.HairStrands.Nanite` is experimental and by its own help text works only for non-simulated grooms and "is incompatible with groom binding" (`GroomAsset.cpp:125`). It would force the feathered species to be non-Nanite and add the hair visibility, shadow and lighting passes for up to 15 animals |
| Groom cards | Same binding path, masked overdraw |
| Shell / fin | Many layers of masked overdraw, no feather silhouettes. Rejected |
| **Real feather geometry, Nanite skinned** | **Chosen** |

For reference, a groom can be made without files: fill `FHairDescription` (`AddStrand`, `AddVertex`, attributes from `HairAttributes.h`), then `FHairStrandsImporter::ImportHair(FHairImportContext, FHairDescription&, ...)` (`HairStrandsEditor`), binding with `UGroomBlueprintLibrary::CreateNewGroomBindingAsset(Groom, SkelMesh, 100, nullptr, 0)`. Or Alembic exported by Blender. The plugin is off by default.

Recipe:

- Separate skeletal mesh `SK_Deino_Feathers` on the same skeleton, own component attached to the body, `Feathers->SetLeaderPoseComponent(Body)`. It copies the leader's final pose, ragdoll included. Separate mesh = separate Nanite settings and material.
- `N.ShapePreservation = ENaniteShapePreservation::PreserveArea` on the feather mesh only: it stops plumage from thinning out with distance (`EngineTypes.h:3266`). `Voxelize` needs `r.Nanite.AllowVoxels` and allows one bone per voxel brick; not for a hero animal.
- Counts, Deinonychus [U]: 8-12 k contour feathers x 30-60 triangles, 150-250 large ones (wing, tail fan) x 600-1500, bristles on the snout. Total 0.6-0.9 M. Gallimimus down: 40-80 k tapered curved tufts x 6-12 triangles over the neck, back and arms, total 0.5-0.8 M.
- Every feather is a slightly curved strip with a raised shaft and 2-4 real splits. **Opaque**, no mask. Barbs come from a normal map and anisotropic-looking streaks in roughness and colour.
- **Weights: whole feather rigid to one bone** (or the same weights for all its vertices, copied from the skin at the root). Then it never bends like rubber, and clusters stay below 16 bones. Large wing and tail feathers get their own bones (20-30) for folding, spreading and ruffling.
- Sort feathers along the body before writing the index buffer, so clusters are local.
- Threat or alarm ruffle: rotate feather "tract" bones (6-10 areas) by a few degrees. Skin under feathers is dark, so gaps look like shadow.
- Material: `MSM_TwoSidedFoliage` with a small subsurface colour for backlit edges, two-sided. Iridescence: tint by `dot(N,V)` in base colour/specular.
- Wind and rain: a small WPO flutter only on a near variant, because WPO turns on programmable raster. Otherwise use tract bones.
- Ray tracing: feather LOD2 = 10-20 k triangles; remember equal sections.
- `bUseBoundsFromLeaderPoseComponent = true`, and grow the body's bounds a little for wings and tail fan (`SetBoundsScale(1.15f)`).

Risk: at 100-300 m thousands of thin opaque shapes can shimmer. If TSR does not hold, fatten LOD feathers or switch the feather component off beyond about 120 m and use a body texture with painted plumage.

Fallback: 3-5 k feather cards, masked, on a non-Nanite skeletal mesh with 60-100 k triangles.

## 9. Eyes

- One opaque mesh slot per eye inside the body mesh (stays Nanite): sclera + bulged cornea as one smooth surface, 3-5 k triangles, bone `eye_l/r` with the X axis along the gaze, plus upper/lower lid and nictitating membrane bones. Add a thin opaque wet strip (tear line) along the lids with roughness 0.05.
- **`MSM_Eye`** (needs a subsurface profile). Its extra pins: Iris Mask (`CustomData0`), Iris Distance (`CustomData1`), iris normal through the `ClearCoatNormalCustomOutput` node, iris plane normal through `TangentOutput` (`Shaders/Private/ShadingModelsMaterial.ush:147-200`). The separate iris normal is compiled only with `r.IrisNormal=1` (project setting, changes shaders; `DeferredShadingRenderer.cpp:244`). Set it; without it only Iris Distance and the tangent output are used.
- Refraction without translucency, in the material: refract the view vector at the cornea normal (IOR 1.336), intersect it with the iris plane at depth `d` below the limbus, convert the offset to iris UV. The engine has no ready function in `/Engine/Functions`; write it in a Custom node:

```hlsl
// V: surface->camera, N: cornea normal, G: gaze axis (all world), R: limbus radius cm, d: iris depth cm
float eta = 1.0 / 1.336;
float3 T = refract(-V, N, eta);
float  h = d * sqrt(saturate(1 - r01 * r01));     // r01 = distance from the eye axis / R
float3 o = T * (h / max(dot(T, -G), 0.2));
o -= G * dot(o, G);                               // keep the part in the iris plane
return UV + float2(dot(o, AxisU), dot(o, AxisV)) / (2 * R);
```
- Slit or round pupil by species: scale iris UV around the centre by a `Pupil` parameter, driven by light level and alarm. Dark limbus ring, AO from the lids (multiply by distance to the lid line in UV2). Specular: roughness 0.03-0.08 on the cornea. Under Lumen the small bright sun or fire glint comes from analytic lights, so the eye always needs a direct light source or the emissive term.
- **Tapetum shine**: light returns to its source, so it is visible only when the viewer is near the light (lamp, muzzle flash, campfire behind the player). Calculate on the CPU per animal: `Shine = LightAtEye * pow(saturate(dot(dirEyeToCamera, dirEyeToLight)), 200) * smoothstep(0.5, 0.8, dot(gaze, dirEyeToCamera)) * Darkness`, pass it as custom primitive data, and multiply by the **refracted** pupil mask in Emissive (green-gold for herbivores, amber-red for theropods). Add a weak moon term for a tiny glint. At a distance the pupil is below one pixel: raise the emissive with distance so that total light stays constant, clamp it to avoid bloom flicker.
- Fallback for extreme close-ups: separate non-Nanite cornea component with a translucent refractive material. It is sorted with other translucency and costs a pass, so only for the trophy camera.

## 10. Settings to add

```ini
[/Script/Engine.RendererSettings]
r.Nanite.AllowSkinnedMeshes=1          ; default 1
r.SkinCache.CompileShaders=True        ; required if r.RayTracing=True, fatal otherwise
r.IrisNormal=1                         ; separate iris normal for MSM_Eye, recompiles shaders
r.GPUSkin.Support16BitBoneIndex=False  ; default, keep < 256 bones
[SystemSettings]
r.SkinnedMesh.RenderNanite=1           ; default 1, set 0 for an A/B test
r.SkeletalMesh.ThrottleNaniteRayTracingUpdates=4  ; default 0 = no limit
r.SSS.HalfRes=1                        ; default 1, compare with 0 for recording
```
Component: `SetForcedLOD(1)`, `bPerBoneMotionBlur = true` (default), `SetGenerateOverlapEvents(false)`, `bCastDynamicShadow = true`.

## 11. Order of work and checks

1. Smoke test: a 3-bone tube of 200 k triangles through the commandlet, saved, loaded in the packaged game, Nanite on, bones moved from the proxy. This proves 80 % of the risk.
2. Performance test with a dummy of 1.5 M triangles x 15 instances before sculpting detail. If it does not fit, reduce influences to 4 and the count to 0.7 M.
3. T. rex end to end (gait, slope IK, hit mesh, wound, ragdoll, sleep), then reuse for the other six.
4. Feathers last, on Deinonychus.

Not verified, test early: compile of the code above; Nanite skinned `PreserveArea` quality; frame cost of anything; `VertexInterpolator` + `PreSkinnedPosition` on a Nanite skinned material (both parts exist in source, the combination was not run); FBX axis behaviour.
