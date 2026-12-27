#pragma once
// Draws the scope over the finished picture: the main view is rendered at the magnified field of view, this pass puts it into the lens and
// a blurred capture of the surroundings outside. Also the hurt/dying look. No assets, shader in Shaders/HunterScope.usf.
#include "CoreMinimal.h"
#include "SceneViewExtension.h"
#include "RendererInterface.h"

class UTextureRenderTarget2D;

struct FHunterScopeFrame
{
	bool bActive = false;                          // anything to draw at all
	bool bScoped = false;                          // the main view is magnified
	FVector2f Center = FVector2f(.5f, .5f);        // of the lens on screen, 0..1
	float Radius = .485f;                          // of the clear lens, in screen heights
	float Cover = 0.f;                             // 0 the hip picture is untouched .. 1 the surroundings are blurred and the tube is drawn
	FVector2f Pupil = FVector2f::ZeroVector;       // offset of the bright circle, lens radii
	float PupilRadius = 1.1f;                      // lens radii, > 1 = whole field visible
	float PupilSoft = .12f;
	float Magnification = 4.f;
	float ReticleLight = 0.f;
	FVector2f Shift = FVector2f::ZeroVector;       // picture shift inside the lens (recoil judder), lens radii
	float SurroundTan = .649f;                     // tan of half the horizontal hip field of view
	float Hurt = 0.f, Fade = 0.f;                  // 0..1
	FVector3f Glint = FVector3f(0, 0, 1);          // light direction in view space (x right, y up, z forward), for the coating
	// surround captures, the newer one is B
	FTextureRHIRef TexA, TexB;
	FMatrix44f ViewToA = FMatrix44f::Identity, ViewToB = FMatrix44f::Identity;  // hip view direction -> capture view direction
	float Mix = 1.f;                               // 0 = A .. 1 = B
	float CaptureTan = 1.f;
	bool bHaveCapture = false;
};

class FHunterScopeView : public FWorldSceneViewExtension
{
public:
	FHunterScopeView(const FAutoRegister& Reg, UWorld* World) : FWorldSceneViewExtension(Reg, World) {}
	void Set(const FHunterScopeFrame& F) { Game = F; }     // game thread

	virtual void BeginRenderViewFamily(FSceneViewFamily& Family) override;
	virtual void SubscribeToPostProcessingPass(EPostProcessingPass Pass, const FSceneView& View, FPostProcessingPassDelegateArray& Out, bool bIsPassEnabled) override;
	virtual int32 GetPriority() const override { return -50; }

private:
	FScreenPassTexture Draw(FRDGBuilder& Graph, const FSceneView& View, const FPostProcessMaterialInputs& Inputs);
	FHunterScopeFrame Game, Render;
	TRefCountPtr<IPooledRenderTarget> HipColour;       // tiny copy of the last hip picture, keeps brightness and colour of the surroundings equal
};
