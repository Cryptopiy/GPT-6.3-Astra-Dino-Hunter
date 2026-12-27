#include "Dino/Anim/DinoSolver.h"

namespace dino
{
bool Rig::Load(const Json& j)
{
	const Json* b = j.Get("bones"); if (!b) return false;
	auto conv = [](const V3& p) { return V3(p.x * 100, -p.y * 100, p.z * 100); }; // file: metres, Y left
	bones.clear(); markers.clear(); sole.clear();
	for (const Json& e : b->a)
	{
		RigBone r; if (const Json* n = e.Get("name")) r.name = n->s;
		r.parent = int(e.Get("parent", -1)); if (const Json* p = e.Get("pos")) r.p = conv(p->Vec());
		bones.push_back(r);
	}
	if (const Json* m = j.Get("markers")) for (auto& e : m->o) markers[e.first] = conv(e.second.Vec());
	if (const Json* m = j.Get("sole"))
		for (const auto& e : m->o)
			for (const auto& p : e.second.a) sole[e.first].push_back(conv(p.Vec()));
	return !bones.empty();
}

const char* const* Params::Names(int& n)
{
#define X(n) #n,
	static const char* const N[] = {DINO_PARAMS(X)};
#undef X
	n = int(sizeof(N) / sizeof(N[0])); return N;
}

void Params::Load(const Json& j)
{
#define X(n) n = j.Get(#n, n);
	DINO_PARAMS(X)
#undef X
}

/** Everything that follows from size and weight. h: hip joint height in metres, w: 0 light and quick .. 1 many tons. */
void Params::Auto(double h, double w, bool q)
{
	const double tau = std::sqrt(h / 9.81);
	auto L = [w](double light, double giant) { return Lerp(light, giant, w); };
	v_walk = 0.36 * std::sqrt(9.81 * h); v_run = L(7, 4); v_max = L(12, 7); v_back = 0.45 * v_walk;
	acc = L(6, 1.5); brake = L(7, 2.2); turn0 = L(190, 36); turn_acc = L(700, 60); lat_acc = L(7, 2.4); jerk = L(0.08, 0.35); start_delay = L(0.05, 0.4); pivot = q ? 0.35 : 0.12;
	slope_up = 1.5; slope_down = 0.8; water_drag = 1.0;
	stride_k = 2.3; stride_e = 0.3; stride_run = 0.86; f_max = 0.95 / tau; run_fr0 = 0.4; run_fr1 = 1.0; gal_fr0 = 1e8; gal_fr1 = 2e8; biped_fr0 = 1e8; biped_fr1 = 2e8;
	tsw_walk = L(1.1, 1.3) * tau; tsw_run = L(0.85, 0.95) * tau; duty_min = L(0.22, 0.5); duty_max = 0.84; reach = 1.0; turn_per_stride = L(70, 44);
	lag_walk = 0.21; lag_run = 0.46; lag_gal = 0.42; split_gal = 0.16; t_step = 1.15 * tau; step_tol = 0.11;
	track_walk = q ? 0.88 : 0.55; track_run = q ? 0.75 : 0.22; track_fore = 0.9; stance_x = q ? 0 : -0.07; stance_fx = 0;
	lift_walk = L(0.13, 0.075); lift_run = L(0.17, 0.12); lift_fore = 1; scatter = 0.014;
	toe_off = q ? 24 : L(48, 34); push = q ? 12 : L(24, 16); fold_walk = q ? 34 : L(48, 36); fold_run = q ? 48 : L(82, 48); fold_fore = 46; droop = q ? 18 : L(38, 28); toe_raise = q ? 5 : 10;
	mt_follow = q ? 0.75 : 0.85; mt_flex = q ? 0.8 : 1.5; knee_yaw = 0.35; knee_out = 0; fmt_flex = 0.6;
	crouch_walk = L(0.05, q ? 0.03 : 0.04); crouch_run = L(0.085, q ? 0.085 : 0.075); bounce_walk = q ? 0.007 : L(0.013, 0.011); bounce_run = L(0.03, 0.016); bounce_gal = 0.045;
	sway = q ? 0.15 : 0.42; surge = 0.006; roll = q ? 3.0 : 4.2; yaw = q ? 3.0 : 6.0; fore_amp = 0.8; chest_counter = 0.55; pitch_osc = 0.8; pitch_walk = 0; pitch_run = 0; pitch_acc = L(0.7, 1.3); slope_pitch = 0.45; slope_roll = 0.3;
	bend_turn = q ? 12 : 10; lean_turn = L(3.0, 1.2); body_f = L(3.2, 1.5); body_z = 0.9; impact = L(0.02, 0.05); impact_f = L(4.5, 2.4);
	scap_slide = 0.10; scap_rot = 0.35; shift_t = L(0.12, 0.45); shift_amt = 0.6;
	steady = L(0.94, 0.72); nod = q ? -0.004 : 0.004; nod_deg = q ? 1.6 : 0.6; bob = 0; head_f = L(3.0, 0.75); gaze_yaw = q ? 60 : 85; gaze_pitch_up = 35; gaze_pitch_dn = 50; gaze_neck = 0.55; snap = w < 0.35 ? 1 : 0;
	look_min = L(0.8, 3.0); look_max = L(4.0, 11.0); look_amp = L(55, 28); neck_walk = 0; neck_run = 0; head_walk = 0; head_run = 0; reach_x = 0; reach_pitch = 1; reach_crouch = q ? 0.2 : L(0.6, 0.45); neck_up = q ? 30 : L(45, 32); neck_min = q ? 0.8 : 0.55; jaw_max = 26; lid_max = 62; lid_rest = 6; eye_max = 20;
	tail_f0 = L(2.6, 1.25); tail_f1 = L(1.6, 0.6); tail_z = L(0.42, 0.6); tail_lift_walk = 0; tail_lift_run = 4; tail_sway = q ? 4 : 5; tail_drag = 0.35; tail_idle = q ? 9 : 5; tail_turn = L(18, 24);
	breath_hz = 0.20 * std::pow(std::max(0.3, h), -0.45); breath_amp = 0.016; blink_min = L(1.5, 3); blink_max = L(7, 11); idle_shift = 0.035; idle_step = L(7, 13); arm_swing = 7; act_speed = L(1.55, 1.0); tuck_x = 0.16; tuck_y = 0.7; tuck_z = -0.42;
	lie_hip = 0.46; lie_chest = 0.42; lie_hx = 0.16; lie_hy = 1.25; lie_fx = 0.10; lie_fy = 1.0; lie_mt = q ? 12 : 58;
	rad_hip = 0.32; rad_chest = 0.32; rad_neck = 0.15; rad_head = 0.12; rad_leg = 0.06; rad_tail = 0.09; width = 0.3; death_roll = 1; fall_adduct = 6.0; fall_abduct = 30.0; fall_knee = 38.0; fall_tone = 0.009; fall_tail = 0.002;
}
} // namespace dino
