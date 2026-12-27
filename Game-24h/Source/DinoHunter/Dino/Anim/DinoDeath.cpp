#include "Dino/Anim/DinoDeath.h"

namespace dino
{
namespace { V3 Lim(double x, double y, double z) { return V3(x, y, z) * kD2R; } }

int Death::Add(Animal& a, const char* bone, int parent, Group g, double sd, double mf, const std::vector<std::string>& owns, const V3& end)
{
	Body B; B.bone = a.rig->Find(bone); B.parent = parent; B.grp = g; B.side = sd; const V3 j = a.bind[B.bone]; B.com = (j + end) * 0.5; B.depth = parent >= 0 ? b[parent].depth + 1 : 0;
	V3 lo(1e9, 1e9, 1e9), hi(-1e9, -1e9, -1e9);
	for (auto& o : owns) { auto it = a.hull.find(o); if (it == a.hull.end()) continue; for (auto& p : it->second) { B.pts.push_back(p * a.scale); } }
	if (B.pts.empty())
	{
		// no measured hull: a rounded box from the radii in the parameters
		const double H = a.H; double r = (g == Trunk ? (parent < 0 ? a.P.rad_hip : a.P.rad_chest) : g == Neck ? (std::string(bone) == "head" ? a.P.rad_head : a.P.rad_neck) : g == Tail ? a.P.rad_tail * (1 - 0.08 * B.depth) : a.P.rad_leg) * H; r = std::max(r, 1.0); const double wd = g == Trunk ? a.P.width * H : r;
		for (const V3& c : {j, B.com, end}) for (int k = 0; k < 8; ++k) { const double an = k * kPi / 4; const V3 d = Norm(end - j); V3 u = Norm(Cross(d, {0, 1, 0}), {0, 0, 1}), s = Norm(Cross(u, d)); B.pts.push_back(c + s * (std::cos(an) * wd) + u * (std::sin(an) * r)); }
	}
	V3 c; for (auto& p : B.pts) { lo = V3(std::min(lo.x, p.x), std::min(lo.y, p.y), std::min(lo.z, p.z)); hi = V3(std::max(hi.x, p.x), std::max(hi.y, p.y), std::max(hi.z, p.z)); } c = (lo + hi) * 0.5;
	if (g == Trunk || std::string(bone) == "head") B.com = V3(c.x, 0, c.z);
	const V3 s = (hi - lo) * 0.85; const double m = std::max(1e-4, mf); B.im = 1 / m; const double mn = 0.05 * Dot(s, s);
	B.iI = V3(12 / (m * std::max(s.y * s.y + s.z * s.z, mn)), 12 / (m * std::max(s.x * s.x + s.z * s.z, mn)), 12 / (m * std::max(s.x * s.x + s.y * s.y, mn)));
	for (auto& p : B.pts) { p = p - B.com; B.rad = std::max(B.rad, Len(p)); }
	if (parent >= 0) { B.ra = j - b[parent].com; B.rb = j - B.com; }
	b.push_back(B); return int(b.size()) - 1;
}

void Death::Begin(Animal& a, const V3& dir, bool sink, int sd)
{
	sinking = sink; const Rig& R = *a.rig; auto P = [&](const char* n) { const int i = R.Find(n); return i < 0 ? V3() : a.bind[i]; }; rest = a.pose;
	const V3 dl = YawQ(-a.root.yaw) * V3(dir.x, dir.y, 0); side = sd ? sd : std::abs(dl.y) > 0.25 * std::max(1e-6, Len(dl)) ? (dl.y > 0 ? 1 : -1) : (a.rng.U() < 0.5 ? -1 : 1);
	const double hv = a.heavy; const bool quad = a.quad;
	const int pel = Add(a, "hips", -1, Trunk, 0, 0.34, {"hips", "spine_01", "spine_02", "belly"}, P("spine_02"));
	const int che = Add(a, "spine_03", pel, Trunk, 0, quad ? 0.28 : 0.24, {"spine_03", "spine_04", "shoulder_l", "shoulder_r", "throat"}, P("neck_01")); b[che].lo = Lim(-7, -9, -9); b[che].hi = Lim(7, 9, 9);
	int p = che; const int nn = int(a.iNeck.size());
	for (int i = 0; i < nn; ++i) { const std::string n = R.bones[a.iNeck[i]].name; const V3 e = a.bind[i + 1 < nn ? a.iNeck[i + 1] : a.iHead]; p = Add(a, n.c_str(), p, Neck, 0, 0.09 / nn, {n}, e); b[p].iI = b[p].iI * 0.3; const double k = 130.0 / nn; b[p].lo = Lim(-k * 0.45, -k * 0.55, -k * 0.5); b[p].hi = Lim(k * 0.45, k * 0.75, k * 0.5); }
	p = Add(a, "head", p, Neck, 0, quad ? 0.07 : 0.06, {"head", "jaw", "chin_jaw", "chin_head"}, P("head") + a.snoutOff); b[p].lo = Lim(-25, -30, -25); b[p].hi = Lim(25, 35, 25);
	p = pel;
	const int nt = int(a.iTail.size());
	const bool club = nt==10 && R.markers.count("club") && R.markers.count("tail_tip");
	for (int i=0; i<nt; ++i)
	{
		const std::string n = R.bones[a.iTail[i]].name;
		if (club && i==5)
		{
			// A single contact body for the ossified shaft and its two lobes.
			// Bones below it inherit the same rigid transform in Output.
			std::vector<std::string> shaft;
			for (int j=i;j<nt;++j) shaft.push_back(R.bones[a.iTail[j]].name);
			p=Add(a,n.c_str(),p,Tail,0,.026,shaft,R.markers.at("tail_tip")*a.scale);
			b[p].lo=Lim(-4,-9,-11);
			b[p].hi=Lim(4,11,11);
			break;
		}
		const V3 e = i+1<nt ? a.bind[a.iTail[i+1]] : a.bind[a.iTail[i]] + Norm(a.bind[a.iTail[i]] - a.bind[a.iTail[i-1]]) * a.tailLen[i];
		const double q=1-double(i)/nt;
		p=Add(a,n.c_str(),p,Tail,0,.022*q*q+.0015,{n},e);
		b[p].lo=Lim(-6,-10,-13);
		b[p].hi=Lim(6,13,13);
	}
	for (int i = 0; i < (quad ? 4 : 2); ++i)
	{
		Leg& L = a.legs[i]; const std::string s = i & 1 ? "r" : "l"; const Group g = L.front ? Fore : Hind; const std::string n0 = (L.front ? "upperarm_" : "thigh_") + s, n1 = (L.front ? "lowerarm_" : "shin_") + s, n2 = (L.front ? "hand_" : "foot_") + s, n3 = (L.front ? "finger_" : "toes_") + s;
		const double m = L.front ? 0.6 : 1.0; const int hj = Add(a, n0.c_str(), L.front ? che : pel, g, L.side, 0.045 * m, {n0}, L.knee); const int k = Add(a, n1.c_str(), hj, g, L.side, 0.022 * m, {n1}, L.ank); const int f = Add(a, n2.c_str(), k, g, L.side, 0.012 * m, {n2, n3}, L.tip);
		// limits as rotation vectors. y: + turns a hanging segment backwards. Out to the side: x with the sign of the side
		// Limits are rotation vectors, not Unreal roll: +X rotates -Z towards +Y.
		// Inward travel stops at the ribcage before a knee can cross to the far flank.
		const double o = L.side, ab = a.P.fall_abduct + (L.side == side ? 0 : 6), ad = a.P.fall_adduct;
		b[hj].lo = Lim(std::min(o * ab, -o * ad), L.front ? -56 : quad ? -55 : -57, -12);
		b[hj].hi = Lim(std::max(o * ab, -o * ad), L.front ? 56 : quad ? 46 : 43, 12);
		const double kb = (L.kneeSgn > 0 ? WrapPi(L.a1 - L.a2) : WrapPi(L.a2 - L.a1)) * kR2D; const double op = std::max(2.0, kb - 6), cl = (quad ? 125 : 150) - kb; b[k].lo = Lim(-4, L.kneeSgn > 0 ? -op : -cl, -4); b[k].hi = Lim(4, L.kneeSgn > 0 ? cl : op, 4);
		b[f].lo = Lim(-6, quad ? -50 : -72, -6); b[f].hi = Lim(6, quad ? 50 : 72, 6); toe0[i] = (a.pose[L.b[2]].q.Inv() * a.pose[L.b[3]].q).Normalized();
	}
	// Bipeds do not stand on their arms. They still land on the shoulder,
	// elbow and hand when rolling over. Give each its own contact support.
	if (!quad) for (int i = 0; i < 2; ++i)
	{
		const std::string suffix = i ? "_r" : "_l";
		const std::string u = "upperarm" + suffix, l = "lowerarm" + suffix,
			m = "hand" + suffix, f = "finger" + suffix;
		if (R.Find(u)<0 || R.Find(l)<0 || R.Find(m)<0 || R.Find(f)<0) continue;
		const double sign = i ? 1.0 : -1.0;
		const int humerus = Add(a,u.c_str(),che,Fore,sign,.008,{u},P(l.c_str()));
		const int radius = Add(a,l.c_str(),humerus,Fore,sign,.0045,{l},P(m.c_str()));
		const int wrist = Add(a,m.c_str(),radius,Fore,sign,.0025,{m,f},P(f.c_str()));
		b[humerus].lo = Lim(i ? -16 : -35,-48,-18);
		b[humerus].hi = Lim(i ? 35 : 16,45,18);
		b[radius].lo = Lim(-8,-33,-9);
		b[radius].hi = Lim(8,47,9);
		b[wrist].lo = Lim(-20,-31,-14);
		b[wrist].hi = Lim(20,37,14);
	}
	// state from the living animal, now and one frame ago
	double tm = 0; for (Body& B : b) { tm += 1 / B.im; } mass = tm;
	for (Body& B : b)
	{
		const BoneX& n = a.worldPose[B.bone]; const BoneX& o = a.worldPrev[B.bone]; const V3 c = B.com - a.bind[B.bone]; B.q = n.q; B.x = n.p + n.q * c; const double idt = 1.0 / std::max(1e-3, a.lastDt);
		B.v = (B.x - (o.p + o.q * c)) * idt; B.w = Log(n.q * o.q.Inv()) * idt; const double vl = Len(B.v), mx = 2200; if (vl > mx) B.v *= mx / vl; const double wl = Len(B.w); if (wl > 8) B.w *= 8 / wl;
		if (B.parent >= 0) { B.rel0 = (b[B.parent].q.Inv() * B.q).Normalized(); B.e0 = Log(B.rel0); }
		B.pen = -1;
	}
	// muscles: stiffness relative to the weight they carry; when they let go
	const double W = kG * a.H * mass, slow = Lerp(0.7, 1.0, hv) * (sink ? 1.6 : 1.0); 
	for (Body& B : b)
	{
		const bool weak = B.side == side; B.limp = B.rel0;
		switch (B.grp)
		{
		case Trunk: B.k0 = W * 3.0; B.fadeT = 0.3; B.fadeD = 1.5; B.kEnd = 0.5; B.limp = Exp(V3(side * 0.03, 0.02, side * 0.05)); break;
		case Fore: B.k0 = W * (B.depth == 1 ? 0.9 : 0.8); B.fadeT = (weak ? 0.0 : 0.26) * slow; B.fadeD = (weak ? 0.24 : 0.50) * slow; B.kEnd = 0.003; break;
		case Hind: B.k0 = W * (B.depth == 1 ? 1.2 : 1.0); B.fadeT = quad ? (weak ? 0.08 : 0.42) * slow : (B.depth == 1 ? 0.30 : weak ? 0.0 : 0.16) * slow; B.fadeD = (quad ? (weak ? 0.30 : 0.55) : B.depth == 1 ? 0.6 : weak ? 0.22 : 0.40) * slow; B.kEnd = a.P.fall_tone; break;
		case Neck: B.k0 = W * 0.22; B.fadeT = 0.20 * slow; B.fadeD = 0.9 * slow; B.kEnd = 0.012; B.limp = Exp(V3(0, 0.05, 0)); break;
		case Tail: B.k0 = W * 0.16 * std::pow(0.72, B.depth - 1); B.fadeT = 0.15 * slow; B.fadeD = 0.9 * slow; B.kEnd = a.P.fall_tail; B.limp = Exp(Log(B.rel0) * 0.3); break;
		}
		if (B.grp == Hind || B.grp == Fore) { if (B.depth == (B.grp == Fore ? 2 : 1)) B.limp = Exp(V3(0, (B.grp == Fore ? -0.12 : -0.10), 0)); else B.limp = Exp(V3(0, B.hi.y > -B.lo.y ? 0.35 : -0.35, 0)); }
		if (B.grp == Fore && !quad)
		{
			B.k0 *= .028;
			B.limp = Exp(V3(0, B.depth == 2 ? .14 : -.23, 0));
		}
		if (B.grp == Hind && !quad)
		{
			if (B.depth == 1) B.limp = Exp(V3(B.side*.07, -.15, 0));
			if (B.depth == 2) B.limp = Exp(V3(0, std::min(B.hi.y, a.P.fall_knee * kD2R), 0));
			if (B.depth == 3) B.limp = Exp(V3(0, -.19, 0));
		}
	}
	pushDir = Norm(V3(dir.x, dir.y, 0), {0, 0, 0}); if (Len(dir) < 1e-6) pushDir = {}; center = a.root.pos; t = 0; settled = false;
}

void Death::Substep(Animal& a, double h, const Ground& g)
{
	const double hv = a.heavy;
	for (Body& B : b) { B.px = B.x; B.pq = B.q; B.v.z -= kG * h; B.x += B.v * h; Rotate(B, B.w * h); B.lastN = 0; }
	// a gentle roll towards the chosen side while the legs give way; the shot pushes a little
	{
		const V3 fwd = b[0].q * V3(1, 0, 0), up = b[0].q * V3(0, 0, 1); const double lying = std::acos(Clamp(up.z, -1, 1)); const double want = Smooth(1.52, 1.25, lying) * Smooth(0.05, 1.0, t) * Smooth(5.0, 3.2, t);
		const double k = a.P.death_roll * (sinking ? 1.1 : 1.0) * Lerp(9.0, 8.5, hv) * std::sqrt(200.0 / a.H) * h * h * want; for (int i = 0; i < 2; ++i) Rotate(b[i], fwd * (-side * k));
		// not over onto the back: broad sides and stiff legs stop the roll
		if (lying > 1.2) { const double w = Dot(b[0].w, fwd), c = (1 - std::exp(-7.0 * h)) * Smooth(1.2, 1.5, lying); for (int i = 0; i < 2; ++i) b[i].w -= fwd * (w * c); const double sd = Dot(b[0].q * V3(0, 1, 0), V3(0, 0, 1)); if (lying > 1.65) for (int i = 0; i < 2; ++i) Rotate(b[i], fwd * ((sd < 0 ? 1.0 : -1.0) * 12.0 * h * h * Smooth(1.65, 2.0, lying))); } if (t < 0.12) for (int i = 0; i < 2; ++i) b[i].x += pushDir * (Lerp(220, 60, hv) * h * h / 0.12);
	}
	auto ang = [&](Body* A, Body& B, const V3& err, double comp) { const double e = Len(err); if (e < 1e-7) return; const V3 n = err / e; const double w1 = A ? Dot(n, InvI(*A, n)) : 0, w2 = Dot(n, InvI(B, n)); const double l = e / (w1 + w2 + comp / (h * h)); if (A) Rotate(*A, InvI(*A, n) * -l); Rotate(B, InvI(B, n) * l); };
	for (int it = 0; it < 2; ++it)
	{
		for (size_t i = 1; i < b.size(); ++i)
		{
			Body& B = b[i]; Body& A = b[B.parent];
			if (it == 0)
			{
				const double u = Smooth(B.fadeT, B.fadeT + B.fadeD, t); const double k = B.k0 * std::pow(std::max(1e-4, B.kEnd), u); const Q4 tr = Slerp(B.rel0, B.limp, Smooth(B.fadeT, B.fadeT + B.fadeD * 2.5, t)); ang(&A, B, Log((A.q * tr) * B.q.Inv()), 1.0 / k);
			}
			const V3 e = Log(A.q.Inv() * B.q); const double wide = Smooth(2.0, 0.3, t); auto lim = [wide](double v, double lo, double hi, double v0) { return Clamp(v, Lerp(lo, std::min(lo, v0), wide), Lerp(hi, std::max(hi, v0), wide)); }; const V3 c(lim(e.x, B.lo.x, B.hi.x, B.e0.x), lim(e.y, B.lo.y, B.hi.y, B.e0.y), lim(e.z, B.lo.z, B.hi.z, B.e0.z)); if (Len(c - e) > 1e-5) { V3 er = Log((A.q * Exp(c)) * B.q.Inv()); const double el = Len(er); if (el > 0.02) er *= 0.02 / el; ang(&A, B, er, 1e-9 / mass); }
		}
		for (size_t i = 1; i < b.size(); ++i)
		{
			Body& B = b[i]; Body& A = b[B.parent]; const V3 r1 = A.q * B.ra, r2 = B.q * B.rb; const V3 d = (A.x + r1) - (B.x + r2); const double l = Len(d); if (l < 1e-6) continue; const V3 n = d / l;
			const V3 c1 = Cross(r1, n), c2 = Cross(r2, n); const double w1 = A.im + Dot(c1, InvI(A, c1)), w2 = B.im + Dot(c2, InvI(B, c2)); const V3 p = n * (l / (w1 + w2)); A.x -= p * A.im; Rotate(A, InvI(A, Cross(r1, p)) * -1.0); B.x += p * B.im; Rotate(B, InvI(B, Cross(r2, p)));
		}
		// ground, once per substep
		if (it == 1) for (Body& B : b)
		{
			if (B.pen < 0) { B.pen = 0; for (const V3& q : B.pts) { const V3 w = B.x + B.q * q; B.pen = std::max(B.pen, g.Height(w.x, w.y) - w.z); } } // what was in the ground at the start comes out slowly
			const double sunk = B.pen * std::exp(-1.6 * t);
			const double gh = g.Height(B.x.x, B.x.y); if (B.x.z - B.rad > gh + 60) { continue; }
			for (const V3& q : B.pts)
			{
				V3 r = B.q * q; V3 w = B.x + r; if (w.z > gh + 0.7 * B.rad + 25) continue; const double d = g.Height(w.x, w.y) - sunk - w.z; if (d <= 0) continue; const V3 n(0, 0, 1); const V3 cn = Cross(r, n); const double wn = B.im + Dot(cn, InvI(B, cn)); const double ln = std::min(d, 400.0 * h + 0.3) / wn; V3 p = n * ln; B.x += p * B.im; Rotate(B, InvI(B, Cross(r, p)));
				// friction: hold the point where it was
				r = B.q * q; const V3 now = B.x + r, before = B.px + B.pq * q; V3 s = now - before; s.z = 0; const double sl = Len(s); if (sl > 1e-6) { const V3 u = s / sl; const V3 cu = Cross(r, u); const double wt = B.im + Dot(cu, InvI(B, cu)); const double lt = std::min(sl / wt, (B.grp == Trunk ? 0.6 : Lerp(0.55, 0.15, Smooth(0.8, 1.6, t))) * ln); p = u * -lt; B.x += p * B.im; Rotate(B, InvI(B, Cross(r, p))); }
				B.touch = true; B.lastN += ln;
			}
		}
	}
	const double damp = Lerp(0.25, 1.6, Smooth(1.2, 3.0, t)) + (hv > 0.5 ? 0.1 : 0.2), ad = Lerp(1.2, 5.0, Smooth(1.0, 3.0, t));
	for (Body& B : b) { B.v = (B.x - B.px) / h * std::exp(-damp * h); B.w = Log(B.q * B.pq.Inv()) / h * std::exp(-(B.grp == Tail || B.grp == Neck ? 0.35 : 1.0) * ad * h); if (B.touch && B.lastN > 0) { B.w *= std::exp(-3.0 * h); } const double up = Lerp(260, 90, hv) * std::sqrt(a.H / 200); if (B.v.z > up && t > 0.25) B.v.z = up; const double wm = Lerp(13, 7, hv) * (B.grp == Trunk ? 0.6 : 1), wl = Len(B.w); if (wl > wm) B.w *= wm / wl; }
	// joint friction
	const double jf = 1 - std::exp(-(4.0 + 5.0 * Smooth(0.8, 2.5, t)) * h); for (size_t i = 1; i < b.size(); ++i) { Body& B = b[i]; const Body& A = b[B.parent]; B.w += (A.w - B.w) * (B.grp == Tail ? jf * 0.3 : jf); }
	t += h;
}

void Death::Step(Animal& a, double dt, const Ground& g)
{
	if (!settled)
	{
		const double pre0 = b[0].v.z, pre1 = b[1].v.z; const int n = std::max(1, int(std::ceil(dt / 0.0026))); for (Body& B : b) B.touch = false; for (int i = 0; i < n; ++i) Substep(a, dt / n, g);
		// events: trunk and head hit the ground
		const int hd = int(a.iNeck.size()) + 2; const int id[3] = {0, 1, hd}; const double pre[3] = {pre0, pre1, 0}; for (int k = 0; k < 3; ++k) if (!bodyFall[k] && b[id[k]].touch) { bodyFall[k] = true; Event e; e.type = Event::BodyFall; e.pos = b[id[k]].x; e.pos.z = g.Height(e.pos.x, e.pos.y); e.strength = Sat(std::abs(k < 2 ? pre[k] : b[hd].v.z) / 500); e.leg = k; e.name = k == 0 ? "hips" : k == 1 ? "chest" : "head"; a.events.push_back(e); }
		double m = 0; for (Body& B : b) m = std::max(m, Len(B.v) + Len(B.w) * B.rad * 0.5); quiet = m < 0.03 * a.H ? quiet + dt : 0;
		if ((quiet > 0.8 && t > 2.5) || t > 14) { settled = true; Event e; e.type = Event::Settled; e.pos = b[0].x; a.events.push_back(e); }
	}
	center = b[0].x; Output(a,g);
}

void Death::Output(Animal& a,const Ground& g)
{
	const Q4 iy = YawQ(-a.root.yaw); auto Put = [&](int bone, const Q4& q, const V3& p) { if (bone >= 0) { a.pose[bone].q = (iy * q).Normalized(); a.pose[bone].p = iy * (p - a.root.pos) * (1.0 / a.scale); a.pose[bone].s = {1, 1, 1}; } };
	auto Bone = [&](const Body& B) { return B.x + B.q * (a.bind[B.bone] - B.com); }; const Rig& R = *a.rig; const Body &H = b[0], &C = b[1];
	std::vector<char> done(a.pose.size(), 0); auto Mark = [&](int i) { if (i >= 0) done[i] = 1; };
	Put(a.iHips, H.q, Bone(H)); Mark(a.iHips);
	{ const V3 rel = Log(H.q.Inv() * C.q); V3 p = Bone(H); Q4 q = H.q; int prev = a.iHips; const double w[4] = {0.2, 0.55, 1, 1}; for (int i = 0; i < 4; ++i) { p += q * (a.bind[a.iSpine[i]] - a.bind[prev]); q = (H.q * Exp(rel * w[i])).Normalized(); if (i == 2) p = Bone(C); Put(a.iSpine[i], q, p); Mark(a.iSpine[i]); prev = a.iSpine[i]; } }
	for (size_t i = 2; i < b.size(); ++i) { Put(b[i].bone, b[i].q, Bone(b[i])); Mark(b[i].bone); }
	Mark(0); a.pose[0] = BoneX(); const double u = Smooth(0.1, 1.2, t);
	for (size_t i = 1; i < a.pose.size(); ++i)
	{
		if (done[i]) continue; const int p = R.bones[i].parent; const BoneX& P = a.pose[p]; const std::string& n = R.bones[i].name; const Q4 r0 = (rest[p].q.Inv() * rest[i].q).Normalized(); Q4 rel = r0;
		if (n == "jaw") rel = Slerp(r0, PitchQ(-0.22 * a.P.jaw_max * kD2R), u);
		else if (n[0] == 'l' && n[1] == 'i') rel = Slerp(r0, PitchQ(-0.55 * a.P.lid_max * kD2R), Smooth(0.5, 2.5, t)); else if (n[0] == 'e') rel = Slerp(r0, PitchQ(-0.10), u);
		else if (n.compare(0, 4, "toes") == 0 || n.compare(0, 6, "finger") == 0) rel = Slerp(r0, PitchQ(-0.28), u); else if (n.compare(0, 8, "shoulder") == 0) rel = Slerp(r0, Q4(), u); else if (n.compare(0, 8, "upperarm") == 0 || n.compare(0, 8, "lowerarm") == 0 || n.compare(0, 4, "hand") == 0) rel = Slerp(r0, PitchQ(0.1), u); else rel = Slerp(r0, Q4(), u);
		// Fingers, toes and the mandible inherit the rigid contact of the
		// parent. Relax a loose digit only as far as the ground permits.
		const bool digit = n.compare(0,4,"toes")==0 || n.compare(0,6,"finger")==0;
		if (digit || n=="jaw")
		{
			const auto samples = a.hull.find(digit ? n : "chin_jaw");
			if (samples!=a.hull.end())
			{
				auto clears = [&](const Q4& angle)
				{
					for (const V3& at : samples->second)
					{
						const V3 pt = a.bind[i] - a.bind[p] + angle * (at*a.scale-a.bind[i]);
						const V3 v = a.ToWorld(P.p*a.scale+P.q*pt);
						if (v.z < g.Height(v.x,v.y) + .08*a.scale) return false;
					}
					return true;
				};
				if (!clears(rel))
				{
					double lo=0., hi=1.;
					if (clears(Q4())) for (int step=0;step<7;++step)
					{
						const double q=.5*(lo+hi);
						if (clears(Slerp(Q4(),rel,q))) lo=q;
						else hi=q;
					}
					rel=Slerp(Q4(),rel,lo);
				}
			}
		}
		a.pose[i].q = (P.q * rel).Normalized(); a.pose[i].p = P.p + P.q * ((a.bind[i] - a.bind[p]) * (1.0 / a.scale)); a.pose[i].s = {1, 1, 1};
	}
	a.headWorld = a.ToWorld(a.pose[a.iHead].p * a.scale); a.mouthWorld = a.ToWorld((a.pose[a.iHead].p * a.scale) + a.pose[a.iHead].q * a.mouthOff);
}
} // namespace dino
