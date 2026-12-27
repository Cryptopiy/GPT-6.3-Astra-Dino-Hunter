#include "Capture/DinoSceneParams.h"
#include "DinoHunterModule.h"
#include "HAL/PlatformProcess.h"
#include "Misc/CommandLine.h"
#include "Misc/Paths.h"
#include "Misc/Parse.h"

namespace
{
	const TCHAR* const SceneNames[]    = { TEXT("None"), TEXT("Hunt"), TEXT("World"), TEXT("Showcase"), TEXT("Camp"), TEXT("Timelapse") };
	const TCHAR* const SpeciesNames[]  = { TEXT("Triceratops"), TEXT("Parasaurolophus"), TEXT("TRex"), TEXT("Deinonychus"), TEXT("Pachycephalosaurus"), TEXT("Ankylosaurus"), TEXT("Gallimimus"), TEXT("Rifle"), TEXT("None") };
	const TCHAR* const PlaceNames[]    = { TEXT("Lake"), TEXT("River"), TEXT("OldForest"), TEXT("AspenSlope"), TEXT("Meadow"), TEXT("Camp"), TEXT("None"), TEXT("Stream"), TEXT("Ledges") };
	const TCHAR* const WeatherNames[]  = { TEXT("Clear"), TEXT("Fog"), TEXT("Rain"), TEXT("Storm"), TEXT("Snow") };
	const TCHAR* const SeasonNames[]   = { TEXT("Spring"), TEXT("Summer"), TEXT("Autumn"), TEXT("Winter") };
	const TCHAR* const CameraNames[]   = { TEXT("Player"), TEXT("Free"), TEXT("Follow"), TEXT("Orbit"), TEXT("Scope"), TEXT("Bullet") };
	const TCHAR* const AutoPlayNames[] = { TEXT("None"), TEXT("Walk"), TEXT("Stalk"), TEXT("Hunt"), TEXT("Shoot"), TEXT("Reload") };

	/** Command line as key -> value. Understands -Key=Value, -Key="a b", "-Key=a b" and -Key. The last one wins. */
	TMap<FString, FString> Split(const TCHAR* Line)
	{
		TMap<FString, FString> Out;
		FString Token;
		FString Last;
		bool bQuote = false;
		auto Flush = [&]()
		{
			if (Token.StartsWith(TEXT("-")))
			{
				FString K = Token.Mid(1), V;
				Token.Mid(1).Split(TEXT("="), &K, &V);
				Last = K.ToLower();
				Out.Add(Last, V.TrimStartAndEnd());
			}
			else if (Token.StartsWith(TEXT(".")) && !Last.IsEmpty() && !Out[Last].IsEmpty()) Out[Last] += Token;   // PowerShell passes -Hour=7.5 and -Shot=a.png as two arguments
			if (!Token.IsEmpty() && !Token.StartsWith(TEXT("-"))) Last.Reset();
			Token.Reset();
		};
		for (const TCHAR* C = Line; *C; ++C)
		{
			if (*C == TEXT('"')) { bQuote = !bQuote; }
			else if (!bQuote && FChar::IsWhitespace(*C)) { Flush(); }
			else { Token.AppendChar(*C); }
		}
		Flush();
		return Out;
	}

	struct FReader
	{
		FDinoSceneParams& P;
		TMap<FString, FString> Map;

		const FString* Find(const TCHAR* Name) const { return Map.Find(FString(Name).ToLower()); }
		void Bad(const TCHAR* Name, const FString& Value, const FString& Valid)
		{
			P.Problems.Add(FString::Printf(TEXT("-%s=%s is not valid, ignored. Valid: %s"), Name, *Value, *Valid));
		}

		template <typename E, int32 N>
		void Enum(const TCHAR* Name, E& Out, const TCHAR* const (&Names)[N])
		{
			const FString* V = Find(Name);
			if (!V) return;
			for (int32 i = 0; i < N; ++i)
			{
				if (V->Equals(Names[i], ESearchCase::IgnoreCase)) { Out = E(i); P.Given.Add(FName(Name)); return; }
			}
			TArray<FString> L;
			for (const TCHAR* S : Names) L.Add(S);
			Bad(Name, *V, FString::Join(L, TEXT(", ")));
		}

		bool Number(const TCHAR* Name, double& Out, double Min, double Max)
		{
			const FString* V = Find(Name);
			if (!V) return false;
			FString S = V->Replace(TEXT(","), TEXT("."));
			double X = 0;
			if (S.IsEmpty() || !FDefaultValueHelperParse(S, X) || X < Min || X > Max)
			{
				Bad(Name, *V, FString::Printf(TEXT("a number from %g to %g"), Min, Max));
				return false;
			}
			Out = X; P.Given.Add(FName(Name));
			return true;
		}
		static bool FDefaultValueHelperParse(const FString& S, double& X)
		{
			return S.IsNumeric() && LexTryParseString(X, *S);
		}
		void Float(const TCHAR* Name, float& Out, double Min, double Max) { double X; if (Number(Name, X, Min, Max)) Out = float(X); }
		void Int(const TCHAR* Name, int32& Out, double Min, double Max) { double X; if (Number(Name, X, Min, Max)) Out = FMath::RoundToInt32(X); }

		void Path(const TCHAR* Name, FString& Out, const TCHAR* Ext)
		{
			const FString* V = Find(Name);
			if (!V) return;
			if (V->IsEmpty()) { Bad(Name, *V, TEXT("a file path")); return; }
			FString F = *V;
			FPaths::NormalizeFilename(F);
			if (FPaths::GetExtension(F).ToLower() != Ext) F += FString(TEXT(".")) + Ext;
			if (FPaths::IsRelative(F))
			{
#if UE_BUILD_SHIPPING || !WITH_EDITOR
				// Build/Windows/DinoHunter.exe starts Build/Windows/DinoHunter/Binaries/Win64/DinoHunter.exe: "next to the exe" is the folder the person sees
				F = FPaths::Combine(FPaths::ConvertRelativePathToFull(FPaths::ProjectDir()), TEXT(".."), F);
#else
				F = FPaths::Combine(FPaths::ConvertRelativePathToFull(FPaths::ProjectDir()), F);
#endif
			}
			F = FPaths::ConvertRelativePathToFull(F);
			FPaths::CollapseRelativeDirectories(F);
			Out = F; P.Given.Add(FName(Name));
		}
	};
}

const TCHAR* LexToString(EDinoScene V)    { return SceneNames[FMath::Min<int32>(int32(V), UE_ARRAY_COUNT(SceneNames) - 1)]; }
const TCHAR* LexToString(EDinoSpecies V)  { return SpeciesNames[FMath::Min<int32>(int32(V), UE_ARRAY_COUNT(SpeciesNames) - 1)]; }
const TCHAR* LexToString(EDinoPlace V)    { return PlaceNames[FMath::Min<int32>(int32(V), UE_ARRAY_COUNT(PlaceNames) - 1)]; }
const TCHAR* LexToString(EDinoWeather V)  { return WeatherNames[FMath::Min<int32>(int32(V), UE_ARRAY_COUNT(WeatherNames) - 1)]; }
const TCHAR* LexToString(EDinoSeason V)   { return SeasonNames[FMath::Min<int32>(int32(V), UE_ARRAY_COUNT(SeasonNames) - 1)]; }
const TCHAR* LexToString(EDinoCamera V)   { return CameraNames[FMath::Min<int32>(int32(V), UE_ARRAY_COUNT(CameraNames) - 1)]; }
const TCHAR* LexToString(EDinoAutoPlay V) { return AutoPlayNames[FMath::Min<int32>(int32(V), UE_ARRAY_COUNT(AutoPlayNames) - 1)]; }

FDinoSceneParams FDinoSceneParams::Parse(const TCHAR* CommandLine)
{
	FDinoSceneParams P;
	FReader R{ P, Split(CommandLine) };
	R.Enum(TEXT("Scene"), P.Scene, SceneNames);
	R.Enum(TEXT("Species"), P.Species, SpeciesNames);
	R.Enum(TEXT("Place"), P.Place, PlaceNames);
	if (P.Scene==EDinoScene::Camp && !P.Has(TEXT("Place"))) P.Place=EDinoPlace::Camp;
	R.Enum(TEXT("Weather"), P.Weather, WeatherNames);
	R.Enum(TEXT("Season"), P.Season, SeasonNames);
	R.Enum(TEXT("Camera"), P.Camera, CameraNames);
	R.Enum(TEXT("AutoPlay"), P.AutoPlay, AutoPlayNames);
	R.Int(TEXT("Count"), P.Count, 0, 100);
	R.Float(TEXT("Distance"), P.Distance, 1, 5000);
	R.Int(TEXT("Seed"), P.Seed, -2147483647.0, 2147483647.0);
	R.Float(TEXT("Seconds"), P.Seconds, 0.01, 36000);
	R.Float(TEXT("Warmup"), P.Warmup, 0, 600);
	R.Float(TEXT("ShotEvery"), P.ShotEvery, 0.01, 3600);
	R.Int(TEXT("FPS"), P.FPS, 1, 240);
	R.Path(TEXT("Record"), P.Record, TEXT("mp4"));
	R.Path(TEXT("Shot"), P.Shot, TEXT("png"));
	R.Path(TEXT("CamPath"), P.CamPath, TEXT("json"));

	if (const FString* V = R.Find(TEXT("Hour")))
	{
		FString H, M;
		double HH = 0, MM = 0;
		if (V->Split(TEXT(":"), &H, &M) && H.IsNumeric() && M.IsNumeric() && LexTryParseString(HH, *H) && LexTryParseString(MM, *M) && HH >= 0 && HH <= 24 && MM >= 0 && MM < 60)
		{
			P.Hour = float(FMath::Fmod(HH + MM / 60.0, 24.0)); P.Given.Add(TEXT("Hour"));
		}
		else
		{
			R.Float(TEXT("Hour"), P.Hour, 0, 24);
			if (P.Hour >= 24.f) P.Hour = 0.f;
		}
	}
	if (const FString* V = R.Find(TEXT("HUD")))
	{
		if (V->IsEmpty() || *V == TEXT("1") || V->Equals(TEXT("true"), ESearchCase::IgnoreCase) || V->Equals(TEXT("on"), ESearchCase::IgnoreCase)) { P.bHUD = true; P.Given.Add(TEXT("HUD")); }
		else if (*V == TEXT("0") || V->Equals(TEXT("false"), ESearchCase::IgnoreCase) || V->Equals(TEXT("off"), ESearchCase::IgnoreCase)) { P.bHUD = false; P.Given.Add(TEXT("HUD")); }
		else R.Bad(TEXT("HUD"), *V, TEXT("0, 1"));
	}
	if (const FString* V = R.Find(TEXT("Res")))
	{
		FString W, H;
		int32 X = 0, Y = 0;
		if (V->ToLower().Split(TEXT("x"), &W, &H) && LexTryParseString(X, *W) && LexTryParseString(Y, *H) && X >= 160 && Y >= 90 && X <= 7680 && Y <= 4320)
		{
			P.Res = FIntPoint(X & ~3, Y & ~1); P.Given.Add(TEXT("Res"));   // the frame converter packs 4 x 2 pixels
		}
		else R.Bad(TEXT("Res"), *V, TEXT("WIDTHxHEIGHT, e.g. 2560x1440"));
	}
	if (!P.Record.IsEmpty() && !P.Shot.IsEmpty())
	{
		P.Problems.Add(TEXT("-Record and -Shot together: -Shot is ignored"));
		P.Shot.Reset();
	}
	return P;
}

const FDinoSceneParams& FDinoSceneParams::Get()
{
	static const FDinoSceneParams P = Parse(FCommandLine::GetOriginal());
	return P;
}

FString FDinoSceneParams::ToString() const
{
	return FString::Printf(TEXT("Scene=%s Species=%s Count=%d Distance=%g Place=%s Hour=%g Weather=%s Season=%s Seed=%d Camera=%s AutoPlay=%s HUD=%d Seconds=%g Warmup=%g Res=%dx%d FPS=%d Record=%s Shot=%s CamPath=%s"),
		LexToString(Scene), LexToString(Species), Count, Distance, LexToString(Place), Hour, LexToString(Weather), LexToString(Season), Seed,
		LexToString(Camera), LexToString(AutoPlay), bHUD ? 1 : 0, Seconds, Warmup, Res.X, Res.Y, FPS, *Record, *Shot, *CamPath);
}
