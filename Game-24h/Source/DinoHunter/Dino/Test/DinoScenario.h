#pragma once
// Test scenarios for the animals: analytic ground plus a time script. The same file format drives the offline tool
// (Scripts/dinoanim/dinotest.cpp) and the test mode of the game (-DinoAnimTest=file.json). Format: Docs/DINO_ANIM.md
#include "Dino/Anim/DinoSolver.h"

namespace dino
{
struct TestGround : Ground
{
	enum T { Flat, Slope, Steps, Hills } t = Flat; double a = 0, dx = 1, dy = 0, h = 30, w = 150, water = -1e9;
	void Load(const Json* j)
	{
		if (!j) return; const Json* n = j->Get("type"); const std::string s = n ? n->s : "flat"; t = s == "slope" ? Slope : s == "steps" ? Steps : s == "hills" ? Hills : Flat;
		a = std::tan(j->Get("deg", 20) * kD2R); const double d = j->Get("dir", 0) * kD2R; dx = std::cos(d); dy = std::sin(d); h = j->Get("h", 0.3) * 100; w = j->Get("w", 1.5) * 100; if (j->Get("depth")) water = j->Get("depth", 0) * 100;
	}
	double Height(double x, double y) const override
	{
		const double u = x * dx + y * dy, v = -x * dy + y * dx;
		switch (t)
		{
		case Slope: return a * u;
		case Steps: { if (u < 0) return 0; const double k = std::floor(u / w), f = u / w - k; const double e = Smooth(1 - 8.0 / w, 1.0, f); const int n = int(k); const double up = n < 4 ? n : 8 - std::min(n, 8), nx = n + 1 < 4 ? n + 1 : 8 - std::min(n + 1, 8); return h * Lerp(up, nx, e); }
		case Hills: return h * (std::sin(u / w) * std::cos(v / w * 0.83 + 0.7) + 0.35 * std::sin(u / w * 2.7 + 1.1) * std::sin(v / w * 2.1)) - h * std::cos(0.7) * 0;
		default: return 0;
		}
	}
	double Water(double, double) const override { return water; }
};

/** Applies the script to an animal. Speeds in m/s, angles in degrees, points in metres. */
struct Script
{
	const Json* s = nullptr; size_t i = 0; double speed = 0, head = 0;
	void Load(const Json* j) { s = j; i = 0; }
	void Step(double t, Animal& A)
	{
		if (!s) return;
		for (; i < s->a.size() && s->a[i].Get("t", 0) <= t + 1e-9; ++i)
		{
			const Json& e = s->a[i]; Control& c = A.ctl;
			if (const Json* v = e.Get("vel")) { speed = v->a[0].n; if (v->a.size() > 1) head = v->a[1].n; c.vel = V3(std::cos(head * kD2R), std::sin(head * kD2R), 0) * (speed * 100); c.face = false; }
			if (const Json* v = e.Get("walk")) { speed = v->n * A.P.v_walk; c.vel = V3(std::cos(head * kD2R), std::sin(head * kD2R), 0) * (speed * 100); }
			if (const Json* v = e.Get("run")) { speed = v->n * A.P.v_run; c.vel = V3(std::cos(head * kD2R), std::sin(head * kD2R), 0) * (speed * 100); }
			if (const Json* v = e.Get("max")) { speed = v->n * A.P.v_max; c.vel = V3(std::cos(head * kD2R), std::sin(head * kD2R), 0) * (speed * 100); }
			if (const Json* v = e.Get("heading")) { head = v->n; c.vel = V3(std::cos(head * kD2R), std::sin(head * kD2R), 0) * (speed * 100); }
			if (const Json* v = e.Get("face")) { c.face = v->t == Json::Num; if (c.face) c.faceYaw = v->n * kD2R; }
			if (const Json* v = e.Get("gaze")) { c.gaze = v->t == Json::Arr; if (c.gaze) c.gazePoint = v->Vec() * 100; }
			c.urgency = e.Get("urgency", c.urgency); c.alert = e.Get("alert", c.alert); c.crouch = e.Get("crouch", c.crouch); c.effort = e.Get("effort", c.effort);
			if (const Json* v = e.Get("limp")) for (int k = 0; k < 4; ++k) c.limp[k] = v->a[k].n;
			if (const Json* v = e.Get("stop")) A.StopAction(v->s);
			if (const Json* v = e.Get("act")) { ActionParams p; p.side = int(e.Get("side", 1)); p.speed = e.Get("speed", 1); p.strength = e.Get("strength", 1); p.time = e.Get("time", 0); if (const Json* q = e.Get("target")) { p.hasTarget = true; p.target = q->Vec() * 100; } A.PlayAction(v->s, p); }
			if (const Json* v = e.Get("hit")) A.Hit(V3(v->a[0].n, v->a[1].n, 0), v->a[2].n);
			if (const Json* v = e.Get("die")) { const Json* m = e.Get("mode"); A.Die(v->t == Json::Arr ? V3(v->a[0].n, v->a[1].n, 0) : V3(), m && m->s == "sink" ? Animal::DeathMode::Sink : Animal::DeathMode::Collapse, int(e.Get("side", 0))); }
		}
	}
};

/** Writes what the picture and measuring tools read (Scripts/dinoanim/sheet.py): bone matrices, leg states, events. */
struct PoseLog
{
	std::vector<float> out; std::string ev; int n = 0;
	/** world: 12 floats per rig bone (x, y, z axis and position by rows); null = take the pose of the solver */
	void Frame(Animal& A, double t, const float* world, bool takeEvents = true)
	{
		if (takeEvents) { for (auto& e : A.events) AddEvent(t, int(e.type), e.leg, e.name.c_str(), e.pos, e.strength); A.events.clear(); }
		const int nb = int(A.pose.size()); ++n;
		if (world) out.insert(out.end(), world, world + nb * 12);
		else { const Q4 yq = YawQ(A.root.yaw); for (int k = 0; k < nb; ++k) { const Q4 q = yq * A.pose[k].q; const V3 p = A.root.pos + yq * (A.pose[k].p * A.scale), x = q * V3(A.scale * A.pose[k].s.x, 0, 0), y = q * V3(0, A.scale * A.pose[k].s.y, 0), z = q * V3(0, 0, A.scale * A.pose[k].s.z); for (double v : {x.x, y.x, z.x, p.x, x.y, y.y, z.y, p.y, x.z, y.z, z.z, p.z}) out.push_back(float(v)); } }
		for (double v : {t, A.root.pos.x, A.root.pos.y, A.root.pos.z, A.root.yaw * kR2D, A.root.speed / 100, A.root.yawRate * kR2D, A.run, A.duty, A.freq, double(A.moving), A.effort, A.reachError, A.headWorld.x, A.headWorld.y, A.headWorld.z, A.mouthWorld.x, A.mouthWorld.y, A.mouthWorld.z, double(A.Dead() + A.Settled()), A.ch[C_reach]}) out.push_back(float(v));
		for (int k = 0; k < 4; ++k) { const Leg& L = A.legs[k]; const V3 b = A.ToWorld(L.ballJ), kn = L.p[1] - L.p[0], sn = L.p[2] - L.p[1]; const double ang = k < A.nLegs ? std::acos(Clamp(Dot(Norm(kn), Norm(sn)), -1, 1)) * kR2D : 0; for (double v : {double(L.st), L.ph, L.s, L.plant.x, L.plant.y, L.plant.z, b.x, b.y, b.z, L.toe * kR2D, L.stretch, ang, L.load}) out.push_back(float(v)); }
	}
	void AddEvent(double t, int type, int leg, const char* name, const V3& p, double str) { char b[256]; snprintf(b, sizeof b, "%s{\"t\":%.3f,\"type\":%d,\"leg\":%d,\"name\":\"%s\",\"pos\":[%.1f,%.1f,%.1f],\"strength\":%.2f}", ev.empty() ? "" : ",", t, type, leg, name, p.x, p.y, p.z, str); ev += b; }
	std::string Header(const Animal& A, double dt, double us, double usMax) const
	{
		return "{\"frames\":" + std::to_string(n) + ",\"bones\":" + std::to_string(A.pose.size()) + ",\"cols\":73,\"dt\":" + std::to_string(dt) + ",\"legs\":" + std::to_string(A.nLegs) + ",\"names\":\"t,x,y,z,yaw,speed,yawRate,run,duty,freq,act,effort,reachErr,headx,heady,headz,mouthx,mouthy,mouthz,dead,ch_reach\",\"leg_names\":\"st,ph,s,px,py,pz,bx,by,bz,toe,stretch,knee,load\",\"H\":" + std::to_string(A.H) + ",\"us\":" + std::to_string(us) + ",\"us_max\":" + std::to_string(usMax) + ",\"events\":[" + ev + "]}";
	}
};
} // namespace dino
