#pragma once
// The dying animal: an articulated body (extended position based dynamics, small substeps) whose muscles let go group by group.
// It starts exactly in the living pose with the living velocities, touches the same Ground as the feet, settles and freezes.
#include "DinoSolver.h"

namespace dino
{
class Death
{
public:
	bool settled = false; double t = 0; V3 center;      // world position under the hips, the root follows it
	void Begin(Animal& a, const V3& dir, bool sink, int side);
	void Step(Animal& a, double dt, const Ground& g);

private:
	enum Group { Trunk, Neck, Tail, Hind, Fore };
	struct Body
	{
		int bone = -1, parent = -1; Group grp = Trunk; double side = 0; int depth = 0;
		V3 com;                       // bind space (scaled)
		V3 x, v, w, px; Q4 q, pq; double im = 1; V3 iI;  // inverse mass, inverse inertia (local diagonal)
		V3 ra, rb;                    // joint anchor in parent and own local frame (from the centres of mass)
		V3 lo, hi, e0; Q4 rel0, limp; double k0 = 0; double fadeT = 0, fadeD = 0.4, kEnd = 0;
		std::vector<V3> pts; double rad = 0; double lastN = 0, pen = 0; bool touch = false; double hitV = 0;
	};
	std::vector<Body> b; std::vector<int> ofBone; double mass = 1; double quiet = 0; double fell = 0; bool bodyFall[3] = {false, false, false};
	V3 pushDir; double pushT = 0; int side = 1; std::vector<BoneX> rest; double toeRel[4] = {0, 0, 0, 0}; Q4 toe0[4]; double e0 = 0; bool sinking = false;
	int Add(Animal& a, const char* bone, int parent, Group g, double sideSign, double massFrac, const std::vector<std::string>& owns, const V3& end);
	void Substep(Animal& a, double h, const Ground& g);
	V3 InvI(const Body& B, const V3& v) const { const V3 l = B.q.Inv() * v; return B.q * V3(l.x * B.iI.x, l.y * B.iI.y, l.z * B.iI.z); }
	void Rotate(Body& B, const V3& d) { B.q = (Exp(d) * B.q).Normalized(); }
	void Output(Animal& a,const Ground& g);
};
} // namespace dino
