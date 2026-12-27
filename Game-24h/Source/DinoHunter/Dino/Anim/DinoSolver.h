#pragma once
// Procedural motion of all seven dinosaurs: mover (root motion with mass), gait with locked feet, body, neck, tail, actions, death.
// Plain C++ (see DinoMath.h). How it works and how to tune it: Docs/DINO_ANIM.md
#include "DinoMath.h"
#include <map>

namespace dino
{
/** The world as the animal feels it. All cm, must be callable from any thread. */
struct Ground
{
	virtual ~Ground() {}
	virtual double Height(double x, double y) const = 0;
	/** height of the water surface, very low if dry */
	virtual double Water(double, double) const { return -1e9; }
	double Depth(double x, double y) const { return std::max(0.0, Water(x, y) - Height(x, y)); }
	V3 Normal(double x, double y, double r) const
	{
		return Norm({(Height(x - r, y) - Height(x + r, y)) / (2 * r), (Height(x, y - r) - Height(x, y + r)) / (2 * r), 1.0}, {0, 0, 1});
	}
};

struct RigBone { std::string name; int parent = -1; V3 p; };
/** rig.json (Docs/DINO_RIG.md) converted to Unreal space */
struct Rig
{
	std::vector<RigBone> bones; std::map<std::string, V3> markers;
	std::map<std::string, std::vector<V3>> sole;
	int Find(const std::string& n) const { for (size_t i = 0; i < bones.size(); ++i) if (bones[i].name == n) return int(i); return -1; }
	bool Load(const Json& j);
};

// name, unit. Defaults come from Params::Auto(hip height, heaviness, on four legs); <species>_motion.json overrides them.
#define DINO_PARAMS(X) \
	/* mover: m/s, m/s2, deg, seconds */ \
	X(v_walk) X(v_run) X(v_max) X(v_back) X(acc) X(brake) X(turn0) X(turn_acc) X(lat_acc) X(jerk) X(start_delay) X(pivot) X(slope_up) X(slope_down) X(water_drag) \
	/* gait */ \
	X(stride_k) X(stride_e) X(stride_run) X(f_max) X(run_fr0) X(run_fr1) X(gal_fr0) X(gal_fr1) X(biped_fr0) X(biped_fr1) X(tsw_walk) X(tsw_run) X(duty_min) X(duty_max) X(reach) X(turn_per_stride) \
	X(lag_walk) X(lag_run) X(lag_gal) X(split_gal) X(t_step) X(step_tol) \
	X(track_walk) X(track_run) X(track_fore) X(stance_x) X(stance_fx) X(lift_walk) X(lift_run) X(lift_fore) X(scatter) \
	/* foot, degrees */ \
	X(toe_off) X(push) X(fold_walk) X(fold_run) X(fold_fore) X(droop) X(toe_raise) X(mt_follow) X(mt_flex) X(knee_yaw) X(knee_out) X(fmt_flex) \
	/* body: fractions of hip height, degrees */ \
	X(crouch_walk) X(crouch_run) X(bounce_walk) X(bounce_run) X(bounce_gal) X(sway) X(surge) X(roll) X(yaw) X(fore_amp) X(chest_counter) X(pitch_osc) X(pitch_walk) X(pitch_run) X(pitch_acc) X(slope_pitch) X(slope_roll) \
	X(bend_turn) X(lean_turn) X(body_f) X(body_z) X(impact) X(impact_f) X(scap_slide) X(scap_rot) X(shift_t) X(shift_amt) \
	/* head and neck */ \
	X(steady) X(nod) X(nod_deg) X(bob) X(head_f) X(gaze_yaw) X(gaze_pitch_up) X(gaze_pitch_dn) X(gaze_neck) X(snap) X(look_min) X(look_max) X(look_amp) X(neck_walk) X(neck_run) X(head_walk) X(head_run) X(reach_x) X(reach_pitch) X(reach_crouch) X(neck_up) X(neck_min) X(jaw_max) X(lid_max) X(lid_rest) X(eye_max) \
	/* tail */ \
	X(tail_f0) X(tail_f1) X(tail_z) X(tail_lift_walk) X(tail_lift_run) X(tail_sway) X(tail_drag) X(tail_idle) X(tail_turn) \
	/* life */ \
	X(breath_hz) X(breath_amp) X(blink_min) X(blink_max) X(idle_shift) X(idle_step) X(arm_swing) X(act_speed) X(tuck_x) X(tuck_y) X(tuck_z) \
	/* lying and death */ \
	X(lie_hip) X(lie_chest) X(lie_hx) X(lie_hy) X(lie_fx) X(lie_fy) X(lie_mt) X(rad_hip) X(rad_chest) X(rad_neck) X(rad_head) X(rad_leg) X(rad_tail) X(width) X(death_roll) X(fall_adduct) X(fall_abduct) X(fall_knee) X(fall_tone) X(fall_tail)

struct Params
{
#define X(n) double n = 0;
	DINO_PARAMS(X)
#undef X
	void Auto(double hip_m, double heavy, bool quad);
	void Load(const Json& params);
	static const char* const* Names(int& n);
};

// Channels that actions animate. Degrees; lengths as fractions of hip height; see Docs/DINO_ANIM.md
#define DINO_CHANNELS(X) \
	X(bx) X(by) X(bz) X(hz) X(cz) X(bpitch) X(broll) X(byaw) X(spitch) X(syaw) X(sroll) \
	X(npitch) X(nyaw) X(nroll) X(hpitch) X(hyaw) X(hroll) X(reach) X(rx) X(ry) X(rz) X(steady) \
	X(jaw) X(lid) X(throat) X(breath) X(tpitch) X(tyaw) X(tcurl) X(tstiff) X(nogaze) X(freeze) \
	X(arm) X(armx) X(armbend) X(sit) X(sitf) X(mt) X(rear) X(vx) X(vyaw) \
	X(FLw) X(FLx) X(FLy) X(FLz) X(FLp) X(FRw) X(FRx) X(FRy) X(FRz) X(FRp) X(HLw) X(HLx) X(HLy) X(HLz) X(HLp) X(HRw) X(HRx) X(HRy) X(HRz) X(HRp)
enum Ch
{
#define X(n) C_##n,
	DINO_CHANNELS(X)
#undef X
	C_Num
};

struct ActionDef
{
	std::string name; double dur = 1, loop0 = -1, loop1 = -1, in = 0.3, out = 0.4; bool hold = false; bool scaleTime = false;
	std::vector<std::pair<int, Curve>> curves;
	struct Osc { int ch; double amp, hz, t0, t1, phase; bool pos; }; std::vector<Osc> osc;
	std::vector<std::pair<double, std::string>> events;
};
struct ActionParams
{
	bool hasTarget = false; V3 target;    // world point for the mouth (bite, drink, browse, feed) or the direction of a leap
	double strength = 1, speed = 1;       // amplitude and time scale
	double time = 0;                      // length of the looped part in seconds, 0 = until StopAction
	int side = 0;                         // -1 left, +1 right, 0 = random; mirrors the action
};

struct Event
{
	enum T { FootDown, FootUp, Action, BodyFall, Settled } type = FootDown;
	int leg = -1;                 // 0 HL, 1 HR, 2 FL, 3 FR
	V3 pos; double yaw = 0;       // world
	double strength = 0;          // 0..1+, footfall force relative to standing
	double depth = 0;             // water depth, cm
	std::string name;             // Action: event name inside the action ("bite", "call", "impact" ...)
};

/** What the AI wants. Keep it filled, everything is continuous. */
struct Control
{
	V3 vel;                       // wanted world velocity cm/s
	bool face = false; double faceYaw = 0;   // turn to this yaw when standing, or keep it while walking (sidestep, back off)
	double urgency = 0;           // 0 calm .. 1 panic: quicker reaction, harder acceleration
	bool gaze = false; V3 gazePoint; double gazeWeight = 1;
	double alert = 0;             // 0 relaxed .. 1 tense: neck high, head still, no idle movements
	double effort = 0;            // minimum breathing effort 0..1 (the solver adds its own from running)
	double limp[4] = {0, 0, 0, 0};// 0..1 per leg (HL HR FL FR)
	double crouch = 0;            // 0..1 stalking low
	double eyesClosed = 0;
	int lod = 0;                  // 0 full, 1 no secondary motion, 2 cheapest
};

struct Root
{
	V3 pos; double yaw = 0; double speed = 0, lat = 0, yawRate = 0, acc = 0; V3 vel; double wantSpeed = 0; double grade = 0; double depth = 0;
};

struct BoneX { Q4 q; V3 p; V3 s = {1, 1, 1}; };

struct Leg
{
	int id = 0; int b[4] = {-1, -1, -1, -1}; int scap = -1; bool front = false; double side = 1;
	V3 hip, knee, ank, ball, tip;         // bind, scaled
	double l1 = 0, l2 = 0, l3 = 0, kneeSgn = 1, a1 = 0, a2 = 0, a3 = 0, D0 = 0, Dmax = 0, toeLen = 0, ballH = 0, yT = 0; V3 kn, sn, mt;
	std::vector<V3> sole; double soleZ = 0, soleRoll[19] = {};
	double SoleHeight(const Q4& roll) const
	{
		if (sole.empty()) return 0;
		double gap = (roll * sole.front()).z;
		for (const V3& sample : sole) gap = std::min(gap, (roll * sample).z);
		return gap;
	}
	enum S { Stance, Swing, Free, Airborne } st = Stance;
	double ph = 0; bool armed = true; double s = 0, rate = 1; double age = 0;
	V3 plant, plantN = {0, 0, 1}; double plantYaw = 0;     // locked sole point under the ball of the foot, world
	V3 A; double A_toe = 0, A_mt = 0, A_yaw = 0; V3 A_n;    // state at lift-off (ball joint, world)
	V3 B, B_n = {0, 0, 1}; double B_yaw = 0; double arc = 0, clr = 0; bool Bset = false;
	double toe = 0, mtx = 0; double stretch = 0; double load = 1; double dev = 0; V3 idleOff; double scx = 0, scy = 0; int steps = 0;
	V3 lastBall, ballV, A_v; double bo = 0, A_st = 0, hang = 0, toeV = 0, mtV = 0, A_toeV = 0, A_mtV = 0; Spring3 freePos; double freeW = 0;                      // 0 on its own feet .. 1 carried (tucked fore leg)
	// result of this frame, root frame
	V3 hipJ, ballJ; Q4 toeQ; Q4 q[4]; V3 p[4];
};

class Death;

class Animal
{
public:
	Animal(); ~Animal();
	Animal(const Animal&) = delete; Animal& operator=(const Animal&) = delete;

	/** scale = size of this individual relative to the rig. hull: contact points per bone from Scripts/dinoanim/measure.py (may be null) */
	bool Init(const Rig& rig, const Json& motion, const Json& commonActions, const Json* hull, double scale, int seed, std::string* err = nullptr);
	void Teleport(const V3& pos, double yaw, const Ground& g);

	/** 1. moves the root (game thread) */
	void Move(double dt, const Ground& g);
	/** 2. poses the skeleton for the current root (any thread, never at the same time as anything else here) */
	void Animate(double dt, const Ground& g);

	int PlayAction(const std::string& name, const ActionParams& p = {});  // handle, 0 if unknown
	void StopAction(const std::string& name, double fade = -1);           // "" = all; plays the end part of looped actions
	bool Playing(const std::string& name) const;
	bool HasAction(const std::string& name) const { return defs.count(name) > 0 || name == "get_up"; }
	void SetActionTarget(const std::string& name, const V3& t);
	/** a blow: world direction it pushes to, 1 = a rifle bullet felt by a big animal, 3 = hit by a tail club */
	void Hit(const V3& dir, double strength, const V3* where = nullptr);
	enum class DeathMode { Collapse, Sink };                               // Sink: bled out, slowly down
	void Die(const V3& dir, DeathMode mode = DeathMode::Collapse, int side = 0);
	bool Dead() const { return death != nullptr; }
	bool Settled() const;

	Control ctl; Root root; Params P;
	std::vector<BoneX> pose;           // component space, unscaled (as the rig), order of the rig
	std::vector<Event> events;         // appended by Animate, cleared by the caller
	Leg legs[4]; int nLegs = 2;
	double H = 100, Hc = 100, trunkLen = 100, scale = 1, heavy = 1; bool quad = false;
	double effort = 0; double run = 0, gal = 0, biped = 0, freq = 0, duty = 0.7, phase = 0; bool moving = false;
	double ch[C_Num], chPrev[C_Num]; const Rig* rig = nullptr;
	V3 headWorld, mouthWorld; double reachError = 0; double stanceSlip = 0;
	double Time() const { return time; }
	V3 ToWorld(const V3& p) const { return root.pos + YawQ(root.yaw) * p; }
	V3 ToRoot(const V3& w) const { return YawQ(-root.yaw) * (w - root.pos); }

private:
	friend class Death;
	struct Act { const ActionDef* d; ActionParams p; double t, w, looped; bool ending, fade; double fadeRate; int side; int id; double amp; size_t ev; double osc = 0; };
	void UpdateActions(double dt); void UpdateGait(double dt, const Ground& g); void UpdateLegs(double dt, const Ground& g);
	void PredictRoot(double tau, V3& pos, double& yaw) const;
	void Replant(const Ground& g); void Lift(Leg& L); void Land(Leg& L, const Ground& g); void Aim(Leg& L, double tTouch, double tMid, const Ground& g, double dt); void Neutral(const Leg& L, V3& p) const; double ReachXY(const Leg& L, double lower = 0) const;
	void UpdateBody(double dt, const Ground& g); void UpdateLegPose(double dt, const Ground& g); void SolveLeg(Leg& L);
	void UpdateGaze(double dt); void UpdateNeck(double dt, const Ground& g); void UpdateTail(double dt, const Ground& g); void UpdateSoft(double dt); void UpdateArms(double dt);
	void Trunk(bool steady, V3& hipsP, Q4& hipsQ, V3 sp[4], Q4 sq[4]) const;
	void Finish();

	std::map<std::string, ActionDef> defs; std::vector<Act> acts; int nextId = 1;
	Rng rng; int seed = 1; double time = 0;
	// bone indices
	int iHips = -1, iSpine[4] = {-1, -1, -1, -1}, iHead = -1, iJaw = -1, iEye[2] = {-1, -1}, iLid[2] = {-1, -1}, iThroat = -1, iBelly = -1; std::vector<int> iNeck, iTail, iExtra;
	std::vector<V3> bind;              // scaled
	V3 mouthOff, chinOff, snoutOff, mouthBind; double neckLen = 1; std::vector<double> tailLen;
	// state
	double startT = 0, sMove = 0, holdT = 0, standT = 0, idleT = 3, shiftTimer = 0, breathPh = 0, blinkT = 2, blink = 0, act = 0, alertN = 0; int stepLeg = -1; double accSm = 0;
	Spring dropH, dropC, slopeX, runS, galS, bipS, zh, zc, impH, impC, pitchS, rollS, yawBend, leanS, shiftX, shiftY, crouchS, accP, idleY, lodS; Spring3 impP, impR;
	double idleYTarget = 0; bool bodyInit = false; double slopeP = 0, slopeR = 0;
	struct Osc { double x = 0, y = 0, z = 0, pitch = 0, roll = 0, yaw = 0, cx = 0, cy = 0, cz = 0, croll = 0, cyaw = 0; } osc;
	struct Body { V3 hips; double pitch = 0, roll = 0, yaw = 0, cpitch = 0, croll = 0, cyaw = 0; } body;
	V3 hipsP; Q4 hipsQ; V3 spP[4]; Q4 spQ[4]; V3 stP[4]; Q4 stQ[4];
	Spring gYaw, gPitch, gRoll, nYaw, nPitch, reachS, crouchReach; double gzYaw = 0, gzPitch = 0, lookT = 1, lookYaw = 0, lookPitch = 0, gzHold = 0, eyeYaw = 0, eyePitch = 0; Spring3 headLag;
	std::vector<Q4> neckQ, neckRel; bool neckInit = false; V3 lastReach; double lastPitch = 0; std::vector<V3> neckP; Q4 headQ; V3 headP;
	struct TailJ { Q4 q; V3 w; }; std::vector<TailJ> tail; std::vector<V3> tailP; bool tailInit = false;
	Spring3 bellyS; Spring jawS, armS; double bobPh = 0; double jawExtra = 0;
	Death* death = nullptr; double sinkT = -1; V3 sinkDir; int sinkSide = 0;
	std::map<std::string, std::vector<V3>> hull; std::vector<BoneX> worldPose, worldPrev; double lastDt = 1.0 / 60;
};
} // namespace dino
