#include "Dino/Anim/DinoSolver.h"
#include "Dino/Anim/DinoDeath.h"

namespace dino
{
namespace
{
	const char* const kCh[] = {
#define X(n) #n,
		DINO_CHANNELS(X)
#undef X
	};
	int FindCh(const std::string& s) { for (int i = 0; i < C_Num; ++i) if (s == kCh[i]) return i; return -1; }
	inline double Ang(double x, double z) { return std::atan2(x, -z); }          // sagittal angle of a leg segment, + = forward of straight down
	inline Q4 LegRot(double a) { return {0, -std::sin(a * 0.5), 0, std::cos(a * 0.5)}; } // turns a hanging segment forward by a
	const int kLegCh[4] = {C_HLw, C_HRw, C_FLw, C_FRw};
	const double kSpineW[4] = {0.22, 0.48, 0.76, 1.0};
}

Animal::Animal() { for (double& c : ch) c = 0; for (double& c : chPrev) c = 0; }
Animal::~Animal() { delete death; }

bool Animal::Init(const Rig& R, const Json& motion, const Json& common, const Json* hullJ, double sc, int sd, std::string* err)
{
	auto Fail = [err](const std::string& m) { if (err) *err = m; return false; };
	rig = &R; scale = sc; seed = sd; rng.s = uint32_t(sd) * 2654435761u + 12345u; for (int i = 0; i < 8; ++i) rng.Next();
	bind.clear(); for (auto& b : R.bones) bind.push_back(b.p * sc);
	auto need = [&](const char* n) { const int i = R.Find(n); return i; };
	iHips = need("hips"); if (iHips < 0) return Fail("rig has no hips");
	for (int i = 0; i < 4; ++i) { char n[16]; snprintf(n, sizeof n, "spine_%02d", i + 1); if ((iSpine[i] = need(n)) < 0) return Fail(std::string("rig has no ") + n); }
	for (int i = 1; i < 12; ++i) { char n[16]; snprintf(n, sizeof n, "neck_%02d", i); const int k = R.Find(n); if (k >= 0) iNeck.push_back(k); }
	for (int i = 1; i < 20; ++i) { char n[16]; snprintf(n, sizeof n, "tail_%02d", i); const int k = R.Find(n); if (k >= 0) iTail.push_back(k); }
	if ((iHead = need("head")) < 0 || iNeck.empty() || iTail.empty()) return Fail("rig needs neck, head and tail");
	iJaw = need("jaw"); iEye[0] = need("eye_l"); iEye[1] = need("eye_r"); iLid[0] = need("lid_l"); iLid[1] = need("lid_r"); iThroat = need("throat"); iBelly = need("belly");
	auto mark = [&](const char* n, const V3& def) { auto it = R.markers.find(n); return it == R.markers.end() ? def : it->second * sc; };

	quad = motion.Get("quad", 1.0) > 0; heavy = motion.Get("heavy", 1.0); nLegs = quad ? 4 : 2;
	const char* names[2][5] = {{"thigh_", "shin_", "foot_", "toes_", "toetip_"}, {"upperarm_", "lowerarm_", "hand_", "finger_", "fingertip_"}};
	for (int i = 0; i < 4; ++i)
	{
		Leg& L = legs[i]; L = Leg(); L.id = i; L.front = i >= 2; const std::string sd2 = (i & 1) ? "r" : "l"; L.side = (i & 1) ? 1 : -1;
		for (int k = 0; k < 4; ++k) if ((L.b[k] = R.Find(names[L.front][k] + sd2)) < 0) return Fail(std::string("rig has no ") + names[L.front][k] + sd2);
		if (L.front) L.scap = R.Find("shoulder_" + sd2);
		L.hip = bind[L.b[0]]; L.knee = bind[L.b[1]]; L.ank = bind[L.b[2]]; L.ball = bind[L.b[3]];
		L.tip = mark((std::string(names[L.front][4]) + sd2).c_str(), L.ball + V3(L.ball.z * 1.5, 0, -L.ball.z));
		L.kn = L.knee - L.hip; L.sn = L.ank - L.knee; L.mt = L.ball - L.ank;
		L.l1 = std::hypot(L.kn.x, L.kn.z); L.l2 = std::hypot(L.sn.x, L.sn.z); L.l3 = std::hypot(L.mt.x, L.mt.z);
		L.a1 = Ang(L.kn.x, L.kn.z); L.a2 = Ang(L.sn.x, L.sn.z); L.a3 = Ang(L.mt.x, L.mt.z); L.kneeSgn = Sign(WrapPi(L.a1 - Ang(L.kn.x + L.sn.x, L.kn.z + L.sn.z)));
		const V3 d = L.ball - L.hip; L.D0 = Len(d); L.yT = d.y; L.Dmax = 0.982 * (L.l1 + L.l2) + 0.965 * L.l3; L.toeLen = std::max(1.0, L.tip.x - L.ball.x); L.ballH = L.ball.z;
		// Contact samples relative to the centre of rotation under the
		// distal phalanges. At toe-off the heel can roll clear of the slope.
		const auto pad = R.sole.find(R.bones[L.b[3]].name);
		if (pad != R.sole.end() && i < nLegs)
		{
			for (const V3& pt : pad->second)
			{
				const V3 q = pt * sc - V3(L.ball.x + L.toeLen, L.ball.y, 0);
				if (L.sole.empty() || q.z < L.soleZ) L.soleZ = q.z;
				L.sole.push_back(q);
			}
			// With a rolling curved digit, instantaneous tangential speed
			// at contact is the support height times the pitch rate. Cancel
			// its integral so the contact patch stays fixed on the terrain.
			double prior = L.soleZ;
			for (int k = 1; k <= 18; ++k)
			{
				const double next = L.SoleHeight(PitchQ(-k * 5.0 * kD2R));
				L.soleRoll[k] = L.soleRoll[k-1] - (prior + next) * 2.5 * kD2R;
				prior = next;
			}
		}
	}
	H = legs[0].hip.z; Hc = legs[2].hip.z; trunkLen = std::max(1.0, bind[iSpine[3]].x - bind[iHips].x);
	P.Auto(H / 100.0, heavy, quad); if (const Json* p = motion.Get("params")) P.Load(*p);
	if (std::abs(sc - 1) > 1e-3) { const double k = std::pow(sc, 0.4); for (double* v : {&P.v_walk, &P.v_run, &P.v_max, &P.v_back}) *v *= k; }
	const V3 hd = bind[iHead];
	snoutOff = mark("snout", hd + V3(H * 0.4, 0, -H * 0.1)) - hd; mouthOff = mark("mouth", hd + snoutOff) - hd; chinOff = V3(mouthOff.x * 0.55, 0, mouthOff.z * 1.15);
	mouthBind = hd + mouthOff; neckLen = 0; for (size_t i = 0; i < iNeck.size(); ++i) neckLen += Len(bind[i + 1 < iNeck.size() ? iNeck[i + 1] : iHead] - bind[iNeck[i]]);
	const V3 tt = mark("tail_tip", bind[iTail.back()] + V3(-H * 0.2, 0, 0)); tailLen.clear();
	for (size_t i = 0; i < iTail.size(); ++i) tailLen.push_back(Len((i + 1 < iTail.size() ? bind[iTail[i + 1]] : tt) - bind[iTail[i]]));
	neckQ.assign(iNeck.size(), Q4()); neckP.assign(iNeck.size(), V3()); tail.assign(iTail.size(), TailJ()); tailP.assign(iTail.size() + 1, V3()); pose.assign(bind.size(), BoneX());
	hull.clear(); if (hullJ) for (auto& e : hullJ->o) if (e.second.t == Json::Arr) for (auto& p : e.second.a) { const V3 q = p.Vec(); hull[e.first].push_back({q.x * 100, -q.y * 100, q.z * 100}); }
	iExtra.clear(); for (const char* n : {"finger2_l", "finger2_r", "finger3_l", "finger3_r", "sickle_l", "sickle_r"}) { const int k = R.Find(n); if (k >= 0) iExtra.push_back(k); }

	// actions: common ones, then the species' own on top
	defs.clear();
	auto load = [&](const Json* src, bool over) -> bool
	{
		if (!src) return true;
		for (auto& e : src->o)
		{
			if (e.first.empty() || e.first[0] == '_') continue;
			const Json* spec = e.second.Get("only"); if (spec && !over) { bool ok = false; const Json* me = motion.Get("species"); for (auto& s : spec->a) ok |= me && me->s == s.s; if (!ok) continue; }
			if (e.second.t == Json::Null) { defs.erase(e.first); continue; }
			ActionDef d; const Json& a = e.second;
			if (a.Get("base")) { auto it = defs.find(a.Get("base")->s); if (it != defs.end()) d = it->second; }
			d.name = e.first; d.dur = a.Get("dur", d.dur); d.in = a.Get("in", d.in); d.out = a.Get("out", d.out); d.hold = a.Get("hold", d.hold ? 1.0 : 0.0) > 0;
			if (const Json* l = a.Get("loop")) if (l->a.size() == 2) { d.loop0 = l->a[0].n; d.loop1 = l->a[1].n; }
			if (const Json* k = a.Get("k")) for (auto& c : k->o)
			{
				const int id = FindCh(c.first); if (id < 0) return Fail("action " + d.name + ": no channel " + c.first);
				Curve cv; if (c.second.t == Json::Num) cv.k.push_back({0, c.second.n}); else for (auto& p : c.second.a) { if (p.a.size() != 2) return Fail("action " + d.name + ": bad key in " + c.first); cv.k.push_back({p.a[0].n, p.a[1].n}); }
				cv.Build(); bool rep = false; for (auto& x : d.curves) if (x.first == id) { x.second = cv; rep = true; } if (!rep) d.curves.push_back({id, cv});
			}
			if (const Json* o = a.Get("osc")) { d.osc.clear(); for (auto& p : o->a) { if (p.a.size() < 5) return Fail("action " + d.name + ": bad osc"); const int id = FindCh(p.a[0].s); if (id < 0) return Fail("action " + d.name + ": no channel " + p.a[0].s); d.osc.push_back({id, p.a[1].n, p.a[2].n, p.a[3].n, p.a[4].n, p.a.size() > 5 ? p.a[5].n : 0.0, p.a.size() > 6 && p.a[6].n > 0}); } }
			if (const Json* v = a.Get("ev")) { d.events.clear(); for (auto& p : v->a) if (p.a.size() == 2) d.events.push_back({p.a[0].n, p.a[1].s}); }
			defs[d.name] = d;
		}
		return true;
	};
	if (!load(&common, false) || !load(motion.Get("actions"), true)) return false;
	bodyInit = tailInit = false; return true;
}

/** how far from the hip joint, horizontally, a foot can stand while the body keeps its normal height */
double Animal::ReachXY(const Leg& L, double lower) const
{
	const double hh = (L.hip.z - L.ballH) - H * (Lerp(P.crouch_walk * Sat(act), P.crouch_run, run) + 0.025) + lower; return P.reach * std::sqrt(std::max(0.05 * L.D0 * L.D0, std::pow(L.Dmax * Lerp(0.965, 0.945, run), 2) - hh * hh));
}

void Animal::Neutral(const Leg& L, V3& p) const
{
	const double a = Sat(act); const double tr = Lerp(P.track_walk, P.track_run, run) * (L.front ? P.track_fore : 1.0);
	p = V3(L.ball.x + (L.front ? P.stance_fx : P.stance_x) * H * a, L.ball.y * Lerp(1.0, tr, a), 0) + L.idleOff * (1 - a);
}

void Animal::Teleport(const V3& pos, double yaw, const Ground& g)
{
	delete death; death = nullptr; sinkT = -1; for (double& c : chPrev) c = 0; worldPose.clear(); worldPrev.clear(); acts.clear(); events.clear();
	root = Root(); root.pos = pos; root.pos.z = g.Height(pos.x, pos.y); root.yaw = WrapPi(yaw); moving = false; act = 0; stepLeg = -1; phase = rng.U(); effort = 0;
	run = gal = biped = 0; runS.Set(0); galS.Set(0); bipS.Set(0);
	double sg = rng.U() < 0.5 ? -1 : 1;
	for (Leg& L : legs)
	{
		sg = -sg; if (L.id == 2 && rng.U() < 0.5) sg = -sg;
		L.st = Leg::Stance; L.idleOff = V3(sg * rng.R(0.035, 0.105) * H, rng.R(-0.02, 0.02) * H, 0); V3 n; Neutral(L, n); n = ToWorld(n);
		L.plant = {n.x, n.y, g.Height(n.x, n.y)}; L.plantN = g.Normal(n.x, n.y, L.toeLen * 0.6); L.plantYaw = yaw + rng.R(-0.05, 0.05); L.s = 0; L.toe = L.mtx = 0; L.load = 1; L.ph = 0.3; L.freeW = 0; L.stretch = 0; L.armed = true; L.lastBall = {}; L.ballV = {};
	}
	for (Spring* s : {&slopeX, &dropH, &dropC, &impH, &impC, &pitchS, &rollS, &yawBend, &leanS, &shiftX, &shiftY, &crouchS, &accP, &idleY, &gYaw, &gPitch, &gRoll, &nYaw, &nPitch, &reachS, &crouchReach, &jawS, &armS}) s->Set(0);
	impP.Set({}); impR.Set({}); headLag.Set({}); bellyS.Set({}); osc = Osc(); bodyInit = tailInit = neckInit = false; startT = 0; idleT = rng.R(2, P.idle_step); lookT = rng.R(0.5, 3); breathPh = rng.U(); blinkT = rng.R(0.5, 4);
}

void Animal::Replant(const Ground& g)
{
	for (Leg& L : legs) { if (L.st == Leg::Free) continue; V3 n; Neutral(L, n); n = ToWorld(n); L.st = Leg::Stance; L.plant = {n.x, n.y, g.Height(n.x, n.y)}; L.plantN = g.Normal(n.x, n.y, L.toeLen * 0.6); L.plantYaw = root.yaw; L.s = 0; L.toe = L.mtx = L.hang = 0; L.lastBall = {}; L.ballV = {}; L.age = 0; L.stretch = 0; L.ballJ = ToRoot(L.plant + V3(0, 0, L.ballH)); }
	tailInit = false; headLag.Set({});
}

// ---------------------------------------------------------------------------------------------------------------- mover
void Animal::Move(double dt, const Ground& g)
{
	if (dt <= 0) return;
	Root& r = root; if (death) { r.speed = r.lat = r.yawRate = r.acc = 0; r.vel = {}; r.pos.x = death->center.x; r.pos.y = death->center.y; r.pos.z = g.Height(r.pos.x, r.pos.y); return; }
	bool hold = false; for (auto& a : acts) if (a.d->hold && !a.ending && a.w > 0.05) hold = true;
	V3 want = hold ? V3() : ctl.vel; double s = Len2D(want); if (s < 4) s = 0;
	const double cy = std::cos(r.yaw), sy = std::sin(r.yaw), urg = Sat(ctl.urgency), m = 100.0;
	const double e4 = 0.35 * H; r.grade = (g.Height(r.pos.x + cy * e4, r.pos.y + sy * e4) - g.Height(r.pos.x - cy * e4, r.pos.y - sy * e4)) / (2 * e4); r.depth = g.Depth(r.pos.x, r.pos.y);
	// how fast it can go here
	double vmax = P.v_max * m * (1 - 0.25 * std::max({ctl.limp[0], ctl.limp[1], ctl.limp[2], ctl.limp[3]}));
	const double gu = std::max(0.0, r.grade), gd = std::max(0.0, -r.grade); const double sl = 1.0 / (1.0 + P.slope_up * gu * (1 + gu) + P.slope_down * gd * (1 + 1.5 * gd));
	const double wd = r.depth / (0.5 * H); const double wt = 1.0 / (1.0 + P.water_drag * std::pow(wd, 1.3));
	vmax *= sl * wt; s = std::min(s * Lerp(1, sl, 0.7) * Lerp(1, wt, 0.55), vmax);
	double face = r.yaw, vF = 0, vL = 0; const double v = r.speed; const double travel = s > 0 ? std::atan2(want.y, want.x) : r.yaw;
	if (ctl.face && !hold && !(s > P.v_walk * m * 1.1 && std::abs(WrapPi(travel - ctl.faceYaw)) < 0.6))
	{
		face = ctl.faceYaw; const double d = WrapPi(travel - r.yaw); vF = s * std::cos(d); vL = Clamp(s * std::sin(d), -0.35 * P.v_walk * m, 0.35 * P.v_walk * m); vF = std::max(vF, -P.v_back * m);
		if (std::abs(WrapPi(face - r.yaw)) > 1.0) { vF *= 0.3; vL *= 0.3; }
	}
	else if (s > 0)
	{
		face = travel; const double e = std::abs(WrapPi(travel - r.yaw));
		const double slow = v < P.v_walk * m * 1.3 ? Smooth(150 * kD2R, 45 * kD2R, e) : 1.0; vF = s * std::max(slow, heavy > 0.6 ? 0.0 : 0.25 * (e < 2.2));
		vF = std::min(vF, std::max(P.v_walk * m * 0.8 * std::max(0.1, slow), P.lat_acc * m * (1 + 0.5 * urg) / std::max(0.05, (e - 0.12) * 1.1)));
	}
	// turning
	const double e = WrapPi(face - r.yaw), al = P.turn_acc * kD2R * (1 + urg); double wm = P.turn0 * kD2R * (1 + 0.6 * urg) * Lerp(1, wt, 0.5); wm = std::min(wm, P.lat_acc * m * (1 + 0.4 * urg) / std::max(1.0, std::abs(v)));
	const bool standing = std::abs(v) < 0.1 * P.v_walk * m && act < 0.3;
	// a heavy animal first shifts its weight, then goes
	const bool wants = vF != 0 || vL != 0 || std::abs(e) > 0.07; if (!wants) startT = 0; else startT += dt;
	const double delay = P.start_delay * (1 - 0.8 * urg); const double go = standing || startT < delay * 2 ? Smooth(delay * 0.4, delay * 1.4 + 1e-3, startT) : 1.0;
	double wT = std::abs(e) < (standing ? 0.07 : 0.004) ? 0 : Sign(e) * std::min(wm, std::sqrt(2 * al * 0.45 * std::abs(e))) * go;
	r.yawRate = Approach(r.yawRate, wT, al * dt);
	// speed
	vF *= go; const double k = 1 + 0.9 * urg; const double aUp = P.acc * m * k * std::max(0.25, 1 - 0.7 * std::abs(v) / (P.v_max * m)), aDn = P.brake * m * k;
	const double at = Clamp((vF - v) * 2.0, v >= 0 ? -aDn : -aUp, v >= 0 ? aUp : aDn);
	r.acc = Ease(r.acc, at, P.jerk * (1 - 0.5 * urg), dt); double nv = v + r.acc * dt;
	if (vF == 0 && std::abs(nv) < 0.06 * P.v_walk * m) { nv = Ease(nv, 0, 0.12, dt); if (std::abs(nv) < 1) { nv = 0; r.acc = Ease(r.acc, 0, 0.1, dt); } }
	r.speed = nv; r.lat = Approach(r.lat, vL, P.acc * m * 0.5 * dt); r.wantSpeed = vF;
	const double sv = r.speed + ch[C_vx] * m, sw = r.yawRate + ch[C_vyaw] * kD2R;
	// integrate, slow turns go around a point between fore and hind feet
	const V3 old = r.pos; const double y1 = WrapPi(r.yaw + sw * dt), ym = r.yaw + sw * dt * 0.5; const double pv = P.pivot * trunkLen * (quad ? 1.0 : 1.0) * (1 - Smooth(0.3, 1.0, std::abs(v) / (P.v_walk * m)));
	r.pos += V3(std::cos(ym) * sv - std::sin(ym) * r.lat, std::sin(ym) * sv + std::cos(ym) * r.lat, 0) * dt;
	r.pos += (V3(cy, sy, 0) - V3(std::cos(y1), std::sin(y1), 0)) * pv; r.yaw = y1;
	r.pos.z = Ease(r.pos.z, g.Height(r.pos.x, r.pos.y), 0.12, dt); r.vel = (r.pos - old) / dt; r.vel.z = 0;
	const double load = Sat(std::abs(v) / (P.v_max * m)); effort = Ease(effort, std::max(load * load * 1.1, ctl.effort), load > effort ? 14 : 25, dt);
}

void Animal::PredictRoot(double t, V3& pos, double& yaw) const
{
	const Root& r = root; const double m = 100; const double vt = r.wantSpeed, a = (std::abs(vt) > std::abs(r.speed) ? P.acc : P.brake) * m * 0.7; const double t1 = std::min(t, std::abs(vt - r.speed) / std::max(1.0, a));
	const double v1 = Approach(r.speed, vt, a * t1); const double dist = (r.speed + v1) * 0.5 * t1 + v1 * (t - t1) + ch[C_vx] * m * t; const double w = (r.yawRate + ch[C_vyaw] * kD2R) * t;
	yaw = r.yaw + w; const double ym = r.yaw + w * 0.5; const double pv = P.pivot * trunkLen * (1 - Smooth(0.3, 1.0, std::abs(r.speed) / (P.v_walk * m)));
	pos = r.pos + V3(std::cos(ym) * dist - std::sin(ym) * r.lat * t, std::sin(ym) * dist + std::cos(ym) * r.lat * t, 0) + (V3(std::cos(r.yaw), std::sin(r.yaw), 0) - V3(std::cos(yaw), std::sin(yaw), 0)) * pv;
}

// ---------------------------------------------------------------------------------------------------------------- gait
void Animal::UpdateGait(double dt, const Ground& g)
{
	(void)g; const double m = 100; const double v = std::hypot(root.speed + ch[C_vx] * m, root.lat), w = std::abs(root.yawRate + ch[C_vyaw] * kD2R);
	// while the start delay runs the legs already begin
	const double ghost = startT > 0 && act < 0.9 ? 0.35 * std::min(std::abs(ctl.vel.x) + std::abs(ctl.vel.y), P.v_walk * m) * Smooth(0.0, 0.25, startT) : 0;
	const double ve = std::max(v, ghost); const double Fr = v * v / (kG * H);
	runS.Step(Smooth(P.run_fr0, P.run_fr1, Fr), 0.9 / std::sqrt(H / 200 + 0.3), 1, dt); run = Sat(runS.x); galS.Step(Smooth(P.gal_fr0, P.gal_fr1, Fr), 0.4, 1, dt); gal = Sat(galS.x);
	bipS.Step(std::max(quad ? Smooth(P.biped_fr0, P.biped_fr1, Fr) : 1.0, Sat(ch[C_rear])), 0.8, 1, dt); biped = quad ? Sat(bipS.x) : 1;
	const double lamE = P.stride_k * std::pow(std::max(ve * ve / (kG * H), 3e-4), P.stride_e) * H * Lerp(1.0, P.stride_run, run);
	double fw = w / (P.turn_per_stride * kD2R); for (int i = 0; i < nLegs; ++i) if (biped < 0.5 || i < 2) { const Leg& L = legs[i]; const double r = std::hypot(L.ball.x - (quad ? P.pivot * trunkLen : 0), L.ball.y); fw = std::max(fw, w * r / (1.7 * ReachXY(L))); }
	double f = std::hypot(ve / lamE, fw); f = std::min(f, P.f_max) * (1 + 0.05 * Noise(time * 0.7, seed)); if (startT > 0 && (w > 0.02 || ghost > 0)) f = std::max(f, 0.22 / std::sqrt(H / kG) * 0.45);
	const double thr = 0.05 * std::sqrt(kG * H); const double foot = std::hypot(legs[0].ball.x - (quad ? P.pivot * trunkLen : 0), legs[0].ball.y); const double veff = std::hypot(ve, w * foot * 1.4);
	const bool was = moving; if (!moving && (veff > thr || std::abs(ch[C_vx]) > 0.3)) moving = true; else if (moving && veff < thr * 0.35) moving = false;
	const double dep = Sat(root.depth / (0.4 * H)); const double tsw = Lerp(P.tsw_walk, P.tsw_run, run) * (1 + 0.3 * dep);
	double b = Clamp(1 - tsw * f, P.duty_min, P.duty_max); if (v > 1) b = std::min(b, std::max(0.14, 1.9 * std::min(ReachXY(legs[0]), quad && biped < 0.5 ? ReachXY(legs[2]) : 1e9) * f / v)); duty = moving && was ? Ease(duty, b, 0.15, dt) : b; freq = Ease(freq, f, was ? 0.12 : 0.0001, dt);
	act = Approach(act, moving ? 1.0 : 0.0, dt / std::max(0.25, 0.9 * P.t_step));
	if (moving && !was)
	{
		// first step: the leg that is most behind where it should be soon
		V3 pp; double py; PredictRoot(0.6, pp, py); double worst = -1e9; int k = 0;
		for (int i = 0; i < nLegs; ++i) { if (biped > 0.5 && i > 1) break; V3 n; Neutral(legs[i], n); const V3 d = pp + YawQ(py) * n - legs[i].plant; const double e = Len2D(d) + (i < 2 ? 0.02 * H : 0) + rng.R(0, 0.02) * H; if (e > worst) { worst = e; k = i; } }
		const double off = k == 0 ? 0 : k == 1 ? 0.5 : k == 2 ? -P.lag_walk : -P.lag_walk - 0.5;
		phase = Wrap01(duty - 0.05 - off); stepLeg = -1;
		for (int i = 0; i < 4; ++i) { const double o = i == 0 ? 0 : i == 1 ? 0.5 : i == 2 ? -P.lag_walk : -P.lag_walk - 0.5; legs[i].ph = Wrap01(phase + o); legs[i].armed = legs[i].ph < duty; }
	}
	if (!moving && was) { standT = 0; idleT = rng.R(0.5, 1.0) * P.idle_step; shiftTimer = 0; stepLeg = -1; }
	if (moving) phase = Wrap01(phase + freq * dt); else standT += dt;
}

void Animal::Lift(Leg& L)
{
	L.st = Leg::Swing; L.s = 0; L.A = ToWorld(L.ballJ); L.A_toe = L.toe; L.A_mt = L.mtx; L.A_v = L.ballV; L.A_toeV = L.toeV; L.A_mtV = L.mtV; L.hang = 0; L.A_st = L.stretch; L.A_yaw = L.plantYaw; L.A_n = L.plantN; L.Bset = false; L.armed = false; L.scx = rng.R(-1, 1) * P.scatter * H; L.scy = rng.R(-1, 1) * P.scatter * H * 0.6;
	Event e; e.type = Event::FootUp; e.leg = L.id; e.pos = L.plant; e.yaw = L.plantYaw; events.push_back(e);
}

void Animal::Land(Leg& L, const Ground& g)
{
	L.st = Leg::Stance; L.s = 0; L.plant = L.B; L.plantN = L.B_n; L.plantYaw = L.B_yaw; L.age = 0; ++L.steps; L.armed = true; L.toe = 0;
	const double v = std::hypot(root.speed, root.lat); const double str = (0.55 + 0.5 * Sat(v / (P.v_walk * 100)) + 0.9 * run) * (1 - 0.5 * ctl.limp[L.id]);
	Event e; e.type = Event::FootDown; e.leg = L.id; e.pos = L.plant; e.yaw = L.plantYaw; e.strength = str; e.depth = g.Depth(L.plant.x, L.plant.y); events.push_back(e);
	(L.front ? impC : impH).v -= P.impact * H * str * (quad ? 0.6 : 1.0); bellyS.v.z -= P.impact * H * str * 1.5;
}

/** Where this foot will come down: neutral place under the body as it will be in the middle of the coming stance. */
void Animal::Aim(Leg& L, double tTouch, double tMid, const Ground& g, double dt)
{
	V3 pp; double py; PredictRoot(tTouch + tMid, pp, py); V3 n; Neutral(L, n); V3 b = pp + YawQ(py) * n; b.x += L.scx * act; b.y += L.scy * act;
	V3 p0; double y0; PredictRoot(tTouch, p0, y0); const V3 hj = p0 + YawQ(y0) * V3(L.hip.x, L.hip.y, 0); V3 d = b - hj; d.z = 0; 
	const double zr = root.pos.z + (L.front ? zc.x : zh.x); for (int k = 0; k < 2; ++k) { const double lim = ReachXY(L, Clamp(zr - g.Height(b.x, b.y), -0.1 * H, 0.35 * H) * 0.85), l = Len2D(d); if (l > lim) { d *= lim / l; b = hj + d; } }
	double yw = py + (quad ? 0 : 0) * L.side;
	// foothold: prefer flat ground, do not stand on an edge
	const double r = std::max(8.0, L.toeLen * 0.8); const V3 f(std::cos(yw), std::sin(yw), 0); double best = 1e18, bo = 0;
	const double h0 = g.Height(b.x + f.x * r, b.y + f.y * r), h1 = g.Height(b.x, b.y), h2 = g.Height(b.x - f.x * r, b.y - f.y * r);
	const double h3 = g.Height(b.x + f.x * r * 1.35, b.y + f.y * r * 1.35); if (std::abs(h0 - 2 * h1 + h2) > 0.25 * r || std::abs(h3 - h1 + 1.35 * (h2 - h1)) > 0.28 * r)
		for (double o : {0.0, 0.6, -0.6, 1.2, -1.2, 1.9, -1.9}) { const V3 c = b + f * (o * r); double lo = 1e18, hi = -1e18; for (double q : {-0.7, 0.0, 0.7, 1.3}) { const double z = g.Height(c.x + f.x * r * q, c.y + f.y * r * q); lo = std::min(lo, z); hi = std::max(hi, z); } const double cost = (hi - lo) + 0.16 * std::abs(o) * r - (std::abs(o - L.bo) < 0.1 ? 0.12 * r : 0.0); if (cost < best - 1e-6) { best = cost; bo = o; } }
	L.bo = bo; b += f * (bo * r); b.z = g.Height(b.x, b.y);
	if (!L.Bset) { L.B = b; L.B_yaw = yw; L.Bset = true; }
	else if (L.s < 0.82) { const double k = 1 - std::exp(-dt / (bo != 0 ? 0.03 : 0.05)); L.B = Lerp(L.B, b, k); L.B_yaw += WrapPi(yw - L.B_yaw) * k; }
	L.B.z = g.Height(L.B.x, L.B.y); L.B_n = g.Normal(L.B.x, L.B.y, r); if (L.B_n.z < 0.8) L.B_n = Norm(Lerp(L.B_n, V3(0, 0, 1), 0.3));
	const V3 a = L.A; double over = 0; for (double q : {0.2, 0.4, 0.6, 0.8, 0.92}) { const double x = Lerp(a.x, L.B.x, q), y = Lerp(a.y, L.B.y, q); const double lift = L.toeLen * ((L.B_n.x * f.x + L.B_n.y * f.y) / L.B_n.z); const double hh = std::max(g.Height(x, y), g.Height(x + f.x * L.toeLen, y + f.y * L.toeLen) + lift); over = std::max(over, (hh - Lerp(L.plant.z, L.B.z, q)) / std::pow(4 * q * (1 - q), 0.6)); }
	L.clr = L.s < 0.05 ? over : std::max(L.clr, over);
	const double dep = std::max(g.Depth(L.B.x, L.B.y), g.Depth(a.x, a.y));
	L.arc = H * Lerp(P.lift_walk, P.lift_run, run) * (L.front ? P.lift_fore : 1) * (1 + 0.18 * Hash1(L.steps, seed + L.id)) * (moving ? 1.0 : 0.75) + std::min(dep, 0.34 * H) * 0.75;
}

void Animal::UpdateLegs(double dt, const Ground& g)
{
	const double off[4] = {0, -Lerp(0.5, P.split_gal, gal), -Lerp(Lerp(P.lag_walk, P.lag_run, run), P.lag_gal, gal), -Lerp(Lerp(P.lag_walk, P.lag_run, run), P.lag_gal, gal) - Lerp(0.5, P.split_gal, gal)};
	auto held = [&](const Leg& L) { return ch[kLegCh[L.id]] > 0.02; };
	int swinging = 0; for (int i = 0; i < nLegs; ++i) if (legs[i].st != Leg::Stance || held(legs[i])) ++swinging;
	const double tsw = Lerp(P.tsw_walk, P.tsw_run, run); const bool vfast = std::abs(root.speed) > P.v_walk * 130;
	for (int i = 0; i < nLegs; ++i)
	{
		Leg& L = legs[i]; L.age += dt;
		if (L.front)
		{
			const bool carry = biped > 0.4 || ctl.limp[i] > 0.95;
			if (carry && L.st != Leg::Free) { if (L.st == Leg::Stance) Lift(L); L.st = Leg::Free; L.freePos.Set(L.ballJ); }
			else if (!carry && L.st == Leg::Free) { L.plantYaw = root.yaw; Lift(L); L.A = ToWorld(L.ballJ); L.A_toe = L.toe; }
			if (L.st == Leg::Free) { L.load = 0; L.ph = Wrap01(phase + off[i]); continue; }
		}
		else if (ctl.limp[i] > 0.95) { if (L.st != Leg::Free) { if (L.st == Leg::Stance) Lift(L); L.st = Leg::Free; L.freePos.Set(L.ballJ); } L.load = 0; continue; }
		else if (L.st == Leg::Free) { Lift(L); L.A = ToWorld(L.ballJ); }
		// A scripted hind limb (pounce, balance, scratch) is neither a stance nor
		// a normal swing. Lifting a leg must not spawn a footprint in mid-air.
		if (!quad && held(L))
		{
			if (L.st != Leg::Airborne)
			{
				if (L.st == Leg::Stance) Lift(L);
				L.A = L.lastBall;
				if (Len(L.A) < 1e-6) L.A = ToWorld(L.ballJ);
				L.A_toe = L.toe;
				L.A_mt = L.mtx;
				L.B = L.plant; L.B_yaw = L.plantYaw; L.B_n = L.plantN;
				L.Bset = false;
				L.st = Leg::Airborne;
				if (stepLeg == i) stepLeg = -1;
			}
			L.load = 0;
			continue;
		}
		if (L.st == Leg::Airborne)
		{
			Land(L, g);
			L.mtx = L.hang = L.ph = 0;
			continue;
		}
		const double db = duty * (1 - 0.22 * ctl.limp[i]); const Leg& O = legs[i ^ 1];
		if (moving)
		{
			const double err = WrapPi((phase + off[i] - L.ph) * 2 * kPi) / (2 * kPi); L.ph += dt * freq * Clamp(1 + 5 * err, L.st == Leg::Stance ? 0.82 : 0.6, 1.8);
			if (L.ph >= 1) { L.ph -= 1; L.armed = true; }
			if (L.st == Leg::Stance && !held(L))
			{
				const bool ok = O.st == Leg::Stance || duty < 0.52 || run > 0.25; const V3 rel = L.ballJ - L.p[0]; const double ds = Len2D(rel); const bool far2 = ds > ReachXY(L) * Lerp(1.10, 1.02, run) && ds > L.dev; L.dev = ds; const bool over = (L.stretch > 1.0 || far2) && L.age > 0.08 && (nLegs > 2 ? swinging < (vfast || L.stretch > 1.005 ? 3 : 2) && (ok || vfast) : ok || vfast);
				if ((L.armed && L.ph >= db && L.ph < 0.97 && ok) || over) { if (over) L.ph = std::max(L.ph, db); Lift(L); ++swinging; }
			}
			if (L.st == Leg::Swing)
			{
				const double ex = L.ph >= db ? (L.ph - db) / (1 - db) : 1.0; const double r = std::max(freq / (1 - db), 0.55 / tsw); L.s += dt * r * Clamp(1 + 3 * (ex - L.s), 0.75, 1.6); L.rate = r;
				if (L.s >= 1) { Land(L, g); if (L.ph > 0.5) L.ph = 0; }
				else Aim(L, (1 - L.s) / r, 0.5 * db / std::max(0.05, freq), g, dt);
			}
		}
		else if (L.st == Leg::Swing)
		{
			L.rate = 1.0 / P.t_step; L.s += dt * std::max(L.rate, 0.5 / tsw); if (L.s >= 1) { Land(L, g); stepLeg = -1; shiftTimer = 0; } else Aim(L, (1 - L.s) / L.rate, 0, g, dt);
		}
	}
	if (!moving && !death)
	{
		// standing: feet only move when they are badly placed or when the animal feels like it
		const double sit = Sat(ch[C_sit]); const bool calm = ctl.alert < 0.5 && acts.empty() && sit < 0.02;
		if (stepLeg < 0 && swinging == 0 && sit < 0.05)
		{
			double worst = P.step_tol * (standT < 1.5 ? 0.8 : 1.0); int k = -1;
			for (int i = 0; i < nLegs; ++i) if (legs[i].st == Leg::Stance && !held(legs[i])) { V3 n; Neutral(legs[i], n); const double e = Len2D(ToWorld(n) - legs[i].plant) / H + std::abs(WrapPi(root.yaw - legs[i].plantYaw)) * 0.14; if (e > worst) { worst = e; k = i; } }
			if (k < 0 && calm) { idleT -= dt; if (idleT < 0) { idleT = rng.R(0.4, 1.5) * P.idle_step; k = int(rng.U() * nLegs) % nLegs; legs[k].idleOff = V3(-Sign(legs[k ^ 1].idleOff.x) * rng.R(0.02, 0.10) * H, rng.R(-0.03, 0.03) * H, 0); } }
			if (k >= 0) { stepLeg = k; shiftTimer = 0; }
		}
		if (stepLeg >= 0 && legs[stepLeg].st == Leg::Stance) { shiftTimer += dt; if (shiftTimer > P.shift_t * (1 - 0.7 * Sat(ctl.urgency))) Lift(legs[stepLeg]); }
	}
}

/** Ball joint and toes of every leg for this frame. */
void Animal::UpdateLegPose(double dt, const Ground& g)
{
	const double vw = Sat(std::hypot(root.speed, root.lat) / (P.v_walk * 100 * 0.7)); const Q4 toRoot = YawQ(-root.yaw);
	for (int i = 0; i < nLegs; ++i)
	{
		Leg& L = legs[i]; V3 ball; Q4 tq; const double toe0 = L.toe, mt0 = L.mtx; const double db = duty * (1 - 0.22 * ctl.limp[i]);
		if (L.st == Leg::Stance)
		{
			double q = moving && L.armed ? Sat(L.ph / db) : 0; const double off = (L.front ? 0.8 : 1.0) * Lerp(0.45, 1.0, Sat(db / std::max(0.05, freq) / 0.22));
			const double uq = Sat((q - 0.70) / 0.30), tt = P.toe_off * kD2R * off * vw * uq * uq + L.hang; L.hang = Ease(L.hang, moving && q > 0.45 ? 45 * kD2R * Sat((L.stretch - 0.97) / 0.05) : 0, 0.05, dt); L.toe = moving ? tt : Ease(L.toe, 0, 0.12, dt);
			const double land = (L.front ? 3 : 5) * kD2R * vw * (1 - Smooth(0, 0.22, q)); const double mt = land - P.push * kD2R * off * vw * std::pow(Sat((q - 0.45) / 0.55), 2); L.mtx = moving ? mt : Ease(L.mtx, 0, 0.15, dt);
			const Q4 R = FromTo({0, 0, 1}, L.plantN) * YawQ(L.plantYaw); const V3 tip(L.toeLen, 0, 0);
			const Q4 roll = PitchQ(-L.toe);
			const double gap = L.SoleHeight(roll);
			const double pitchIndex = Sat(L.toe / (90.0 * kD2R)) * 18.0;
			const int bin = std::min(int(pitchIndex), 17);
			const double grip = Lerp(L.soleRoll[bin], L.soleRoll[bin+1], pitchIndex-bin);
			ball = L.plant + R * (tip + roll * V3(-L.toeLen, 0, L.ballH) + V3(grip, 0, -gap)); tq = R * roll;
			const double up = moving ? Smooth(0, 0.14, q) * (1 - 0.9 * Smooth(0.86, 1.0, q)) : 1; L.load = Approach(L.load, stepLeg == i ? 0.25 : up, dt * 8 / std::max(0.4, P.t_step * 4));
		}
		else if (L.st == Leg::Swing)
		{
			const double s = L.s, h = Lerp(MinJerk(s / 0.98), s * s * (3 - 2 * s) + 0.55 * (s * s * s - s * s), 0.7 * run); const Q4 Rb = FromTo({0, 0, 1}, L.B_n) * YawQ(L.B_yaw); const V3 Bb = L.B + Rb * V3(0, 0, L.ballH - L.soleZ);
			const double vk = s * std::pow(1 - s, 4) / std::max(0.3, L.rate); ball = Lerp(L.A, Bb, h) + L.A_v * vk; const double shape = std::pow(s, 1.25) * std::pow(1 - s, 1.5) / 0.1494; ball.z += shape * (L.arc + L.clr);
			if (L.age > 0 && Len(L.p[0]) > 0) { V3 rb = ToRoot(ball) - L.p[0]; const double D = Len(rb), dl = Lerp(Lerp(0.965, 0.90, run), Lerp(0.985, 0.97, run), Smooth(0.55, 1.0, s)), Dm = L.Dmax * Lerp(std::max(std::min(L.A_st, 1.02) + 0.06, dl), dl, Smooth(0, 0.45, s)), D2 = std::max(SoftMin(D, Dm, 0.05 * L.Dmax), 0.5 * L.Dmax + 0.5 * std::max(0.0, D - 0.5 * L.Dmax) * 0); if (D > Dm * 0.9 || D < 0.5 * L.Dmax) ball = ToWorld(L.p[0] + rb * (D2 / D)); }
			const double dr = P.droop * kD2R * (L.front ? 0.9 : 1); L.toe = s < 0.35 ? Lerp(L.A_toe, dr, Smooth(s / 0.35)) : s < 0.80 ? Lerp(dr, -P.toe_raise * kD2R, Smooth((s - 0.35) / 0.45)) : Lerp(-P.toe_raise * kD2R, 0, Smooth((s - 0.80) / 0.2)); L.toe += L.A_toeV * vk;
			const double fold = (L.front ? P.fold_fore * Lerp(0.8, 1.2, run) : Lerp(P.fold_walk, P.fold_run, run)) * kD2R * (moving ? 1 : 0.7); const double land = (L.front ? 3 : 5) * kD2R * vw;
			L.mtx = Lerp(L.A_mt, land, Smooth(0.25, 1.0, s)) - fold * std::pow(std::sin(kPi * std::pow(s, 0.82)), 1.3) + L.A_mtV * vk;
			const double ym = L.A_yaw + WrapPi(L.B_yaw - L.A_yaw) * Smooth(s); const Q4 R = FromTo({0, 0, 1}, Norm(Lerp(L.A_n, L.B_n, h))) * YawQ(ym); tq = R * PitchQ(-L.toe);
			const V3 nm = Norm(Lerp(L.A_n, L.B_n, h)); const double cym = std::cos(ym), sym = std::sin(ym); const double gz = std::max(g.Height(ball.x, ball.y), g.Height(ball.x + cym * L.toeLen, ball.y + sym * L.toeLen) + L.toeLen * (nm.x * cym + nm.y * sym) / nm.z); const double mn = gz + L.ballH * (0.35 + 0.65 * std::cos(L.toe)) + std::max(0.0, std::sin(L.toe)) * L.toeLen; const double gate = Smooth(1.0, 0.92, s); if (ball.z < mn) ball.z = Lerp(ball.z, mn, gate); L.load = Approach(L.load, 0, dt * 8);
		}
		else if (L.st == Leg::Airborne)
		{
			// Blend out of the last ground transform. On the way down, blend
			// into a fixed world point, independent of the advancing pelvis.
			const Q4 base = FromTo({0,0,1}, L.B_n) * YawQ(L.B_yaw);
			ball = L.Bset ? L.B + base * V3(0,0,L.ballH - L.soleZ) : L.A;
			L.toe = L.Bset ? 0 : L.A_toe;
			L.mtx = L.Bset ? 0 : L.A_mt;
			tq = base * PitchQ(-L.toe);
		}
		else // carried: tucked fore legs of the running or rearing hadrosaur, a useless leg
		{
			const V3 off = L.front ? V3(P.tuck_x * H + (L.ball.x - L.hip.x) * 0, 0, P.tuck_z * Hc) : V3(0.05 * H, 0, -0.80 * H); const double sw = 0.035 * H * std::sin(2 * kPi * (phase + (i & 1) * 0.5)) * act;
			const V3 hj = L.front ? spP[3] + spQ[3] * (L.hip - bind[iSpine[3]]) : hipsP + hipsQ * (L.hip - bind[iHips]); V3 t = hj + (L.front ? spQ[3] : hipsQ) * V3(off.x + sw, L.side * (std::abs(L.ball.y) * P.tuck_y - std::abs(L.hip.y)), off.z);
			L.freePos.Step(t, Lerp(3.0, 1.6, heavy), 0.8, dt); ball = ToWorld(L.freePos.x); L.toe = Ease(L.toe, 55 * kD2R, 0.2, dt); L.mtx = Ease(L.mtx, (L.front ? -55 : -30) * kD2R, 0.2, dt); tq = YawQ(root.yaw) * (L.front ? spQ[3] : hipsQ) * PitchQ(-L.toe); L.load = 0;
		}
		// actions take a leg
		const int c = kLegCh[i]; const double w = Smooth(ch[c]);
		if (w > 0)
		{
			V3 n = L.ball; n.z = 0; V3 p = ToWorld(n + V3(ch[c + 1] * H, ch[c + 2] * H * L.side, 0)); p.z = g.Height(p.x, p.y) + L.ballH + ch[c + 3] * H; const double tp = ch[c + 4] * kD2R; p.z += std::max(0.0, std::sin(tp)) * L.toeLen * 0.9;
			if (w > 0.98 && L.st == Leg::Airborne)
			{
				L.B = V3(p.x, p.y, g.Height(p.x, p.y));
				L.B_n = g.Normal(p.x, p.y, L.toeLen * 0.6);
				L.B_yaw = root.yaw; L.Bset = true;
			}
			else if (w > 0.98) { L.plant = V3(p.x, p.y, g.Height(p.x, p.y)); L.plantN = g.Normal(p.x, p.y, L.toeLen * 0.6); L.plantYaw = root.yaw; L.age = 0; }
			ball = Lerp(ball, p, w); L.toe = Lerp(L.toe, tp, w); L.mtx = Lerp(L.mtx, -std::max(0.0, tp) * 0.9 - ch[c + 3] * 1.2, w); tq = Slerp(tq, YawQ(root.yaw) * PitchQ(-tp), w); L.load = std::min(L.load, 1 - w);
		}
		// Settling unloads the sole before the joints fold.
		const double sit = Smooth(L.front ? std::max(ch[C_sitf], ch[C_sit]) : ch[C_sit]); if (sit > 0) L.load *= 1 - sit;
		L.toeV = Clamp((L.toe - toe0) / dt, -8, 8); L.mtV = Clamp((L.mtx - mt0) / dt, -8, 8);
		L.ballV = L.lastBall.x != 0 || L.lastBall.y != 0 ? (ball - L.lastBall) / dt : V3(); L.lastBall = ball; if (Len(L.ballV) > 6 * H) L.ballV = {};
		L.ballJ = ToRoot(ball); L.toeQ = toRoot * tq;
	}
}

// ---------------------------------------------------------------------------------------------------------------- body
void Animal::UpdateBody(double dt, const Ground& g)
{
	const double v = std::hypot(root.speed, root.lat), vw = Sat(v / (P.v_walk * 100)), a = Smooth(act);
	// ground under the feet
	double z[2] = {0, 0}, fx = 0, fy = 0, zl = 0, zr = 0; int cnt = 0;
	for (int i = 0; i < nLegs; ++i)
	{
		Leg& L = legs[i]; double zz; if (L.st == Leg::Stance) zz = L.plant.z; else if (L.st == Leg::Swing) zz = Lerp(L.plant.z, L.B.z, Smooth(L.s)); else { const V3 q = ToWorld({L.ball.x, L.ball.y, 0}); zz = g.Height(q.x, q.y); }
		zz -= root.pos.z; z[L.front] += 0.5 * zz; (L.side < 0 ? zl : zr) += zz / (nLegs / 2);
		if (L.st == Leg::Stance) { V3 n; Neutral(L, n); const V3 p = ToRoot(L.plant) - n; fx += p.x; fy += p.y; ++cnt; }
	}
	if (!quad) { const V3 q = ToWorld({trunkLen, 0, 0}); z[1] = g.Height(q.x, q.y) - root.pos.z; }
	if (cnt) { fx /= cnt; fy /= cnt; }
	const double hw = std::max(1.0, std::abs(legs[0].ball.y) * 2);
	if (!bodyInit) { zh.Set(z[0]); zc.Set(z[1]); }
	zh.Step(z[0], P.body_f, P.body_z, dt); zc.Step(z[1], P.body_f, P.body_z, dt);
	slopeP = std::atan2(zc.x - zh.x, quad ? std::max(1.0, legs[2].ball.x - legs[0].ball.x) : trunkLen); slopeR = std::atan2(zl - zr, hw);

	// rhythm from the leg phases: pelvis and chest each follow their own pair of legs
	Osc o; const double br = Lerp(P.bounce_walk * std::pow(std::max(vw, 0.3 * a), 0.8), -P.bounce_run, run) * H * (1 - gal), bg = P.bounce_gal * H * gal; const double at = a * (1 - 0.55 * run) * std::max(0.35, vw);
	for (int k = 0; k < (quad && biped < 0.9 ? 2 : 1); ++k)
	{
		double zz = 0, lat = 0, ro = 0, yw = 0, su = 0;
		for (int i = 0; i < 2; ++i)
		{
			const Leg& L = legs[k * 2 + i]; const double p = 2 * kPi * (L.ph - duty * 0.5); const double c1 = std::cos(p), c2 = std::cos(2 * p), s1 = std::sin(p), s2 = std::sin(2 * p); const double lp = ctl.limp[L.id] * a;
			zz += 0.5 * (br * c2 - bg * c1) + lp * 0.035 * H * std::max(0.0, c1); lat += 0.5 * L.side * c1 * (1 - lp); ro += 0.5 * L.side * c1; yw += 0.5 * L.side * s1; su -= 0.5 * s2;
		}
		const double amp = k ? P.fore_amp : 1; zz *= a * (k ? 1.0 : 1.0);
		if (!k) { o.z = zz; o.y = lat * P.sway * std::abs(legs[0].ball.y) * at; o.roll = -ro * P.roll * kD2R * at; o.yaw = yw * P.yaw * kD2R * a * std::max(0.4, vw) * (1 - 0.3 * run); o.x = su * P.surge * H * a * vw; o.pitch = P.pitch_osc * kD2R * su * a * vw; }
		else { o.cz = zz * amp; o.cy = lat * P.sway * std::abs(legs[2].ball.y) * at * amp; o.croll = -ro * P.roll * kD2R * at * amp; o.cyaw = yw * P.yaw * kD2R * a * vw * amp; }
	}
	if (!quad || biped > 0.9) { o.croll = -o.roll * P.chest_counter; o.cyaw = -o.yaw * P.chest_counter; o.cz = o.z; o.cy = o.y; }
	impH.Step(0, P.impact_f, 0.28, dt); impC.Step(0, P.impact_f, 0.28, dt); o.z += impH.x; o.cz += quad ? impC.x : impH.x;
	impP.Step({}, Lerp(1.9, 0.95, heavy), 0.45, dt); impR.Step({}, Lerp(2.2, 1.1, heavy), 0.4, dt);
	osc = o;

	// weight shift: away from the leg that is about to step, slow idle sway
	double sx = 0, sy = 0; if (!moving && stepLeg >= 0) { double n = 0; for (int i = 0; i < nLegs; ++i) if (i != stepLeg) { sx += legs[i].ball.x; sy += legs[i].ball.y; ++n; } sx /= n; sy /= n; for (int i = 0; i < nLegs; ++i) sx -= legs[i].ball.x / nLegs; sx *= P.shift_amt * 0.5; sy *= P.shift_amt; }
	for (int i = 0; i < nLegs; ++i) if (ch[kLegCh[i]] > 0.02) { const double w = Smooth(ch[kLegCh[i]]); sy -= w * legs[i].ball.y * (nLegs > 2 ? 0.33 : 0.8) * P.shift_amt * 1.3; sx -= w * (legs[i].front ? 1 : -1) * 0.05 * H * (nLegs > 2); }
	const double calm = (1 - a) * (1 - alertN) * (1 - ch[C_freeze]); idleY.Step(idleYTarget * calm, 0.22, 1, dt); if (rng.U() < dt / 6.0) idleYTarget = rng.R(-1, 1) * P.idle_shift * H;
	shiftX.Step(sx + fx * 0.55 * (1 - a) + Noise(time * 0.13, seed + 5) * 0.012 * H * calm, Lerp(2.2, 0.8, heavy), 1, dt); shiftY.Step(sy + fy * 0.55 * (1 - a), Lerp(2.2, 0.8, heavy), 1, dt);

	// a pitched trunk moves the shoulders and hips off their feet: bring the body back over them
	if (quad) { const V3 fj = spP[3] + spQ[3] * (legs[2].hip - bind[iSpine[3]]), hj = hipsP + hipsQ * (legs[0].hip - bind[iHips]); const double ex = bodyInit ? 0.5 * ((fj.x - hipsP.x + bind[iHips].x - legs[2].hip.x) + (hj.x - hipsP.x + bind[iHips].x - legs[0].hip.x)) : 0; slopeX.Step(Clamp(-ex, -0.2 * H, 0.2 * H) * (1 - Smooth(biped)) * (1 - Sat(ch[C_sit] + ch[C_sitf])), 1.5, 1, dt); }
	accP.Step(Clamp(root.acc / 100, -8, 8), Lerp(2.0, 0.9, heavy), 0.8, dt); yawBend.Step(root.yawRate / std::max(0.2, P.turn0 * kD2R) * (1 + 0.6 * vw), Lerp(2.0, 0.8, heavy), 1, dt); leanS.Step(Clamp(root.yawRate * root.speed / 100, -12, 12), Lerp(1.8, 0.8, heavy), 0.9, dt);
	crouchS.Step(ctl.crouch, 0.8, 1, dt);
	const double cr = a * Lerp(P.crouch_walk * vw, P.crouch_run, run) + 0.16 * crouchS.x + 0.05 * Sat(root.depth / H) * a + std::min(0.05, std::abs(slopeP) * 0.10);
	const double sit = Smooth(ch[C_sit]), sitf = quad ? Smooth(std::max(ch[C_sitf], ch[C_sit])) : sit;
	body.hips = V3(shiftX.x + slopeX.x + ch[C_bx] * H, shiftY.x + idleY.x + ch[C_by] * H, 0); body.hips += impP.x;
	const double lean = Clamp(leanS.x * P.lean_turn, -16, 16) * kD2R;
	body.yaw = -0.25 * P.bend_turn * kD2R * Clamp(yawBend.x, -1.6, 1.6) + impR.x.z; body.cyaw = P.bend_turn * kD2R * Clamp(yawBend.x, -1.6, 1.6) + impR.x.z * 0.4 + ch[C_byaw] * kD2R + ch[C_syaw] * kD2R; body.yaw += ch[C_byaw] * kD2R;
	body.roll = lean + slopeR * P.slope_roll + ch[C_broll] * kD2R + impR.x.x; body.croll = body.roll + ch[C_sroll] * kD2R;
	double pb = slopeP * P.slope_pitch + Lerp(P.pitch_walk * vw, P.pitch_run, run) * kD2R - accP.x * P.pitch_acc * kD2R * (quad ? 0.35 : 1) - 5 * kD2R * crouchS.x - (quad ? 0 : crouchReach.x * 48 * kD2R); const double rear = ch[C_rear];
	pitchS.Step(pb, Lerp(3, 1.4, heavy), 0.9, dt); body.pitch = pitchS.x + (ch[C_bpitch] + 0 * rear) * kD2R + impR.x.y; body.cpitch = ch[C_spitch] * kD2R;

	// heights: free target, then never higher than the legs can reach
	double hz = bind[iHips].z * 1.0 + zh.x - cr * H + (ch[C_bz] + ch[C_hz]) * H + impP.x.z; const double cbz = bind[iSpine[3]].z; const double kt = quad ? std::min(1.0, trunkLen / std::max(1.0, legs[2].ball.x - legs[0].ball.x)) : 1; double cz = cbz + zh.x + (zc.x - zh.x) * kt - cr * H * 0.9 + (ch[C_bz] + ch[C_cz]) * H + impP.x.z - crouchReach.x * Hc;
	hz -= quad ? 0 : crouchReach.x * 0.42 * H; hz = Lerp(hz, zh.x + P.lie_hip * H + (bind[iHips].z - H), sit); cz = Lerp(cz, zc.x + P.lie_chest * Hc + (cbz - Hc), sitf);
	const double kS = 0.022 * H, hz0 = hz, cz0 = cz;
	for (int pass = 0; pass < nLegs; ++pass)
	{
		const Leg& L = legs[pass]; if (L.st == Leg::Free || L.Dmax <= 0) continue; const V3 off = L.hip - (L.front ? bind[iSpine[3]] : bind[iHips]); double add = 0; V3 b = L.ballJ;
		if (L.st == Leg::Swing) { const V3 lb = ToRoot(L.B) + V3(0, 0, L.ballH); if (L.s < 0.4) add = 0.5 * H * Smooth(L.s / 0.3); else { b = lb; b.x -= root.speed * (1 - L.s) / std::max(0.3, L.rate); add = 0.5 * H * (1 - Smooth((L.s - 0.72) / 0.28)); if (L.s < 0.72) continue; } }
		if (ch[kLegCh[pass]] > 0.02) add += 0.6 * H * Smooth(ch[kLegCh[pass]]);
		const V3 j((L.front ? bind[iSpine[3]].x : 0) + body.hips.x + off.x + (L.front ? L.scap >= 0 ? 0 : 0 : 0), body.hips.y + (L.front ? o.cy : o.y) + L.hip.y, 0); const double dh2 = (j.x - b.x) * (j.x - b.x) + (j.y - b.y) * (j.y - b.y); const double Dm = L.Dmax * 0.992;
		const double cap = b.z + std::sqrt(std::max(Dm * Dm - dh2, 0.05 * Dm * Dm)) - off.z + add - (L.front ? o.cz : o.z);
		if (L.front) cz = SoftMin(cz, cap, kS); else hz = SoftMin(hz, cap, kS);
	}
	{ const double fd = Lerp(7.0, 3.6, heavy) * (1 + 0.6 * run); double lo = 1e18, hi = -1e18; for (int i = 0; i < nLegs; ++i) { lo = std::min(lo, legs[i].plant.z); hi = std::max(hi, legs[i].plant.z); } const double mxd = Lerp(0.09, 0.045, run) * H + std::min(0.7 * (hi - lo), 0.20 * H); dropH.Step(std::min(hz0 - hz, mxd), fd, 1, dt); dropC.Step(std::min(cz0 - cz, mxd), fd, 1, dt); hz = hz0 - std::max(0.0, dropH.x); cz = cz0 - std::max(0.0, dropC.x); }
	body.hips.z = hz; bodyInit = true; stP[0].z = cz; // chest height goes to Trunk through osc
	osc.cx = cz; Trunk(false, hipsP, hipsQ, spP, spQ); V3 hp; Q4 hq; Trunk(true, hp, hq, stP, stQ);
}

void Animal::Trunk(bool st, V3& hp, Q4& hq, V3 sp[4], Q4 sq[4]) const
{
	const double k = st ? 0 : 1; const Osc& o = osc; hp = body.hips + V3(o.x, o.y, o.z) * k; double pitch = body.pitch + o.pitch * k;
	if (quad && biped < 0.999)
	{
		const V3 c = bind[iSpine[3]] - bind[iHips]; const double l = std::hypot(c.x, c.z), b0 = std::atan2(c.z, c.x); const double dz = osc.cx + o.cz * k - hp.z; pitch = Lerp(std::asin(Clamp(dz / l, -0.95, 0.95)) - b0 + ch[C_bpitch] * kD2R * Sat(ch[C_rear]) + impR.x.y * 0.3, pitch, Smooth(biped));
	}
	const double hy = body.yaw + o.yaw * k; hq = YawQ(hy) * PitchQ(pitch) * RollQ(body.roll + o.roll * k);
	double cy = body.cyaw + o.cyaw * k; if (quad) cy += std::atan2((o.cy - o.y) * k, trunkLen);
	const Q4 cq = YawQ(cy) * PitchQ(pitch + body.cpitch) * RollQ(body.croll + o.croll * k); const V3 rel = Log(hq.Inv() * cq);
	for (int i = 0; i < 4; ++i) { sq[i] = (hq * Exp(rel * kSpineW[i])).Normalized(); sp[i] = i ? sp[i - 1] + sq[i - 1] * (bind[iSpine[i]] - bind[iSpine[i - 1]]) : hp + hq * (bind[iSpine[0]] - bind[iHips]); }
}

// ---------------------------------------------------------------------------------------------------------------- legs
void Animal::SolveLeg(Leg& L)
{
	const Q4 base = L.front ? spQ[3] : hipsQ; V3 hj; 
	const double sit = Smooth(L.front ? std::max(ch[C_sitf], ch[C_sit]) : ch[C_sit]);
	// A resting animal moves its feet to fold them beneath it. During a collapse
	// the toes stay planted until physics takes over, even as the knee buckles.
	if (sit > 0 && !(sinkT >= 0 && L.st == Leg::Stance))
	{
		// folded beside the body, sole on the ground
		const V3 j0 = L.front ? spP[3] + spQ[3] * (L.hip - bind[iSpine[3]]) : hipsP + hipsQ * (L.hip - bind[iHips]);
		V3 t(j0.x + (L.front ? P.lie_fx : P.lie_hx) * H, body.hips.y + L.ball.y * (L.front ? P.lie_fy : P.lie_hy), (L.front ? zc.x : zh.x) + L.ballH); L.ballJ = Lerp(L.ballJ, t, sit); L.toeQ = Slerp(L.toeQ, YawQ(L.side * (L.front ? 0.05 : 0.25)), sit);
	}
	if (L.front)
	{
		// shoulder blade slides on the rib cage with the leg
		const V3 so = bind[L.scap >= 0 ? L.scap : L.b[0]] - bind[iSpine[3]]; const V3 j0 = spP[3] + base * (L.hip - bind[iSpine[3]]); const V3 d = L.ballJ - j0; const V3 d0 = L.ball - L.hip; const double fwd = Clamp((base.Inv() * d).x - d0.x, -0.6 * Hc, 0.6 * Hc);
		const double sc = quad ? 1 : 0; const V3 sl(fwd * P.scap_slide * sc, 0, (0.012 * Hc * (1 - 2 * Sat(L.load))) * -sc * (1 - sit)); const Q4 sr = LegRot(fwd / Hc * P.scap_rot * sc);
		const V3 sp = spP[3] + base * (so + sl); const Q4 sq = base * sr; if (L.scap >= 0) { pose[L.scap].p = sp; pose[L.scap].q = sq; }
		hj = sp + sq * (L.hip - bind[L.scap >= 0 ? L.scap : L.b[0]]);
	}
	else hj = hipsP + hipsQ * (L.hip - bind[iHips]);
	V3 d = L.ballJ - hj; double D = Len(d); const double Dlim = L.Dmax * 1.012; L.stretch = D / L.Dmax; if (D > Dlim) { d *= Dlim / D; D = Dlim; }
	const double Dp = std::sqrt(std::max(D * D - L.yT * L.yT, 1.0)); const V3 e0 = Norm(V3(L.ball.x - L.hip.x, 0, L.ball.z - L.hip.z)); const V3 tl(e0.x * Dp, L.yT, e0.z * Dp);
	Q4 R = FromTo(Norm(base * tl), Norm(d)) * base; const double fy = WrapPi(YawOf(L.toeQ) - YawOf(base)); R = AxisAngle(Norm(-d), Clamp(fy, -0.9, 0.9) * P.knee_yaw + sit * L.side * (L.front ? 0.10 : 0.30) + (L.front ? 0 : (1 - sit) * L.side * P.knee_out * kD2R * Smooth(0.03, 0.30, 1 - D / L.D0))) * R;   // knee_out: a folded thigh swings past the belly, not through it
	// metatarsus: follows the leg, leans more when the leg is compressed, plus push-off and folding; mt = lying flat
	const V3 db = base.Inv() * d; const double alpha = WrapPi(Ang(db.x, db.z) - Ang(L.ball.x - L.hip.x, L.ball.z - L.hip.z)); const double flex = 1 - D / L.D0;
	double a3 = L.a3 + (P.mt_follow - 1) * alpha + (L.front ? P.fmt_flex : P.mt_flex) * flex + L.mtx; a3 = Lerp(a3, L.a3 + P.lie_mt * kD2R * (L.front ? 0.8 : 1), std::max(sit, L.front ? 0.0 : Smooth(ch[C_mt])));
	const double bx = e0.x * Dp, bz = e0.z * Dp; const double hipAng = Ang(bx, bz); const double dMax = (L.l1 + L.l2) * 0.994, dMin = std::max(std::abs(L.l1 - L.l2) * 1.03, 0.16 * (L.l1 + L.l2));
	auto gam = [&](double dd) { return std::acos(Clamp((Dp * Dp + L.l3 * L.l3 - dd * dd) / (2 * Dp * L.l3), -1, 1)); };
	double rel = WrapPi(a3 - hipAng); const double gM = gam(dMax), gm = gam(dMin); { const double s = Sign(rel); double r = std::abs(rel); r = SoftMin(r, gM, 0.10); r = std::max(r, gm); rel = s * r; } a3 = hipAng + rel;
	const double ax = bx - std::sin(a3) * L.l3, az = bz + std::cos(a3) * L.l3; const double dd = Clamp(std::hypot(ax, az), 1.0, (L.l1 + L.l2) * 0.9995); const double ha = Ang(ax, az);
	const double A = std::acos(Clamp((L.l1 * L.l1 + dd * dd - L.l2 * L.l2) / (2 * L.l1 * dd), -1, 1)); const double t1 = ha + L.kneeSgn * A; const double kx = std::sin(t1) * L.l1, kz = -std::cos(t1) * L.l1; const double t2 = Ang(ax - kx, az - kz);
	L.q[0] = R * LegRot(t1 - L.a1); L.q[1] = R * LegRot(t2 - L.a2); L.q[2] = R * LegRot(a3 - L.a3); L.q[3] = L.toeQ;
	L.p[0] = hj; L.p[1] = hj + L.q[0] * L.kn; L.p[2] = L.p[1] + L.q[1] * L.sn; L.p[3] = L.p[2] + L.q[2] * L.mt;
	for (int k = 0; k < 4; ++k) { pose[L.b[k]].q = L.q[k]; pose[L.b[k]].p = L.p[k]; }
}

void Animal::UpdateArms(double dt)
{
	if (quad) return; armS.Step(ch[C_arm], 2.0, 0.7, dt);
	for (int i = 2; i < 4; ++i)
	{
		Leg& L = legs[i]; const Q4 b = spQ[3]; const V3 cb = bind[iSpine[3]]; const double sw = (std::sin(2 * kPi * (legs[0].ph + (i == 3 ? 0.5 : 0.0))) * P.arm_swing * act * (1 - 0.6 * run) + impH.x / H * 260 + Noise(time * 0.35 + i * 7, seed) * 3) * kD2R; const double tuck = run * 14 * kD2R;
		const double a = armS.x * kD2R, x = ch[C_armx] * kD2R, bend = ch[C_armbend] * kD2R; const Q4 sc = b * LegRot(a * 0.25); const int s = L.scap; const V3 sp = spP[3] + b * (bind[s >= 0 ? s : L.b[0]] - cb); if (s >= 0) { pose[s].q = sc; pose[s].p = sp; }
		const Q4 out = RollQ(-L.side * x); L.q[0] = b * out * LegRot(a + sw - tuck); L.q[1] = b * out * LegRot(a * 0.9 + sw * 1.3 + tuck + bend); L.q[2] = b * out * LegRot(a * 0.8 + sw * 1.6 + tuck * 1.5 + bend * 0.7); L.q[3] = b * out * LegRot(a * 0.8 + sw * 1.8 + tuck * 1.5 + bend * 1.2);
		// In a balancing leap the forearm uncurls away from the ribs.
		// Rotating the humerus alone would fold the wrist back under the chin.
		if (x > 0)
		{
			const Q4 sweep = YawQ(L.side * std::min(1.62, 1.21 * x));
			const double fan = Smooth(0, 0.95, x);
			L.q[1] = b * sweep * LegRot(Lerp(a * 0.9 + sw + tuck + bend, 0.33, fan));
			L.q[2] = b * sweep * LegRot(Lerp(a * 0.8 + sw + 1.5 * tuck, 0.19, fan));
			L.q[3] = L.q[2] * LegRot(-0.15 * fan);
		}
		L.p[0] = sp + sc * (L.hip - bind[s >= 0 ? s : L.b[0]]); L.p[1] = L.p[0] + L.q[0] * L.kn; L.p[2] = L.p[1] + L.q[1] * L.sn; L.p[3] = L.p[2] + L.q[2] * L.mt;
		for (int k = 0; k < 4; ++k) { pose[L.b[k]].q = L.q[k]; pose[L.b[k]].p = L.p[k]; }
	}
}

// ---------------------------------------------------------------------------------------------------------------- head, neck
void Animal::UpdateGaze(double dt)
{
	const double chestYaw = YawOf(stQ[3]); double ty = 0, tp = 0, w = 0;
	if (ctl.gaze) { const V3 d = ToRoot(ctl.gazePoint) - headP; ty = WrapPi(std::atan2(d.y, d.x) - chestYaw * 0); tp = std::atan2(d.z, std::max(1.0, Len2D(d))); w = Sat(ctl.gazeWeight); if (std::abs(ty) > 2.7) ty = Sign(gYaw.x) * 2.7; }
	else
	{
		lookT -= dt; if (lookT < 0) { lookT = rng.R(P.look_min, P.look_max) * (moving ? 1.5 : 1); const double r = rng.U(); const double am = P.look_amp * kD2R * (moving ? 0.35 : 1); lookYaw = r < 0.35 ? rng.R(-0.12, 0.12) : rng.R(-1, 1) * am; lookPitch = rng.R(-0.10, 0.12); }
		ty = lookYaw + Clamp(root.yawRate * 0.55, -0.6, 0.6); tp = lookPitch * (1 - 0.6 * run); w = 1 - 0.5 * run;
	}
	w *= 1 - Sat(ch[C_nogaze]); ty = Clamp(ty * w, -P.gaze_yaw * kD2R, P.gaze_yaw * kD2R); tp = Clamp(tp * w, -P.gaze_pitch_dn * kD2R, P.gaze_pitch_up * kD2R);
	// the eyes go first, the head follows; small animals move the head in quick steps and hold it
	if (P.snap > 0) { gzHold -= dt; if (gzHold < 0 && std::hypot(ty - gzYaw, tp - gzPitch) > 0.10) { gzYaw = ty; gzPitch = tp; gzHold = rng.R(0.25, 0.7); } if (run > 0.4) { gzYaw = Ease(gzYaw, ty, 0.15, dt); gzPitch = Ease(gzPitch, tp, 0.15, dt); } } else { gzYaw = ty; gzPitch = tp; }
	const double f = P.head_f * (1 + 0.8 * Sat(ctl.urgency) + 0.5 * alertN); gYaw.Step(gzYaw, f, 0.95, dt); gPitch.Step(gzPitch, f, 0.95, dt); nYaw.Step(gzYaw * P.gaze_neck, f * 0.75, 1, dt); nPitch.Step(gzPitch * 0.4, f * 0.75, 1, dt);
	const double em = P.eye_max * kD2R; const double ey = Clamp(ty - gYaw.x, -em, em) + Hash1(int(time * 1.7), seed + 9) * 0.03, ep = Clamp(tp - gPitch.x, -em, em) + Hash1(int(time * 1.3), seed + 10) * 0.02; eyeYaw = Ease(eyeYaw, ey, 0.03, dt); eyePitch = Ease(eyePitch, ep, 0.03, dt);
}

void Animal::UpdateNeck(double dt, const Ground& g)
{
	const size_t N = iNeck.size(); const double v = std::hypot(root.speed, root.lat), vw = Sat(v / (P.v_walk * 100)), a = Smooth(act);
	const double al = alertN; const double lift = Lerp(P.neck_walk * vw, P.neck_run, run) + al * 10 * (quad ? 0.8 : 1.4) - 8 * crouchS.x - (quad ? slopeP * kR2D * 0.35 : 0);
	const double np = (lift + ch[C_npitch]) * kD2R + nPitch.x, ny = nYaw.x + ch[C_nyaw] * kD2R + yawBend.x * 0.12, nr = ch[C_nroll] * kD2R; const double hr = ch[C_hroll] * kD2R + impR.x.x * -0.5;
	const double breath = std::sin(2 * kPi * breathPh);
	const double hp = (Lerp(P.head_walk * vw, P.head_run, run) + ch[C_hpitch]) * kD2R + gPitch.x + breath * 0.004, hy = gYaw.x + ch[C_hyaw] * kD2R + ch[C_byaw] * kD2R * 0.0;
	auto fk = [&](const V3 p3, const Q4 q3, std::vector<V3>& P2, std::vector<Q4>& Q2, V3& head)
	{
		V3 p = p3 + q3 * (bind[iNeck[0]] - bind[iSpine[3]]); const V3 r(-nr, -np, ny);
		for (size_t i = 0; i < N; ++i) { const double w = (i + 1.0) / N; Q2[i] = (Q4(YawQ(ny * w)) * q3 * PitchQ(np * w) * RollQ(nr * w)).Normalized(); P2[i] = p; p += Q2[i] * ((i + 1 < N ? bind[iNeck[i + 1]] : bind[iHead]) - bind[iNeck[i]]); } (void)r; head = p;
	};
	V3 hs, ha; fk(stP[3], stQ[3], neckP, neckQ, hs); fk(spP[3], spQ[3], neckP, neckQ, ha);
	const double steady = Lerp(P.steady, 1.0, 0) * (1 - Sat(ch[C_steady])); V3 goal = Lerp(ha, hs, steady);
	// nod with the fore feet, bird bob
	if (quad) { double c = 0; for (int i = 2; i < 4; ++i) c += 0.5 * std::cos(4 * kPi * (legs[i].ph - duty * 0.5 - 0.08)) - ctl.limp[i] * -1.6 * std::max(0.0, std::cos(2 * kPi * (legs[i].ph - duty * 0.5))); goal.z += c * P.nod * H * a * vw * (1 - Sat(ch[C_reach])); }
	if (P.bob > 0) { const double t = Wrap01(2 * phase); const double sw = t < 0.62 ? 1 - 2 * t / 0.62 : -1 + 2 * Smooth((t - 0.62) / 0.38); goal.x += sw * P.bob * H * vw * (1 - run) * a; }
	double hpt = hp + (quad ? 0 : 0); { double c = 0; for (int i = 0; i < 2; ++i) c += 0.5 * std::cos(4 * kPi * (legs[quad ? i + 2 : i].ph - duty * 0.5)); hpt += c * P.nod_deg * kD2R * a * vw; }
	headLag.Step({}, Lerp(2.6, 1.1, heavy), 0.5, dt); goal += headLag.x;
	{ const double lowR = Smooth(ch[C_reach]) * Smooth(0.6, 0.2, ch[C_rz]); hpt += (P.reach_pitch - 1) * std::min(0.0, ch[C_hpitch]) * kD2R * lowR; }
	const double body2 = PitchOf(stQ[3]) * 0.15; Q4 hq = YawQ(hy) * PitchQ(hpt + body2) * RollQ(hr);
	// reach: the mouth goes to a point: food, water, prey
	const V3 base = neckP[0]; double rw = Sat(ch[C_reach]); reachError = 0;
	if (rw > 0.001)
	{
		const Act* ta = nullptr; bool live = false; for (auto& A : acts) if (A.w > 0 && !A.fade) for (auto& c : A.d->curves) if (c.first == C_reach) { live = true; if (A.p.hasTarget) ta = &A; }
		V3 m;
		if (ta) { m = ToRoot(ta->p.target) + V3(0, 0, ch[C_rz] * H); m += V3(ch[C_bx] * 0, 0, 0); }
		else { m = V3(mouthBind.x + (ch[C_rx] + P.reach_x * Smooth(0.6, 0.2, ch[C_rz])) * H, ch[C_ry] * H, 0); const V3 w = ToWorld(m); double gz = g.Height(w.x, w.y); const double wz = g.Water(w.x, w.y); if (wz > gz) gz = wz; m.z = gz - root.pos.z + ch[C_rz] * H; }
		// During a low reach the muzzle marker sits behind the forward edge
		// of the lips. Limit immersion by the moving lower jaw and the bed.
		if (live && ch[C_rz] < 0.18)
		{
			const Q4 open = PitchQ(-Clamp(jawS.x, 0.0, 1.1) * P.jaw_max * kD2R);
			double chinLift = 0;
			auto clearGround = [&](const char* name, bool lower)
			{
				auto it = hull.find(name);
				if (it == hull.end()) return;
				for (const V3& v : it->second)
				{
					V3 at = v * scale;
					if (lower) at = bind[iJaw] + open * (at - bind[iJaw]);
					const V3 w = ToWorld(m + hq * (at - mouthBind));
					const double floor = g.Height(w.x,w.y) + 0.32 * scale;
					const double wet = g.Water(w.x,w.y) - H * 0.037;
					chinLift = std::max(chinLift, std::max(floor, wet) - w.z);
				}
			};
			clearGround("chin_head", false);
			if (iJaw >= 0) clearGround("chin_jaw", true);
			m.z += chinLift * Smooth(0.18, 0.07, ch[C_rz]);
		}
		if (live) { lastReach = ToWorld(m); lastPitch = hpt; } else { m = ToRoot(lastReach); hq = YawQ(hy) * PitchQ(Lerp(hpt, lastPitch, Smooth(rw)) + body2) * RollQ(hr); } // the action is over: let go of the last point
		const V3 gh = m - hq * mouthOff; const V3 d0 = goal - base, d1 = gh - base; const double l0 = Len(d0), l1 = Len(d1), w = Smooth(rw); const V3 u0 = Norm(d0), u1 = Norm(d1); goal = base + Exp(Log(FromTo(u0, u1)) * w) * u0 * Lerp(l0, l1, w);
		// too far for the neck: the chest goes down, the elbows bend
		const double miss = l1 - neckLen * 0.985; crouchReach.Step(w * Clamp(miss > 0 && d1.z < 0 ? crouchReach.x + miss / Hc * 0.8 : crouchReach.x - 0.03, 0, P.reach_crouch), quad ? 0.9 : Lerp(1.8, 0.9, heavy), 1, dt); reachError = std::max(0.0, l1 - neckLen) * w;
	}
	else crouchReach.Step(0, 0.7, 1, dt);
	{
		// the neck does not rise, fold or stretch more than anatomy allows
		V3 d = goal - base; double l = Len(d); const V3 r0 = ha - base; const double el = std::atan2(d.z, std::max(1.0, Len2D(d))), mxe = std::atan2(r0.z, Len2D(r0)) + P.neck_up * kD2R; if (el > mxe) { const double h2 = std::max(1.0, Len2D(d)), c = std::cos(mxe) * l / h2; d = V3(d.x * c, d.y * c, std::sin(mxe) * l); }
		const double mx = neckLen * 0.992, mn = std::min(neckLen * P.neck_min, Len(r0)); if (l > mx) d *= mx / l; else if (l < mn) { V3 u = Norm(d); u.x = std::max(u.x, 0.25); d = Norm(u) * mn; } goal = base + d;
	}
	// start with an even bend towards the goal, then a few weighted least squares steps
	{ const V3 u0 = Norm(ha - base), u1 = Norm(goal - base); const V3 r = Log(FromTo(u0, u1)); V3 p = base; for (size_t i = 0; i < N; ++i) { neckQ[i] = (Exp(r * (0.35 + 1.05 * (i + 0.5) / N)) * neckQ[i]).Normalized(); if (neckInit) neckQ[i] = Slerp(neckQ[i], spQ[3] * neckRel[i], std::exp(-dt / 0.22)); neckP[i] = p; p += neckQ[i] * ((i + 1 < N ? bind[iNeck[i + 1]] : bind[iHead]) - bind[iNeck[i]]); } headP = p; }
	for (int it = 0; it < (ctl.lod > 0 ? 3 : 7); ++it)
	{
		V3 e = goal - headP; const double el = Len(e); if (el < 0.02 * scale) break; if (el > 0.35 * neckLen) e *= 0.35 * neckLen / el;
		double M[6] = {0, 0, 0, 0, 0, 0}; for (size_t i = 0; i < N; ++i) { const V3 r = headP - neckP[i]; const double w = 1.0; const double rr = Dot(r, r); M[0] += w * (rr - r.x * r.x); M[1] += w * (rr - r.y * r.y); M[2] += w * (rr - r.z * r.z); M[3] -= w * r.x * r.y; M[4] -= w * r.x * r.z; M[5] -= w * r.y * r.z; }
		const double mu = 0.004 * neckLen * neckLen; M[0] += mu; M[1] += mu; M[2] += mu;
		const double c0 = M[1] * M[2] - M[5] * M[5], c1 = M[4] * M[5] - M[3] * M[2], c2 = M[3] * M[5] - M[4] * M[1], det = M[0] * c0 + M[3] * c1 + M[4] * c2; if (std::abs(det) < 1e-12) break;
		const V3 y((c0 * e.x + c1 * e.y + c2 * e.z) / det, (c1 * e.x + (M[0] * M[2] - M[4] * M[4]) * e.y + (M[3] * M[4] - M[0] * M[5]) * e.z) / det, (c2 * e.x + (M[3] * M[4] - M[0] * M[5]) * e.y + (M[0] * M[1] - M[3] * M[3]) * e.z) / det);
		Q4 acc; V3 p = base; std::vector<V3>& NP = neckP; V3 hOld = headP; for (size_t i = 0; i < N; ++i) { const V3 r = hOld - NP[i]; acc = (Exp(Cross(r, y)) * acc).Normalized(); neckQ[i] = (acc * neckQ[i]).Normalized(); }
		for (size_t i = 0; i < N; ++i) { NP[i] = p; p += neckQ[i] * ((i + 1 < N ? bind[iNeck[i + 1]] : bind[iHead]) - bind[iNeck[i]]); } headP = p;
	}
	headQ = hq; neckRel.resize(N); for (size_t i = 0; i < N; ++i) neckRel[i] = (spQ[3].Inv() * neckQ[i]).Normalized(); neckInit = true;
}

// ---------------------------------------------------------------------------------------------------------------- tail
void Animal::UpdateTail(double dt, const Ground& g)
{
	const size_t N = tail.size();
	const bool club = N==10 && rig->markers.count("club") && rig->markers.count("tail_tip");
	const size_t bendCount=club?6:N;
	const double v = std::hypot(root.speed, root.lat), vw = Sat(v / (P.v_walk * 100)); const Q4 yq = YawQ(root.yaw);
	// The armoured tail should remain near-parallel to the ground. Its
	// hinge frame already contains the pitch of the pelvis. Cancelling
	// that pitch a second time drags the club on a descending slope.
	const double slopeCompensation = club ? 0. : Clamp(PitchOf(hipsQ), -1.0, 1.0) * 0.6;
	const double lift = (Lerp(P.tail_lift_walk * vw, P.tail_lift_run, run) + ch[C_tpitch] + 6 * alertN) * kD2R + slopeCompensation; const double calm = (1 - alertN) * (1 - Sat(ch[C_freeze]));
	const double swing = P.tail_sway * kD2R * act * std::sin(2 * kPi * (legs[0].ph - duty * 0.5) + 0.6) * std::max(0.3, vw) * (1 - 0.6 * run) + P.tail_idle * kD2R * calm * (1 - 0.7 * act) * Noise(time * Lerp(0.55, 0.22, heavy), seed + 3);
	const double yawT = -Clamp(yawBend.x, -1.6, 1.6) * P.tail_turn * kD2R + ch[C_tyaw] * kD2R; const double slope = quad ? 0 : 0; (void)slope;
	const int sub = std::max(1, int(std::ceil(dt / (ctl.lod > 0 ? 0.02 : 0.0085)))); const double h = dt / sub; const double zd = P.tail_z * (1 + Sat(ch[C_tstiff])); const double fk = 1 + 1.6 * Sat(ch[C_tstiff]);
	const V3 base = hipsP + hipsQ * (bind[iTail[0]] - bind[iHips]); const Q4 hw = yq * hipsQ;
	std::vector<Q4> tgt(N); const double sm = ctl.lod > 1 ? 0.6 : 1; (void)sm;
	for (size_t i = 0; i < bendCount; ++i)
	{
		const double t = (i + 0.5) / bendCount; const double wv = std::sin(2 * kPi * (time * Lerp(0.5, 0.2, heavy)) - t * 3.0) * 1.3 * kD2R * calm; const double y = yawT * (0.7 + 0.9 * t) / bendCount + swing * (0.5 + 1.2 * t) / bendCount * 2.0 + wv + ch[C_tcurl] * kD2R * t * 2 / bendCount;
		tgt[i] = YawQ(-y) * PitchQ(-lift * (1.35 - 0.7 * t) / bendCount * 1.4);
		if (!tailInit) { tail[i].q = ((i ? tail[i - 1].q : hw) * tgt[i]).Normalized(); tail[i].w = {}; }
	}
	tailInit = true;
	for (int s = 0; s < sub; ++s)
	{
		V3 pw; Q4 pq = hw;
		for (size_t i = 0; i < bendCount; ++i)
		{
			const double t = double(i) / std::max<size_t>(1, bendCount - 1); const double f = Lerp(P.tail_f0, P.tail_f1, std::pow(t, 0.7)) * fk * 1.9, om = 2 * kPi * f; TailJ& J = tail[i]; const V3 e = Log((pq * tgt[i]) * J.q.Inv());
			const double k = 1.0 / (1.0 + h * 2 * zd * om + h * h * om * om); J.w = (J.w + e * (h * om * om) + pw * (h * 2 * zd * om * (1 - P.tail_drag))) * k; J.q = (Exp(J.w * h) * J.q).Normalized(); pw = J.w; pq = J.q;
		}
	}
	// positions, keep off the ground
	V3 p = base; const Q4 inv = yq.Inv(); tailP[0] = p;
	for (size_t i = 0; i < N; ++i)
	{
		if (club && i + 1 == bendCount)
		{
			// The fused handle and knob move as one lever. Test the underside
			// along its length, then raise the whole lever at the last hinge.
			const V3 tip = rig->markers.at("tail_tip") * scale;
			for (int pass=0; pass<3; ++pass)
			{
				double rise=0;
				V3 far;
				for (size_t j=i; j<N; ++j)
				{
					const V3 point = (j+1<N ? bind[iTail[j+1]] : tip) - bind[iTail[i]];
					far = inv * tail[i].q * point;
					const V3 sample = ToWorld(p+far);
					const double pad = scale * (j+2==N ? 30. : j+1==N ? 20. : 18.);
					const double gap = g.Height(sample.x,sample.y) + pad - sample.z;
					rise = std::max(rise, gap / std::max(5., Len(far)));
				}
				if (rise < .0001) break;
				const V3 lifted(far.x,far.y,far.z+Len(far)*rise);
				const Q4 c=FromTo(Norm(far),Norm(lifted));
				tail[i].q=(yq*c*inv*tail[i].q).Normalized();
				tail[i].w *= .84;
			}
			for (size_t j=i; j<N; ++j)
			{
				tail[j]=tail[i];
				const V3 at = (j+1<N ? bind[iTail[j+1]] : tip) - bind[iTail[i]];
				tailP[j+1]=p+inv*tail[i].q*at;
			}
			break;
		}
		const V3 b = i + 1 < N ? bind[iTail[i + 1]] - bind[iTail[i]] : Norm(bind[iTail[i]] - bind[iTail[i - 1]]) * tailLen[i]; V3 d = inv * tail[i].q * b; V3 e = p + d; const V3 w = ToWorld(e); const double r = H * P.rad_tail * (1.0 - 0.75 * double(i + 1) / N); const double mn = g.Height(w.x, w.y) - root.pos.z + r;
		if (e.z < mn) { const V3 t(e.x, e.y, mn); const V3 n = Norm(t - p); const Q4 c = FromTo(Norm(d), n); const Q4 cw = yq * c * inv; for (size_t k = i; k < N; ++k) tail[k].q = (Slerp(Q4(), cw, k == i ? 1.0 : 0.8) * tail[k].q).Normalized(); tail[i].w *= 0.8; d = n * Len(d); e = p + d; }
		p = e; tailP[i + 1] = p;
	}
}

// ---------------------------------------------------------------------------------------------------------------- face, breathing, output
void Animal::UpdateSoft(double dt)
{
	const double eff = std::max(effort, ch[C_breath]); breathPh = Wrap01(breathPh + dt * P.breath_hz * (1 + 4.0 * eff) * (1 - 0.6 * alertN * (eff < 0.3)));
	if (!blink) { blinkT -= dt; if (blinkT < 0) { blink = 1e-3; blinkT = rng.R(P.blink_min, P.blink_max); } } else { blink += dt / Lerp(0.16, 0.34, heavy); if (blink > 1) blink = 0; }
	bellyS.Step({}, Lerp(3.4, 1.7, heavy), 0.22, dt); jawS.Step(ch[C_jaw] + jawExtra, 5, 0.9, dt);
}

void Animal::Finish()
{
	auto Set = [&](int b, const Q4& q, const V3& p) { if (b >= 0) { pose[b].q = q; pose[b].p = p; pose[b].s = {1, 1, 1}; } };
	Set(0, Q4(), {}); Set(iHips, hipsQ, hipsP); for (int i = 0; i < 4; ++i) Set(iSpine[i], spQ[i], spP[i]);
	for (size_t i = 0; i < iNeck.size(); ++i) Set(iNeck[i], neckQ[i], neckP[i]);
	Set(iHead, headQ, headP);
	const double jw = Clamp(jawS.x, -0.05, 1.1) * P.jaw_max * kD2R; if (iJaw >= 0) Set(iJaw, headQ * PitchQ(-jw), headP + headQ * (bind[iJaw] - bind[iHead]));
	const double bl = blink > 0 ? std::pow(std::sin(kPi * blink), 0.6) : 0; const double lid = std::max({bl, Sat(ch[C_lid]), Sat(ctl.eyesClosed)}); const double la = Lerp(P.lid_rest, P.lid_max, lid) * kD2R;
	for (int i = 0; i < 2; ++i) { if (iEye[i] >= 0) Set(iEye[i], headQ * YawQ(eyeYaw) * PitchQ(eyePitch), headP + headQ * (bind[iEye[i]] - bind[iHead])); if (iLid[i] >= 0) Set(iLid[i], headQ * PitchQ(-la), headP + headQ * (bind[iLid[i]] - bind[iHead])); }
	const Q4 inv = YawQ(-root.yaw); for (size_t i = 0; i < iTail.size(); ++i) Set(iTail[i], inv * tail[i].q, tailP[i]);
	const double br = std::sin(2 * kPi * breathPh), am = P.breath_amp * (1 + 2.2 * std::max(effort, ch[C_breath]));
	auto child = [&](int b, V3 add, double s) { if (b < 0) return; const int pr = rig->bones[b].parent; pose[b].q = pose[pr].q; pose[b].p = pose[pr].p + pose[pr].q * (bind[b] - bind[pr] + add); pose[b].s = {1, 1 + s, 1 + s * 0.8}; };
	child(iBelly, V3(0, 0, -br * am * 0.5 * H) + bellyS.x, br * am * 2.2); child(iThroat, V3(0, 0, -(ch[C_throat] * 0.05 + 0.2 * am * std::sin(2 * kPi * breathPh + 0.8)) * H), ch[C_throat] * 0.5 + am * br);
	for (int b : iExtra) { const int pr = rig->bones[b].parent; const std::string& n = rig->bones[b].name; const bool r = n.back() == 'r'; const bool sick = n[0] == 's'; const double fan = Smooth(5, 65, ch[C_armx]);
		const Q4 q = sick ? pose[pr].q * LegRot(12 * kD2R * fan)
			: legs[r ? 3 : 2].q[3] * YawQ((r ? 1 : -1) * (n[6] == '3' ? 0.13 : 0.065) * fan); pose[b].q = q; pose[b].p = pose[pr].p + pose[pr].q * (bind[b] - bind[pr]); pose[b].s = {1, 1, 1}; }
	headWorld = ToWorld(headP); mouthWorld = ToWorld(headP + headQ * mouthOff);
	worldPrev.swap(worldPose); worldPose.resize(pose.size()); const Q4 yq = YawQ(root.yaw); for (size_t i = 0; i < pose.size(); ++i) { worldPose[i].q = yq * pose[i].q; worldPose[i].p = root.pos + yq * pose[i].p; } if (worldPrev.size() != pose.size()) worldPrev = worldPose;
	if (scale != 1) for (auto& b : pose) b.p *= 1.0 / scale;
}

void Animal::Animate(double frameDt, const Ground& g)
{
	frameDt = Clamp(frameDt, 1.e-4, .25);
	// At 24 fps a small theropod can move 46 cm in one exposure. Solve
	// intermediate supports using the observed transform, preserving the
	// movement, accumulated events and the final world pose of this frame.
	auto sample = [&](double dt)
	{
		time += dt; lastDt = dt;
		if (sinkT >= 0 && !death) { sinkT += dt; if (sinkT > 4.2 * Lerp(0.6, 1.0, heavy)) { acts.clear(); death = new Death(); death->Begin(*this, sinkDir, true, sinkSide); } }
		if (death) { UpdateSoft(dt); death->Step(*this, dt, g); return; }
		alertN = Ease(alertN, Sat(ctl.alert), Lerp(0.14, 0.38, heavy), dt); UpdateActions(dt); if (!bodyInit) { UpdateGait(dt, g); UpdateLegPose(dt, g); UpdateBody(dt, g); headP = spP[3] + V3(neckLen, 0, 0); }
		// nobody looked for a while (far animals are only posed when they are visible): put the feet back under the body
		for (int i = 0; i < nLegs; ++i) if (legs[i].st != Leg::Free && legs[i].st != Leg::Airborne) { V3 n; Neutral(legs[i], n); if (Len2D(ToWorld(n) - (legs[i].st == Leg::Swing ? legs[i].A : legs[i].plant)) > 1.7 * H + root.speed * 0.6) { Replant(g); break; } }
		UpdateGait(dt, g); UpdateLegs(dt, g); UpdateLegPose(dt, g); UpdateBody(dt, g);
		for (int i = 0; i < nLegs; ++i) SolveLeg(legs[i]);
		UpdateArms(dt); UpdateGaze(dt); UpdateNeck(dt, g); UpdateTail(dt, g); UpdateSoft(dt); Finish();
	};
	const bool continuous = !death && sinkT < 0 && bodyInit && !worldPose.empty()
		&& frameDt > (1.0 / 59.9) && frameDt < .126 && ctl.lod < 2;
	if (!continuous) { sample(frameDt); return; }
	const V3 from = worldPose[0].p;
	const double beginYaw = YawOf(worldPose[0].q);
	const V3 to = root.pos;
	const double endYaw = root.yaw;
	if (Len(to - from) > 1.8 * H + Len(root.vel) * frameDt) { sample(frameDt); return; }
	const int steps = std::min(8, int(std::ceil(frameDt * 59.9)));
	for (int k = 1; k <= steps; ++k)
	{
		const double t = double(k) / steps;
		root.pos = k == steps ? to : Lerp(from, to, t);
		root.yaw = k == steps ? endYaw : WrapPi(beginYaw + WrapPi(endYaw - beginYaw) * t);
		sample(frameDt / steps);
	}
}

void Animal::Hit(const V3& dir, double s, const V3* where)
{
	const V3 d = Norm(YawQ(-root.yaw) * V3(dir.x, dir.y, 0)); const double k = s * Lerp(1.6, 0.8, heavy) * H; impP.v += V3(d.x * 0.30, d.y * 0.34, -0.22) * k; double tw = 0; if (where) { const V3 r = ToRoot(*where) - V3(trunkLen * 0.5, 0, 0); tw = Cross(r, d).z / std::max(1.0, trunkLen); }
	impR.v += V3(d.y * 0.55, -d.x * 0.35, Clamp(tw, -1, 1) * 0.6) * (s * Lerp(1.6, 0.9, heavy)); headLag.v += V3(-d.x * 0.5 + 0.1, -d.y * 0.6, 0.55) * (k * 0.55); bellyS.v += V3(d.x, d.y, 0) * (k * 0.3); blink = 1e-3;
	for (int i = 0; i < nLegs; ++i) legs[i].idleOff += V3(d.x, d.y, 0) * (Sat(s * 0.35) * 0.16 * H); idleT = 0.5;
}

void Animal::Die(const V3& dir, DeathMode mode, int side) 
{
	if (death) return;
	if (mode == DeathMode::Sink) { if (sinkT < 0) { sinkT = 0; sinkDir = dir; sinkSide = side; PlayAction("die_sink", {}); } return; }
	acts.clear(); if (worldPose.empty()) return; death = new Death(); death->Begin(*this, dir, false, side);
}
bool Animal::Settled() const { return death && death->settled; }

// ---------------------------------------------------------------------------------------------------------------- actions
int Animal::PlayAction(const std::string& name, const ActionParams& p)
{
	if (name == "get_up") { bool any = false; for (auto& a : acts) if (a.d->loop1 > 0) for (auto& c : a.d->curves) if (c.first == C_sit) { a.ending = any = true; } return any ? nextId++ : 0; }
	auto it = defs.find(name); if (it == defs.end() || death) return 0;
	for (auto& a : acts) if (a.d == &it->second && !a.ending && !a.fade) { a.p = p; return a.id; }
	// one main action at a time: a new one pushes the old ones out
	for (auto& a : acts) { a.fade = true; a.fadeRate = 1.0 / std::max(0.15, it->second.in); }
	Act a; a.d = &it->second; a.p = p; a.t = 0; a.w = 0; a.looped = 0; a.ending = false; a.fade = false; a.fadeRate = 0; a.side = p.side ? p.side : (rng.U() < 0.5 ? -1 : 1); a.id = nextId++; a.amp = p.strength * rng.R(0.94, 1.06); a.ev = 0; acts.push_back(a); return a.id;
}
void Animal::StopAction(const std::string& n, double fade) { for (auto& a : acts) if (n.empty() || a.d->name == n) { a.ending = true; if (fade >= 0 || a.d->loop0 < 0) { a.fade = true; a.fadeRate = 1.0 / std::max(0.05, fade >= 0 ? fade : a.d->out); } } }
bool Animal::Playing(const std::string& n) const { for (auto& a : acts) if (!a.fade && (n.empty() || a.d->name == n)) return true; return false; }
void Animal::SetActionTarget(const std::string& n, const V3& t) { for (auto& a : acts) if (a.d->name == n) { a.p.hasTarget = true; a.p.target = t; } }

void Animal::UpdateActions(double dt)
{
	for (double& c : ch) c = 0;
	static const int lateral[] = {C_by, C_broll, C_byaw, C_syaw, C_sroll, C_nyaw, C_nroll, C_hyaw, C_hroll, C_ry, C_tyaw, C_tcurl, C_vyaw};
	for (auto& a : acts)
	{
		const ActionDef& d = *a.d; const double h = dt * a.p.speed * P.act_speed * (a.ending && a.t < d.loop1 ? (d.hold ? 7.0 : 2.5) : 1.0); const double t0 = a.t; a.t += h; a.osc += dt * a.p.speed * P.act_speed; bool wrapped = false;
		if (d.loop1 > d.loop0 && d.loop0 >= 0 && !a.ending && a.t >= d.loop1) { a.looped += d.loop1 - d.loop0; if (a.p.time > 0 && a.looped >= a.p.time) a.ending = true; else { a.t -= d.loop1 - d.loop0; wrapped = true; } }
		if (a.fade) a.w = std::max(0.0, a.w - dt * a.fadeRate); else a.w = std::min({1.0, a.w + h / std::max(0.02, d.in), a.t > d.dur - d.out ? std::max(0.0, (d.dur - a.t) / std::max(0.02, d.out)) : 1.0});
		const double w = Smooth(a.w);
		for (auto& e : d.events) if ((e.first > t0 && e.first <= a.t) || (wrapped && e.first <= a.t && e.first > d.loop0) || (wrapped && e.first > t0 && e.first <= d.loop1)) { Event v; v.type = Event::Action; v.name = e.second; v.pos = mouthWorld; v.yaw = root.yaw; v.strength = a.p.strength; events.push_back(v); }
		double loc[C_Num] = {0}; for (auto& c : d.curves) loc[c.first] += c.second.At(a.t);
		const double tt = a.osc; for (auto& o : d.osc) if (a.t > o.t0 && a.t < o.t1) { const double env = Smooth(std::min({1.0, (a.t - o.t0) / std::min(0.35, 0.3 * (o.t1 - o.t0)), (o.t1 - a.t) / std::min(0.35, 0.3 * (o.t1 - o.t0))})); double s = std::sin(2 * kPi * (o.hz * tt + o.phase)); if (o.pos) s = 0.5 + 0.5 * s; loc[o.ch] += s * o.amp * env * (1 + 0.25 * Noise(tt * 0.9, seed + o.ch)); }
		const double str = a.amp; for (int i = 0; i < C_Num; ++i) if (loc[i] != 0) { const bool abs = i == C_reach || i == C_rx || i == C_ry || i == C_rz || i == C_sit || i == C_sitf || i == C_rear || i == C_nogaze || i == C_mt || i == C_lid || i == C_freeze || i == C_steady || (i >= C_FLw); if (!abs) loc[i] *= str; }
		if (a.side < 0) { for (int i : lateral) loc[i] = -loc[i]; for (int k = 0; k < 5; ++k) { std::swap(loc[C_FLw + k], loc[C_FRw + k]); std::swap(loc[C_HLw + k], loc[C_HRw + k]); } }
		// absolute reach coordinates are averaged by weight, all others add up
		for (int i = 0; i < C_Num; ++i) { const bool pos = i == C_rx || i == C_ry || i == C_rz || (i >= C_FLw && (i - C_FLw) % 5 != 0); if (pos) { ch[i] = Lerp(ch[i], loc[i], loc[i] != 0 || a.w >= 0.999 ? std::max(w, std::abs(ch[i]) < 1e-9 ? 1.0 : 0.0) : 0); } else ch[i] += loc[i] * w; }
	}
	// an interrupted action never makes the body jump: every channel has a top speed
	for (int i = 0; i < C_Num; ++i)
	{
		double r = 1e9; auto R = [this](double light, double giant) { return Lerp(light, giant, heavy); };
		switch (i)
		{
		case C_bpitch: case C_broll: case C_byaw: case C_spitch: case C_syaw: case C_sroll: r = R(450, 170); break;
		case C_npitch: case C_nyaw: case C_nroll: case C_hpitch: case C_hyaw: case C_hroll: r = R(1000, 480); break;
		case C_tpitch: case C_tyaw: case C_tcurl: r = R(900, 650); break;
		case C_sit: r = R(1.8, 0.55); break; case C_sitf: r = R(2.2, 0.7); break; case C_rear: r = 3; break; case C_reach: r = R(8, 2.6); break;
		case C_rx: case C_ry: case C_rz: r = R(7, 2.2); break; case C_bx: case C_by: case C_bz: case C_hz: case C_cz: r = R(6, 1.3); break; case C_mt: r = 3; break; case C_steady: case C_nogaze: case C_freeze: r = R(7, 3); break; case C_lid: r = 9; break;
		case C_FLw: case C_FRw: case C_HLw: case C_HRw: r = R(18, 5); break;
		default: break;
		}
		if ((i == C_rx || i == C_ry || i == C_rz) && chPrev[C_reach] < 0.02) r = 1e9;
		ch[i] = chPrev[i] = Approach(chPrev[i], ch[i], r * dt);
	}
	acts.erase(std::remove_if(acts.begin(), acts.end(), [](const Act& a) { return (a.fade && a.w <= 0) || a.t >= a.d->dur; }), acts.end());
}
} // namespace dino
