#include "DinoBodyTestCommandlet.h"
#include "DinoBody.h"
#include "DinoBodyTest.h"
#include "DinoImportCommandlet.h"
#include "DinoTypes.h"
#include "HAL/FileManager.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "ReferenceSkeleton.h"

int32 UDinoBodyTestCommandlet::Main(const FString& Params)
{
	using namespace DinoImport;
	if (!FParse::Value(*Params, TEXT("GameRoot="), Root, false)) Root = FPaths::ConvertRelativePathToFull(FPaths::ProjectDir() / TEXT(".."));
	FString Bones, Json, Tests, Out;
	FParse::Value(*Params, TEXT("Bones="), Bones, false);
	FParse::Value(*Params, TEXT("Json="), Json, false);
	FParse::Value(*Params, TEXT("Tests="), Tests, false);
	FParse::Value(*Params, TEXT("Out="), Out, false);
	float Fps = 60.f, Scale = 1.f;
	FParse::Value(*Params, TEXT("Fps="), Fps);
	FParse::Value(*Params, TEXT("Scale="), Scale);
	EDinoSpecies Species = EDinoSpecies::Triceratops;
	FString Kind;
	if ((FParse::Value(*Params, TEXT("Species="), Kind) && (!Dino::Parse(Kind, Species) || Species == EDinoSpecies::None))
		|| !FMath::IsFinite(Scale) || Scale <= 0.f || !FMath::IsFinite(Fps) || Fps < 1.f || Fps > 600.f)
	{
		UE_LOG(LogDino, Error, TEXT("Invalid body test parameters: %s, %.3f x, %.1f fps"), *Kind, Scale, Fps);
		return 2;
	}
	FDinoMeshFile File;
	if (!File.Load(Abs(Bones))) { UE_LOG(LogDino, Error, TEXT("cannot read %s"), *Bones); return 2; }
	FReferenceSkeleton Ref;
	{
		FReferenceSkeletonModifier Mod(Ref, nullptr);
		TArray<FTransform> Comp;
		TArray<FName> Names;
		for (const auto& V : File.Header->GetArrayField(TEXT("bones")))
		{
			const auto O = V->AsObject();
			const auto P = O->GetArrayField(TEXT("pos")), Q = O->GetArrayField(TEXT("quat"));
			const TSharedPtr<FJsonValue> PV = O->TryGetField(TEXT("parent"));
			const int32 Parent = PV && PV->Type == EJson::Number ? (int32)PV->AsNumber() : PV && PV->Type == EJson::String ? Names.IndexOfByKey(FName(*PV->AsString())) : INDEX_NONE;
			const FTransform X(FQuat(Q[0]->AsNumber(), Q[1]->AsNumber(), Q[2]->AsNumber(), Q[3]->AsNumber()).GetNormalized(), FVector(P[0]->AsNumber(), P[1]->AsNumber(), P[2]->AsNumber()));
			const FString N = O->GetStringField(TEXT("name"));
			Mod.Add(FMeshBoneInfo(FName(*N), N, Parent), Parent < 0 ? X : X.GetRelativeTransform(Comp[Parent]));
			Comp.Add(X);
			Names.Add(FName(*N));
		}
	}
	FDinoSpeciesData D;
	D.Name = FPaths::GetBaseFilename(Bones);
	if (!D.Setup(Species, Ref, Json.IsEmpty() ? TEXT("-") : Abs(Json))) return 3;
	UE_LOG(LogDino, Display, TEXT("%s: hip %.0f cm, trunk %.0f cm, %s, walk %.2f run %.2f max %.2f m/s"), *D.Name, D.HipH, D.TrunkL, D.bBiped ? TEXT("biped") : TEXT("quadruped"), D.WalkSpeed, D.RunSpeed, D.MaxSpeed);

	TArray<FString> List;
	Tests.ParseIntoArray(List, TEXT("+"));
	if (!List.Num())
	{
		List = FDinoBodyTest::Names();
		if (D.BipedAbove > 0.f && !D.bBiped) List.Add(TEXT("rear"));
	}
	const FString Dir = Out.IsEmpty() ? FString() : Abs(Out);
	if (!Dir.IsEmpty()) IFileManager::Get().MakeDirectory(*Dir, true);
	const bool bPoseFrames = FParse::Param(*Params, TEXT("PoseFrames")) && !Dir.IsEmpty();
	bool bOk = true;
	for (const FString& N : List)
	{
		FDinoBody B;
		FDinoPose Pose;
		B.Ground.Origin = FVector::ZeroVector;
		FDinoBodyTest::SetGround(N, D, B.Ground);
		B.Init(&D, FVector(0, 0, 0), 0.f, Scale, 5);
		Pose.Init(&D, 5);
		if (N == TEXT("limp")) B.SetPain(2, 0.8f);
		TArray<FTransform> Cs;
		TArray<float> Raw, Skin;
		FDinoMotionCommand C;
		const float Dt = 1.f / Fps;
		float Slide = 0, Err = 0, MaxAcc = 0, MaxAccTime = 0, MaxErrTime = 0;
		int32 MaxAccBone = INDEX_NONE;
		double CostStep = 0, CostPose = 0;
		int32 Frames = 0, Down = 0;
		FVector Plant[4];
		bool bPl[4] = {};
		float MaxArmClearance = 0.f;
		bool bArmsReleased = false, bReturned = false;
		TArray<FVector> Prev, PrevV;
		for (float T = 0; FDinoBodyTest::Drive(N, T, 0.f, B, C); T += Dt)
		{
			if (N == TEXT("die") && T > 4.f && !B.IsCollapsing()) B.BeginCollapse(0.9f, 2);
			const double T0 = FPlatformTime::Seconds();
			B.Step(Dt, C, {});
			const double T1 = FPlatformTime::Seconds();
			Pose.Solve(B.F, Cs);
			B.F.bTeleport = false;
			CostStep += T1 - T0;
			CostPose += FPlatformTime::Seconds() - T1;
			++Frames;
			Down += B.State.Footfalls.Num();
			const FTransform Comp(FRotator(0, B.F.Yaw, 0), B.F.Pos, FVector(Scale));
			B.MuzzleWorld = Comp.TransformPosition(Cs[D.Head].TransformPosition(D.Ref[D.Head].InverseTransformPosition(D.Muzzle)));
			if (Pose.FootError * Scale > Err) { Err = Pose.FootError * Scale; MaxErrTime = T; }
			// Sliding is measured on the finished bones, not inside the solver.
			for (int32 i = 0; i < (D.bBiped ? 2 : 4); ++i)
			{
				const bool bOn = !B.F.Leg[i].bSwing && !B.F.Leg[i].bHeld;
				const FVector X = Comp.TransformPosition(Cs[D.Leg[i].End].GetLocation());
				if (bOn && !bPl[i]) Plant[i] = X;
				if (bOn) Slide = FMath::Max(Slide, (float)FVector::Dist(X, Plant[i]));
				bPl[i] = bOn;
			}
			if (D.BipedAbove > 0.f && !D.bBiped)
			{
				if (B.F.FrontSupport < .01f && B.F.Leg[2].bHeld && B.F.Leg[3].bHeld)
				{
					bArmsReleased = true;
					float Low = BIG_NUMBER;
					for (int32 i = 2; i < 4; ++i)
					{
						const FVector X = Comp.TransformPosition(Cs[D.Leg[i].End].GetLocation());
						Low = FMath::Min(Low, float(X.Z - B.Ground.Height(X.X, X.Y)) - D.Leg[i].SoleZ * Scale);
					}
					MaxArmClearance = FMath::Max(MaxArmClearance, Low);
				}
				if (bArmsReleased && B.F.FrontSupport >= 1.f && bPl[2] && bPl[3]) bReturned = true;
			}
			// Pops: acceleration of any joint relative to gravity.
			TArray<FVector> Now, Vel;
			for (const FTransform& X : Cs) Now.Add(Comp.TransformPosition(X.GetLocation()));
			if (Prev.Num()) for (int32 b = 0; b < Now.Num(); ++b) Vel.Add((Now[b] - Prev[b]) / Dt);
			if (PrevV.Num()) for (int32 b = 0; b < Now.Num(); ++b) { const float A = (float)((Vel[b] - PrevV[b]).Size() / Dt / 981.0); if (A > MaxAcc) { MaxAcc = A; MaxAccBone = b; MaxAccTime = T; } }
			PrevV = Vel;
			Prev = Now;
			if (bPoseFrames)
			{
				// Bind-to-pose transforms in component space preserve the axial
				// twist a joint position cannot convey. xyzw, then translation in cm.
				for (int32 k = 0; k < Cs.Num(); ++k)
				{
					const FTransform X = D.Ref[k].Inverse() * Cs[k];
					const FQuat R = X.GetRotation();
					const FVector P = X.GetLocation();
					Skin.Append({(float)R.X,(float)R.Y,(float)R.Z,(float)R.W,(float)P.X,(float)P.Y,(float)P.Z});
				}
			}
			Raw.Add(T); Raw.Add((float)B.F.Pos.X); Raw.Add((float)B.F.Pos.Y); Raw.Add((float)B.F.Pos.Z); Raw.Add(B.F.Yaw); Raw.Add(B.State.SpeedMS); Raw.Add((float)FMath::Fmod(B.F.Phase, 1000.0));
			for (int32 i = 0; i < 4; ++i) { Raw.Add(bPl[i] ? 1.f : 0.f); Raw.Add(B.F.Leg[i].Load); }
			for (const FVector& X : Now) { Raw.Add((float)X.X); Raw.Add((float)X.Y); Raw.Add((float)X.Z); }
			const FVector Mz = B.MuzzleWorld;
			Raw.Add((float)Mz.X); Raw.Add((float)Mz.Y); Raw.Add((float)Mz.Z);
		}
		const bool bRaiseTest = D.BipedAbove > 0.f && !D.bBiped && (N == TEXT("rear") || N == TEXT("run") || N == TEXT("gears"));
		const bool bClear = bArmsReleased && MaxArmClearance > .17f * D.HipH * Scale && (N == TEXT("run") || bReturned);
		if (bRaiseTest) UE_LOG(LogDino, Display, TEXT("HANDS %s lifted %d clearance %.1f cm returned %d"), *N, bArmsReleased, MaxArmClearance, bReturned);
		const bool bGood = Slide < 1.f && Err < 2.f && (!bRaiseTest || bClear);
		bOk &= bGood;
		if (!bGood) UE_LOG(LogDino, Display, TEXT("Max extension %s at %.3f s"), *N, MaxErrTime);
		UE_LOG(LogDino, Display, TEXT("BODY %-8s %s slide %.3f cm, stretch %.2f cm, %d steps, end speed %.2f, joint acc %.1f g (%s at %.2f s), step %.1f us, pose %.1f us"), *N, bGood ? TEXT("ok  ") : TEXT("BAD "), Slide, Err, Down, B.State.SpeedMS, MaxAcc,
			D.BoneNames.IsValidIndex(MaxAccBone) ? *D.BoneNames[MaxAccBone].ToString() : TEXT("-"), MaxAccTime, CostStep / Frames * 1e6, CostPose / Frames * 1e6);
		if (bPoseFrames && !FFileHelper::SaveArrayToFile(TArrayView<const uint8>(reinterpret_cast<const uint8*>(Skin.GetData()), Skin.Num()*sizeof(float)), *(Dir / N + TEXT(".skin"))))
		{
			UE_LOG(LogDino, Error, TEXT("Failed to save %s poses in %s"), *N, *Dir);
			bOk = false;
		}
		if (!Dir.IsEmpty()) FFileHelper::SaveArrayToFile(TArrayView<const uint8>(reinterpret_cast<const uint8*>(Raw.GetData()), Raw.Num() * sizeof(float)), *(Dir / N + TEXT(".f32")));
	}
	if (!Dir.IsEmpty())
	{
		FString S = TEXT("{\"names\":[");
		for (int32 i = 0; i < D.BoneNames.Num(); ++i) S += FString::Printf(TEXT("%s\"%s\""), i ? TEXT(",") : TEXT(""), *D.BoneNames[i].ToString());
		S += TEXT("],\"parent\":[");
		for (int32 i = 0; i < D.Parent.Num(); ++i) S += FString::Printf(TEXT("%s%d"), i ? TEXT(",") : TEXT(""), D.Parent[i]);
		S += FString::Printf(TEXT("],\"hip\":%f,\"scale\":%f}"), D.HipH, Scale);
		FFileHelper::SaveStringToFile(S, *(Dir / TEXT("rig.json")));
	}
	return bOk ? 0 : 1;
}
