// Offline runner of the motion solver: dinotest.exe scenario.json [more.json ...]   (built by Scripts/dinoanim/build.py)
#include "Dino/Test/DinoScenario.h"
#include <chrono>
#include <cstdio>
#include <fstream>
#include <iterator>
using namespace dino;
static std::string Read(const std::string& p) { std::ifstream f(p, std::ios::binary); return std::string(std::istreambuf_iterator<char>(f), {}); }
static bool Load(const std::string& p, Json& j) { std::string e; const std::string t = Read(p); if (t.empty()) { printf("cannot read %s\n", p.c_str()); return false; } if (!Json::Parse(t, j, &e)) { printf("%s: %s\n", p.c_str(), e.c_str()); return false; } return true; }

static int RunFiles(int argc, const char** argv)
{
	for (int a = 1; a < argc; ++a)
	{
		Json sc, rj, mj, aj; if (!Load(argv[a], sc)) return 1; auto S = [&](const char* k) { const Json* j = sc.Get(k); return j ? j->s : std::string(); };
		if (!Load(S("rig"), rj) || !Load(S("motion"), mj) || !Load(S("actions"), aj)) return 1;
		if (const Json* o = sc.Get("params")) { for (auto& e : mj.o) if (e.first == "params") for (auto& k : o->o) { bool f = false; for (auto& x : e.second.o) if (x.first == k.first) { x.second = k.second; f = true; } if (!f) e.second.o.push_back(k); } }
		Rig rig; if (!rig.Load(rj)) { printf("bad rig\n"); return 1; }
		Animal A; std::string err; if (!A.Init(rig, mj, aj, rj.Get("hull"), sc.Get("scale", 1), int(sc.Get("seed", 1)), &err)) { printf("init: %s\n", err.c_str()); return 1; }
		TestGround g; g.Load(sc.Get("ground")); Script s; s.Load(sc.Get("script")); const Json* st = sc.Get("start"); const V3 p0 = st ? st->Vec() : V3(); A.Teleport(V3(p0.x * 100, p0.y * 100, 0), p0.z * kD2R, g);
		const double dt = sc.Get("dt", 1.0 / 60), T = sc.Get("seconds", 6); const int n = int(T / dt + 0.5); PoseLog log; double cpu = 0, worst = 0;
		for (int i = 0; i < n; ++i)
		{
			s.Step(i * dt, A); auto t0 = std::chrono::high_resolution_clock::now(); A.Move(dt, g); A.Animate(dt, g); const double c = std::chrono::duration<double>(std::chrono::high_resolution_clock::now() - t0).count(); cpu += c; worst = std::max(worst, c);
			log.Frame(A, i * dt, nullptr);
		}
		const std::string o = S("out"), head = log.Header(A, dt, cpu / n * 1e6, worst * 1e6); std::ofstream f(o, std::ios::binary); const uint32_t hl = uint32_t(head.size()); f.write(reinterpret_cast<const char*>(&hl), 4); f.write(head.data(), hl); f.write(reinterpret_cast<const char*>(log.out.data()), std::streamsize(log.out.size() * 4));
		printf("%s: %d frames, %.1f us per frame (worst %.0f)\n", o.c_str(), n, cpu / n * 1e6, worst * 1e6);
	}
	return 0;
}
int main(int argc, char** argv) { return RunFiles(argc, const_cast<const char**>(argv)); }
/** the same as a DLL call for the warm Python worker (Scripts/dinoanim/daemon.py) */
extern "C" __declspec(dllexport) int dino_run(const char* file) { const char* a[2] = {"", file}; const int r = RunFiles(2, a); fflush(stdout); return r; }
