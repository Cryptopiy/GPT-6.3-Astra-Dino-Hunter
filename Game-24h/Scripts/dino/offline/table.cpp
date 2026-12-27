// The wound model without the engine: table of typical shots, random shots. Built and fed by run.py
#include "Dino/DinoShotCases.h"
#include <fstream>
#include <sstream>
#include <chrono>
static const char* On[] = {"None","Skin","Muscle","Bone","Armour","Brain","Spine","Heart","Lung","Liver","Gut","Artery","Leg"};
static bool Read(const char* File, FDinoBodyModel& M)
{
	std::ifstream f(File); if (!f) return false; std::string w; std::map<std::string, int> Ix; auto V = [&] { FVector3f p; f >> p.X >> p.Y >> p.Z; return p; }; auto Bones = [&](TSet<int32>& S) { int n; f >> n; while (n--) { int b; f >> b; S.Add(b); } };
	while (f >> w)
	{
		if (w == "species") { int s, q; f >> M.Key.s >> s >> M.MassKg >> M.LengthM >> M.HipM >> M.TopSpeed >> M.FleeSeconds >> M.HideCm >> M.HideSigma >> q; M.Species = EDinoSpecies(s); M.bQuadruped = q; }
		else if (w == "bone") { std::string n; int p; f >> n >> p; M.BoneNames.Add(FName(n)); M.Parents.Add(p); M.Bind.Add(V()); }
		else if (w == "marker") { std::string n; f >> n; M.Markers.Add(FName(n), V()); }
		else if (w == "organ") { FDinoOrgan O; std::string n, s; int k; f >> n >> k >> O.Bone >> s; O.Name = FName(n); O.Organ = EDinoOrgan(k); O.Center = V(); if (s == "capsule") { O.Shape = FDinoOrgan::EShape::Capsule; O.B = V(); f >> O.R; } else { O.Shape = s == "ribs" ? FDinoOrgan::EShape::Ribs : FDinoOrgan::EShape::Ellipsoid; O.Axes = V(); f >> O.Rot.X >> O.Rot.Y >> O.Rot.Z >> O.Rot.W >> O.Thickness >> O.Pitch >> O.Width >> O.Slant; } M.Organs.Add(O); }
		else if (w == "fill") { int k; FDinoTissue T; TSet<int32> S; f >> k >> T.Density >> T.Sigma; Bones(S); for (int b : S.s) M.Fills.Add(b, {EDinoOrgan(k), T}); }
		else if (w == "armour") { FDinoArmour A; f >> A.MinNormalZ >> A.MinZ >> A.Thickness >> A.Sigma >> A.Coverage >> A.DeflectDeg >> A.Cell; Bones(A.Bones); M.Armour.Add(A); }
		else if (w == "weapon0") { FDinoWeaponDef W; W.Points.Add({0, V()}); M.Weapons.Add(W); }
		else if (w == "skin") { std::string b; int nv, nt; f >> b >> nv >> nt; FILE* g = std::fopen(b.c_str(), "rb"); M.P.SetNum(nv); M.T.SetNum(nt); M.Kind.SetNum(nt); M.BI.SetNum(nv * 4); M.BW.SetNum(nv * 4); size_t r = fread(M.P.GetData(), 12, nv, g); r = fread(M.T.GetData(), 12, nt, g); r = fread(M.Kind.GetData(), 1, nt, g); r = fread(M.BI.GetData(), 1, nv * 4, g); r = fread(M.BW.GetData(), 2, nv * 4, g); std::fclose(g);
			for (int i=0;i<nt;++i) if (M.Kind[i]==5) { M.bSculptedArmour=true; break; }
			M.BoneSpheres.SetNum(M.Bind.Num()); for (int i = 0; i < M.Bind.Num(); ++i) { FVector3f lo(1e9f), hi(-1e9f); bool any = false; for (int v = 0; v < nv; ++v) for (int k = 0; k < 4; ++k) if (M.BI[v * 4 + k] == i && M.BW[v * 4 + k] > 3000) { FVector3f p = M.P[v]; lo = -((-lo).ComponentMax(-p)); hi = hi.ComponentMax(p); any = true; } M.BoneSpheres[i] = any ? FSphere3f((lo + hi) * .5f, ((hi - lo) * .5f).Size()) : FSphere3f(); } }
	}
	return M.P.Num() > 0;
}
int main(int argc, char** argv)
{
	const bool bFuzz = std::string(argv[1]) == "fuzz";
	if (!bFuzz) std::printf("| species | shot | organs hit (J left there) | depth cm | exit | time to collapse s | run m | lies down s | blood left | trail ml/m |\n|---|---|---|---|---|---|---|---|---|---|\n");
	for (int a = 2; a < argc; ++a)
	{
		FDinoBodyModel M; if (!Read(argv[a], M)) { std::printf("cannot read %s\n", argv[a]); return 1; }
		TArray<FMatrix44f> Skin; Skin.Init(FMatrix44f::Identity, M.Bind.Num()); FDinoPosedSkin Posed; Posed.P = M.P;
		if (std::string(argv[1])=="armour")
		{
			if (!M.bSculptedArmour) { std::printf("No labelled plates on %s\n",M.Key.s.c_str()); return 2; }
			// Sweep adjacent samples across the same mantle. The result must
			// agree with the label on the very triangle that was struck.
			for (float speed : {585.f,760.f,872.f})
			{
				int plates=0,stops=0,bounces=0,soft=0,bad=0,seams=0,both=0;
				for (int x=-95;x<=241;x+=7)
				{
					int prev=-1;
					for (int y=-110;y<=110;y+=4)
					{
						FDinoShotInput In; In.A=FVector3f(float(x),float(y),410.f);
						In.Dir=FVector3f(0,0,-1); In.Speed=speed; In.Length=500.f;
						In.Seed=104; In.AnimalKg=M.MassKg;
						FDinoShotResult R;
						if (!DinoBallistics::Trace(M,Skin,Posed,In,R)) continue;
						bool sawArmour=false;
						for (const auto& K:R.Damage) if (K.Organ==EDinoOrgan::Armour) sawArmour=true;
						const bool hard=R.Entry.Kind==5;
						if (prev>=0 && prev!=int(hard)) ++seams;
						prev=int(hard);
						if (hard!=sawArmour || hard!=(M.Kind[R.Entry.Tri]==5)) ++bad;
						if (hard)
						{
							++plates; stops+=R.bArmourStop; bounces+=R.bRicochet;
							both+=R.bArmourStop && R.bRicochet;
						}
						else if (R.Entry.Kind==0) ++soft;
					}
				}
				std::printf("%s %.0f: plates %d stop %d ricochet %d pass %d skin %d changes %d mismatches %d\n",
					M.Key.s.c_str(),speed,plates,stops,bounces,plates-stops-bounces,soft,seams,bad);
				if (!plates || !stops || !bounces || !soft || !seams || bad || both) return 3;
			}
			continue;
		}
		if (!bFuzz)
		{
			for (const auto& C : DinoShots::Cases(M))
			{
				const auto A = DinoShots::Average(M, Skin, Posed, C, 760.f); if (!A.bHit) { std::printf("| %s | %s | MISSED |\n", M.Key.s.c_str(), C.Name); continue; }
				std::string o; std::set<int> seen; for (const auto& D : A.R.Damage) { char b[64]; if (D.bNear) snprintf(b, 64, "~%s ", On[int(D.Organ)]); else snprintf(b, 64, "%s %.0f, ", D.Organ == EDinoOrgan::Bone || D.Organ == EDinoOrgan::Leg ? D.Name.s.c_str() : On[int(D.Organ)], D.Energy); if (!D.bNear || seen.insert(int(D.Organ)).second) o += b; }
				char ex[40], cl[40]; if (A.R.bRicochet) strcpy(ex, "ricochet"); else if (A.R.bArmourStop) strcpy(ex, "armour holds"); else if (A.R.bExit) snprintf(ex, 40, "%.0f J", A.R.EnergyOut); else strcpy(ex, "no"); if (!A.nDead) strcpy(cl, "lives"); else if (A.nDead < 5) snprintf(cl, 40, "%.0f (%d of 5)", A.Collapse, A.nDead); else snprintf(cl, 40, "%.0f", A.Collapse);
				std::printf("| %s | %s | %s | %.0f | %s | %s | %.0f | %s | %.2f | %.1f |\n", M.Key.s.c_str(), C.Name, o.c_str(), A.R.Depth, ex, cl, A.Run, A.nLie ? std::to_string(int(A.Lie)).c_str() : "-", A.Blood, A.Trail);
			}
			continue;
		}
		FRandomStream R(a); TArray<FMatrix44f> Comp; Comp.SetNum(M.Bind.Num());
		for (int b = 0; b < M.Bind.Num(); ++b) { FMatrix44f L, S; const FQuat4f Q(FVector3f(R.VRand()), R.FRandRange(-.18f, .18f)); const FVector3f x = Q.RotateVector({1, 0, 0}), y = Q.RotateVector({0, 1, 0}), z = Q.RotateVector({0, 0, 1}); L.M[0][0] = x.X; L.M[0][1] = x.Y; L.M[0][2] = x.Z; L.M[1][0] = y.X; L.M[1][1] = y.Y; L.M[1][2] = y.Z; L.M[2][0] = z.X; L.M[2][1] = z.Y; L.M[2][2] = z.Z; const int p = M.Parents[b]; L.T = p >= 0 ? M.Bind[b] - M.Bind[p] : M.Bind[b]; Comp[b] = p >= 0 ? L * Comp[p] : L; S.T = -M.Bind[b]; Skin[b] = S * Comp[b]; }
		auto T0 = std::chrono::steady_clock::now(); Posed.Pose(M, Skin); auto T1 = std::chrono::steady_clock::now(); int Hits = 0, Bad = 0, Ex = 0, Lost = 0, Dead = 0, Bent = 0; float Gap = 0; const int N = 4000;
		for (int i = 0; i < N; ++i)
		{
			FDinoShotInput In; In.Dir = FVector3f(R.VRand()); In.A = Posed.P[R.RandRange(0, Posed.P.Num() - 1)] + FVector3f(R.VRand()) * 5.f - In.Dir * 3000.f; In.Length = 6000.f; In.Speed = R.FRandRange(300, 890); In.AnimalKg = M.MassKg * R.FRandRange(.3f, 1.2f); In.Seed = i; FDinoShotResult O; const bool h = DinoBallistics::Trace(M, Skin, Posed, In, O);
			if (h && !FDinoPosedSkin::MayTouch(M, Skin, In.A, In.Dir, In.Length)) ++Lost; if (!h) continue; ++Hits; Ex += O.bExit; Bent += O.bExit && (O.OutDir | In.Dir) < .9999f; float Sum = O.EnergyOut; for (auto& D : O.Damage) Sum += D.Energy; bool ok = std::fabs(Sum - O.EnergyIn) < .02f * O.EnergyIn + 25 && O.Path.Num() && !O.OutDir.ContainsNaN();
			for (int k = 0; k < O.Path.Num(); ++k) { ok &= O.Path[k].EnergyOut <= O.Path[k].EnergyIn + .01f && !O.Path[k].Out.ContainsNaN(); if (k) Gap = std::max(Gap, float((O.Path[k].In - O.Path[k - 1].Out).Size())); }
			if (!ok && ++Bad < 4) std::printf("  bad shot %d: in %.0f sum %.0f out %.0f path %d exit %d ricochet %d\n", i, O.EnergyIn, Sum, O.EnergyOut, O.Path.Num(), O.bExit, O.bRicochet);
			FDinoBodyState S; S.Init(In.AnimalKg, .5f); S.Shot(O, M.bQuadruped, i); for (int k = 0; k < 3000 && !S.Get().bDead; ++k) S.Step(.1f, .8f); const auto& C = S.Get(); Dead += C.bDead; if (!(C.Blood >= 0 && C.Blood <= 1 && C.Speed >= 0 && C.Speed <= 1 && C.ExternalMlPerS >= 0)) { ++Bad; std::printf("  bad state\n"); }
		}
		auto T2 = std::chrono::steady_clock::now(); std::printf("%s: %d hits of %d, %d exits (%d turned), %d dead within 5 min, %d lost by the broad phase, %d BAD, gap %.2f cm, pose %.2f ms, shot+life %.3f ms\n", M.Key.s.c_str(), Hits, N, Ex, Bent, Dead, Lost, Bad, Gap, std::chrono::duration<double>(T1 - T0).count() * 1e3, std::chrono::duration<double>(T2 - T1).count() * 1e3 / N);
	}
}
