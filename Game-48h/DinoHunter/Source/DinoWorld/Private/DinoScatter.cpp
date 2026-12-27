#include "DinoScatter.h"
#include "DinoEnv.h"
#include "DinoReserve.h"
#include "DinoTrees.h"
#include "DinoWorldMap.h"
#include "Async/Async.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Dom/JsonObject.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "HAL/IConsoleManager.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

namespace DinoScatter
{
	constexpr double Cell = 3600.;
	constexpr double GroveCell = 16000.;
	constexpr int32 Habitats = 6;
	struct FTree
	{
		UObject* Mesh = nullptr;
		UObject* Snow = nullptr;
		UStaticMesh* Occ = nullptr;
		UStaticMesh* Distant = nullptr;
		USkeletalMesh* Bare = nullptr;
		UStaticMesh* DistantBare = nullptr;
		int32 Cull = 0;
	};
	struct FGrove
	{
		int32 Id = INDEX_NONE;
		FDinoTreeTile Tile;
		UPrimitiveComponent* Far = nullptr;
		UPrimitiveComponent* Close = nullptr;
		bool bBare = false;
		float WinterPoint = .18f;
		UPrimitiveComponent* Shadow = nullptr;
		UPrimitiveComponent* Snow = nullptr;
	};
	struct FPlant
	{
		// All values are plain data so that planting can run off the game thread.
		FName Name;
		float D[Habitats]{};
		float Min = .8f, Max = 1.2f, Tilt = .2f, Slope = 1.f, WetLo = 0.f, WetHi = 1.f, Width = 60.f;
		int32 Cull = 8000, Wpo = 2500;
		bool bShadow = true, bShore = false, bReed = false, bLitter = false, bFlower = false, bAspen = false;
		bool bFern = false, bShrub = false, bSmallStone = false, bGravel = false, bEvergreen = false;
		int32 Summer = INDEX_NONE, Winter = INDEX_NONE;
		// Old forest: which neighbourhood the plant looks for (EGuild), instances per 100 m2, height in cm.
		uint8 Guild = 0;
		float Forest = 0.f, High = 50.f;
		// Open country: EOpen; its densities are the habitat weights D. bLean: turned into the prevailing wind.
		uint8 Open = 0;
		bool bLean = false, bFar = false, bWinterOnly = false;
	};
	enum EOpen : uint8 { OpenNone, OpenTall, OpenLeafy, OpenDry, OpenLow, OpenTurf, OpenUmbel, OpenLupine, OpenHerb, OpenWillow, OpenBracken, OpenSedge, OpenCobble, OpenBed };
	enum EGuild : uint8 { GuildNone, GuildFern, GuildLady, GuildThicket, GuildLow, GuildSorrel, GuildMoss, GuildGrass, GuildLitter, GuildCrozier, GuildStone, GuildRoot, GuildWood };

	/** A hand-made group of plants (WorldData/beds.json, written by Assets/trees/reserve.py) or a place that must stay open. */
	struct FBedSpot { double X, Y, R; float Size; int32 Count; float Yaw; bool bYaw; };
	struct FOpen { double X, Y, R; float High; };
	struct FForestData
	{
		int32 Res = 0;
		TArray<uint8> Trail;                     // metres to the middle of the nearest trail / 8 * 255, 1 m grid
		TMap<FName,TArray<FBedSpot>> Beds;
		TArray<FOpen> Open;
		/** Metres; 0.65 is the edge of the tread. */
		float Tread(double X, double Y) const
		{
			if (Res < 2) return 8.f;
			const double Half = .5*(Res-1);
			const double U = FMath::Clamp(X*.01+Half,0.,Res-1.001), V = FMath::Clamp(Y*.01+Half,0.,Res-1.001);
			const int32 I = (int32)U, J = (int32)V;
			const float A = (float)(U-I), B = (float)(V-J);
			const uint8* P = Trail.GetData()+(int64)J*Res+I;
			return FMath::Lerp(FMath::Lerp((float)P[0],(float)P[1],A),FMath::Lerp((float)P[Res],(float)P[Res+1],A),B)*(8.f/255.f);
		}
		/** False where a plant of this height would stand in a kept opening. */
		bool Allowed(double X, double Y, float High) const
		{
			for (const FOpen& O : Open)
				if (High > O.High && FMath::Square(X-O.X)+FMath::Square(Y-O.Y) < O.R*O.R) return false;
			return true;
		}
	};

	/** What a plant of the old forest finds at one point. */
	struct FSpot { float Tread, Bank, Solid, SolidR, Big, BigR; };
	float Blob(double X, double Y, double Metres, int32 Seed)
	{
		return FMath::PerlinNoise2D(FVector2D(X,Y)/(Metres*100.)+FVector2D(Seed*17.31,Seed*9.77));
	}
	/** Smooth step from 0 at A to 1 at B; falls when A > B (FMath::SmoothStep does not). */
	float Rise(float A, float B, float X) { return A<B ? FMath::SmoothStep(A,B,X) : 1.f-FMath::SmoothStep(B,A,X); }
	/** Preference 0..3 around a mean of about 1, so that the forest floor falls into fern beds, moss, thickets and bare litter. */
	float Prefer(const FPlant& P, double X, double Y, const FSpot& S)
	{
		const float Half = P.Width*.005f;                                          // m
		const float Bed = Rise(-.16f,.20f,Blob(X,Y,9.,1)+.45f*Blob(X,Y,3.1,2));    // fern beds
		const float Thick = Rise(.06f,.30f,Blob(X,Y,17.,3)+.30f*Blob(X,Y,5.,4));   // thickets, with open lanes between them: animals must be seen
		const float Foot = S.BigR>0.f ? FMath::Exp(-FMath::Square((S.Big-.7f)/1.1f)) : 0.f;    // ring around an old tree
		const float Shelter = S.SolidR>0.f ? FMath::Exp(-FMath::Square((S.Solid-.35f)/.7f)) : 0.f;   // around logs and boulders
		const float Stream = FMath::Clamp(1.f-S.Bank/140.f,0.f,1.f);
		// The tread stays open; big plants stand back but may lean over its edge.
		const float Off = Rise(.52f+.42f*Half,.80f+.50f*Half,S.Tread);
		const float Verge = FMath::Exp(-FMath::Square((S.Tread-1.15f)/.55f));
		switch (P.Guild)
		{
		case GuildFern: return Off*(.05f+2.0f*Bed*(.55f+.45f*Rise(-.2f,.1f,Blob(X,Y,2.2,13)))+1.8f*Foot+1.0f*Shelter+.9f*FMath::Exp(-FMath::Square((S.Tread-1.9f)/.8f)))*(1.f-.5f*Thick);
		case GuildLady: return Off*(.15f+.7f*Bed+2.4f*Stream+.6f*Shelter+.5f*Verge);
		case GuildThicket: return Rise(.75f+.30f*Half,1.35f+.36f*Half,S.Tread)*(.04f+3.0f*Thick)*(1.f-.55f*Foot)*(1.f-.4f*Bed);
		case GuildLow: return Off*(.30f+1.1f*Rise(-.1f,.25f,Blob(X,Y,6.,5))+.8f*Verge+.5f*Shelter);
		case GuildSorrel: return Rise(.62f,.98f,S.Tread)*2.6f*Rise(.02f,.20f,Blob(X,Y,4.2,6)+.35f*Blob(X,Y,1.4,7)+.12f*Verge+.14f*Foot);
		case GuildMoss: return Rise(.60f,.95f,S.Tread)*(.15f+1.5f*Rise(.0f,.22f,Blob(X,Y,3.6,8)+.12f*Foot)+1.7f*Foot+1.3f*Shelter+.7f*Stream);
		case GuildGrass: return Rise(.55f,.80f,S.Tread)*(.10f+2.1f*Verge*Rise(-.25f,.12f,Blob(X,Y,3.3,9))+2.2f*Stream*Rise(-.1f,.2f,Blob(X,Y,2.6,10)));
		case GuildLitter: return .35f+.65f*Rise(.4f,1.f,S.Tread)+.5f*Foot;
		case GuildCrozier: return Off*(.05f+1.4f*Bed*Rise(.0f,.25f,Blob(X,Y,2.7,11))+1.2f*Foot+.8f*Verge);
		case GuildStone: return .35f+1.6f*FMath::Exp(-FMath::Square((S.Tread-.75f)/.5f))+3.5f*Stream;
		case GuildRoot: return S.BigR>0.f && S.Big>.5f && S.Big<3.6f ? (S.Tread<1.0f ? 5.5f : 1.1f) : (S.Tread<.9f ? .25f : 0.f);
		case GuildWood: return Rise(.35f,.95f,S.Tread)*(.55f+.8f*Shelter+.6f*Bed);
		default: return 0.f;
		}
	}
	constexpr float PreferMost = 3.2f;

	/** The same for meadows, banks, bars and the aspen slope. Bank: cm above the water, Wood: closeness of crowns 0..1. */
	float PreferOpen(const FPlant& P, double X, double Y, const FSpot& S, bool bGravel, float Wood)
	{
		const float Off = Rise(.55f,1.35f,S.Tread);
		const float Verge = FMath::Exp(-FMath::Square((S.Tread-1.05f)/.65f));
		const float Kind = Blob(X,Y,23.,21)+.45f*Blob(X,Y,7.,22);          // which grass rules here
		const float Shelter = S.SolidR>0.f ? FMath::Exp(-FMath::Square((S.Solid-.4f)/.8f)) : 0.f;
		const float Soil = bGravel ? .05f : 1.f;
		const float High = Rise(12.f,55.f,S.Bank);
		switch (P.Open)
		{
		case OpenTall: return Off*Soil*High*(.45f+1.1f*Rise(-.18f,.12f,Kind))*(1.f-.5f*Wood);
		case OpenLeafy: return Off*Soil*High*(.60f+.8f*Rise(.10f,-.15f,Kind)+.4f*Shelter);
		case OpenDry: return Off*(bGravel ? .16f : 1.f)*High*(.25f+1.5f*Rise(-.05f,.20f,Blob(X,Y,31.,23)+.4f*Blob(X,Y,9.,24)))*(1.f-.6f*Wood);
		case OpenLow: return Rise(.50f,1.0f,S.Tread)*Soil*Rise(4.f,22.f,S.Bank)*(.6f+.7f*Rise(.05f,-.2f,Kind)+.5f*Verge);
		case OpenTurf: return Rise(.38f,.70f,S.Tread)*Soil*Rise(2.f,9.f,S.Bank)*(.20f+2.1f*Verge+1.6f*Rise(90.f,25.f,S.Bank)+.4f*Shelter);
		case OpenUmbel: return Off*Soil*High*3.1f*Rise(.10f,.26f,Blob(X,Y,12.,25)+.35f*Blob(X,Y,3.5,26));
		case OpenLupine: return Off*Soil*High*3.2f*Rise(.12f,.24f,Blob(X,Y,17.,27)+.45f*Blob(X,Y,4.3,28));
		case OpenHerb: return Rise(.6f,1.f,S.Tread)*Soil*Rise(4.f,30.f,S.Bank)*(.15f+2.4f*Rise(.0f,.22f,Blob(X,Y,8.,29)+.4f*Blob(X,Y,2.4,30)+.1f*Verge));
		case OpenWillow: return Rise(1.2f,2.4f,S.Tread)*Rise(8.f,30.f,S.Bank)*Rise(330.f,150.f,S.Bank)*3.2f*Rise(.05f,.20f,Blob(X,Y,24.,31)+.45f*Blob(X,Y,7.,32))*(1.f-.7f*Wood);
		case OpenBracken: return Off*Soil*High*(.05f+2.6f*Rise(.08f,.26f,Blob(X,Y,13.,33)+.35f*Blob(X,Y,3.6,34))+1.1f*Shelter+.5f*Wood);
		case OpenSedge: return Off*(bGravel ? .35f : 1.f)*Rise(-9.f,0.f,S.Bank)*(.12f+2.9f*Rise(75.f,22.f,S.Bank)*Rise(-.12f,.12f,Blob(X,Y,5.,35)));
		case OpenCobble: return bGravel ? .35f+2.6f*Rise(-.08f,.22f,Blob(X,Y,9.,36)+.5f*Blob(X,Y,2.6,37)) : (S.Bank<45.f ? .5f : .03f)+.5f*Verge;
		case OpenBed: return bGravel ? 3.f*Rise(-.20f,.10f,Blob(X,Y,13.,41)+.4f*Blob(X,Y,3.7,42)) : (S.Bank<22.f ? .9f : 0.f);
		default: return 0.f;
		}
	}
	/** Grass is combed by the wind that blows most: to the right when one looks at the peaks. */
	float Combed(double X, double Y, float Dice) { return 90.f+48.f*Blob(X,Y,34.,38)+(Dice-.5f)*62.f; }

	static TAutoConsoleVariable<float> CVarQuality(TEXT("dino.scatter.Quality"),1.f,
		TEXT("Density of the forest floor and reach of small plants. 1 in play, 1.6 for -Record, -Snap and -Shots (set at start unless given)."));

	/** The furniture of DinoCamp.cpp: metres from the fire toward the peaks and to the right. */
	bool CampAllows(const FPlant& P, double Dx, double Dy, float Dice)
	{
		const double R = FMath::Sqrt(Dx*Dx+Dy*Dy);
		if (R < 1.05) return false;
		const double Tent = FMath::Max(FMath::Abs((Dx-1.9)*.86+(Dy+3.74)*-.51)/1.75,FMath::Abs((Dx-1.9)*.51+(Dy+3.74)*.86)/1.75);
		if (Tent < 1.) return false;
		const bool bLow = P.Open==OpenTurf || P.High < 24.f;
		const double Court = FMath::Square((Dx+2.2)/5.2)+FMath::Square(Dy/3.6);
		if (!bLow && (Court < 1.1 || Tent < 1.35)) return false;
		if (P.High > 60.f && Dx > -1. && Dx < 14. && FMath::Abs(Dy) < 3.2+.34*Dx) return false;      // the lake stays in sight
		// Feet have worn the grass around the fire, in front of the log and on the way to the table.
		const double Along = FMath::Clamp(Dx,-5.6,0.), Worn = FMath::Abs(Dy-.10*Along)-.12*FMath::Sin(Dx*2.1);
		const float Bare = FMath::Max(Rise(1.85f,1.2f,(float)R),Dx<0. && Dx>-6.2 ? .75f*Rise(.62f,.18f,(float)Worn) : 0.f);
		return Dice > Bare*.93f;
	}

	struct FBatch
	{
		int32 Id = 0;
		TArray<FTransform> Transforms;
		TArray<float> Colors;
	};
	struct FChunk
	{
		FIntPoint Key;
		bool bFar = false;
		TArray<FBatch> Batch;
	};
	struct FPiece
	{
		int32 Id;
		UInstancedStaticMeshComponent* Component;
	};
	struct FTile
	{
		TArray<FPiece> Draw;
		TArray<FBox> Crowns;
		int32 Count = 0;
		bool bFar = false;
	};

	FVector2D Center(const FIntPoint& P) { return FVector2D(P.X+.5,P.Y+.5)*Cell; }
	FQuat Rotation(float Yaw, float Tilt, const FVector3f& N)
	{
		return FDinoWorldMap::GroveRotation(Yaw, Tilt, N);
	}

	// Indexed by grove.json. For small plants, mix the forest, clearing and shore continuously in 6 m patches.
	struct FPatch
	{
		float Mix[Habitats]{};
		float Activity = 0;
		float Canopy = 0;
		float Moisture = 0;
		float Variation = 0;
		float Forest = 0;       // closed conifer forest with its own floor
		bool bGravel = false;
		void At(const FDinoWorldMap& W, double X, double Y)
		{
			if (!W.InsidePlayable(X,Y,-5500.f)) return;
			const float Z = W.Height(X,Y);
			const float Bank = Z-W.Water(X,Y);
			if (Bank < -110.f) return;
			const float Water = FMath::Clamp(1.f-Bank/220.f,0.f,1.f);
			const float Trail = W.Trail(X,Y);
			const float Under = W.Undergrowth(X,Y);
			const float Lake = W.Habitat(EDinoPlace::Lake,X,Y);
			const float River = W.Habitat(EDinoPlace::River,X,Y);
			const float Aspen = W.Habitat(EDinoPlace::AspenSlope,X,Y);
			const float Old = W.Habitat(EDinoPlace::OldForest,X,Y);
			const float Meadows = W.Habitat(EDinoPlace::Meadow,X,Y);
			Canopy = W.Canopy(X,Y);
			Variation = FMath::PerlinNoise2D(FVector2D(X,Y)*.00096);
			bGravel = W.Surface(X,Y) == EDinoSurface::Gravel;
			const float Fr = FMath::Clamp(.2f*Old+1.12f*Canopy-.6f*Aspen,0.f,1.f);
			const float Shore = FMath::Max(Water,FMath::Max(.72f*Lake,.68f*River));
			const float Edge = FMath::Clamp(Trail*1.25f+Canopy*(1.f-Canopy)*.86f,0.f,1.f);
			Mix[0] = Fr * (1.f-.5f*Shore);
			Mix[1] = Edge;
			Mix[2] = FMath::Max(Meadows,1.f-1.6f*Canopy)*(1.f-Shore)*(1.f-.85f*Aspen);
			Mix[3] = Aspen*(1.f-.5f*Shore);
			Mix[4] = Lake >= River ? Shore : 0.f;
			Mix[5] = River > Lake ? Shore : 0.f;
			Forest = FMath::SmoothStep(.10f,.55f,.75f*Old+1.15f*Canopy-1.2f*Aspen-.12f)*(1.f-.8f*FMath::Clamp(Lake*Water*2.f,0.f,1.f));
			float Total = 0.f;
			for (float F : Mix) Total += F;
			for (float& F : Mix) F /= FMath::Max(1.f, Total);
			Activity = FMath::Clamp(.57f+.85f*Under+.18f*Variation,.35f,1.42f);
			Moisture = FMath::Clamp(.19f+.32f*Canopy+.15f*Under+.54f*Water+.14f*Variation,0.f,1.f);
			if (bGravel) Activity *= .26f;
		}
	};

	/** bFar: a cell beyond the grass, only large shrubs. */
	FChunk Plant(const TArray<FPlant>& Catalog, const FForestData& Wild, const FIntPoint Key, float Density, float Quality, bool bFar)
	{
		const FDinoWorldMap& W = FDinoWorldMap::Get();
		const double Left = Key.X*Cell, Bottom = Key.Y*Cell;
		const FVector Fire = W.PlaceCenter(EDinoPlace::Camp);
		const bool bNearCamp = Fire.X >= Left-1650. && Fire.X <= Left+Cell+1650. && Fire.Y >= Bottom-1150. && Fire.Y <= Bottom+Cell+1150.;
		FChunk Out;
		Out.Key = Key;
		Out.bFar = bFar;
		constexpr int32 Count = 6;
		constexpr double Step = Cell / Count;
		constexpr float Area = (float)(Step * Step / 1000000.);
		FPatch Field[Count*Count];
		for (int32 J = 0; J < Count; ++J)
		for (int32 I = 0; I < Count; ++I)
			Field[J*Count+I].At(W, Left+(I+.5)*Step, Bottom+(J+.5)*Step);
		// Everything solid of this cell and a margin: ferns gather around old trees, nothing grows inside of them.
		TArray<const FDinoTrunk*, TInlineAllocator<64>> Solid;
		W.QueryTrunks(FVector2D(Left+.5*Cell,Bottom+.5*Cell),Cell*.75f+450.f,Solid);
		for (int32 Id = 0; Id < Catalog.Num(); ++Id)
		{
			const FPlant& P = Catalog[Id];
			if (bFar && !P.bFar) continue;
			FBatch Batch;
			Batch.Id = Id;
			FRandomStream R((uint32)Key.X*1597334677U ^ (uint32)Key.Y*3812015801U ^ (uint32)(Id+108)*2246822519U);
			for (int32 J=0; J<Count; ++J)
			for (int32 I=0; I<Count; ++I)
			{
				const FPatch& Site = Field[J*Count+I];
				if (Site.Activity <= 0.f || P.Open != OpenNone) continue;
				float Expected = 0.f;
				for (int K=0; K<Habitats; ++K) Expected += P.D[K]*Site.Mix[K];
				Expected *= Area * Density * Site.Activity * (1.f-Site.Forest);
				if (P.bGravel) Expected = Area*Density*(Site.bGravel ? 92.f : 0.f);
				if (P.bReed) Expected *= .70f;
				if (P.bFern) Expected *= 1.85f+.75f*Site.Canopy;
				if (P.bFlower) Expected *= 1.6f;
				if (P.Name==TEXT("SM_MeadowGrass_A") || P.Name==TEXT("SM_MeadowGrass_B")) Expected *= 1.31f;
				if (Site.Moisture+.16f<P.WetLo || Site.Moisture-.16f>P.WetHi) Expected *= .09f;
				const int32 N = FMath::FloorToInt(Expected+R.FRand());
				if (N<=0) continue;
				const double X0 = Left+I*Step, Y0 = Bottom+J*Step;
				const float Phase = R.FRand();
				const double Cx = X0+Step*R.FRand(), Cy = Y0+Step*R.FRand();
				for (int32 K=0; K<N; ++K)
				{
					double X = X0+R.FRand()*Step, Y = Y0+R.FRand()*Step;
					if (K > 0 && (P.bFern || P.bFlower || P.bShrub || P.bShore) && R.FRand() < .72f)
					{
						const double D = FMath::Sqrt(R.FRand())*FMath::Clamp(P.Width*1.6f,76.f,235.f);
						const double A = R.FRand()*UE_TWO_PI;
						X = Cx + D*FMath::Cos(A);
						Y = Cy + D*FMath::Sin(A);
						if (X<X0 || X>=X0+Step || Y<Y0 || Y>=Y0+Step) continue;
					}
					// Keep the narrow paths to named lookouts open at eye height.
					if (P.bShrub && P.Width>120.f)
					{
						bool bAcross=false;
						for (const auto& View:W.Viewpoints())
						{
							const FVector2D V(X-View.Pos.X,Y-View.Pos.Y);
							if (V.SizeSquared() > FMath::Square(850.)) continue;
							const FVector2D Fwd(View.Rot.Vector());
							const double Ahead=FVector2D::DotProduct(Fwd,V);
							if (Ahead > -90. && FMath::Abs(Fwd.X*V.Y-Fwd.Y*V.X) < 112.+.15*Ahead) { bAcross=true; break; }
						}
						if (bAcross) continue;
					}
					const float Path = W.Trail(X,Y);
					if (Path > .12f && !P.bLitter && !P.bSmallStone && R.FRand() < FMath::SmoothStep(.20f,.75f,Path)) continue;
					if (bNearCamp && !P.bLitter)
					{
						const double Dx = X-Fire.X, Dy = Y-Fire.Y;
						// Worn footpath, seat, table and the tent skirt. Keep moss at the edges.
						const double Court = FMath::Square((Dx+180.)/480.) + FMath::Square(Dy/324.);
						const double Tent = FMath::Square((Dx-254.)/253.) + FMath::Square((Dy+436.)/201.);
						const double Clearing = FMath::Min(Court,Tent);
						if (P.bSmallStone)
						{
							if (Clearing < .99 || Dx*Dx+Dy*Dy < 156.*156.) continue;
						}
						else if (Clearing < .50 || (Clearing < 1.24 && R.FRand() > FMath::SmoothStep(.72,1.24,Clearing))) continue;
						if ((P.bShrub || P.bReed) && (Clearing < 1.95 || (Dx > -30. && Dx < 1400. && FMath::Abs(Dy-.035*Dx) < 280.+.29*Dx))) continue;
					}
					const float H = W.Height(X,Y);
					const float Bank = H-W.Water(X,Y);
					if (P.bSmallStone && Path > .30f && Bank > 4.f) continue;
					if (P.bReed ? (Bank>24.f || Bank< -24.f) : (Bank < (P.bSmallStone ? -115.f : (P.bShrub ? 12.f : (P.bShore ? -3.f : 1.f))))) continue;
					if (!P.bLitter && !Wild.Allowed(X,Y,P.High)) continue;
					if (P.bReed && (W.Flow(X,Y).SizeSquared()>3800.f || (Bank<1.f && FMath::PerlinNoise2D(FVector2D(X,Y)*.0011)<.25))) continue;
					if (P.bGravel && W.Surface(X,Y)!=EDinoSurface::Gravel && Bank>0) continue;
					const FVector3f Nrm = W.Normal(X,Y,55.f);
					if (Nrm.Z*Nrm.Z*(1.f+P.Slope*P.Slope)<1.f) continue;
					const float Sz = R.FRandRange(P.Min,P.Max) * FMath::Clamp(1.f+Site.Variation*.16f-.4f*Path,.63f,1.25f);
					const float Sink = FMath::Min(10.f, (1.f-Nrm.Z)*P.Width*.3f) + (P.bSmallStone ? .8f : .2f);
					const float Turn = R.FRand();
					Batch.Transforms.Emplace(Rotation(P.bLean ? Combed(X,Y,Turn) : Turn*360.f, P.Tilt, Nrm), FVector(X,Y,H-Sink), FVector(Sz));
					Batch.Colors.Add(FMath::Clamp(.6f*Site.Variation+Phase-.5f+R.FRandRange(-.36f,.36f),-1.f,1.f));
					Batch.Colors.Add(FMath::Clamp(.34f-.42f*Site.Moisture+.16f*Phase+R.FRandRange(-.08f,.18f),0.f,.85f));
				}
			}
			// Meadows, banks, bars and the open aspen slope: closed grass of several kinds, drifts of flowers, thickets.
			if (P.Open != OpenNone)
			{
				FRandomStream F((uint32)Key.X*2246822519U ^ (uint32)Key.Y*2654435761U ^ (uint32)(Id+57)*3812015801U);
				for (int32 J=0; J<Count; ++J)
				for (int32 I=0; I<Count; ++I)
				{
					const FPatch& Site = Field[J*Count+I];
					if (Site.Activity<=0.f) continue;
					float Expected = 0.f;
					for (int32 K=0; K<Habitats; ++K) Expected += P.D[K]*Site.Mix[K];
					// Closed grass does not get thinner where the undergrowth mask is low, only the wide shrubs do.
					const float Lush = P.Open==OpenWillow || P.Open==OpenBracken ? FMath::Clamp(Site.Activity*1.3f,.5f,1.4f) : P.Open>=OpenCobble ? 1.f : 1.f+.12f*Site.Variation;
					// The yard of the camp is short grass, whatever the masks say.
					const bool bCourt = bNearCamp && P.Open==OpenTurf && FMath::Square(Left+(I+.5)*Step-Fire.X+200.)+FMath::Square(Bottom+(J+.5)*Step-Fire.Y) < FMath::Square(1500.);
					const float Most = (bCourt ? FMath::Max(Expected,62.f) : Expected*Lush*(1.f-Site.Forest))*Area*Density*(P.Open<=OpenTurf ? FMath::Min(1.35f,FMath::Sqrt(Quality)) : 1.f)*PreferMost;
					const int32 N = FMath::FloorToInt(Most+F.FRand());
					for (int32 K=0; K<N; ++K)
					{
						const double X = Left+(I+F.FRand())*Step, Y = Bottom+(J+F.FRand())*Step;
						const float Dice = F.FRand()*PreferMost, Size = F.FRand(), Turn = F.FRand(), Tone = F.FRandRange(-.4f,.4f), Old = F.FRand();
						const float H = W.Height(X,Y);
						FSpot S{Wild.Tread(X,Y),H-W.Water(X,Y),99.f,0.f,99.f,0.f};
						if (S.Bank < (P.Open>=OpenCobble ? -45.f : P.Open==OpenSedge ? -8.f : 2.f)) continue;
						const bool bGravel = W.Surface(X,Y)==EDinoSurface::Gravel;
						const bool bYard = bCourt && FMath::Square(X-Fire.X+200.)+FMath::Square(Y-Fire.Y) < FMath::Square(1050.);
						if (!bYard && Dice > PreferOpen(P,X,Y,S,bGravel,0.f)+1.2f) continue;     // most of the misses end here
						bool bInside=false;
						for (const FDinoTrunk* T : Solid)
						{
							const float Free = (float)FMath::Sqrt(FMath::Square(X-T->Base.X)+FMath::Square(Y-T->Base.Y))-T->RadiusCm;
							if (Free < (P.Open==OpenWillow ? 60.f : P.Open>=OpenCobble ? 4.f : P.Width*.10f)) { bInside=true; break; }
							if (T->Kind>=3 && T->RadiusCm>25.f && Free*.01f<S.Solid) { S.Solid=Free*.01f; S.SolidR=T->RadiusCm*.01f; }
						}
						if (bInside) continue;
						const float Wood = FMath::SmoothStep(.25f,.85f,Site.Canopy);
						if (Dice > (bYard ? 2.6f : PreferOpen(P,X,Y,S,bGravel,Wood))) continue;
						if (!Wild.Allowed(X,Y,P.High)) continue;
						if (bNearCamp && !CampAllows(P,(X-Fire.X)*.01,(Y-Fire.Y)*.01,Old)) continue;
						const FVector3f Nrm = W.Normal(X,Y,75.f);
						if (Nrm.Z*Nrm.Z*(1.f+P.Slope*P.Slope)<1.f) continue;
						float Sz = P.Open==OpenCobble ? FMath::Lerp(.35f,1.75f,FMath::Pow(Size,3.f)) : FMath::Lerp(P.Min,P.Max,Size);
						// Grass gets shorter toward the path and the water.
						if (P.Open<=OpenLow) Sz *= FMath::Min(FMath::Lerp(.58f,1.f,FMath::Clamp((S.Tread-.7f)/1.7f,0.f,1.f)),FMath::Lerp(.62f,1.f,FMath::Clamp((S.Bank-10.f)/70.f,0.f,1.f)));
						const float Sink = P.Open==OpenCobble ? 2.6f*Sz : FMath::Min(9.f,(1.f-Nrm.Z)*P.Width*.22f)+1.f;
						Batch.Transforms.Emplace(Rotation(P.bLean ? Combed(X,Y,Turn) : Turn*360.f,P.Tilt,Nrm),FVector(X,Y,H-Sink),FVector(Sz));
						Batch.Colors.Add(FMath::Clamp(.8f*Blob(X,Y,16.,39)+Tone,-1.f,1.f));
						Batch.Colors.Add(FMath::Clamp(.22f*Rise(-.05f,.3f,Blob(X,Y,27.,40))+.12f*Old,0.f,.5f));
					}
				}
			}
			// The floor of the closed forest: every plant looks for its own neighbourhood.
			if (P.Forest > 0.f && P.Guild != GuildNone)
			{
				FRandomStream F((uint32)Key.X*2654435761U ^ (uint32)Key.Y*1597334677U ^ (uint32)(Id+31)*3266489917U);
				for (int32 J=0; J<Count; ++J)
				for (int32 I=0; I<Count; ++I)
				{
					const FPatch& Site = Field[J*Count+I];
					if (Site.Forest<=.02f || Site.Activity<=0.f) continue;
					const float Most = P.Forest*Area*Density*Quality*Site.Forest*(.7f+.4f*Site.Activity)*PreferMost;
					const int32 N = FMath::FloorToInt(Most+F.FRand());
					for (int32 K=0; K<N; ++K)
					{
						const double X = Left+(I+F.FRand())*Step, Y = Bottom+(J+F.FRand())*Step;
						const float Dice = F.FRand()*PreferMost, Size = F.FRand(), Turn = F.FRand()*360.f, Tone = F.FRandRange(-.5f,.5f), Dry = F.FRand();
						FSpot S{Wild.Tread(X,Y),0.f,99.f,0.f,99.f,0.f};
						bool bInside=false;
						for (const FDinoTrunk* T : Solid)
						{
							const float Dist = (float)FMath::Sqrt(FMath::Square(X-T->Base.X)+FMath::Square(Y-T->Base.Y));
							const bool bOld = T->Kind==0 && T->RadiusCm>38.f;
							// The buttresses of an old tree reach about 1.7 radii at the ground.
							const float Body = T->Kind==0 ? T->RadiusCm*(bOld ? 1.55f : 1.1f) : T->RadiusCm*.92f;
							const float Free = Dist-Body;
							if (Free < (P.Guild==GuildMoss ? -12.f : P.Guild==GuildLitter ? 0.f : FMath::Min(26.f,P.Width*.13f))) { bInside=true; break; }
							if (bOld) { if (Free*.01f<S.Big) { S.Big=Free*.01f; S.BigR=T->RadiusCm*.01f; } }
							else if (T->Kind>=3 && T->RadiusCm>18.f && Free*.01f<S.Solid) { S.Solid=Free*.01f; S.SolidR=T->RadiusCm*.01f; }
						}
						if (bInside) continue;
						const float H = W.Height(X,Y);
						S.Bank = H-W.Water(X,Y);
						// Pale river stones never lie loose on the trodden path.
						if (P.Guild==GuildStone && S.Tread<.95f && S.Bank>4.f) continue;
						if (S.Bank < (P.Guild==GuildStone ? -30.f : P.Guild==GuildGrass || P.Guild==GuildLady ? 2.f : 9.f)) continue;
						if (Dice > Prefer(P,X,Y,S)) continue;
						if (!Wild.Allowed(X,Y,P.High)) continue;
						if (bNearCamp && P.Guild!=GuildLitter && (FMath::Square((X-Fire.X+180.)/560.)+FMath::Square((Y-Fire.Y)/420.)<1.5 || !CampAllows(P,(X-Fire.X)*.01,(Y-Fire.Y)*.01,Dry))) continue;
						const FVector3f Nrm = W.Normal(X,Y,55.f);
						if (Nrm.Z*Nrm.Z*(1.f+P.Slope*P.Slope)<1.f) continue;
						// Squared dice: many young plants, few large ones.
						float Sz = FMath::Lerp(P.Min*.88f,P.Max*1.12f,P.Guild==GuildFern ? .25f+.75f*Size : Size*Size*.6f+Size*.4f);
						if (S.Tread<1.5f && P.High>45.f) Sz *= FMath::Lerp(.62f,1.f,FMath::Clamp((S.Tread-.7f)/.8f,0.f,1.f));
						float Yaw = Turn;
						if (P.Guild==GuildRoot && S.Tread<1.1f)
						{
							// Roots cross the path: their long axis points across the tread.
							const float Dx=Wild.Tread(X+110.,Y)-Wild.Tread(X-110.,Y), Dy=Wild.Tread(X,Y+110.)-Wild.Tread(X,Y-110.);
							if (FMath::Abs(Dx)+FMath::Abs(Dy)>.1f) Yaw = FMath::RadiansToDegrees(FMath::Atan2(Dy,Dx))+(Turn-180.f)*.13f;
						}
						const float Sink = FMath::Min(10.f,(1.f-Nrm.Z)*P.Width*.3f)+(P.Guild==GuildStone ? 2.f+.05f*P.High*Sz : P.Guild==GuildMoss ? 2.2f : .4f)
							// the worn path lies below the landscape surface
							+(P.Guild!=GuildLitter ? 5.5f*(1.f-Rise(.45f,1.0f,S.Tread)) : 3.f*(1.f-Rise(.45f,.9f,S.Tread)));
						Batch.Transforms.Emplace(Rotation(Yaw,P.Guild==GuildRoot ? 1.f : P.Tilt,Nrm),FVector(X,Y,H-Sink),FVector(Sz));
						Batch.Colors.Add(FMath::Clamp(.55f*Blob(X,Y,11.,12)+Tone*.8f-.12f,-1.f,1.f));
						Batch.Colors.Add(P.Guild==GuildFern && Dry>.90f ? .5f : .10f*Dry);
					}
				}
			}
			if (const TArray<FBedSpot>* Spots = Wild.Beds.Find(P.Name))
			{
				for (int32 B=0; B<Spots->Num(); ++B)
				{
					const FBedSpot& Q = (*Spots)[B];
					if (Q.X+Q.R<Left || Q.X-Q.R>Left+Cell || Q.Y+Q.R<Bottom || Q.Y-Q.R>Bottom+Cell) continue;
					FRandomStream G(77003+B*977+Id*131);
					for (int32 K=0; K<Q.Count; ++K)
					{
						const double D = Q.R*FMath::Sqrt(G.FRand()), A = G.FRand()*UE_TWO_PI;
						const double X = Q.X+D*FMath::Cos(A), Y = Q.Y+D*FMath::Sin(A);
						const float Turn = G.FRand();
						const float Sz = Q.Size*(Q.Count>1 ? (P.Open==OpenCobble ? FMath::Lerp(.45f,1.7f,FMath::Pow(G.FRand(),2.6f)) : G.FRandRange(.80f,1.18f)) : 1.f), Yaw = Q.bYaw ? Q.Yaw : P.bLean ? Combed(X,Y,Turn) : Turn*360.f, Tone = G.FRandRange(-.4f,.4f);
						if (X<Left || X>=Left+Cell || Y<Bottom || Y>=Bottom+Cell) continue;
						Batch.Transforms.Emplace(Rotation(Yaw,P.Tilt,W.Normal(X,Y,50.f)),FVector(X,Y,(P.bReed ? FMath::Max(W.Height(X,Y),W.Water(X,Y)-52.f) : W.Height(X,Y))-(P.Guild==GuildMoss ? 2.4f : .6f)-5.5f*(1.f-Rise(.45f,1.f,Wild.Tread(X,Y)))),FVector(Sz));
						Batch.Colors.Add(Tone);
						Batch.Colors.Add(.04f);
					}
				}
			}
			if (Batch.Transforms.Num()) Out.Batch.Add(MoveTemp(Batch));
		}
		return Out;
	}
}


using namespace DinoScatter;

struct FDinoScatterState
{
	TArray<FTree> Trees;
	TMap<FIntPoint,TArray<FGrove>> Groves;
	FVector2D TreeFocus = FVector2D(1.e12,1.e12);
	double TreeRadius = 15300.;
	bool bHadSnow = false;
	float Leaves = -1.f;
	int32 NearCount = 0;
	/** Aspens beyond the reserve lose their leaves too. */
	TArray<TPair<int32,UPrimitiveComponent*>> FarBroad;
	bool bFarBare = false;
	void MoveForest(ADinoScatter* Owner, const FVector2D& Eye)
	{
		const float NowLeaves=UDinoEnvSubsystem::State(Owner).LeafAmount;
		if (Groves.IsEmpty() || (FVector2D::DistSquared(Eye,TreeFocus)<FMath::Square(1300.) && bWinter==bHadSnow && FMath::Abs(NowLeaves-Leaves)<.012f)) return;
		Leaves=NowLeaves;
		const bool bReport=FVector2D::DistSquared(Eye,TreeFocus)>FMath::Square(TreeRadius);
		TreeFocus = Eye;
		bHadSnow = bWinter;
		if ((Leaves<.35f)!=bFarBare)
		{
			bFarBare = !bFarBare;
			for (const auto& Row:FarBroad)
				if (auto* C=Cast<UInstancedStaticMeshComponent>(Row.Value))
				{
					C->UnregisterComponent();
					C->SetStaticMesh(bFarBare ? Trees[Row.Key].DistantBare : Trees[Row.Key].Distant);
					C->RegisterComponent();
				}
		}
		for (auto& Pair:Groves)
		{
			// Nearest point on a patch. Reuse the same proxy until the patch is safely outside the detailed area.
			const FVector2D R = Eye - FVector2D(Pair.Key.X+.5,Pair.Key.Y+.5)*GroveCell;
			const double D = FMath::Sqrt(FMath::Square(FMath::Max(0.,FMath::Abs(R.X)-.5*GroveCell))+
				FMath::Square(FMath::Max(0.,FMath::Abs(R.Y)-.5*GroveCell)));
			for (auto& G:Pair.Value)
			{
				const FTree& Spec = Trees[G.Id];
				const bool Bare = Spec.Bare && Leaves<G.WinterPoint;
				if (Bare!=G.bBare)
				{
					G.bBare=Bare;
					if (auto* C=Cast<UInstancedStaticMeshComponent>(G.Far))
					{
						C->UnregisterComponent();
						C->SetStaticMesh(Bare ? Spec.DistantBare : Spec.Distant);
						C->RegisterComponent();
					}
					if (G.Close)
					{
						G.Close->DestroyComponent();
						G.Close=nullptr;
						if (G.Shadow) { G.Shadow->DestroyComponent(); G.Shadow=nullptr; }
						NearCount-=G.Tile.Trees.Num();
					}
				}
				const bool bNear = D<TreeRadius+(G.Close ? 3400. : 0.);
				if (bNear && !G.Close)
				{
					G.Tile.Mesh = Bare ? Spec.Bare : Spec.Mesh;
					G.Tile.Occluder = Bare ? nullptr : Spec.Occ;
					G.Close = DinoTrees::AddTile(Owner,G.Tile,&G.Shadow);
					if (G.Far && G.Close) G.Far->SetVisibility(false);
					NearCount+=G.Tile.Trees.Num();
				}
				if (G.Close && !bNear)
				{
					if (G.Far) G.Far->SetVisibility(true);
					G.Close->DestroyComponent();
					G.Close = nullptr;
					if (G.Shadow) { G.Shadow->DestroyComponent(); G.Shadow = nullptr; }
					NearCount-=G.Tile.Trees.Num();
				}
				if (bNear && bWinter && Spec.Snow && !G.Snow)
				{
					G.Tile.Mesh = Spec.Snow;
					G.Tile.Occluder = nullptr;
					G.Snow = DinoTrees::AddTile(Owner,G.Tile);
				}
				if ((!bNear || !bWinter) && G.Snow) { G.Snow->DestroyComponent(); G.Snow=nullptr; }
			}
		}
		if (bReport)
			UE_LOG(LogDino,Display,TEXT("Forest: %d articulated trees in %.0f m around %.1f %.1f"),NearCount,TreeRadius/100.,Eye.X,Eye.Y);
	}
	TSharedPtr<TArray<FPlant>, ESPMode::ThreadSafe> Catalog = MakeShared<TArray<FPlant>, ESPMode::ThreadSafe>();
	TSharedPtr<FForestData, ESPMode::ThreadSafe> Wild = MakeShared<FForestData, ESPMode::ThreadSafe>();
	float Quality = 1.f;
	TMap<FIntPoint, FTile> Loaded;
	TMap<FIntPoint, TFuture<FChunk>> Working;
	TArray<FIntPoint> Pending;
	float FarRadius = 46000.f;               // large shrubs
	TArray<UPrimitiveComponent*> Snow;
	TArray<FDinoTreeTile> Winter;
	TArray<UStaticMesh*> PlantMeshes;
	FVector2D Focus = FVector2D(1.e12,1.e12);
	int32 Live = 0;
	int32 Season = -1;
	bool bLoading = false, bWinter = false;
	float Radius = 16200.f, Density = 1.f;
	double BeginTime = FPlatformTime::Seconds();

	UStaticMesh* Choose(int32 I, const FDinoEnvState& S) const
	{
		const FPlant& P = (*Catalog)[I];
		if (P.bAspen && S.FallenLeaves < .16f) return nullptr;
		if (P.bFlower && S.Bloom < .14f) return nullptr;
		const bool Cold = P.bShrub ? S.LeafAmount < .10f : S.SnowCover>.19f || S.FernAge>1.22f;
		if (P.bWinterOnly && !Cold) return nullptr;
		const int32 Id = Cold && !P.bEvergreen ? P.Winter : P.Summer;
		return PlantMeshes.IsValidIndex(Id) ? PlantMeshes[Id] : nullptr;
	}

	void Draw(ADinoScatter* Owner, FChunk&& Tile, const FDinoEnvState& S)
	{
		if (FTile* Old = Loaded.Find(Tile.Key))
		{
			// A cell with shrubs only becomes a full one, or the other way round: the shrubs stand at the same places.
			for (const FPiece& Part : Old->Draw) Part.Component->DestroyComponent();
			Live -= Old->Count;
			Loaded.Remove(Tile.Key);
		}
		FTile& Dest = Loaded.Add(Tile.Key);
		Dest.bFar = Tile.bFar;
		for (FBatch& Batch : Tile.Batch)
		{
			const FPlant& P = (*Catalog)[Batch.Id];
			const double Dist = FVector2D::Distance(Focus,Center(Tile.Key));
			if (Dist > P.Cull+Cell*1.7 && P.Cull < Radius*.75f)
			{
				// Cells are replanted when crossing a cull ring, avoiding invisible litter in the distance.
				continue;
			}
			UStaticMesh* Selected = Choose(Batch.Id,S);
			UStaticMesh* Original = PlantMeshes.IsValidIndex(P.Summer) ? PlantMeshes[P.Summer] : nullptr;
			if (!Original) continue;
			auto* C = NewObject<UInstancedStaticMeshComponent>(Owner);
			C->SetMobility(EComponentMobility::Static);
			C->SetStaticMesh(Selected ? Selected : Original);
			C->SetVisibility(Selected != nullptr);
			C->SetCanEverAffectNavigation(false);
			C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			C->SetGenerateOverlapEvents(false);
			C->SetCastShadow(P.bShadow);
			C->bAffectDistanceFieldLighting = P.bShrub || P.bFern;
			C->bAffectDynamicIndirectLighting = P.bShadow;
			C->ShadowCacheInvalidationBehavior = EShadowCacheInvalidationBehavior::Rigid;
			C->SetCullDistances(P.Cull*4/5,P.Cull);
			C->SetWorldPositionOffsetDisableDistance(P.Wpo);
			C->SetNumCustomDataFloats(2);
			C->AddInstances(Batch.Transforms,false,false,false);
			if (P.bShrub || P.bReed || P.bFern)
			{
				const FBox Bounds = Original->GetBoundingBox();
				for (const FTransform& X : Batch.Transforms)
				{
					const FBox Crown = Bounds.TransformBy(X);
					if (Crown.GetSize().Z > 67.) Dest.Crowns.Add(Crown);
				}
			}
			for (int32 I=0; I<Batch.Transforms.Num(); ++I)
				C->SetCustomData(I, MakeArrayView(&Batch.Colors[I*2],2), false);
			C->RegisterComponent();
			Dest.Draw.Add({Batch.Id,C});
			Dest.Count += Batch.Transforms.Num();
		}
		Live += Dest.Count;
	}

	void Seasons(ADinoScatter* Owner, const FDinoEnvState& S)
	{
		const bool Snowy = S.SnowCover>.29f;
		const int32 State = (Snowy ? 1:0) | (S.SnowCover>.19f || S.FernAge>1.22f ? 2:0)
			| (S.LeafAmount<.10f ? 4:0) | (S.FallenLeaves<.16f ? 8:0) | (S.Bloom<.14f ? 16:0);
		if (Season == State) return;
		Season = State;
		if (Snowy != bWinter)
		{
			bWinter = Snowy;
			if (bWinter && !Snow.Num())
			{
				for (const FDinoTreeTile& T : Winter)
					if (UPrimitiveComponent* C = DinoTrees::AddTile(Owner,T)) Snow.Add(C);
				Winter.Empty();
			}
			for (UPrimitiveComponent* C : Snow) C->SetVisibility(bWinter);
		}
		for (TPair<FIntPoint,FTile>& Map : Loaded)
		for (const FPiece& Part : Map.Value.Draw)
		{
			UStaticMesh* Mesh = Choose(Part.Id,S);
			if (Mesh && Mesh != Part.Component->GetStaticMesh())
			{
				Part.Component->UnregisterComponent();
				Part.Component->SetStaticMesh(Mesh);
				Part.Component->RegisterComponent();
			}
			Part.Component->SetVisibility(Mesh!=nullptr);
		}
	}

	void Recenter(const FVector2D& Eye)
	{
		const FVector2D Previous = Focus;
		Focus = Eye;
		const double Limit = Radius+Cell*.72;
		for (auto It=Loaded.CreateIterator();It;++It)
		{
			const auto Pos = Center(It.Key());
			const double Next = FVector2D::Distance(Eye,Pos);
			const double Was = FVector2D::Distance(Previous,Pos);
			bool Expand = false;
			if (It.Value().bFar)
			{
				if (Next<=FarRadius+Cell) continue;
			}
			else if (Next>Limit+Cell*.62 && Next<=FarRadius) continue;      // thinned out below, when its replacement is ready
			else if (Next < Was)
			{
				for (const FPlant& P : *Catalog)
				{
					if (P.Cull<Radius*.75f && Was>P.Cull+Cell*1.7 && Next<=P.Cull+Cell*1.7) { Expand = true; break; }
				}
			}
			if (Next>Limit+Cell*.62 || Expand)
			{
				for (const FPiece& Part : It.Value().Draw) Part.Component->DestroyComponent();
				Live -= It.Value().Count;
				It.RemoveCurrent();
			}
		}
		Pending.Reset();
		const FIntPoint Here(FMath::FloorToInt(Eye.X/Cell),FMath::FloorToInt(Eye.Y/Cell));
		const int32 Range = FMath::CeilToInt(FMath::Max<double>(Limit,FarRadius)/Cell)+1;
		for (int32 X = -Range; X<=Range; ++X)
		for (int32 Y = -Range; Y<=Range; ++Y)
		{
			const FIntPoint Key = Here+FIntPoint(X,Y);
			const double Dist = FVector2D::Distance(Eye,Center(Key));
			if (Dist>FarRadius || Working.Contains(Key)) continue;
			const FTile* Have = Loaded.Find(Key);
			if (!Have || (Have->bFar ? Dist<=Limit : Dist>Limit+Cell*.62)) Pending.Add(Key);
		}
		Pending.Sort([Eye](const FIntPoint& A,const FIntPoint& B) { return FVector2D::DistSquared(Eye,Center(A))>FVector2D::DistSquared(Eye,Center(B)); });
	}
};

float ADinoScatter::BrushInFrame(const FVector& Eye, const FVector& Subject) const
{
	if (!Data) return 0.f;
	const FVector Ray = Subject - Eye;
	const double Length2 = Ray.SizeSquared();
	if (Length2 < 100.) return 0.f;
	const double Length = FMath::Sqrt(Length2);
	float Score = 0.f;
	for (const auto& Pair : Data->Loaded)
	{
		if (FVector2D::DistSquared(Center(Pair.Key), FVector2D(Eye)) > FMath::Square(Length+Cell*.8)) continue;
		for (const FBox& Crown : Pair.Value.Crowns)
		{
			const FVector Delta = Crown.GetCenter() - Eye;
			const double Along = FVector::DotProduct(Ray,Delta)/Length2;
			if (Along > .96 || Along*Length < -100.) continue;
			const FVector R = Crown.GetExtent();
			const double Spread = FMath::Min(42., FMath::Max(0.,Along*Length)*.09);
			const FVector D = Delta - FMath::Max(0.,Along)*Ray;
			const double Side2 = D.SizeSquared2D() / FMath::Square(.43*(R.X+R.Y)+16.+Spread);
			if (Side2 > 1.) continue;
			const double Hit = 1. - Side2 - FMath::Square(D.Z/(R.Z+18.+Spread*.7));
			if (Hit > 0.) Score += (float)Hit * (Along < .32 ? 3.5f : 1.25f);
		}
	}
	return Score;
}

ADinoScatter::ADinoScatter()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.TickGroup = TG_PostUpdateWork;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	RootComponent->SetMobility(EComponentMobility::Static);
}

void ADinoScatter::BeginPlay()
{
	Super::BeginPlay();
	Data = MakeShared<FDinoScatterState>();
	auto& D = *Data;
	const TCHAR* Cmd = FCommandLine::Get();
	FString Recording;
	const bool bRecord = FParse::Value(Cmd,TEXT("Record="),Recording);
	if (bRecord) { D.Radius = 19500.f; D.TreeRadius = 18900.; }
	float WindRadius = D.TreeRadius*.01;
	FParse::Value(Cmd,TEXT("TreeRadius="),WindRadius);
	D.TreeRadius = FMath::Clamp(WindRadius,0.f,480.f)*100.;
	if (auto* Wind=GetWorld()->GetSubsystem<UDinoTreeWindSubsystem>()) Wind->MoveDistance = bRecord ? 174.f : 90.f;
	FParse::Value(Cmd,TEXT("PlantDensity="),D.Density);
	FParse::Value(Cmd,TEXT("PlantRadius="),D.Radius);
	D.Density = FMath::Clamp(D.Density,0.f,3.f);
	const bool bFilm = bRecord || FString(Cmd).Contains(TEXT("-Snap=")) || FString(Cmd).Contains(TEXT("-Shots="));
	D.Quality = bFilm && !FString(Cmd).Contains(TEXT("scatter.Quality")) ? 1.6f : CVarQuality.GetValueOnGameThread();
	FParse::Value(Cmd,TEXT("scatter.Quality="),D.Quality);
	D.Quality = FMath::Clamp(D.Quality,.2f,4.f);
	CVarQuality->Set(D.Quality,ECVF_SetByCode);
	D.Radius = FMath::Clamp(D.Radius,2200.f,30000.f);
	const bool bTrees = !FParse::Param(Cmd,TEXT("NoTrees"));
	const bool bUnder = !FParse::Param(Cmd,TEXT("NoUnder")) && D.Density > .001f;
	const FString Dir = FPaths::ProjectContentDir()/TEXT("WorldData");
	TSharedPtr<FJsonObject> Root;
	FString Json;
	if (!FFileHelper::LoadFileToString(Json,*(Dir/TEXT("grove.json"))) || !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Json),Root) || !Root.IsValid())
	{
		UE_LOG(LogDino,Error,TEXT("Scatter: missing or invalid WorldData/grove.json"));
		SetActorTickEnabled(false);
		return;
	}
	{
		FForestData& F = *D.Wild;
		const int32 Res = FDinoWorldMap::Get().HeightRes;
		if (FFileHelper::LoadFileToArray(F.Trail,*(Dir/TEXT("trail_dist.r8"))) && (int64)F.Trail.Num()==(int64)Res*Res) F.Res = Res;
		else UE_LOG(LogDino,Error,TEXT("Scatter: WorldData/trail_dist.r8 is missing, run Assets/ground/paths.py"));
		FString Text;
		TSharedPtr<FJsonObject> Beds;
		if (FFileHelper::LoadFileToString(Text,*(Dir/TEXT("beds.json"))) && FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text),Beds) && Beds.IsValid())
		{
			// Rows: [mesh, x cm, y cm, radius cm, count, size, yaw or null] and [x, y, radius, height that stays open].
			for (const auto& Row : Beds->GetArrayField(TEXT("beds")))
			{
				const auto& A = Row->AsArray();
				FBedSpot& Q = F.Beds.FindOrAdd(FName(*A[0]->AsString())).AddDefaulted_GetRef();
				Q.X=A[1]->AsNumber(); Q.Y=A[2]->AsNumber(); Q.R=A[3]->AsNumber(); Q.Count=(int32)A[4]->AsNumber(); Q.Size=(float)A[5]->AsNumber();
				Q.bYaw = A.Num()>6 && A[6]->Type==EJson::Number;
				Q.Yaw = Q.bYaw ? (float)A[6]->AsNumber() : 0.f;
			}
			for (const auto& Row : Beds->GetArrayField(TEXT("open")))
			{
				const auto& A = Row->AsArray();
				F.Open.Add({A[0]->AsNumber(),A[1]->AsNumber(),A[2]->AsNumber(),(float)A[3]->AsNumber()});
			}
		}
	}
	TMap<FString,UObject*> Lookup;
	auto LoadMesh = [this,&Lookup](const FString& Path)->UObject*
	{
		if (Path.IsEmpty()) return nullptr;
		if (UObject** Existing = Lookup.Find(Path)) return *Existing;
		const FString Long = Path.Contains(TEXT(".")) ? Path : Path+TEXT(".")+FPaths::GetCleanFilename(Path);
		UObject* Item = LoadObject<UObject>(nullptr,*Long,nullptr,LOAD_NoWarn | LOAD_Quiet);
		if (!Item) { UE_LOG(LogDino,Error,TEXT("Scatter mesh missing: %s"),*Long); }
		else Resources.Add(Item);
		Lookup.Add(Path,Item);
		return Item;
	};
	const FDinoWorldMap& W = FDinoWorldMap::Get();
	if (bTrees)
	{
		for (const auto& Entry : Root->GetArrayField(TEXT("grove")))
		{
			const auto& O = Entry->AsObject();
			FTree& Spec = D.Trees.AddDefaulted_GetRef();
			const FString MeshPath = O->GetStringField(TEXT("name"));
			Spec.Mesh = LoadMesh(MeshPath);
			if (MeshPath.Contains(TEXT("/SK_")))
				Spec.Distant = Cast<UStaticMesh>(LoadMesh(MeshPath.Replace(TEXT("/SK_"),TEXT("/SM_"))+TEXT("_distant")));
			if (MeshPath.Contains(TEXT("/SK_aspen_")))
			{
				Spec.Bare=Cast<USkeletalMesh>(LoadMesh(MeshPath+TEXT("_bare")));
				Spec.DistantBare=Cast<UStaticMesh>(LoadMesh(MeshPath.Replace(TEXT("/SK_"),TEXT("/SM_"))+TEXT("_bare_distant")));
			}
			Spec.Snow = LoadMesh(O->GetStringField(TEXT("snow")));
			Spec.Occ = Cast<UStaticMesh>(LoadMesh(O->GetStringField(TEXT("occ"))));
			Spec.Cull = O->GetIntegerField(TEXT("distance"))*100;
		}
		TArray<uint8> Bytes;
		if (!FFileHelper::LoadFileToArray(Bytes, *(Dir/TEXT("grove.f32"))) || Bytes.Num()%(7*sizeof(float)))
			UE_LOG(LogDino,Error,TEXT("Missing or invalid grove.f32"));
		TMap<FIntVector,FDinoTreeTile> Tiles;
		const float* P = reinterpret_cast<const float*>(Bytes.GetData());
		const int32 Num = Bytes.Num()/(7*sizeof(float));
		for (int32 I=0; I<Num; ++I,P+=7)
		{
			const int32 K = (int32)P[5];
			if (!D.Trees.IsValidIndex(K) || !D.Trees[K].Mesh) continue;
			const double Step = D.Trees[K].Distant ? GroveCell : 51200.;
			FDinoTreeTile& T = Tiles.FindOrAdd(FIntVector(FMath::FloorToInt(P[0]/Step),FMath::FloorToInt(P[1]/Step),K));
			const FVector3f N = P[6]>.001f ? W.Normal(P[0],P[1],110.f) : FVector3f(0,0,1);
			T.Trees.Emplace(Rotation(P[3],P[6],N),FVector(P[0],P[1],P[2]),FVector(P[4]));
			T.Custom.Add(FMath::Frac(FMath::Abs(P[3])*.34719f+P[4]*10.f));
		}
		for (auto& Pair : Tiles)
		{
			const FTree& Spec = D.Trees[Pair.Key.Z];
			auto& T = Pair.Value;
			T.Mesh = Spec.Mesh;
			T.Occluder = Spec.Occ;
			T.FloatsPerTree = 1;
			T.CullCm = Spec.Cull;
			if (Spec.Distant)
			{
				T.Mesh=Spec.Distant;
				T.Occluder=nullptr;
				FGrove& G = D.Groves.FindOrAdd(FIntPoint(Pair.Key.X,Pair.Key.Y)).AddDefaulted_GetRef();
				G.Id=Pair.Key.Z;
				G.WinterPoint=.09f+.55f*FRandomStream(GetTypeHash(Pair.Key)).FRand();
				G.Far=DinoTrees::AddTile(this,T);
				G.Tile=MoveTemp(T);
				continue;
			}
			DinoTrees::AddTile(this,T);
			if (Spec.Snow)
			{
				T.Mesh = Spec.Snow;
				T.Occluder = nullptr;
				T.CullCm = T.CullCm>0 ? FMath::Min(40000,T.CullCm) : 48000;
				D.Winter.Add(MoveTemp(T));
			}
		}
		if (!FParse::Param(Cmd,TEXT("NoFarForest")) && D.Trees.Num()>=4)
		{
			// Outside the playable landscape there is no simulation, collision or wind skinning. Rows of Assets/trees/far_forest.py:
			// x y z (cm), height as a share of 25 m, tree of grove.json.
			TArray<uint8> Far;
			if (FFileHelper::LoadFileToArray(Far,*(Dir/TEXT("far_trees.f32"))) && Far.Num()%(5*sizeof(float))==0)
			{
				TMap<FIntVector,FDinoTreeTile> Rows;
				const float* Q = reinterpret_cast<const float*>(Far.GetData());
				const int32 N = Far.Num()/(5*sizeof(float));
				FRandomStream Rng(56321);
				for (int32 I=0; I<N; ++I,Q+=5)
				{
					const int32 K=(int32)Q[4];
					if (!D.Trees.IsValidIndex(K) || !D.Trees[K].Distant) continue;
					auto& T = Rows.FindOrAdd(FIntVector(FMath::FloorToInt(Q[0]/102400.f),FMath::FloorToInt(Q[1]/102400.f),K));
					const float Scale=2500.f*Q[3]/FMath::Max(100.f,(float)D.Trees[K].Distant->GetBoundingBox().Max.Z);
					T.Trees.Emplace(FQuat(FVector::UpVector,Rng.FRand()*UE_TWO_PI),FVector(Q[0],Q[1],Q[2]),FVector(Scale));
				}
				for (auto& Pair:Rows)
				{
					Pair.Value.Mesh=D.Trees[Pair.Key.Z].Distant;
					if (UPrimitiveComponent* C=DinoTrees::AddTile(this,Pair.Value))
					{
						C->bAffectDistanceFieldLighting=false;
						C->bAffectDynamicIndirectLighting=false;
						C->ShadowCacheInvalidationBehavior=EShadowCacheInvalidationBehavior::Rigid;
						if (D.Trees[Pair.Key.Z].DistantBare) D.FarBroad.Add({Pair.Key.Z,C});
					}
				}
				UE_LOG(LogDino,Display,TEXT("Forest: %d beyond the reserve in %d groups"),N,Rows.Num());
			}
			else UE_LOG(LogDino,Error,TEXT("Scatter: WorldData/far_trees.f32 is missing, run Assets/trees/far_forest.py"));
		}
		UE_LOG(LogDino,Display,TEXT("Scatter: %d trees, stones and logs in %d groups, %.2fs"),Num,Tiles.Num(),FPlatformTime::Seconds()-D.BeginTime);
	}

	if (bUnder)
	{
		auto LoadPlant = [&D,&LoadMesh](const FString& Path)->int32
		{
			if (Path.IsEmpty()) return INDEX_NONE;
			UStaticMesh* Mesh = Cast<UStaticMesh>(LoadMesh(Path));
			return Mesh ? D.PlantMeshes.AddUnique(Mesh) : INDEX_NONE;
		};
		for (const auto& Entry : Root->GetArrayField(TEXT("plants")))
		{
			const auto& O = Entry->AsObject();
			const auto& Weights = O->GetArrayField(TEXT("weights"));
			FPlant P;
			float Sum = 0.f;
			for (int K=0;K<Habitats;++K) { P.D[K] = Weights[K]->AsNumber(); Sum += P.D[K]; }
			if (Sum <= .001f) continue;
			P.Summer = LoadPlant(O->GetStringField(TEXT("path")));
			const FString Winter = O->GetStringField(TEXT("winter"));
			if (Winter.Len()) P.Winter = LoadPlant(FString(TEXT("/Game/Foliage/Under/"))+Winter);
			P.Cull = O->GetIntegerField(TEXT("cull_m"))*100;
			P.Wpo = O->GetIntegerField(TEXT("wpo_m"))*100;
			P.bShadow = O->GetIntegerField(TEXT("shadow"))>0;
			P.Slope = O->GetNumberField(TEXT("max_slope"));
			P.Tilt = O->GetNumberField(TEXT("align_to_ground"));
			P.Width = O->GetNumberField(TEXT("width_cm"));
			const auto& Sc = O->GetArrayField(TEXT("scale"));
			const auto& Wet = O->GetArrayField(TEXT("wetness"));
			P.Min=Sc[0]->AsNumber(); P.Max=Sc[1]->AsNumber();
			P.WetLo=Wet[0]->AsNumber(); P.WetHi=Wet[1]->AsNumber();
			const FString Name = O->GetStringField(TEXT("name"));
			P.Name=FName(*Name);
			const FString Months = O->GetStringField(TEXT("seasons"));
			P.bReed = Name.Contains(TEXT("Reed"));
			P.bShore = P.bReed || Name.Contains(TEXT("Sedge")) || Name.Contains(TEXT("Willow"));
			P.bShrub = Name.Contains(TEXT("berry_")) || Name.Contains(TEXT("VineMaple")) || Name.Contains(TEXT("Willow"));
			P.bFern = Name.Contains(TEXT("Fern")) || Name.Contains(TEXT("Bracken"));
			P.bFlower = Months==TEXT("SU") || Name.Contains(TEXT("Yarrow"));
			P.bAspen = Name.Contains(TEXT("AspenLeaves"));
			P.bLitter = P.bAspen || Name.Contains(TEXT("Litter")) || Name.Contains(TEXT("Cone")) || Name.Contains(TEXT("BrownLeaves"));
			P.bEvergreen = Months.Contains(TEXT("W"));
			P.bWinterOnly = Months==TEXT("W");
			P.Forest = P.D[0];
			static const TPair<const TCHAR*,EGuild> Guilds[]={{TEXT("SwordFern"),GuildFern},{TEXT("LadyFern"),GuildLady},{TEXT("Bracken"),GuildLow},{TEXT("Huckleberry_A"),GuildLow},
				{TEXT("Huckleberry"),GuildThicket},{TEXT("VineMaple"),GuildThicket},{TEXT("Blueberry"),GuildLow},{TEXT("Sorrel"),GuildSorrel},{TEXT("Bunchberry"),GuildSorrel},{TEXT("Moss"),GuildMoss},
				{TEXT("Grass"),GuildGrass},{TEXT("Sedge"),GuildGrass},{TEXT("Herb"),GuildLow},{TEXT("Litter"),GuildLitter},{TEXT("Leaves"),GuildLitter},{TEXT("Cone"),GuildLitter},
				{TEXT("Crozier"),GuildCrozier},{TEXT("DeadBranch"),GuildWood}};
			for (const auto& G : Guilds) if (Name.Contains(G.Key)) { P.Guild=G.Value; break; }
			static const TPair<const TCHAR*,EOpen> Kinds[]={{TEXT("Sward_A"),OpenTall},{TEXT("Sward_B"),OpenLeafy},{TEXT("Sward_C"),OpenDry},{TEXT("Sward_D"),OpenLow},{TEXT("Turf"),OpenTurf},
				{TEXT("MeadowGrass_C"),OpenLeafy},{TEXT("MeadowGrass"),OpenTall},{TEXT("BunchGrass"),OpenDry},{TEXT("Umbel"),OpenUmbel},{TEXT("Yarrow"),OpenUmbel},{TEXT("Lupine"),OpenLupine},
				{TEXT("Buttercup"),OpenHerb},{TEXT("Daisy"),OpenHerb},{TEXT("Clover"),OpenHerb},{TEXT("Willow"),OpenWillow},{TEXT("Bracken"),OpenBracken},{TEXT("Sedge"),OpenSedge}};
			for (const auto& G : Kinds) if (Name.Contains(G.Key)) { P.Open=G.Value; break; }
			P.bLean = Name.Contains(TEXT("Sward")) || Name.Contains(TEXT("MeadowGrass")) || Name.Contains(TEXT("BunchGrass")) || Name.Contains(TEXT("Turf"));
			P.bFar = P.Open==OpenWillow;
			if (P.Summer != INDEX_NONE)
			{
				P.High = (float)D.PlantMeshes[P.Summer]->GetBoundingBox().Max.Z;
				if (P.Cull<9000) P.Cull = (int32)(P.Cull*FMath::Min(1.5f,FMath::Sqrt(D.Quality)));
				D.Catalog->Add(P);
			}
		}
		auto Extra = [&D,&LoadPlant](const FString& Name, float Forest, float Edge, float Meadow, float Rock, float Dist, bool Gravel = false, EGuild Guild = GuildStone)
		{
			FPlant P;
			P.Summer = LoadPlant(FString(TEXT("/Game/Foliage/"))+Name);
			P.Cull = (int32)(Dist*100);
			P.D[0]=Forest; P.D[1]=Edge; P.D[2]=Meadow; P.D[3]=Forest*.6f; P.D[4]=Rock; P.D[5]=Rock;
			P.Tilt=.82f; P.Width=65.f; P.Slope=1.5f; P.Wpo=0;
			P.bEvergreen=true; P.bSmallStone=true; P.bGravel=Gravel;
			P.Min=.61f; P.Max=1.4f;
			P.Name=FName(*FPaths::GetCleanFilename(Name));
			P.Guild=Gravel ? GuildNone : Guild;
			if (Name.EndsWith(TEXT("Cobble_06"))) P.Open=OpenCobble;
			if (Name.Contains(TEXT("CobbleBed"))) P.Open=OpenBed;
			P.Forest=Forest;
			if (P.Summer!=INDEX_NONE)
			{
				const FBox Box=D.PlantMeshes[P.Summer]->GetBoundingBox();
				P.Width=(float)FMath::Max(Box.GetSize().X,Box.GetSize().Y);
				P.High=(float)Box.Max.Z;
				D.Catalog->Add(P);
			}
		};
		Extra(TEXT("Rocks/SM_Gravel_01"),0,0,0,0,64,true);
		Extra(TEXT("Rocks/SM_Cobble_06"),3.2f,6,1,95,90);
		Extra(TEXT("Rocks/SM_CobbleBed_01"),0,0,0,13,170);
		Extra(TEXT("Rocks/SM_CobbleBed_02"),0,0,0,12,190);
		Extra(TEXT("Rocks/SM_FlatStone_02"),.12f,.55f,.15f,1.3f,98);
		Extra(TEXT("Rocks/SM_FlatStone_03"),.40f,.85f,.25f,1.9f,94);
		Extra(TEXT("Wood/SM_Branch_01"),.8f,.29f,.08f,.52f,92,false,GuildWood);
		Extra(TEXT("Wood/SM_Branch_03"),1.3f,.4f,.1f,.75f,73,false,GuildWood);
		Extra(TEXT("Wood/SM_Branch_05"),4.f,1.5f,.1f,1.f,45,false,GuildLitter);
		Extra(TEXT("Wood/SM_Bark_01"),2.f,.3f,0,.2f,56,false,GuildWood);
		Extra(TEXT("Wood/SM_Bark_03"),5.f,.3f,0,.2f,40,false,GuildLitter);
		for (int32 K=1;K<=4;++K) Extra(FString::Printf(TEXT("Trees/SM_Roots_%02d"),K),.55f,0,0,0,90,false,GuildRoot);
	}
	if (D.Catalog->Num())
	{
		GetWorld()->GetSubsystem<UDinoReserveSubsystem>()->PartStarted();
		D.bLoading = true;
	}
	D.Seasons(this,UDinoEnvSubsystem::State(this));
}

void ADinoScatter::Tick(float DeltaTime)
{
	Super::Tick(DeltaTime);
	if (!Data) return;
	auto& D = *Data;
	const FDinoEnvState& S = UDinoEnvSubsystem::State(this);
	D.Seasons(this,S);
	const APlayerController* PC = GetWorld()->GetFirstPlayerController();
	if (!PC || !PC->PlayerCameraManager) return;
	const FVector Eye = PC->PlayerCameraManager->GetCameraLocation();
	if (Eye.IsNearlyZero() && GetWorld()->GetTimeSeconds()<.4) return;
	const FVector2D Focus(Eye.X,Eye.Y);
	D.MoveForest(this,Focus);
	if (!D.Catalog->Num()) return;
	const double Change = FVector2D::Distance(Focus,D.Focus);
	if (Change>1300.)
	{
		if (Change>D.Radius*.48 && !D.bLoading)
		{
			GetWorld()->GetSubsystem<UDinoReserveSubsystem>()->PartStarted();
			D.bLoading = true;
		}
		D.Recenter(Focus);
	}
	const double Start = FPlatformTime::Seconds();
	for (auto It=D.Working.CreateIterator();It;++It)
	{
		if (!It.Value().IsReady()) continue;
		FChunk Tile = It.Value().Get();
		const double Dist = FVector2D::Distance(Center(It.Key()),D.Focus);
		It.RemoveCurrent();
		if (Dist<=FMath::Max(D.Radius,D.FarRadius)+Cell*1.35) D.Draw(this,MoveTemp(Tile),S);
		if (FPlatformTime::Seconds()-Start > (D.bLoading ? .015 : .0025)) break;
	}
	while (!D.Pending.IsEmpty() && D.Working.Num() < (D.bLoading ? 5 : 2))
	{
		const auto Key = D.Pending.Pop(EAllowShrinking::No);
		const auto Catalog = D.Catalog;
		const auto Wild = D.Wild;
		const float Density = D.Density, Quality = D.Quality;
		const bool bFar = FVector2D::Distance(Center(Key),D.Focus) > D.Radius+Cell*.72;
		D.Working.Add(Key,Async(EAsyncExecution::ThreadPool,[Catalog,Wild,Key,Density,Quality,bFar](){ return Plant(*Catalog,*Wild,Key,Density,Quality,bFar); }));
	}
	if (D.bLoading && !D.Working.Num() && !D.Pending.Num())
	{
		GetWorld()->GetSubsystem<UDinoReserveSubsystem>()->PartReady();
		D.bLoading = false;
		UE_LOG(LogDino,Display,TEXT("Understory: %d plants in %d cells, focus %.1f %.1f, ready in %.2fs"),D.Live,D.Loaded.Num(),D.Focus.X,D.Focus.Y,FPlatformTime::Seconds()-D.BeginTime);
	}
}

void ADinoScatter::EndPlay(const EEndPlayReason::Type Reason)
{
	if (Data)
	{
		for (auto& Pair : Data->Working) Pair.Value.Wait();
		Data.Reset();
	}
	Super::EndPlay(Reason);
}
