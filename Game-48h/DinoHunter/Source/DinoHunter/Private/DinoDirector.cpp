#include "DinoDirector.h"
#include "DinoLanguage.h"
#include "DinoAnimal.h"
#include "DinoAudio.h"
#include "DinoAutoPlayer.h"
#include "DinoBallistics.h"
#include "DinoCamera.h"
#include "DinoCamp.h"
#include "DinoEnv.h"
#include "DinoEvents.h"
#include "DinoGameUtil.h"
#include "DinoGuide.h"
#include "DinoHunterCharacter.h"
#include "DinoJournal.h"
#include "DinoPlayerController.h"
#include "DinoPopulation.h"
#include "DinoReserve.h"
#include "DinoRifle.h"
#include "DinoSettings.h"
#include "DinoScatter.h"
#include "DinoStandIn.h"
#include "DinoUI.h"
#include "DinoWorldMap.h"
#include "Camera/CameraComponent.h"
#include "Camera/PlayerCameraManager.h"
#include "ContentStreaming.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/Texture2D.h"
#include "Materials/MaterialInterface.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "HAL/FileManager.h"
#include "HAL/PlatformMisc.h"
#include "Kismet/GameplayStatics.h"
#include "Misc/App.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "RenderCore.h"
#include "RHIGlobals.h"
#include "RHIStats.h"
#include "DynamicRHI.h"
#include "ShaderPipelineCache.h"
#include "UnrealClient.h"
#if __has_include("DinoRecorder.h")
#include "DinoRecorder.h"
#define DINO_HAS_RECORDER 1
#else
#define DINO_HAS_RECORDER 0
#endif
#if WITH_EDITOR
#include "AssetCompilingManager.h"
#include "ShaderCompiler.h"
#endif

namespace
{
	// The branch of the animals' minds adds calls to the population; they are used as soon as they exist.
	struct FEventStart { bool bFound = false; EDinoSpecies Species = EDinoSpecies::None; int32 Count = -1; float DistanceM = 100.f; EDinoPlace Place = EDinoPlace::None; float Hour = 12.f; EDinoWeather Weather = EDinoWeather::Clear; EDinoSeason Season = EDinoSeason::Summer; };
	template <typename T> FEventStart FindEvent(T*, const FString& Name)
	{
		FEventStart R;
		if constexpr (requires { T::FindEvent(Name)->Hour; })
		{
			if (const auto* E = Name.IsEmpty() ? nullptr : T::FindEvent(Name)) R = { true, E->Species, E->Count, E->DistanceM, E->Place, E->Hour, E->Weather, E->Season };
		}
		return R;
	}
	template <typename T> bool AddEvent(T* P, const FString& Name, const FVector& Hunter, float Yaw, int32 Seed)
	{
		if constexpr (requires { P->AddEvent(Name, Hunter, Yaw, Seed); }) return P->AddEvent(Name, Hunter, Yaw, Seed);
		else return false;
	}
	/** True when the animals live through a rest at the fire by themselves. */
	template <typename T> constexpr bool LivesThroughRest(T*) { return requires(T* P) { P->Dread(FVector::ZeroVector); }; }

	/** Hours and places where each species is at its best (TASK.md section 3). */
	struct FNature { EDinoPlace Place; float Hour; EDinoSeason Season; int32 Count; float Near, Far; };
	const FNature& NatureOf(EDinoSpecies S)
	{
		static const FNature T[] = {
			{ EDinoPlace::River, 17.6f, EDinoSeason::Autumn, 3, 60.f, 110.f },
			{ EDinoPlace::Lake, 6.4f, EDinoSeason::Spring, 5, 70.f, 130.f },
			{ EDinoPlace::OldForest, 21.f, EDinoSeason::Summer, 1, 45.f, 80.f },
			{ EDinoPlace::OldForest, 5.6f, EDinoSeason::Spring, 2, 30.f, 60.f },
			{ EDinoPlace::AspenSlope, 7.6f, EDinoSeason::Autumn, 3, 70.f, 120.f },
			{ EDinoPlace::OldForest, 13.f, EDinoSeason::Summer, 1, 50.f, 90.f },
			{ EDinoPlace::Meadow, 10.f, EDinoSeason::Summer, 9, 90.f, 150.f },
		};
		static const FNature D = { EDinoPlace::Lake, 7.2f, EDinoSeason::Spring, 1, 80.f, 140.f };
		return (int32)S < Dino::NumSpecies ? T[(int32)S] : D;
	}

	// A scene capture is not a streaming camera. A magnified animal may be
	// only a few dozen pixels wide in the player's main view. Request its own
	// maps at the appropriate scale, without promoting the whole forest.
	void StreamThroughScope(ADinoHunterCharacter* Hunter)
	{
		if (!Hunter || !Hunter->Camera || !Hunter->Rifle) return;
		const FDinoRifleView& View = Hunter->Rifle->View();
		if (View.AimAlpha < .22f || !IStreamingManager::Get().IsTextureStreamingEnabled()) return;
		static const bool bInspect = FParse::Param(FCommandLine::Get(),TEXT("ScopeStats"));
		static const bool bBoost = !FParse::Param(FCommandLine::Get(),TEXT("NoScopeMips"));
		const FVector Eye = Hunter->Camera->GetComponentLocation();
		const FVector Axis = Hunter->Camera->GetForwardVector();
		const float Zoom = FMath::Max(1.f,View.Magnification);
		TArray<ADinoAnimal*> Animals;
		DinoGame::Animals(Hunter->GetWorld(),Animals);
		TSet<USkeletalMesh*> Seen;
		for (ADinoAnimal* A : Animals)
		{
			if (!A->Body || !A->Body->GetSkeletalMeshAsset()) continue;
			const FVector Delta = DinoGame::Center(A)-Eye;
			const double Forward = FVector::DotProduct(Delta,Axis);
			if (Forward<0. || Forward>56000.) continue;
			const double Radius = .53*DinoGame::Length(A) + Forward * (.029+.202/Zoom);
			if ((Delta-Axis*Forward).SizeSquared()>Radius*Radius) continue;
			auto* Mesh = A->Body->GetSkeletalMeshAsset();
			if (Seen.Contains(Mesh)) continue;
			Seen.Add(Mesh);
			const float Factor = bBoost ? FMath::Clamp(1.34f*Zoom,1.f,8.f) : 1.f;
			if (bBoost) IStreamingManager::Get().GetRenderAssetStreamingManager().BoostTextures(A,Factor);
			if (bInspect && GFrameCounter%60==0)
			{
				TArray<UTexture*> Textures;
				A->Body->GetUsedTextures(Textures,GetCurrentMaterialQualityLevelChecked());
				for (UTexture* T : Textures)
				{
					UTexture2D* M = Cast<UTexture2D>(T);
					if (!M || !M->GetName().StartsWith(TEXT("T_"))) continue;
					if (M->GetNumMips()==0 || M->GetSizeX()==0 || M->GetSizeY()==0)
						UE_LOG(LogDino,Error,TEXT("Scope texture without mips: %s"),*M->GetName());
					UE_LOG(LogDino,Display,TEXT("Scope residency %s %d/%d mips distance %.1f boost %.2f"),
						*M->GetName(),M->GetNumResidentMips(),M->GetNumMips(),Forward*.01,Factor);
				}
			}
		}
	}

	// Blocking for the showcase only. Keep the same reserve, population and
	// collision data. Look for an unobstructed section of the selected habitat.
	struct FShowSites
	{
		FVector Open, Shore;
		float Heading = 0.f, DrinkYaw = 0.f, StationYaw = 0.f;
		bool bWater = false;
	};
	// The negative shoulder angle in this profile looks from the other
	// bank. Reverse the walking direction too, so both opening shots
	// look out over the clearing scouted below.
	float ProfileYaw(EDinoSpecies Species, float Yaw)
	{
		return Yaw + (Species == EDinoSpecies::Pachycephalosaurus ? -90.f : 90.f);
	}
	FShowSites ScoutShowcase(EDinoSpecies Species, const FVector& Origin, float Yaw, bool bRidge)
	{
		const FDinoWorldMap& Map = FDinoWorldMap::Get();
		const FVector F = FRotator(0.f,Yaw,0.f).Vector();
		const FVector R(-F.Y,F.X,0.);
		const float Across = ProfileYaw(Species,Yaw);
		FShowSites Site{Origin, Origin, Across, Yaw, Across};
		if (!Map.IsLoaded()) return Site;
		const float L = DinoGame::Body(Species).LengthCm, H = DinoGame::Body(Species).HipCm;
		const float Radius = FMath::Max(820.f,1.35f*L);
		float Top = -1.e9f, Wet = Top;
		TArray<const FDinoTrunk*,TInlineAllocator<64>> Objects;
		for (int32 J=-19; J<=19; ++J)
		for (int32 I=-16; I<=16; ++I)
		{
			FVector Q = Origin + F*(I*300.) + R*(J*300.);
			const float Slope = Map.Slope(Q.X,Q.Y);
			const float Depth = Map.WaterDepth(Q.X,Q.Y);
			if (Depth > .18f*H || Slope > .35f) continue;
			Q.Z = Map.Height(Q.X,Q.Y);
			Objects.Reset();
			Map.QueryTrunks(FVector2D(Q), Radius+200.f, Objects);
			float Space = Radius;
			for (const FDinoTrunk* O : Objects)
			{
				if (O->HeightCm < .12f*H) continue;
				const float Gap = FVector::Dist2D(FVector(O->Base),Q) - O->RadiusCm;
				Space = FMath::Min(Space, Gap - .23f*O->CrownRadiusCm);
			}
			if (Space < .35f*L) continue;
			const float Distance = FMath::Sqrt(float(I*I+J*J));
			const float Base = 3.2f*Space/Radius - .041f*Distance - 2.4f*Slope
				- .63f*Map.Undergrowth(Q.X,Q.Y) - .38f*Map.Canopy(Q.X,Q.Y);
			// The lowered muzzle needs real water. Prefer a gently sloping shelf
			// with a few centimetres over the toes and a clear side view.
			for (float Bias : {0.f, -35.f, 35.f, -70.f, 70.f, -120.f, 120.f, 180.f})
			{
				const FVector Dir = FRotator(0.f,Yaw+Bias,0.f).Vector();
				const FVector M = Q + Dir * (.35f*L);
				const float HeadD = Map.WaterDepth(M.X,M.Y);
				if (HeadD < 8.f || HeadD > .39f*H) continue;
				const float Score = Base - .005f*FMath::Abs(Bias) - .018f*FMath::Abs(Depth-.06f*H)
					- .012f*FMath::Abs(HeadD-.14f*H);
				if (Score > Wet) { Wet=Score; Site.Shore=Q; Site.DrinkYaw=Yaw+Bias; Site.bWater=true; }
			}
			if (Depth > 1.f) continue;
			const FVector Eye = Q - F*(1.55f*L) + FVector(0.,0.,.75f*H);
			float WaterView = 0.f;
			for (float DistanceM : {7.f, 14.f, 23.f, 35.f})
			{
				const FVector ToLake = Q + F*(100.f*DistanceM);
				if (Map.WaterDepth(ToLake.X,ToLake.Y)>3.f) WaterView += .48f;
			}
			const float Score = Base + WaterView - 1.8f*Map.SightBlock(Eye,Q+FVector(0,0,H));
			if (Score > Top) { Top=Score; Site.Open=Q; }
		}
		// A measured camera mark for the demonstration only. The first
		// opening on this slope points straight into a grove. The level
		// shoulder to its east gives a clear profile over several metres.
		if (bRidge)
		{
			const FVector Terrace(-48697.5,90539.1,Map.Height(-48697.5,90539.1));
			Objects.Reset();
			Map.QueryTrunks(FVector2D(Terrace),.69f*L,Objects);
			if (!Objects.Num() && Map.Slope(Terrace.X,Terrace.Y)<.35f && Map.WaterDepth(Terrace.X,Terrace.Y)<1.f)
			{
				Site.Open = Terrace;
				Site.StationYaw = -80.f;
			}
		}
		if (!Site.bWater) Site.Shore = Site.Open;
		// Choose the clearer direction along the margin. The subject can still
		// turn, slow down in water, and react to smaller obstacles on the way.
		float Best = -1.e9f;
		for (float Bias : {0.f,-12.f,12.f,-25.f,25.f,-45.f,45.f})
		{
			const FVector Dir = FRotator(0.f,Site.StationYaw+Bias,0.f).Vector();
			float Score = -.053f*FMath::Abs(Bias);
			for (int32 I=1; I<=25; ++I)
			{
				const FVector At = Site.Open + Dir*(300.*I);
				Objects.Reset();
				Map.QueryTrunks(FVector2D(At),FMath::Max(.21f*L,150.f),Objects);
				bool bClash=false;
				for (const FDinoTrunk* O : Objects) bClash |= O->HeightCm > .20f*H;
				const float D = Map.WaterDepth(At.X,At.Y);
				if (bClash || D > .34f*H || Map.Slope(At.X,At.Y) > .40f) break;
				Score += 1.f - .35f*Map.Undergrowth(At.X,At.Y) - D/H;
			}
			if (Score>Best) { Best=Score; Site.Heading=Site.StationYaw+Bias; }
		}
		UE_LOG(LogDino,Display,TEXT("Showcase: clearing %.1f %.1f heading %.1f, shore %.1f %.1f depth %.1f cm, water %d"),
			Site.Open.X*.01, Site.Open.Y*.01, Site.Heading, Site.Shore.X*.01, Site.Shore.Y*.01, Map.WaterDepth(Site.Shore.X, Site.Shore.Y),Site.bWater);
		return Site;
	}

	/** One step of the showcase: what the animal does and how the lens looks at it. */
	struct FShowStep
	{
		EDinoAct Act; float Speed; float Turn; float Seconds; float Strength;
		float Az, Dist, Height; int32 Part; float Drift, Fov;
	};
	TArray<FShowStep> ShowSteps(EDinoSpecies S)
	{
		const bool bBiped = S == EDinoSpecies::TRex || S == EDinoSpecies::Deinonychus || S == EDinoSpecies::Gallimimus || S == EDinoSpecies::Pachycephalosaurus;
		const bool bMeat = S == EDinoSpecies::TRex || S == EDinoSpecies::Deinonychus;
		static const float Walk[] = { 1.3f, 1.4f, 1.7f, 1.1f, 1.2f, 0.9f, 1.4f }, Trot[] = { 3.6f, 3.8f, 4.2f, 3.4f, 3.2f, 2.0f, 4.5f }, Run[] = { 6.8f, 8.0f, 7.0f, 9.5f, 7.5f, 2.8f, 12.f };
		const int32 i = FMath::Clamp((int32)S, 0, 6);
		TArray<FShowStep> L;
		//          act                    speed    turn  sec  str    az    dist   h    part drift fov
		if (S == EDinoSpecies::Pachycephalosaurus)
		{
			// Start at shoulder height with room for the long balancing tail.
			L.Add({ EDinoAct::None,       0.f, 0.f, 6.f, 1.f, -80.f, 1.15f, .74f, 0,  1.84f, 40.f });
			L.Add({ EDinoAct::LookAround, 0.f, 0.f, 6.f, 1.f, -56.f, .34f, 1.22f, 1, -2.35f, 32.f });
		}
		else
		{
			L.Add({ EDinoAct::None,        0.f,     0.f,  6.f, 1.f,   62.f, 1.15f, 0.55f, 0, -3.5f, 42.f });
			L.Add({ EDinoAct::LookAround,  0.f,     0.f,  6.f, 1.f,   28.f, 0.34f, 1.05f, 1,  4.0f, 34.f });
		}
		L.Add({ EDinoAct::None,        Walk[i], 5.f,  9.f, 1.f,   78.f, 1.05f, 0.50f, 0,  1.0f, 46.f });
		L.Add({ EDinoAct::None,        Walk[i], 5.f,  6.f, 1.f,   70.f, 0.42f, 0.25f, 2,  2.0f, 46.f });
		L.Add({ EDinoAct::None,        Trot[i], 9.f,  6.f, 1.f,   64.f, 1.25f, 0.55f, 0, -2.0f, 48.f });
		L.Add({ EDinoAct::None,        Run[i], 11.f,  6.f, 1.f,   40.f, 1.60f, 0.45f, 0,  3.0f, 50.f });
		if (bMeat) L.Add({ EDinoAct::Eat,   0.f, 0.f, 6.f, 1.f,   48.f, 0.55f, 0.45f, 1, -3.0f, 40.f });
		else       L.Add({ EDinoAct::Graze, 0.f, 0.f, 7.f, 1.f,   48.f, 0.55f, 0.45f, 1, -3.0f, 40.f });
		L.Add({ EDinoAct::Drink,       0.f,     0.f,  6.f, 1.f,  -52.f, 0.60f, 0.40f, 1,  3.0f, 42.f });
		L.Add({ EDinoAct::Sniff,       0.f,     0.f,  4.f, 1.f,   74.f, 0.36f, 1.15f, 1,  2.0f, 36.f });
		L.Add({ EDinoAct::Sniff,       0.f,     0.f,  4.f, 0.f,   40.f, 0.60f, 0.40f, 1,  2.0f, 42.f });
		L.Add({ EDinoAct::Alert,       0.f,     0.f,  4.f, 1.f,   14.f, 0.75f, 0.80f, 0,  1.5f, 38.f });
		if (S == EDinoSpecies::Parasaurolophus) L.Add({ EDinoAct::RearUp, 0.f, 0.f, 7.f, 1.f, 56.f, 1.25f, 0.45f, 0, -3.f, 48.f });
		L.Add({ EDinoAct::Call,        0.f,     0.f,  5.f, 1.f,  -34.f, 0.40f, 1.00f, 1,  3.0f, 40.f });
		// The danger is behind this one: it is seen from where the club points.
		const bool bClub = S == EDinoSpecies::Ankylosaurus;
		L.Add({ EDinoAct::Threat,      0.f,     0.f,  bClub ? 6.f : 5.f, 1.f, bClub ? 134.f : 20.f, bClub ? 1.12f : 0.95f, 0.45f, 0, -2.0f, 46.f });
		if (S == EDinoSpecies::Triceratops || S == EDinoSpecies::Pachycephalosaurus) L.Add({ EDinoAct::PawGround, 0.f, 0.f, 4.f, 1.f, 44.f, 0.80f, 0.30f, 0, 2.f, 44.f });
		L.Add({ EDinoAct::Attack,      0.f,     0.f,  4.f, 1.f, bClub ? 148.f : 50.f, bClub ? 1.30f : 1.20f, bClub ? 1.05f : 0.50f, 0, 2.0f, 48.f });
		L.Add({ EDinoAct::Shake,       0.f,     0.f,  4.f, 1.f,   66.f, 0.95f, 0.60f, 0, -2.0f, 44.f });
		if (bBiped || S == EDinoSpecies::Parasaurolophus) L.Add({ EDinoAct::Scratch, 0.f, 0.f, 5.f, 1.f, -70.f, 0.9f, 0.6f, 0, 2.f, 44.f });
		L.Add({ EDinoAct::Flinch,      0.f,     0.f, 2.5f, 1.f,   70.f, 1.05f, 0.55f, 0,  1.0f, 44.f });
		L.Add({ EDinoAct::Stumble,     Walk[i], 0.f, 3.5f, 1.f,   80.f, 1.05f, 0.45f, 0,  1.0f, 46.f });
		L.Add({ EDinoAct::LieDown,     0.f,     0.f,  7.f, 1.f,   58.f, 1.10f, 0.45f, 0, -2.0f, 46.f });
		L.Add({ EDinoAct::Sleep,       0.f,     0.f,  6.f, 1.f,   30.f, 0.42f, 0.35f, 1,  2.5f, 38.f });
		L.Add({ EDinoAct::GetUp,       0.f,     0.f,  7.f, 1.f,   60.f, 1.15f, 0.45f, 0, -2.0f, 46.f });
		return L;
	}
	const TCHAR* ActName(EDinoAct A)
	{
		static const TCHAR* N[] = { TEXT("Move"), TEXT("Graze"), TEXT("Drink"), TEXT("LookAround"), TEXT("Sniff"), TEXT("Alert"), TEXT("RearUp"), TEXT("Call"), TEXT("Threat"), TEXT("PawGround"), TEXT("Attack"),
			TEXT("Shake"), TEXT("Scratch"), TEXT("Eat"), TEXT("LieDown"), TEXT("Sleep"), TEXT("GetUp"), TEXT("Flinch"), TEXT("Stumble") };
		return (int32)A < UE_ARRAY_COUNT(N) ? N[(int32)A] : TEXT("?");
	}
}

UDinoDirector* UDinoDirector::Get(const UObject* C)
{
	const UWorld* W = GEngine ? GEngine->GetWorldFromContextObject(C, EGetWorldErrorMode::ReturnNull) : nullptr;
	return W ? W->GetSubsystem<UDinoDirector>() : nullptr;
}

bool UDinoDirector::ShouldCreateSubsystem(UObject* Outer) const { return FDinoLaunchParams::Get().Shots.IsEmpty() && Super::ShouldCreateSubsystem(Outer); }
TStatId UDinoDirector::GetStatId() const { RETURN_QUICK_DECLARE_CYCLE_STAT(UDinoDirector, STATGROUP_Tickables); }

void UDinoDirector::OnWorldBeginPlay(UWorld& W)
{
	// Warnings of the engine never belong into the picture.
	GAreScreenMessagesEnabled = false;
	Super::OnWorldBeginPlay(W);
	P = FDinoLaunchParams::Get();
	if (!P.bSeedGiven) P.Seed = P.IsCaptureRun() ? 1 : (int32)(FPlatformTime::Cycles64() & 0x7fffffff);
	Rng.Initialize(P.Seed * 1009 + 77);
	LoadStart = FPlatformTime::Seconds();
	bFrameStats = FParse::Param(FCommandLine::Get(),TEXT("FrameStats"));
	GEngine->bEnableOnScreenDebugMessages = false;
	const TCHAR* Cmd = FCommandLine::Get();
	if (FParse::Value(Cmd, TEXT("-Snap="), SnapDir, false))
	{
		if (FPaths::IsRelative(SnapDir)) SnapDir = DinoGame::Root() / SnapDir;
		// Pictures of a camera cut must be as clean as films (see DinoRecorder.cpp).
		if (IConsoleVariable* Pool = IConsoleManager::Get().FindConsoleVariable(TEXT("r.RDG.TransientAllocator"))) Pool->Set(0, ECVF_SetByCode);
		IFileManager::Get().MakeDirectory(*SnapDir, true);
		if (!FParse::Value(Cmd, TEXT("-SnapEvery="), SnapEvery)) SnapEvery = 2.f;
	}
	// Runs without a person need an even time step: the result must not depend on the speed of the machine.
	if (!SnapDir.IsEmpty() || P.IsRecording() || FParse::Param(Cmd, TEXT("PlayFixed")))
	{
		FApp::SetUseFixedTimeStep(true);
		FApp::SetFixedDeltaTime(1.0 / 60.0);
	}
	if (GEngine->GameViewport)
	{
		SAssignNew(Root, SDinoRoot).Director(this);
		GEngine->GameViewport->AddViewportWidgetContent(Root.ToSharedRef(), 10);
	}
	if (UDinoJournal* J = UDinoJournal::Get(this))
	{
		EntryHandle = J->OnEntry.AddUObject(this, &UDinoDirector::HandleEntry);
		BookHandle = J->OnBook.AddUObject(this, &UDinoDirector::HandleBook);
	}
	DinoStandIn::BuildWorld(W);
	if ((FDinoWorldMap::Get().IsLoaded() && W.GetMapName().Contains(TEXT("Reserve"))) || DinoStandIn::Active()) W.SpawnActor<ADinoCamp>();
#if DINO_HAS_RECORDER
	if (UDinoRecorderSubsystem* R = UDinoRecorderSubsystem::Get(&W); R && R->Stage() != EDinoRecStage::Off)
	{
		bHoldRoll = bRecorderOwnsExit = true;
		R->OnPlace.AddUObject(this, &UDinoDirector::PlaceForRecorder);
		R->OnRoll.AddUObject(this, &UDinoDirector::Roll);
	}
#endif
	// A start with -ResX may have left a small picture in the file: the whole screen always means the size of this screen.
	if (UDinoGameSettings* Own = UDinoGameSettings::Get(); !P.IsCaptureRun() && !FCString::Stristr(Cmd, TEXT("-ResX=")) && Own->GetFullscreenMode() != EWindowMode::Windowed)
	{
		const FIntPoint Desk = Own->GetDesktopResolution();
		if (Desk.X > 640) Own->SetScreenResolution(Desk);
	}
	UDinoGameSettings::Get()->Push(!P.IsCaptureRun());
	// Alt+Tab in the middle of a hunt: the valley waits.
	if (!P.IsCaptureRun() && FSlateApplication::IsInitialized())
		ActiveHandle = FSlateApplication::Get().OnApplicationActivationStateChanged().AddWeakLambda(this, [this](const bool bActive)
		{
			if (!bActive && FlowNow == EDinoFlow::Play && PanelNow == EDinoPanel::None && !bResting && FadeGoal <= 0.f) ShowPanel(EDinoPanel::Pause);
		});
}

void UDinoDirector::Deinitialize()
{
	if (UDinoJournal* J = UDinoJournal::Get(this)) { J->OnEntry.Remove(EntryHandle); J->OnBook.Remove(BookHandle); }
	if (Root && GEngine && GEngine->GameViewport) GEngine->GameViewport->RemoveViewportWidgetContent(Root.ToSharedRef());
	Root.Reset();
	if (ActiveHandle.IsValid() && FSlateApplication::IsInitialized()) FSlateApplication::Get().OnApplicationActivationStateChanged().Remove(ActiveHandle);
	Super::Deinitialize();
}

float UDinoDirector::Black() const
{
	const float H = HunterPtr.IsValid() ? HunterPtr->FadeBlack() : 0.f;
	return FMath::Max(FadeNow, bOutsideView ? 0.f : H);
}

bool UDinoDirector::WorldReady() const
{
	const UDinoReserveSubsystem* R = GetWorld()->GetSubsystem<UDinoReserveSubsystem>();
	return (!R || R->IsReady()) && GetNumAsyncPackages() == 0 && FShaderPipelineCache::NumPrecompilesRemaining() == 0;
}

// ---------------------------------------------------------------- start of a scene

FTransform UDinoDirector::ViewFrame(EDinoPlace Place) const
{
	const FDinoWorldMap& M = FDinoWorldMap::Get();
	if (const FDinoWorldMap::FViewpoint* V = M.FindView(FName(Dino::ToString(Place)))) return FTransform(FRotator(0.f, V->Rot.Yaw, 0.f), V->Pos);
	const FVector C = M.IsLoaded() ? M.PlaceCenter(Place) : FVector::ZeroVector;
	return FTransform(FRotator::ZeroRotator, FVector(C.X, C.Y, DinoGame::Ground(C.X, C.Y) + 165.0));
}

void UDinoDirector::PlaceHunter(EDinoPlace Place, float DistanceM)
{
	const FDinoWorldMap& M = FDinoWorldMap::Get();
	const FTransform V = ViewFrame(Place);
	HunterStart = V.GetLocation();
	HunterYaw = (float)V.Rotator().Yaw;
	float Pitch = -1.5f;
	if (const FDinoWorldMap::FViewpoint* View = M.FindView(FName(Dino::ToString(Place)))) Pitch = (float)View->Rot.Pitch;
	if (M.IsLoaded() && P.bSeedGiven && P.Seed != 0 && P.Scene == EDinoScene::Hunt)
	{
		// Another seed, another spot of the same bank: open view toward the animals, something near for depth, dry feet.
		const float D = FMath::Max(3.f, DistanceM) * 100.f;
		const float SubjectHeight = FMath::Clamp(.86f*DinoGame::Body(P.Species).HipCm,65.f,225.f);
		const FVector F = V.Rotator().Vector(), R(-F.Y, F.X, 0);
		float Best = -1e9f;
		FVector BestP = HunterStart;
		for (int32 i = 0; i < 40; ++i)
		{
			const FVector Q = V.GetLocation() + R * Rng.FRandRange(-1400.f, 1400.f) + F * Rng.FRandRange(-900.f, 350.f);
			if (M.WaterDepth(Q.X, Q.Y) > 5.f || M.Slope(Q.X, Q.Y) > 0.55f) continue;
			TArray<const FDinoTrunk*, TInlineAllocator<64>> T;
			M.QueryTrunks(FVector2D(Q.X, Q.Y), 90.f, T);
			if (T.Num()) continue;
			const FVector E(Q.X, Q.Y, M.Height(Q.X, Q.Y) + 165.0);
			float S = Rng.FRandRange(0.f, 0.3f);
			for (int32 k = -1; k <= 1; ++k)
			{
				const FVector A = E + FRotator(0.f, HunterYaw + k * 12.f, 0.f).Vector() * D;
				// For short shots test the actual range, not a point on the
				// bottom of the lake twenty metres behind the subject.
				const float Surface = FMath::Max(M.Height(A.X,A.Y),M.Water(A.X,A.Y));
				const float Block = M.SightBlock(E,FVector(A.X,A.Y,Surface+SubjectHeight));
				S += .8f*(1.f-Block);
				if (!k && Block>.98f) S -= 1.15f;
			}
			T.Reset();
			M.QueryTrunks(FVector2D(Q.X + F.X * 500.0, Q.Y + F.Y * 500.0), 420.f, T);
			int32 FrameTrees = 0;
			for (const FDinoTrunk* Tr : T)
			{
				if (E.Z > Tr->Base.Z + Tr->HeightCm) continue;
				const FVector Delta = FVector(Tr->Base) - E;
				const float Along = float(Delta | F);
				const float Side = FMath::Abs(float(Delta | R)) - Tr->RadiusCm;
				if (Along > 0.f && Side < 16.f+.22f*Along)
					S -= 2.2f*FMath::Clamp((16.f+.22f*Along-Side)/FMath::Max(35.f,.22f*Along),0.f,1.f);
				else ++FrameTrees;
			}
			S += .12f*FMath::Min(3,FrameTrees);
			if (S > Best) { Best = S; BestP = Q; }
		}
		HunterStart = BestP;
	}
	if (ADinoHunterCharacter* H = HunterPtr.Get()) H->Place(HunterStart, HunterYaw, Pitch);
	if (HunterPtr.IsValid()) HunterStart = HunterPtr->Feet();
}

// A hunt starts where the hunter has a view of the animals, as a hunter picks
// his stand. Test the actual loaded shrubs and the standing animal once during
// pre-roll. Camera=Scope without shooting searches a short arc at the same
// range; the other hunts look at a wider sector. The pack of RaptorTrail is
// behind the hunter and stays unseen.
void UDinoDirector::ScoutObservation()
{
	// A trunk with hanging boughs a few steps before the lens hides more than the ray to the animal tells.
	const auto Boughs = [](const FVector& Q, const FVector& To)
	{
		const FDinoWorldMap& M = FDinoWorldMap::Get();
		const FVector F = (To - Q).GetSafeNormal2D();
		TArray<const FDinoTrunk*, TInlineAllocator<64>> T;
		M.QueryTrunks(FVector2D(Q + F * 450.0), 520.f, T);
		float Sum = 0.f;
		for (const FDinoTrunk* X : T)
		{
			if (X->Kind != 0 || X->HeightCm < 200.f) continue;
			const FVector D = FVector(X->Base) - Q;
			const double Along = D | F, Side = FMath::Abs(D.X * F.Y - D.Y * F.X);
			const double Wide = 60.0 + .30 * Along + FMath::Min(170.0, .45 * X->CrownRadiusCm);
			if (Along > -60.0 && Side < Wide) Sum += float((1.0 - Side / Wide) * (1.3 - FMath::Min(1.0, Along / 1100.0)));
		}
		return FMath::Min(Sum, 1.6f);
	};
	const bool bHide = P.Camera==EDinoCamera::Scope && P.AutoPlay==EDinoAutoPlay::None;
	if (bScouted || Rolling || !bPrepared || P.Scene!=EDinoScene::Hunt || P.Species==EDinoSpecies::None ||
		P.EventName.Equals(TEXT("RaptorTrail"),ESearchCase::IgnoreCase) ||
		FParse::Param(FCommandLine::Get(),TEXT("NoScopeScout"))) return;
	ADinoHunterCharacter* H = HunterPtr.Get();
	const ADinoAnimal* A = PickSubject();
	const FDinoWorldMap& Map = FDinoWorldMap::Get();
	if (!H || !A || A->IsDead() || !Map.IsLoaded()) return;
	bScouted = true;
	TActorIterator<ADinoScatter> It(GetWorld());
	const ADinoScatter* Brush = It ? *It : nullptr;
	if (Stage.bFound && Stage.Sight.Num())
	{
		// The composed opening: a few steps to the side decide whether a shrub stands in front of it.
		FVector Opening = FVector::ZeroVector;
		for (const FVector& V : Stage.Sight) Opening += V;
		Opening /= Stage.Sight.Num();
		const auto Closed = [&](const FVector& Q)
		{
			const FVector Eye = Q + FVector(0., 0., Stage.bLow ? 115. : 165.);
			float Sum = 0.f;
			const int32 Skip = FMath::Max(1, Stage.Sight.Num() / 9);
			int32 Num = 0;
			for (int32 i = 0; i < Stage.Sight.Num(); i += Skip, ++Num)
				Sum += 2.2f * Map.SightBlock(Eye, Stage.Sight[i]) + (Brush ? .85f * FMath::Min(Brush->BrushInFrame(Eye, Stage.Sight[i]), 4.f) : 0.f);
			return Sum / FMath::Max(1, Num) + .9f * Boughs(Q, Opening);
		};
		const FVector Centre = H->Feet();
		const float First = Closed(Centre);
		float Least = First;
		FVector Spot = Centre;
		TArray<const FDinoTrunk*, TInlineAllocator<64>> Trees;
		for (int32 Ring = 1; Ring <= 4; ++Ring) for (int32 k = 0; k < 6 + 2 * Ring; ++k)
		{
			FVector Q = Centre + FRotator(0.f, k * 360.f / (6 + 2 * Ring) + Ring * 17.f, 0.f).Vector() * (Ring * 60.0);
			Q.Z = Map.Height(Q.X, Q.Y);
			if (Map.WaterDepth(Q.X, Q.Y) > 5.f || Map.Slope(Q.X, Q.Y) > .5f) continue;
			Trees.Reset();
			Map.QueryTrunks(FVector2D(Q), 105.f, Trees);
			if (Trees.Num()) continue;
			const float C = Closed(Q) + .03f * Ring;
			if (C < Least) { Least = C; Spot = Q; }
		}
		if (Spot != Centre) { HunterYaw = (float)(Opening - Spot).Rotation().Yaw; H->Place(Spot, HunterYaw, Stage.PitchDeg); HunterStart = H->Feet(); }
		UE_LOG(LogDino, Display, TEXT("Hunter's stand at %s: cover of the opening %.2f to %.2f, %.1f m aside"), *Stage.View.ToString(), First, Least, FVector::Dist2D(Spot, Centre) * .01);
		return;
	}
	const FVector Body = DinoGame::Chest(A);
	const FVector Face = A->Motion().EyePos.IsNearlyZero() ? DinoGame::Head(A) : A->Motion().EyePos;
	const FVector Feet = DinoGame::Feet(A);
	const FVector From = H->Feet()-Feet;
	const double Range = From.Size2D();
	if (Range<450. || Range>25000.) return;
	const double Arc = bHide ? FMath::Min(475.,Range*.265) : FMath::Min(4500.,Range*.62);
	const auto Cover = [&](const FVector& Eye,const FVector& To)
	{
		const float Solid = Map.SightBlock(Eye,To);
		const float Leaves = Brush ? Brush->BrushInFrame(Eye,To) : 0.f;
		return 2.2f*Solid + .85f*FMath::Min(Leaves,5.f);
	};
	// No hunt begins beside a strange herd: it would notice the hunter first and decide everything.
	TArray<FVector2D,TInlineAllocator<64>> Strangers;
	for (TActorIterator<ADinoAnimal> K(GetWorld()); K; ++K)
		if (*K!=A && !K->IsDead() && K->Species!=A->Species) Strangers.Add(FVector2D(DinoGame::Feet(*K)));
	const auto Crowd = [&](const FVector& Q)
	{
		double Near = 12000.;
		for (const FVector2D& S : Strangers) Near = FMath::Min(Near,FVector2D::Distance(S,FVector2D(Q)));
		return float(8.*(1.-Near/12000.));
	};
	const auto Cost = [&](const FVector& Q)
	{
		const FVector Eye = Q + FVector(0.,0.,165.);
		return .64f*Cover(Eye,Face) + .36f*Cover(Eye,Body) + .6f*Boughs(Q,Body) + Crowd(Q);
	};
	const float Initial = Cost(H->Feet());
	float Best = Initial;
	float Turn = 0.f;
	FVector Station = H->Feet();
	TArray<const FDinoTrunk*,TInlineAllocator<64>> Obstacles;
	const TArray<double,TInlineAllocator<3>> Ranges = bHide ? TArray<double,TInlineAllocator<3>>{1.} : TArray<double,TInlineAllocator<3>>{1.,.85,1.1};
	for (int32 I=bHide?1:0; I<=12 && Best>.055f; ++I)
	for (double Scale : Ranges)
	for (int32 Side : {-1,1})
	{
		const float Angle = FMath::RadiansToDegrees(Arc*I*Side/(12.*Range));
		FVector Q = Feet + From.RotateAngleAxis(Angle,FVector::UpVector)*Scale;
		Q.Z = Map.Height(Q.X,Q.Y);
		if (Map.WaterDepth(Q.X,Q.Y)>3.f || Map.Slope(Q.X,Q.Y)>.42f) continue;
		Obstacles.Reset();
		Map.QueryTrunks(FVector2D(Q),87.f,Obstacles);
		if (Obstacles.Num()) continue;
		const float Score = Cost(Q) + .018f*I;
		if (Score+.002f<Best) { Best=Score; Turn=Angle; Station=Q; }
	}
	if (FVector::DistSquared2D(Station,H->Feet())>1.)
	{
		HunterYaw = (Feet-Station).Rotation().Yaw;
		H->Place(Station,HunterYaw,H->Look().Pitch);
		HunterStart = H->Feet();
	}
	UE_LOG(LogDino,Display,TEXT("Hunter's stand: cover %.3f to %.3f, arc %.1f deg, range %.2f to %.2f m"),
		Initial,Cost(H->Feet()),Turn,Range*.01,FVector::Dist2D(H->Feet(),Feet)*.01);
}

void UDinoDirector::SetWind(const FVector& Hunter, const FVector& Animals)
{
	UDinoEnvSubsystem* Env = UDinoEnvSubsystem::Get(this);
	if (!Env) return;
	// Usually the wind comes from the animals; one hunt in five begins with a bad wind.
	const FVector D = Hunter - Animals;
	const float Good = (float)D.Rotation().Yaw;
	Env->S.WindDirDeg = Rng.FRand() < 0.8f ? Good + Rng.FRandRange(-50.f, 50.f) : Rng.FRandRange(-180.f, 180.f);
}

void UDinoDirector::SpawnCamera()
{
	if (CameraActor) return;
	CameraActor = GetWorld()->SpawnActor<ADinoCamera>();
	CameraActor->Init(P.Seed);
}

void UDinoDirector::UseCamera(bool bOutside, float Blend)
{
	APlayerController* PC = GetWorld()->GetFirstPlayerController();
	if (!PC) return;
	bOutsideView = bOutside;
	AActor* T = bOutside ? static_cast<AActor*>(CameraActor.Get()) : static_cast<AActor*>(HunterPtr.Get());
	if (!T) return;
	if (Blend > 0.f) PC->SetViewTargetWithBlend(T, Blend, VTBlend_EaseInOut, 2.f);
	else
	{
		PC->SetViewTarget(T);
		if (PC->PlayerCameraManager) PC->PlayerCameraManager->SetGameCameraCutThisFrame();
	}
	const bool bNoRifle = P.Scene == EDinoScene::World || P.Scene == EDinoScene::Timelapse || P.Scene == EDinoScene::Camp;
	if (HunterPtr.IsValid()) HunterPtr->SetRifleHidden(bNoRifle, bOutside);
}

void UDinoDirector::PrepareScene()
{
	FlowNow = EDinoFlow::Scene;
	SpawnCamera();
	UDinoPopulationSubsystem* Pop = GetWorld()->GetSubsystem<UDinoPopulationSubsystem>();
	const FEventStart Ev0 = FindEvent(Pop, P.EventName);
	const EDinoPlace PlaceAsked = P.Place;
	Stage = FDinoStage();
	if (Ev0.bFound)
	{
		// A described situation fills in whatever the command line left open.
		if (P.Species == EDinoSpecies::None) P.Species = Ev0.Species;
		if (P.Count < 0) P.Count = Ev0.Count;
		if (P.DistanceM <= 0.f) P.DistanceM = Ev0.DistanceM;
		if (P.Place == EDinoPlace::None) P.Place = Ev0.Place;
		if (P.Hour < 0.f) P.Hour = Ev0.Hour;
		if (P.Weather == EDinoWeather::None) P.Weather = Ev0.Weather;
		if (P.Season == EDinoSeason::None) P.Season = Ev0.Season;
	}
	if (P.Scene==EDinoScene::Hunt && P.Species==EDinoSpecies::None)
	{
		TArray<EDinoSpecies,TInlineAllocator<8>> Choices;
		for (int32 I=0; I<Dino::NumSpecies; ++I)
			if (UDinoPopulationSubsystem::Installed((EDinoSpecies)I)) Choices.Add((EDinoSpecies)I);
		if (Choices.Num()) P.Species = Choices[Rng.RandRange(0,Choices.Num()-1)];
	}
	if (Ev0.bFound && P.Scene == EDinoScene::Hunt)
	{
		Stage = FDinoStage::Find(P.EventName, P.Seed, PlaceAsked, P.Species, P.Count);
		if (Stage.bFound) P.Place = Stage.Place;
	}
	const FNature& N = NatureOf(P.Species);
	const bool bShow = P.Scene == EDinoScene::Showcase, bCamp = P.Scene == EDinoScene::Camp;
	PlaceNow = P.Place != EDinoPlace::None ? P.Place : bCamp ? EDinoPlace::Camp : bShow && P.Species == EDinoSpecies::None ? EDinoPlace::Lake : N.Place;
	const float Hour = P.Hour >= 0.f ? P.Hour : bCamp ? 20.4f : P.Scene == EDinoScene::Timelapse ? (P.TimelapseMode.Equals(TEXT("Seasons"), ESearchCase::IgnoreCase) ? 10.4f : 4.5f) : N.Hour;
	const EDinoWeather We = P.Weather != EDinoWeather::None ? P.Weather : EDinoWeather::Clear;
	const EDinoSeason Se = P.Season != EDinoSeason::None ? P.Season : N.Season;
	UDinoEnvSubsystem* Env = UDinoEnvSubsystem::Get(this);
	Env->bAutoWeather = false;
	Env->SetNow(Hour, We, Se, P.Seed);
	const float Dist = P.DistanceM > 0.f ? P.DistanceM : Rng.FRandRange(N.Near, N.Far);
	if (Stage.bFound)
	{
		HunterStart = Stage.Feet;
		HunterYaw = Stage.YawDeg;
		if (ADinoHunterCharacter* Him = HunterPtr.Get()) { Him->Place(HunterStart, HunterYaw, Stage.PitchDeg); HunterStart = Him->Feet(); if (Stage.bLow && Him->Stance() == EDinoStance::Stand) Him->InputCrouch(); }
		Env->S.WindDirDeg = Stage.WindDirDeg + Rng.FRandRange(-12.f, 12.f);
	}
	else PlaceHunter(PlaceNow, Dist);

	const FVector Ahead = HunterStart + FRotator(0.f, HunterYaw, 0.f).Vector() * Dist * 100.f;
	if (P.Scene == EDinoScene::Hunt || P.Scene == EDinoScene::World)
	{
		// The rest of the reserve lives too: neighbours may hear the shot or smell the kill.
		const bool bRexEvent = P.EventName.Equals(TEXT("RexCarcass"),ESearchCase::IgnoreCase) ||
			P.EventName.Equals(TEXT("RexChase"),ESearchCase::IgnoreCase);
		Pop->Populate(P.Seed,P.Species,bRexEvent ? EDinoSpecies::TRex : EDinoSpecies::None);
		if (P.Species != EDinoSpecies::None || P.Scene == EDinoScene::Hunt)
		{
			FDinoGroupRequest R;
			R.Species = P.Species != EDinoSpecies::None ? P.Species : (EDinoSpecies)Rng.RandRange(0, Dino::NumSpecies - 1);
			R.Count = P.Count;
			R.Near = HunterStart;
			R.DistanceM = Dist;
			R.SectorYawDeg = HunterYaw;
			R.SectorWidthDeg = 34.f;
			R.Place = PlaceNow;
			R.Seed = P.Seed;
			const bool bStaged = Stage.bFound && Pop->AddStage(Stage, P.Seed);
			if (!bStaged && (!Ev0.bFound || !AddEvent(Pop, P.EventName, HunterStart, HunterYaw, P.Seed))) Pop->AddGroup(R);
			DinoStandIn::AddGroup(*GetWorld(), R);
			if (!bStaged) SetWind(HunterStart, Ahead);
		}
		Pop->HoldForCapture(true);
	}
	ADinoHunterCharacter* H = HunterPtr.Get();
	if (bShow)
	{
		if (P.bRifle || P.Species == EDinoSpecies::None) UseCamera(false);
		else
		{
			H->SetBody(EDinoBody::Away);
			const FVector C = HunterStart + FRotator(0.f, HunterYaw, 0.f).Vector() * 1400.f;
			FString TestPose;
			const bool bTest = FParse::Value(FCommandLine::Get(),TEXT("-TestBody="), TestPose);
			const bool bRidge = !bTest && P.Species==EDinoSpecies::Pachycephalosaurus && PlaceNow==EDinoPlace::AspenSlope;
			const FShowSites Sites = ScoutShowcase(P.Species, FVector(C.X,C.Y,DinoGame::Ground(C.X,C.Y)),HunterYaw,bRidge);
			ShowOpen = Sites.Open;
			ShowShore = Sites.Shore;
			ShowHeading = Sites.Heading;
			ShowDrinkYaw = Sites.DrinkYaw;
			bShowWater = Sites.bWater;
			ShowStationYaw = bTest ? HunterYaw+90.f : Sites.StationYaw;
			const FTransform X(FRotator(0.f,ShowStationYaw,0.f),ShowOpen);
			UClass* Cl = DinoStandIn::AnimalClass();
			ADinoAnimal* A = GetWorld()->SpawnActorDeferred<ADinoAnimal>(Cl, X, nullptr, nullptr, ESpawnActorCollisionHandlingMethod::AlwaysSpawn);
			A->Species = P.Species;
			A->Traits.Seed = P.Seed;
			A->Traits.bMale = true;
			FString Variant;
			if (FParse::Value(FCommandLine::Get(), TEXT("-Variant="), Variant))
			{
				if (Variant.Equals(TEXT("Juvenile"), ESearchCase::IgnoreCase))
				{
					A->Traits.Age = .37f;
					A->Traits.Scale = P.Species == EDinoSpecies::Parasaurolophus ? .58f : .50f;
				}
				else if (Variant.Equals(TEXT("Female"), ESearchCase::IgnoreCase))
				{
					A->Traits.bMale = false;
					if (P.Species == EDinoSpecies::Pachycephalosaurus) A->Traits.Scale = .976f;
				}
				else if (Variant.Equals(TEXT("OldBull"), ESearchCase::IgnoreCase))
				{
					A->Traits.bMale = true;
					A->Traits.Age = 1.26f;
					A->Traits.Scale = P.Species == EDinoSpecies::Triceratops ? 1.05f : 1.02f;
					A->Traits.ScarSet = 2;
				}
			}
			int32 Colour;
			if (FParse::Value(FCommandLine::Get(), TEXT("-ColorVariant="), Colour)) A->Traits.ColorVariant = FMath::Clamp(Colour, 0, 3);
			A->bPuppet = true;
			A->bHoldTestClock = true;
			A->Test = TestPose;
			A->FinishSpawning(X);
			Model = A;
		}
	}
	if (bCamp && P.EventName.Equals(TEXT("Table"), ESearchCase::IgnoreCase))
	{
		// The seat at the table: the picture of References/world/camp_day.png.
		if (ADinoHunterCharacter* Guest = HunterPtr.Get())
		{
			const FTransform Seat = ViewFrame(EDinoPlace::Camp);
			Guest->SitAt(Seat.GetLocation(), Seat.GetLocation() + (Seat.Rotator() + FRotator(-4.5, 0, 0)).Vector() * 3000.0, 115.f);
		}
	}
	else if (bCamp && !P.EventName.Equals(TEXT("Standing"), ESearchCase::IgnoreCase)) SitByFire(P.bHUD && P.EventName.Equals(TEXT("RestMenu"), ESearchCase::IgnoreCase));
	if (P.Scene == EDinoScene::Timelapse && H) H->SetBody(EDinoBody::Away);
	if (H && P.AutoPlay != EDinoAutoPlay::None && !bShow)
	{
		H->Auto = NewObject<UDinoAutoPlayer>(H);
		H->Auto->Init(H, P.AutoPlay, P.Seed);
	}
	else if (H && (P.Camera == EDinoCamera::Scope || P.Camera == EDinoCamera::Bullet) && !bShow)
	{
		// Somebody has to hold the rifle: the scope view only watches, the bullet view needs a shot.
		H->Auto = NewObject<UDinoAutoPlayer>(H);
		H->Auto->Init(H, P.Camera == EDinoCamera::Scope ? EDinoAutoPlay::None : EDinoAutoPlay::Shoot, P.Seed);
	}
	static const TCHAR* Scenes[] = { TEXT("Menu"), TEXT("Hunt"), TEXT("World"), TEXT("Showcase"), TEXT("Camp"), TEXT("Timelapse") };
	Summary = FString::Printf(TEXT("scene %s species %s count %d distance %.0f m place %s hour %.2f weather %s season %s seed %d hunter (%.0f %.0f %.0f) yaw %.0f wind %.0f deg %.1f m/s"),
		Scenes[(int32)P.Scene], P.bRifle ? TEXT("Rifle") : Dino::ToString(P.Species), P.Count, Dist, Dino::ToString(PlaceNow), Env->S.Hour, Dino::ToString(We), Dino::ToString(Se), P.Seed,
		HunterStart.X, HunterStart.Y, HunterStart.Z, HunterYaw, Env->S.WindDirDeg, Env->S.WindSpeed);
	UE_LOG(LogDino, Display, TEXT("%s"), *Summary);

	// Opening camera.
	if (bShow)
	{
		if (Model)
		{
			ActIndex = -1;
			const TArray<FShowStep> Steps = ShowSteps(P.Species);
			for (int32 I=0; I<Steps.Num(); ++I)
			{
				if (!P.EventName.Equals(ActName(Steps[I].Act),ESearchCase::IgnoreCase)) continue;
				ActIndex = I-1;
				break;
			}
			NextAct();
			CameraActor->HoldShowcase(true);
			UseCamera(true);
		}
	}
	else if (P.Scene == EDinoScene::Timelapse || P.Camera == EDinoCamera::Free)
	{
		// The hours need a view that hardly moves: Lapse<Place> if there is one.
		FString Name = !P.CameraPath.IsEmpty() ? P.CameraPath : FString(Dino::ToString(PlaceNow));
		if (P.Scene == EDinoScene::Timelapse && P.CameraPath.IsEmpty())
		{
			const FString Calm = TEXT("Lapse") + Name;
			if (FPaths::FileExists(DinoGame::FindFile(Calm, TEXT("paths")))) Name = Calm;
		}
		LapseLen = P.Seconds > 0.f ? P.Seconds : 30.f;
		const float Stretch = P.Scene == EDinoScene::Timelapse ? LapseLen : (P.CameraPath.IsEmpty() && P.Seconds > 0.f ? P.Seconds : 0.f);
		if (CameraActor->StartPath(DinoGame::FindFile(Name, TEXT("paths")), ViewFrame(PlaceNow), Stretch)) UseCamera(true);
		else UseCamera(false);
	}
	else if (P.Camera == EDinoCamera::Follow || P.Camera == EDinoCamera::Orbit)
	{
		UseCamera(false);   // TickCameras takes over as soon as the animal stands on the ground
	}
	else UseCamera(false);
}

void UDinoDirector::PrepareMenu()
{
	FlowNow = EDinoFlow::Menu;
	SpawnCamera();
	UDinoEnvSubsystem* Env = UDinoEnvSubsystem::Get(this);
	const UDinoJournal* J = UDinoJournal::Get(this);
	const bool bSaved = J && J->HasSave();
	// The menu looks at the lake in the season of the saved game, always at a good hour.
	const EDinoSeason Se = bSaved ? (EDinoSeason)(FMath::RoundToInt(J->Save->SeasonPos) & 3) : EDinoSeason::Spring;
	static const float Dawn[] = { 6.12f, 5.66f, 7.72f, 8.9f };
	Env->SetNow(Dawn[(int32)Se], EDinoWeather::Clear, Se, P.Seed);
	Env->bAutoWeather = false;
	Env->bFreezeTime = false;
	PlaceNow = EDinoPlace::Lake;
	PlaceHunter(EDinoPlace::Camp, 0.f);
	if (HunterPtr.IsValid()) HunterPtr->SetBody(EDinoBody::Away);
	if (UDinoPopulationSubsystem* Pop = GetWorld()->GetSubsystem<UDinoPopulationSubsystem>())
	{
		Pop->Clear();
		Pop->Populate(P.Seed);
	}
	if (CameraActor->StartPath(DinoGame::FindFile(TEXT("Menu"), TEXT("paths")), ViewFrame(EDinoPlace::Lake))) UseCamera(true);
	ShowPanel(EDinoPanel::Main);
}

void UDinoDirector::Roll()
{
	if (Rolling) return;
	LoadProgress = 1.f;
	Rolling = true;
	SceneT = 0.f;
	if (UDinoPopulationSubsystem* Pop = UDinoPopulationSubsystem::Get(this)) Pop->HoldForCapture(false);
	if (UDinoEventSubsystem* Ev = UDinoEventSubsystem::Get(this); Ev && !bRecorderOwnsExit) Ev->StartClock();
	FadeGoal = 0.f;
	FadeSpeed = 1.2f;
	if (FlowNow == EDinoFlow::Scene) FadeNow = 0.f;
	if (P.Scene == EDinoScene::Showcase && Model)
	{
		Model->bHoldTestClock = false;
		if (CameraActor) CameraActor->HoldShowcase(false);
	}
	OnRoll.Broadcast();
	UE_LOG(LogDino, Display, TEXT("roll (%.1f s after the start)"), FPlatformTime::Seconds() - LoadStart);
	if (P.Scene == EDinoScene::Showcase && P.bRifle && HunterPtr.IsValid()) HunterPtr->Rifle->PlayShowcase();
	if (P.Scene == EDinoScene::Timelapse)
	{
		UDinoEnvSubsystem* Env = UDinoEnvSubsystem::Get(this);
		if (P.TimelapseMode.Equals(TEXT("Seasons"), ESearchCase::IgnoreCase))
		{
			Env->bFreezeTime = true;
			Env->BlendSeason(Env->S.SeasonPos + 4.f, LapseLen);
		}
		else Env->FastForward(Env->S.Hour, Env->CurrentWeather(), Env->S.Season(), LapseLen);
	}
	if (P.bHUD && P.Scene == EDinoScene::Camp && P.EventName.Equals(TEXT("RestMenu"), ESearchCase::IgnoreCase)) ShowPanel(EDinoPanel::Rest);
	if (P.bHUD && P.Scene == EDinoScene::Camp && P.EventName.Equals(TEXT("Journal"), ESearchCase::IgnoreCase))
	{
		if (UDinoJournal* J = UDinoJournal::Get(this)) J->Open(P.Species == EDinoSpecies::None ? 0 : (int32)P.Species);
	}
	if (P.Scene == EDinoScene::Camp && P.EventName.Equals(TEXT("Rest"), ESearchCase::IgnoreCase))
	{
		// -Event=Rest [-RestHour= -RestWeather= -RestSeason=] : the rest at the fire as the player sees it.
		const FDinoEnvState& S = UDinoEnvSubsystem::State(this);
		float Hr = FMath::Fmod(S.Hour + 11.f, 24.f);
		EDinoWeather We = EDinoWeather::Clear;
		EDinoSeason Se = S.Season();
		FString V;
		FParse::Value(FCommandLine::Get(), TEXT("-RestHour="), Hr);
		if (FParse::Value(FCommandLine::Get(), TEXT("-RestWeather="), V)) Dino::Parse(V, We);
		if (FParse::Value(FCommandLine::Get(), TEXT("-RestSeason="), V)) Dino::Parse(V, Se);
		StartRest(Hr, We, Se);
	}
}

// ---------------------------------------------------------------- frame

void UDinoDirector::PlaceForRecorder()
{
	if (bPrepared) return;
	FindHunter();
	if (!HunterPtr.IsValid()) { UE_LOG(LogDino, Error, TEXT("The recorder wants the scene, but there is no hunter yet")); return; }
	bPrepared = true;
	PrepareScene();
	LoadFrames = 0;
}

void UDinoDirector::FindHunter()
{
	if (!HunterPtr.IsValid())
	{
		if (APlayerController* PC = GetWorld()->GetFirstPlayerController())
		{
			HunterPtr = Cast<ADinoHunterCharacter>(PC->GetPawn());
			if (ADinoHunterCharacter* H = HunterPtr.Get())
			{
				H->OnUse.AddUObject(this, &UDinoDirector::HandleUse);
				H->OnDied.AddUObject(this, &UDinoDirector::HandleDeath);
				H->OnShotFired.AddUObject(this, &UDinoDirector::HandleShot);
			}
		}
	}
}

void UDinoDirector::Tick(float Dt)
{
	Super::Tick(Dt);
	FindHunter();
	// Fades run on real frames, also while the game is paused.
	if (FadeNow != FadeGoal)
	{
		FadeNow = FMath::FInterpConstantTo(FadeNow, FadeGoal, FMath::Min(Dt, 0.05f), FadeSpeed);
		if (FadeNow >= 1.f && AtBlack) { TFunction<void()> F = MoveTemp(AtBlack); AtBlack = nullptr; F(); }
	}
	if (BannerLeft > 0.f) { BannerLeft -= Dt; if (BannerLeft <= 0.f) BannerText.Empty(); }
	if (FlowNow == EDinoFlow::Loading || !Rolling) { TickLoading(Dt); TickSnap(Dt); return; }
	if (GetWorld()->IsPaused()) { TickSnap(Dt); return; }
	if (bFrameStats)
	{
		const double Now = FPlatformTime::Seconds();
		if (LastFrameWall>0. && SceneT>=.75f)
		{
			FrameMillis.Add(float((Now-LastFrameWall)*1000.));
			const float G = FPlatformTime::ToMilliseconds(GGameThreadTime), Rt = FPlatformTime::ToMilliseconds(GRenderThreadTime), Gp = FPlatformTime::ToMilliseconds(RHIGetGPUFrameCycles());
			PartMillis += FVector(G, Rt, Gp);
			LateMillis += FrameMillis.Last() > 22.f ? FVector4(G, Rt, Gp, 1.) : FVector4(0., 0., 0., 0.);
			if (FrameMillis.Last() > 50.f) UE_LOG(LogDino, Display, TEXT("Hitch %.0f ms at %.2f s (game %.0f, render %.0f, card %.0f)"), FrameMillis.Last(), SceneT, G, Rt, Gp);
		}
		LastFrameWall=Now;
	}
	SceneT += Dt;
	StageFlash();
	// Nobody turns the page for the autoplayer.
	BookT = PanelNow == EDinoPanel::Journal && HunterPtr.IsValid() && HunterPtr->Auto ? BookT + Dt : 0.f;
	if (BookT > 7.f) if (UDinoJournal* J = UDinoJournal::Get(this)) J->Close();
	TickRest(Dt);
	TickTrophy(Dt);
	if (FlowNow == EDinoFlow::Scene || (FlowNow == EDinoFlow::Menu && !SnapDir.IsEmpty() && P.Seconds > 0.f)) TickScene(Dt);
	TickCameras(Dt);
	TickSnap(Dt);
}

/**
 * StormShadow: weather is part of the conditions. For the first minute and a half the heart of the storm stands beyond the opening
 * in front of the hunter: its bolts strike there at irregular intervals of their own, whatever the animal is doing.
 */
void UDinoDirector::StageFlash()
{
	if (SceneT < NextFlash || SceneT > 90.f || !HunterPtr.IsValid() || !P.EventName.Equals(TEXT("StormShadow"), ESearchCase::IgnoreCase)) return;
	UDinoEnvSubsystem* Env = UDinoEnvSubsystem::Get(this);
	if (!Env) return;
	FRandomStream R(P.Seed * 419 + StagedFlash * 37 + 5);
	R.FRand();
	++StagedFlash;
	// Often a second stroke follows in the same channel.
	const bool bAgain = StagedFlash % 3 == 1;
	NextFlash = SceneT + (bAgain ? R.FRandRange(.9f, 1.6f) : R.FRandRange(3.4f, 6.8f));
	const FVector Eye = HunterPtr->Feet() + FVector(0, 0, 165);
	FVector Mid = Eye + FRotator(0.f, HunterYaw, 0.f).Vector() * 3000.0;
	if (Stage.Sight.Num())
	{
		Mid = FVector::ZeroVector;
		for (const FVector& V : Stage.Sight) Mid += V;
		Mid /= Stage.Sight.Num();
	}
	const FVector To = (Mid - Eye).GetSafeNormal2D().RotateAngleAxis(R.FRandRange(-13.f, 13.f), FVector::UpVector);
	Env->TriggerLightning(Eye + To * R.FRandRange(120000.f, 190000.f), R.FRandRange(.85f, 1.f));
}

void UDinoDirector::TickLoading(float Dt)
{
	if (!HunterPtr.IsValid()) return;
	++LoadFrames;
	const double Waited = FPlatformTime::Seconds() - LoadStart;
	if (bRecorderOwnsExit)
	{
		if (bPrepared && !bScouted && P.Camera==EDinoCamera::Scope && LoadFrames>=12 && WorldReady())
			ScoutObservation();
		// During warm-up, let the scatter cells and the posed head settle.
		if (bPrepared && LoadFrames==30 && P.Scene==EDinoScene::Showcase && Model && CameraActor)
			CameraActor->ReframeShowcase();
		return;
	}
	if (!bPrepared)
	{
		// Parts of the reserve start in the first frames.
		if (LoadFrames < 4) return;
		bPrepared = true;
		if (P.IsCaptureRun()) PrepareScene();
		else PrepareMenu();
		return;
	}
#if WITH_EDITOR
	if (LoadFrames == 8 || LoadFrames == 30)
	{
		FAssetCompilingManager::Get().FinishAllCompilation();
		if (GShaderCompilingManager) GShaderCompilingManager->FinishAllCompilation();
	}
#endif
	ReadyFrames = WorldReady() ? ReadyFrames + 1 : 0;
	if (LoadFrames == 5 || LoadFrames % 300 == 0)
	{
		const UDinoReserveSubsystem* R = GetWorld()->GetSubsystem<UDinoReserveSubsystem>();
		UE_LOG(LogDino, Display, TEXT("Warmup %.1f s, parts %s, async %d, PSO %u, stable frames %d"),
			Waited, !R || R->IsReady() ? TEXT("ready") : TEXT("pending"), GetNumAsyncPackages(), FShaderPipelineCache::NumPrecompilesRemaining(), ReadyFrames);
	}
	if (ReadyFrames == 6 && !SnapDir.IsEmpty() && FParse::Param(FCommandLine::Get(), TEXT("LoadSnap")))
		FScreenshotRequest::RequestScreenshot(SnapDir / TEXT("loading.png"), true, false);
	if (ReadyFrames == 5)
	{
		ScoutObservation();
		if (P.Scene==EDinoScene::Showcase && Model && CameraActor) CameraActor->ReframeShowcase();
		IStreamingManager::Get().StreamAllResources(3.f);
	}
	const int32 Need = P.IsCaptureRun() ? 45 : 20;
	const uint32 Remaining = FShaderPipelineCache::NumPrecompilesRemaining();
	PeakPrecompiles = FMath::Max(PeakPrecompiles, Remaining);
	const UDinoReserveSubsystem* Reserve = GetWorld()->GetSubsystem<UDinoReserveSubsystem>();
	const float Terrain = (!Reserve || Reserve->IsReady()) ? 0.23f : 0.07f;
	const float Pipeline = 0.55f * (1.f - float(Remaining) / PeakPrecompiles);
	const float Stable = 0.22f * FMath::Clamp(float(ReadyFrames) / Need, 0.f, 1.f);
	LoadProgress = FMath::Max(LoadProgress, Terrain + Pipeline + Stable);
	if (ReadyFrames < Need && Waited < 180.0) return;
	if (ReadyFrames < Need) UE_LOG(LogDino, Error, TEXT("The world was not ready after %.0f s"), Waited);
	if (!bEnded) { bEnded = true; OnSceneReady.Broadcast(); }
	if (!bHoldRoll) { bEnded = false; Roll(); }
}

/** Speed since the last report: -FrameStats at the end of a scene, or the line "stats name" of -Play. */
void UDinoDirector::FrameReport(const FString& Name)
{
	if (!bFrameStats || FrameMillis.IsEmpty()) return;
	FrameMillis.Sort();
	const int32 N = FrameMillis.Num();
	double Ms = 0.;
	int32 Hitches = 0;
	for (float F : FrameMillis) { Ms += F; Hitches += F > 50.f; }
	auto Percentile = [&](float Pct) { return FrameMillis[FMath::RoundToInt32((N-1)*Pct)]; };
	UE_LOG(LogDino, Display, TEXT("Performance %s parts: game %.1f ms, render thread %.1f ms, card %.1f ms; in the %d frames over 22 ms: %.1f, %.1f, %.1f"), *Name, PartMillis.X / N, PartMillis.Y / N, PartMillis.Z / N,
		(int32)LateMillis.W, LateMillis.X / FMath::Max(1., LateMillis.W), LateMillis.Y / FMath::Max(1., LateMillis.W), LateMillis.Z / FMath::Max(1., LateMillis.W));
	UE_LOG(LogDino, Display, TEXT("Performance %s: %d frames in %.2f s, %.1f FPS, median %.2f ms, p95 %.2f ms, p99 %.2f ms, max %.2f ms, %d over 50 ms, fixed step %d, recording %d"),
		*Name, N, Ms*.001, 1000.*N/FMath::Max(Ms, .01), Percentile(.5f), Percentile(.95f), Percentile(.99f), FrameMillis.Last(), Hitches, FApp::UseFixedTimeStep(), P.IsRecording());
	FrameMillis.Reset();
	PartMillis = FVector::ZeroVector;
	LateMillis = FVector4(0., 0., 0., 0.);
	LastFrameWall = 0.;
}

void UDinoDirector::TickScene(float Dt)
{
	if (P.Scene == EDinoScene::Showcase) TickShowcase(Dt);
	if (P.Scene == EDinoScene::Timelapse) TickTimelapse(Dt);
	const float Limit = P.Seconds;
	if (Limit > 0.f && SceneT >= Limit && !bEnded)
	{
		bEnded = true;
		OnSceneEnd.Broadcast();
		FrameReport(TEXT("scene"));
		UE_LOG(LogDino, Display, TEXT("scene end after %.2f s"), SceneT);
		if (!bRecorderOwnsExit) Quit();
	}
}

void UDinoDirector::NextAct()
{
	const TArray<FShowStep> L = ShowSteps(P.Species);
	ActIndex = (ActIndex + 1) % L.Num();
	const FShowStep& S = L[ActIndex];
	ActT = 0.f;
	ActLen = S.Seconds;
	ADinoAnimal* A = Model;
	if (!A) return;
	// Side changes from act to act; related acts glide, others cut.
	const float Sd = (ActIndex & 2) ? -1.f : 1.f;
	const bool bRear = S.Act == EDinoAct::RearUp;
	const bool bDrink = S.Act == EDinoAct::Drink;
	const bool bCutNow = !Rolling || ActIndex == 0 || S.Part != 0 || L[ActIndex-1].Part != 0 || ActIndex % 3 == 0 || bRear || S.Act == EDinoAct::Alert;
	// In the demonstration reel a hard cut separates the travelling shot from
	// the feeding and water shots. Never move a wild animal or interrupt a test.
	const bool bReturn = S.Act == EDinoAct::Eat || S.Act == EDinoAct::Graze ||
		(ActIndex>0 && L[ActIndex-1].Act == EDinoAct::Drink);
	if (bCutNow && A->bPuppet && !A->IsDead() && A->Test.IsEmpty())
	{
		if (bDrink && bShowWater) A->TeleportBody(ShowShore,ShowDrinkYaw);
		else if (bReturn || (ActIndex == 0 && Rolling)) A->TeleportBody(ShowOpen,ShowStationYaw);
	}
	if (!A->Test.IsEmpty())
	{
		// Follow the test in one uninterrupted broadside shot, including the
		// entire settling phase. Do not cut to the demonstration's next pose.
		float TestSide = -82.f;
		FParse::Value(FCommandLine::Get(),TEXT("-TestSide="),TestSide);
		CameraActor->StartShowcase(A, TestSide, 1.15f, .52f, 0, .45f, 43.f, true, 16.f, false);
		return;
	}
	const bool bCrest = A->Species == EDinoSpecies::Parasaurolophus;
	const bool bRaptor = A->Species==EDinoSpecies::Deinonychus;
	const float Angle = bRaptor && ActIndex==0 ? -86.f : bRaptor && S.Act==EDinoAct::LookAround ? -52.f :
		bRaptor && S.Act==EDinoAct::Threat ? -23.f :
		A->Species==EDinoSpecies::Pachycephalosaurus && ActIndex==0 && PlaceNow==EDinoPlace::AspenSlope ? -91.f :
		bCrest && ActIndex==0 ? 98.f : bCrest && S.Act==EDinoAct::LookAround ? 67.f :
		bCrest && S.Act==EDinoAct::Alert ? 72.f : bRear ? 94.f : S.Az * Sd;
	CameraActor->StartShowcase(A, Angle, S.Dist, S.Height, S.Part, S.Drift * Sd, S.Fov, bCutNow, S.Seconds, bRear);
	UE_LOG(LogDino, Display, TEXT("showcase %.2f act %s %.1f m/s"), SceneT, ActName(S.Act), S.Speed);
	if (UDinoEventSubsystem* Ev = UDinoEventSubsystem::Get(this)) Ev->Log(TEXT("showcase"), A->Species, DinoGame::Feet(A), ActName(S.Act), S.Speed);
}

void UDinoDirector::TickShowcase(float Dt)
{
	ADinoAnimal* A = Model;
	if (!A || !A->Test.IsEmpty()) return;
	const TArray<FShowStep> L = ShowSteps(P.Species);
	const FShowStep& S = L[FMath::Max(0, ActIndex)];
	ActT += Dt;
	FDinoMotionCommand& C = A->Command;
	const FVector F = DinoGame::Forward(A);
	if (S.Speed > 0.f)
	{
		const FVector OnRoute = FRotator(0.f,ShowHeading,0.f).Vector();
		const FVector Here = DinoGame::Feet(A);
		const FDinoWorldMap& Map = FDinoWorldMap::Get();
		const float H = DinoGame::HipHeight(A);
		const float Lcm = DinoGame::Length(A);
		float Top = -1.e9f;
		FVector Dir = OnRoute;
		for (float Offset : {0.f, -20.f, 20.f, -41.f, 41.f, -65.f, 65.f})
		{
			const FVector Candidate = F.RotateAngleAxis(Offset,FVector::UpVector);
			float Score = 2.f*FVector::DotProduct(Candidate,OnRoute) - .009f*FMath::Abs(Offset);
			for (int32 K=1; K<=4; ++K)
			{
				const FVector Q = Here + Candidate*(Lcm*.29f + K*FMath::Max(S.Speed*49.f,Lcm*.24f));
				TArray<const FDinoTrunk*,TInlineAllocator<64>> Obs;
				Map.QueryTrunks(FVector2D(Q),.16f*Lcm,Obs);
				bool bClash=false;
				for (const FDinoTrunk* O : Obs) bClash |= O->HeightCm > .2f*H;
				Score -= (bClash ? 3.2f : 0.f)/K + FMath::Min(2.f, Map.WaterDepth(Q.X,Q.Y)/H*2.9f);
			}
			if (Score > Top) { Top=Score; Dir=Candidate; }
		}
		C.MoveDir = Dir;
		C.SpeedMS = S.Speed;
	}
	else { C.MoveDir = FVector::ZeroVector; C.SpeedMS = 0.f; }
	C.Urgency = S.Speed > 5.f ? 0.8f : 0.3f;
	C.Act = ActT > 0.4f ? S.Act : EDinoAct::None;
	C.ActStrength = S.Strength;
	C.ActTarget = DinoGame::Head(A) + F * DinoGame::Length(A) * 0.25f - FVector(0, 0, DinoGame::HipHeight(A) * 0.3f);
	if (S.Act==EDinoAct::Eat)
	{
		// The prop-free demonstration samples a fixed height above the ground.
		// Using the moving muzzle as a target would pull the chin through it.
		const FVector Q = DinoGame::Feet(A) + F*(.32f*DinoGame::Length(A));
		C.ActTarget = FVector(Q.X,Q.Y,DinoGame::Ground(Q.X,Q.Y) + .18f*DinoGame::HipHeight(A));
	}
	const bool bEyes = S.Act == EDinoAct::Alert || S.Act == EDinoAct::Threat;
	C.LookAt = CameraActor->GetActorLocation();
	C.LookWeight = bEyes ? 0.9f : S.Act == EDinoAct::None && S.Speed <= 0.f ? 0.35f * FMath::Clamp(FMath::Sin(ActT * 1.1f), 0.f, 1.f) : 0.f;
	C.Tension = bEyes || S.Act == EDinoAct::Attack ? 0.9f : 0.15f;
	C.HeadRaise = S.Act == EDinoAct::Alert ? 0.7f : 0.f;
	const bool bDone = A->Motion().bActDone && S.Act != EDinoAct::None && ActT > 2.0f;
	if (ActT >= ActLen || (bDone && ActT > 0.6f * ActLen)) NextAct();
}

void UDinoDirector::TickTimelapse(float Dt)
{
	UDinoEnvSubsystem* Env = UDinoEnvSubsystem::Get(this);
	FDinoEnvState& S = Env->S;
	const float U = FMath::Clamp(SceneT / FMath::Max(1.f, LapseLen), 0.f, 1.f);
	if (Env->bFreezeTime)
	{
		// A year in half a minute: snow and ice must follow the season, not the clock of the weather.
		const float Pos = FMath::Fmod(S.SeasonPos, 4.f);
		const float Win = FMath::SmoothStep(2.55f, 2.95f, Pos) * (1.f - FMath::SmoothStep(3.35f, 3.8f, Pos));
		S.SnowCover = FMath::FInterpTo(S.SnowCover, 0.9f * Win, Dt, 2.5f);
		S.Ice = FMath::FInterpTo(S.Ice, 0.75f * Win, Dt, 1.8f);
		if (P.Weather == EDinoWeather::None)
		{
			const int32 Now = FMath::FloorToInt(Pos * 2.f);
			if (Now != LapseStage)
			{
				LapseStage = Now;
				static const EDinoWeather Year[] = { EDinoWeather::Clear, EDinoWeather::Rain, EDinoWeather::Clear, EDinoWeather::Clear, EDinoWeather::Clear, EDinoWeather::Snow, EDinoWeather::Clear, EDinoWeather::Fog };
				Env->BlendWeather(Year[Now & 7], LapseLen / 14.f);
			}
		}
	}
	else if (P.Weather == EDinoWeather::None)
	{
		// One day with its own story: mist before sunrise, a clear morning, a shower in the afternoon, clear night.
		static const struct { float At; EDinoWeather W; float Len; } Day[] = { { 0.02f, EDinoWeather::Fog, 0.08f }, { 0.13f, EDinoWeather::Clear, 0.12f }, { 0.46f, EDinoWeather::Rain, 0.10f }, { 0.60f, EDinoWeather::Clear, 0.10f }, { 2.f, EDinoWeather::Clear, 1.f } };
		if (LapseStage < 4 && U >= Day[LapseStage].At) { Env->BlendWeather(Day[LapseStage].W, Day[LapseStage].Len * LapseLen); ++LapseStage; }
	}
}

// ---------------------------------------------------------------- cameras

ADinoAnimal* UDinoDirector::PickSubject() const
{
	const FVector From = HunterPtr.IsValid() && HunterPtr->BodyState() != EDinoBody::Away ? HunterPtr->Feet() : HunterStart;
	return DinoGame::Nearest(GetWorld(), From, P.Species, false);
}

void UDinoDirector::TickCameras(float Dt)
{
	if (!bOutsideView) StreamThroughScope(HunterPtr.Get());
	APlayerController* PC = GetWorld()->GetFirstPlayerController();
	if (bBulletView)
	{
		const FDinoShotRecord* S = DinoGame::Shot(this, BulletShot);
		if (Slowed.Num() && (!S || !S->bFlying)) RestoreFlight();
		if (CameraActor->BulletDone()) EndBullet();
	}
	else if (!bTrophyView && FlowNow == EDinoFlow::Scene && (P.Camera == EDinoCamera::Follow || P.Camera == EDinoCamera::Orbit) && P.Scene != EDinoScene::Timelapse && P.Scene != EDinoScene::Showcase)
	{
		const EDinoShot Want = P.Camera == EDinoCamera::Follow ? EDinoShot::Follow : EDinoShot::Orbit;
		if (CameraActor->Current() != Want || !CameraActor->Target())
		{
			if (ADinoAnimal* A = PickSubject())
			{
				if (Want == EDinoShot::Follow) CameraActor->StartFollow(A);
				else CameraActor->StartOrbit(A);
				UseCamera(true);
			}
		}
	}
	if (CameraActor && CameraActor->TakeCut() && bOutsideView && PC && PC->PlayerCameraManager) PC->PlayerCameraManager->SetGameCameraCutThisFrame();
}

void UDinoDirector::HandleShot(uint32 Id)
{
	const UDinoBallisticsSubsystem* B = UDinoBallisticsSubsystem::Get(this);
	const FDinoShotRecord* S = B ? DinoGame::Shot(this, Id) : nullptr;
	const bool bForced = P.Camera == EDinoCamera::Bullet;
	if (!S || bBulletView || (!bForced && (!UDinoGameSettings::Get()->bBulletCamera || P.Camera != EDinoCamera::Player || FlowNow != EDinoFlow::Play))) return;
	// Look along the way the bullet is going to fly.
	const float Speed = S->Velocity.Size() > 1.0 ? (float)S->Velocity.Size() * 0.01f : 820.f;
	ADinoAnimal* Victim = nullptr;
	float HitM = 0.f;
	FVector A = S->Muzzle;
	for (float D = 10.f; D <= 420.f && B->TraceAnimals; D += 10.f)
	{
		const FVector C = B->Predict(S->Muzzle, S->Dir, Speed, S->DragK, D);
		FDinoBulletHit H;
		if (B->TraceAnimals(A, C, Speed, 3000.f, H)) { Victim = Cast<ADinoAnimal>(H.Animal.Get()); HitM = D; break; }
		if (C.Z < DinoGame::Ground(C.X, C.Y)) break;
		A = C;
	}
	const double Now = GetWorld()->GetTimeSeconds();
	if (bForced ? HitM > 0.f && HitM < 20.f : (!Victim || HitM < 110.f || Now - LastBulletView < 240.0 || Rng.FRand() > 0.45f)) return;
	if (!bForced && !Victim) return;
	LastBulletView = Now;
	bBulletView = true;
	BulletShot = Id;
	const float FlightM = HitM > 0.f ? HitM : 140.f;
	const float Seconds = FMath::Clamp(1.1f + FlightM * 0.008f, 1.4f, 3.2f);
	// Only the flight is slow. The animals share the same slow time, otherwise they would walk out of the bullet's way.
	const float K = FMath::Clamp(FlightM / Speed / Seconds, 0.02f, 1.f);
	UDinoBallisticsSubsystem* Bm = UDinoBallisticsSubsystem::Get(this);
	Bm->FlightTimeScale = K;
	TArray<ADinoAnimal*> L;
	DinoGame::Animals(GetWorld(), L);
	Slowed.Reset();
	for (ADinoAnimal* X : L) { X->CustomTimeDilation = K; Slowed.Add(X); }
	CameraActor->StartBullet(Id, Victim);
	UseCamera(true);
	if (UDinoEventSubsystem* Ev = UDinoEventSubsystem::Get(this)) Ev->Log(TEXT("bullet_camera"), Victim ? Victim->Species : EDinoSpecies::None, S->Muzzle, FString(), FlightM);
}

void UDinoDirector::RestoreFlight()
{
	if (UDinoBallisticsSubsystem* B = UDinoBallisticsSubsystem::Get(this)) B->FlightTimeScale = 1.f;
	for (const TWeakObjectPtr<ADinoAnimal>& X : Slowed) if (X.IsValid()) X->CustomTimeDilation = 1.f;
	Slowed.Reset();
}

void UDinoDirector::EndBullet()
{
	RestoreFlight();
	if (!bBulletView) return;
	bBulletView = false;
	CameraActor->Stop();
	UseCamera(false);
}

// ---------------------------------------------------------------- camp

bool UDinoDirector::CampSpots(const FVector& Near, FVector& Fire, FVector& Book)
{
	const FDinoWorldMap& M = FDinoWorldMap::Get();
	const FVector C = M.IsLoaded() ? M.PlaceCenter(EDinoPlace::Camp) : FVector::ZeroVector;
	if (!M.IsLoaded() && !DinoStandIn::Active()) return false;
	if (FVector::DistSquared2D(C, Near) > FMath::Square(3500.0)) return false;
	const double Now = FPlatformTime::Seconds();
	if (Now - CampScan > 3.0 && !(bFireFound && bBookFound))
	{
		CampScan = Now;
		for (TActorIterator<AActor> It(GetWorld()); It; ++It)
		{
			if (It->ActorHasTag(TEXT("CampFire"))) { FirePos = It->GetActorLocation(); bFireFound = true; }
			if (It->ActorHasTag(TEXT("CampJournal"))) { BookPos = It->GetActorLocation(); bBookFound = true; }
			for (UActorComponent* X : It->GetComponents())
			{
				const USceneComponent* S = Cast<USceneComponent>(X);
				if (!S || !S->ComponentTags.Num()) continue;
				if (S->ComponentHasTag(TEXT("CampFire"))) { FirePos = S->Bounds.Origin; bFireFound = true; }
				if (S->ComponentHasTag(TEXT("CampJournal"))) { BookPos = S->Bounds.Origin; bBookFound = true; }
			}
		}
		if (!bFireFound) FirePos = C;
		if (!bBookFound) BookPos = FVector(1e9);
	}
	Fire = FirePos;
	Book = BookPos;
	return true;
}

void UDinoDirector::SitByFire(bool bChoices)
{
	ADinoHunterCharacter* H = HunterPtr.Get();
	if (!H) return;
	FVector Fire, Book;
	const FTransform V = ViewFrame(EDinoPlace::Camp);
	if (!CampSpots(V.GetLocation(), Fire, Book)) Fire = V.GetLocation() + V.GetRotation().GetForwardVector() * 260.0;
	Fire.Z = DinoGame::Ground(Fire.X, Fire.Y);
	// Behind the fire as seen from the lake: the flames in the lower third, the water and the peaks above them.
	const FVector Lake = FRotator(0.f, V.Rotator().Yaw, 0.f).Vector();
	const FVector Seat = Fire - Lake * (bChoices ? 322.0 : 296.0) + FVector(-Lake.Y, Lake.X, 0) * 9.0;
	H->SitAt(Seat, Fire + Lake * 1500.0 - FVector(0, 0, bChoices ? 246 : 72), bChoices ? 55.f : 92.f);
}

void UDinoDirector::StartRest(float Hour, EDinoWeather We, EDinoSeason Se)
{
	ShowPanel(EDinoPanel::None);
	UDinoEnvSubsystem* Env = UDinoEnvSubsystem::Get(this);
	SitByFire();
	bResting = true;
	RestT = 0.f;
	float Hours = FMath::Fmod(Hour - Env->S.Hour + 48.f, 24.f);
	if (Hours < 0.05f) Hours += 24.f;
	const bool bSeason = Se != Env->S.Season();
	RestLen = FMath::Clamp(5.f + Hours * 0.5f + (bSeason ? 5.f : 0.f), 7.f, 18.f);
	Env->FastForward(Hour, We, Se, RestLen);
	if (UDinoEventSubsystem* Ev = UDinoEventSubsystem::Get(this)) Ev->Log(TEXT("rest"), EDinoSpecies::None, FirePos, FString::Printf(TEXT("%s %s %s"), *DinoGame::ClockText(Hour), Dino::ToString(We), Dino::ToString(Se)), RestLen);
	if (UDinoAudioSubsystem* Au = GetWorld()->GetSubsystem<UDinoAudioSubsystem>()) Au->Play2D(TEXT("fire_log"), 0.7f);
}

void UDinoDirector::TickRest(float Dt)
{
	if (!bResting) return;
	RestT += Dt;
	const UDinoEnvSubsystem* Env = UDinoEnvSubsystem::Get(this);
	if (RestT < RestLen + 0.6f || Env->IsFastForwarding()) return;
	bResting = false;
	if (FlowNow != EDinoFlow::Play) return;
	if (HunterPtr.IsValid()) HunterPtr->Rifle->Restock();
	if (LivesThroughRest(GetWorld()->GetSubsystem<UDinoPopulationSubsystem>()))
	{
		if (ADinoHunterCharacter* H = HunterPtr.Get())
		{
			H->Revive();
			H->ShowNote(FString::Printf(TEXT("%s. %s."), *DinoGame::ClockText(Env->S.Hour), *DinoGame::NameRu(Env->S.Season())), 4.f);
		}
		if (UDinoJournal* J = UDinoJournal::Get(this)) J->Write();
		return;
	}
	// The eyes close for a moment; in that moment the herds take the places that belong to the new hour.
	FadeGoal = 1.f;
	FadeSpeed = 2.2f;
	AtBlack = [this]()
	{
		if (UDinoPopulationSubsystem* Pop = GetWorld()->GetSubsystem<UDinoPopulationSubsystem>()) { Pop->Clear(); Pop->Populate(Rng.RandRange(1, 1 << 30)); }
		if (ADinoHunterCharacter* H = HunterPtr.Get())
		{
			H->Revive();
			const FDinoEnvState& S = UDinoEnvSubsystem::State(this);
			H->ShowNote(FString::Printf(TEXT("%s. %s."), *DinoGame::ClockText(S.Hour), *DinoGame::NameRu(S.Season())), 4.f);
		}
		if (UDinoJournal* J = UDinoJournal::Get(this)) J->Write();
		FadeGoal = 0.f;
		FadeSpeed = 1.1f;
	};
}

void UDinoDirector::HandleDeath()
{
	FadeNow = FadeGoal = 1.f;
	UDinoEnvSubsystem* Env = UDinoEnvSubsystem::Get(this);
	EndBullet();
	if (P.Camera != EDinoCamera::Player && FlowNow == EDinoFlow::Scene) { if (HunterPtr.IsValid()) HunterPtr->SetBody(EDinoBody::Away); FadeNow = FadeGoal = 0.f; return; }
	// The hunter comes to himself in the camp on the next morning.
	const EDinoSeason Se = Env->S.Season();
	static const float Morning[] = { 7.0f, 6.2f, 8.2f, 9.2f };
	const int32 Day = Env->S.Day + (Env->S.Hour > Morning[(int32)Se] ? 1 : 0);
	const float Wind = Env->S.WindDirDeg;
	Env->SetNow(Morning[(int32)Se], Se == EDinoSeason::Winter ? EDinoWeather::Snow : EDinoWeather::Fog, Se, Rng.RandRange(1, 1 << 20));
	Env->S.WindDirDeg = Wind;
	Env->S.Day = Day;
	if (UDinoPopulationSubsystem* Pop = GetWorld()->GetSubsystem<UDinoPopulationSubsystem>()) { Pop->Clear(); Pop->Populate(Rng.RandRange(1, 1 << 30)); }
	if (ADinoHunterCharacter* H = HunterPtr.Get())
	{
		H->Revive();
		H->Auto = nullptr;
		SitByFire();
		if (FlowNow == EDinoFlow::Play) H->SetBody(EDinoBody::Free);
		H->Rifle->Restock();
		H->ShowNote(H->LastAttacker() == EDinoSpecies::None ? FString(DINO_LABEL(TEXT("Вы очнулись в лагере."), TEXT("You woke up at camp."))) : DINO_MESSAGE(TEXT("Вы очнулись в лагере.\nВас сбил с ног %s."), TEXT("You woke up at camp.\nA %s knocked you down."), *DinoGame::Lower(DinoGame::NameRu(H->LastAttacker()))), 7.f);
	}
	if (UDinoEventSubsystem* Ev = UDinoEventSubsystem::Get(this)) Ev->Log(TEXT("wake_up"), EDinoSpecies::None, HunterPtr.IsValid() ? HunterPtr->Feet() : FVector::ZeroVector);
	if (UDinoJournal* J = UDinoJournal::Get(this)) J->Write();
	FadeGoal = 0.f;
	FadeSpeed = 0.35f;
}

// ---------------------------------------------------------------- trophy

void UDinoDirector::HandleUse(const FDinoUse& Use)
{
	ADinoHunterCharacter* H = HunterPtr.Get();
	if (!H) return;
	if (bTrophyView) { TrophyT = -1.f; return; }
	switch (Use.Kind)
	{
	case FDinoUse::Fire: SitByFire(true); ShowPanel(EDinoPanel::Rest); break;
	case FDinoUse::Book: KeyJournal(); break;
	case FDinoUse::Animal:
		if (ADinoAnimal* A = Use.Beast.Get())
		{
			FDinoKill* K = H->FindKill(A);
			if (!K || !K->Hits) { H->ShowNote(DINO_LABEL(TEXT("Этот зверь погиб не от вашей пули."), TEXT("This animal was not killed by your shot.")), 4.f); return; }
			bTrophyView = true;
			TrophyT = 0.f;
			TrophyAnimal = A;
			H->SetBody(EDinoBody::Inspecting);
			CameraActor->StartTrophy(A, H->Eye());
			UseCamera(true, 2.4f);
			CameraActor->TakeCut();
			if (UDinoEventSubsystem* Ev = UDinoEventSubsystem::Get(this)) Ev->Log(TEXT("trophy"), A->Species, DinoGame::Feet(A), FString(), A->Traits.TrophyScore);
		}
		break;
	default: break;
	}
}

ADinoAnimal* UDinoDirector::InspectedAnimal() const
{
	return bTrophyView ? TrophyAnimal.Get() : nullptr;
}

void UDinoDirector::TickTrophy(float Dt)
{
	if (!bTrophyView) return;
	if (TrophyT >= 0.f) TrophyT += Dt;
	const bool bAuto = HunterPtr.IsValid() && HunterPtr->Auto != nullptr;
	// The player leaves with E; the autoplayer looks for a while.
	if (TrophyT >= 0.f && !(bAuto && TrophyT > 9.f) && TrophyAnimal.IsValid()) return;
	bTrophyView = false;
	CameraActor->Stop();
	UseCamera(false, 1.6f);
	ADinoHunterCharacter* H = HunterPtr.Get();
	if (!H) return;
	H->SetBody(EDinoBody::Free);
	ADinoAnimal* A = TrophyAnimal.Get();
	FDinoKill* K = A ? H->FindKill(A) : nullptr;
	UDinoJournal* J = UDinoJournal::Get(this);
	if (!K || !J) return;
	K->bInspected = true;
	const FDinoTrophy T = J->Describe(*A, *K);
	UE_LOG(LogDino, Display, TEXT("Inspection %s: %s, %.1f m, profile (%.3f %.3f %.3f) to (%.3f %.3f %.3f)"),
		Dino::ToString(T.Species), *T.PathText(), T.DistanceM, T.Entry.X,T.Entry.Y,T.Entry.Z,T.Exit.X,T.Exit.Y,T.Exit.Z);
	const bool bNew = J->Add(T);
	if (bNew && P.bHUD) J->Open((int32)T.Species);
	else H->ShowNote(DINO_MESSAGE(TEXT("%s, %.0f кг. В журнале есть трофей лучше."), TEXT("%s, %.0f kg. Your best entry still stands."), *DinoGame::NameRu(T.Species), T.WeightKg), 5.f);
}

void UDinoDirector::HandleEntry(EDinoSpecies S)
{
	UDinoJournal* J = UDinoJournal::Get(this);
	if (UDinoEventSubsystem* Ev = UDinoEventSubsystem::Get(this)) Ev->Log(TEXT("journal"), S, FVector::ZeroVector, J->Entry(S).Grade(), J->Entry(S).Score);
	if (J->IsComplete() && !J->Save->bWon)
	{
		J->Save->bWon = true;
		J->Write();
		BannerText = DINO_LABEL(TEXT("Журнал заполнен. Все семь трофеев добыты."), TEXT("Journal complete. All seven trophies collected."));
		BannerLeft = 12.f;
		if (UDinoEventSubsystem* Ev = UDinoEventSubsystem::Get(this)) Ev->Log(TEXT("victory"), EDinoSpecies::None, FVector::ZeroVector);
	}
}

// ---------------------------------------------------------------- menus

void UDinoDirector::ShowPanel(EDinoPanel New)
{
	if (New == PanelNow) return;
	if (New == EDinoPanel::Settings || New == EDinoPanel::Keys) PanelBefore = PanelNow;
	PanelNow = New;
	const bool bPauses = FlowNow == EDinoFlow::Play && New != EDinoPanel::None && New != EDinoPanel::Rest;
	UGameplayStatics::SetGamePaused(GetWorld(), bPauses);
	if (Root) Root->Build(New);
	if (ADinoPlayerController* PC = Cast<ADinoPlayerController>(GetWorld()->GetFirstPlayerController())) PC->SetPanelMode(New != EDinoPanel::None, Root ? Root->FirstChoice() : TSharedPtr<SWidget>());
}

void UDinoDirector::PanelBack()
{
	switch (PanelNow)
	{
	case EDinoPanel::Settings:
	case EDinoPanel::Keys:
		UDinoGameSettings::Get()->Store();
		ShowPanel(PanelBefore);
		break;
	case EDinoPanel::Pause: ShowPanel(EDinoPanel::None); break;
	case EDinoPanel::Rest:
		ShowPanel(EDinoPanel::None);
		if (ADinoHunterCharacter* H = HunterPtr.Get(); H && H->BodyState() == EDinoBody::Resting)
		{
			H->SetBody(EDinoBody::Free);
			if (H->Stance() == EDinoStance::Crouch) H->InputCrouch();
		}
		break;
	case EDinoPanel::Journal: if (UDinoJournal* J = UDinoJournal::Get(this)) J->Close(); break;
	default: break;
	}
}

void UDinoDirector::KeyMenu()
{
	if (FlowNow == EDinoFlow::Scene) { Quit(); return; }
	if (FlowNow != EDinoFlow::Play || bResting || FadeGoal > 0.f) return;
	if (bTrophyView) { TrophyT = -1.f; return; }
	if (bBulletView) { EndBullet(); return; }
	if (PanelNow == EDinoPanel::None) ShowPanel(EDinoPanel::Pause);
	else PanelBack();
}

void UDinoDirector::KeyJournal()
{
	UDinoJournal* J = UDinoJournal::Get(this);
	if (!J || FlowNow == EDinoFlow::Menu || bResting || bBulletView || bTrophyView || FadeGoal > 0.f) return;
	if (J->IsOpen()) J->Close();
	else J->Open();
}

void UDinoDirector::HandleBook()
{
	const UDinoJournal* J = UDinoJournal::Get(this);
	if (J->IsOpen() == (PanelNow == EDinoPanel::Journal)) { if (Root) Root->PageTurned(); if (J->IsOpen()) if (UDinoAudioSubsystem* Au = GetWorld()->GetSubsystem<UDinoAudioSubsystem>()) Au->Play2D(TEXT("page_turn"), 0.7f); return; }
	ShowPanel(J->IsOpen() ? EDinoPanel::Journal : EDinoPanel::None);
	if (UDinoAudioSubsystem* Au = GetWorld()->GetSubsystem<UDinoAudioSubsystem>()) Au->Play2D(J->IsOpen() ? TEXT("book_open") : TEXT("book_close"), 0.7f);
}

void UDinoDirector::KeyHints() { bHintsShown = !bHintsShown; }

void UDinoDirector::StartNewGame()
{
	if (UDinoJournal* J = UDinoJournal::Get(this)) J->Reset();
	StartPlay(true);
}

void UDinoDirector::ContinueGame() { StartPlay(false); }

void UDinoDirector::StartPlay(bool bNew)
{
	ShowPanel(EDinoPanel::None);
	FadeGoal = 1.f;
	FadeSpeed = 1.6f;
	AtBlack = [this, bNew]()
	{
		FlowNow = EDinoFlow::Play;
		UDinoJournal* J = UDinoJournal::Get(this);
		UDinoSave* S = J ? J->Save.Get() : nullptr;
		UDinoEnvSubsystem* Env = UDinoEnvSubsystem::Get(this);
		if (S && bNew) { S->Seed = Rng.RandRange(1, 1 << 30); S->Hour = 6.5f; S->SeasonPos = 0.f; S->Day = 1; S->Weather = EDinoWeather::Clear; }
		const EDinoSeason Se = S ? (EDinoSeason)(FMath::RoundToInt(S->SeasonPos) & 3) : EDinoSeason::Spring;
		Env->SetNow(S ? S->Hour : 6.5f, S ? S->Weather : EDinoWeather::Clear, Se, S ? S->Seed : 1);
		Env->S.Day = S ? S->Day : 1;
		Env->bAutoWeather = true;
		ADinoHunterCharacter* H = HunterPtr.Get();
		H->Revive();
		PlaceNow = EDinoPlace::Camp;
		PlaceHunter(EDinoPlace::Camp, 0.f);
		// The first step forward must not end at the table: a little aside when furniture stands in the way.
		{
			const FVector At = H->Feet();
			const float Yaw = H->Look().Yaw, Pitch = H->Look().Pitch;
			const FVector Aside = FRotator(0.f, Yaw - 90.f, 0.f).Vector();
			for (const float Off : { 0.f, 30.f, -30.f, 60.f, -60.f, 90.f, -90.f, 120.f, -120.f, 160.f, -160.f, 200.f })
			{
				if (!H->WayFree(At + Aside * Off, Yaw, 3.f)) continue;
				if (Off != 0.f) H->Place(At + Aside * Off, Yaw, Pitch);
				UE_LOG(LogDino, Display, TEXT("start in the camp %.0f cm aside"), Off);
				break;
			}
		}
		FillValley(S, bNew);
		H->Rifle->Restock();
		CameraActor->Stop();
		UseCamera(false);
		if (J) J->Write();
		bHintsShown = false;
		if (UDinoGuide* Guide = UDinoGuide::Get(this)) Guide->Begin(bNew);
		FadeGoal = 0.f;
		FadeSpeed = 0.7f;
		SceneT = 0.f;
		if (UDinoEventSubsystem* Ev = UDinoEventSubsystem::Get(this)) Ev->StartClock();
		UE_LOG(LogDino, Display, TEXT("play: %s game, hour %.2f, day %d, season %s, trophies %d"), bNew ? TEXT("new") : TEXT("saved"), Env->S.Hour, Env->S.Day, Dino::ToString(Se), J ? J->NumTaken() : 0);
	};
}

/**
 * Who lives where. A new hunter starts on a morning when a peaceful herd feeds within a few minutes of the camp and no big
 * predator is near: the seed of the reserve is chosen so, nobody is put in front of him.
 */
void UDinoDirector::FillValley(UDinoSave* S, bool bNew)
{
	UDinoPopulationSubsystem* Pop = GetWorld()->GetSubsystem<UDinoPopulationSubsystem>();
	ADinoHunterCharacter* H = HunterPtr.Get();
	if (!Pop || !H) return;
	const int32 Tries = bNew ? 9 : 1;
	for (int32 i = 0; i < Tries; ++i)
	{
		Pop->Clear();
		Pop->Populate(S ? S->Seed + S->Day : 1);
		float Herd = 1e9f, Teeth = 1e9f;
		for (const ADinoAnimal* A : Pop->Animals())
		{
			if (!A) continue;
			const float D = (float)FVector::Dist2D(A->GetActorLocation(), H->Feet()) * 0.01f;
			if (A->Species == EDinoSpecies::TRex || A->Species == EDinoSpecies::Deinonychus) Teeth = FMath::Min(Teeth, D);
			else if (D < Herd)
			{
				// The herd on the other bank does not count: he should reach it with dry feet.
				const FVector To = A->GetActorLocation(), From = H->Feet();
				int32 Wet = 0;
				for (int32 k = 1; k < 20; ++k) Wet += FDinoWorldMap::Get().WaterDepth(FMath::Lerp(From.X, To.X, k / 20.0), FMath::Lerp(From.Y, To.Y, k / 20.0)) > 70.f;
				if (Wet < 3) Herd = D;
			}
		}
		UE_LOG(LogDino, Display, TEXT("valley %d: herd at %.0f m, predator at %.0f m"), S ? S->Seed : 1, Herd, Teeth);
		if (!bNew || (Herd > 110.f && Herd < 300.f && Teeth > (i < 5 ? 380.f : 260.f))) return;
		if (i == Tries - 1) break;
		if (S) S->Seed = Rng.RandRange(1, 1 << 30);
	}
}

void UDinoDirector::ToMainMenu()
{
	if (UDinoJournal* J = UDinoJournal::Get(this)) J->Write();
	ShowPanel(EDinoPanel::None);
	bHintsShown = false;
	FadeGoal = 1.f;
	FadeSpeed = 1.8f;
	if (UDinoGuide* Guide = UDinoGuide::Get(this)) Guide->Stop();
	AtBlack = [this]() { PrepareMenu(); FadeGoal = 0.f; FadeSpeed = 0.9f; };
}

void UDinoDirector::Quit()
{
	if (FlowNow == EDinoFlow::Play) if (UDinoJournal* J = UDinoJournal::Get(this)) J->Write();
	FPlatformMisc::RequestExitWithStatus(false, 0);
}

// ---------------------------------------------------------------- test pictures

void UDinoDirector::TickSnap(float Dt)
{
	if (SnapDir.IsEmpty() || !Rolling) return;
	if (SceneT < SnapNext && !GetWorld()->IsPaused()) return;
	if (GetWorld()->IsPaused()) { SceneT += 1.f / 60.f; if (SceneT < SnapNext) return; }
	SnapNext += SnapEvery;
	const FString F = SnapDir / FString::Printf(TEXT("%03d_%05.1f.png"), SnapIndex++, SceneT);
	IFileManager::Get().Delete(*F, false, true, true);
	FScreenshotRequest::RequestScreenshot(F, true, false);
}
