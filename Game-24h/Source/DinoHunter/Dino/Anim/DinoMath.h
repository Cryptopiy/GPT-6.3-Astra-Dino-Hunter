#pragma once
// Small maths, curves and JSON for the dinosaur motion solver. Plain C++ without the engine, so that the same code runs in the
// offline test tool (Scripts/dinoanim). Space = Unreal: X forward, Y right, Z up, cm. Quaternion algebra is that of FQuat.
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <string>
#include <utility>
#include <vector>
#include <algorithm>

namespace dino
{
constexpr double kPi = 3.14159265358979323846;
constexpr double kD2R = kPi / 180.0;
constexpr double kR2D = 180.0 / kPi;
constexpr double kG = 981.0; // cm/s2

inline double Clamp(double v, double a, double b) { return v < a ? a : (v > b ? b : v); }
inline double Sat(double v) { return Clamp(v, 0.0, 1.0); }
inline double Lerp(double a, double b, double t) { return a + (b - a) * t; }
inline double Smooth(double t) { t = Sat(t); return t * t * (3.0 - 2.0 * t); }
inline double Smooth(double a, double b, double v) { return Smooth((v - a) / (b - a)); }
inline double MinJerk(double t) { t = Sat(t); return t * t * t * (10.0 + t * (-15.0 + 6.0 * t)); }
inline double Wrap01(double v) { return v - std::floor(v); }
inline double WrapPi(double a) { while (a > kPi) a -= 2 * kPi; while (a < -kPi) a += 2 * kPi; return a; }
inline double Sign(double v) { return v < 0 ? -1.0 : 1.0; }
/** smooth minimum with transition width k */
inline double SoftMin(double a, double b, double k) { const double h = Sat(0.5 + 0.5 * (b - a) / k); return Lerp(b, a, h) - k * h * (1.0 - h); }

struct V3
{
	double x = 0, y = 0, z = 0;
	V3() = default;
	V3(double X, double Y, double Z) : x(X), y(Y), z(Z) {}
	V3 operator+(const V3& b) const { return {x + b.x, y + b.y, z + b.z}; }
	V3 operator-(const V3& b) const { return {x - b.x, y - b.y, z - b.z}; }
	V3 operator*(double s) const { return {x * s, y * s, z * s}; }
	V3 operator/(double s) const { return {x / s, y / s, z / s}; }
	V3 operator-() const { return {-x, -y, -z}; }
	V3& operator+=(const V3& b) { x += b.x; y += b.y; z += b.z; return *this; }
	V3& operator-=(const V3& b) { x -= b.x; y -= b.y; z -= b.z; return *this; }
	V3& operator*=(double s) { x *= s; y *= s; z *= s; return *this; }
};
inline double Dot(const V3& a, const V3& b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
inline V3 Cross(const V3& a, const V3& b) { return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x}; }
inline double Len(const V3& a) { return std::sqrt(Dot(a, a)); }
inline double Len2D(const V3& a) { return std::sqrt(a.x * a.x + a.y * a.y); }
inline V3 Norm(const V3& a, const V3& def = {1, 0, 0}) { const double l = Len(a); return l > 1e-9 ? a / l : def; }
inline V3 Lerp(const V3& a, const V3& b, double t) { return a + (b - a) * t; }

struct Q4
{
	double x = 0, y = 0, z = 0, w = 1;
	Q4() = default;
	Q4(double X, double Y, double Z, double W) : x(X), y(Y), z(Z), w(W) {}
	/** apply b first, then this */
	Q4 operator*(const Q4& b) const
	{
		return {w * b.x + x * b.w + y * b.z - z * b.y, w * b.y - x * b.z + y * b.w + z * b.x, w * b.z + x * b.y - y * b.x + z * b.w, w * b.w - x * b.x - y * b.y - z * b.z};
	}
	V3 operator*(const V3& v) const
	{
		const V3 u(x, y, z); const V3 t = Cross(u, v) * 2.0; return v + t * w + Cross(u, t);
	}
	Q4 Inv() const { return {-x, -y, -z, w}; }
	Q4 Normalized() const { const double l = std::sqrt(x * x + y * y + z * z + w * w); return l > 1e-12 ? Q4(x / l, y / l, z / l, w / l) : Q4(); }
};
inline Q4 AxisAngle(const V3& n, double a) { const double s = std::sin(a * 0.5); return {n.x * s, n.y * s, n.z * s, std::cos(a * 0.5)}; }
inline Q4 YawQ(double a) { return {0, 0, std::sin(a * 0.5), std::cos(a * 0.5)}; }       // + = turn to the right (+Y)
inline Q4 PitchQ(double a) { return {0, -std::sin(a * 0.5), 0, std::cos(a * 0.5)}; }    // + = nose up
inline Q4 RollQ(double a) { return {-std::sin(a * 0.5), 0, 0, std::cos(a * 0.5)}; }     // + = right side down
inline Q4 Exp(const V3& r) { const double a = Len(r); return a > 1e-9 ? AxisAngle(r / a, a) : Q4(r.x * 0.5, r.y * 0.5, r.z * 0.5, 1).Normalized(); }
inline V3 Log(Q4 q)
{
	if (q.w < 0) q = Q4(-q.x, -q.y, -q.z, -q.w);
	const double s = std::sqrt(q.x * q.x + q.y * q.y + q.z * q.z);
	if (s < 1e-9) return V3(q.x, q.y, q.z) * 2.0;
	return V3(q.x, q.y, q.z) * (2.0 * std::atan2(s, q.w) / s);
}
inline Q4 Slerp(const Q4& a, const Q4& b, double t) { return (a * Exp(Log(a.Inv() * b) * t)).Normalized(); }
inline Q4 FromTo(const V3& a, const V3& b) // both unit
{
	const double d = Dot(a, b);
	if (d < -0.99999) { V3 ax = Cross({0, 0, 1}, a); if (Len(ax) < 1e-3) ax = Cross({0, 1, 0}, a); return AxisAngle(Norm(ax), kPi); }
	const V3 c = Cross(a, b); return Q4(c.x, c.y, c.z, 1.0 + d).Normalized();
}
inline double YawOf(const Q4& q) { const V3 f = q * V3(1, 0, 0); return std::atan2(f.y, f.x); }
inline double PitchOf(const Q4& q) { const V3 f = q * V3(1, 0, 0); return std::asin(Clamp(f.z, -1, 1)); }

struct Xf { Q4 q; V3 p; V3 operator*(const V3& v) const { return p + q * v; } };

/** Damped spring, implicit step: stable at any dt. f in Hz, z = damping ratio. */
struct Spring
{
	double x = 0, v = 0;
	void Step(double target, double f, double z, double dt)
	{
		const double w = 2 * kPi * f; v = (v + dt * w * w * (target - x)) / (1.0 + 2.0 * z * w * dt + w * w * dt * dt); x += v * dt;
	}
	void Set(double t) { x = t; v = 0; }
};
struct Spring3
{
	V3 x, v;
	void Step(const V3& t, double f, double z, double dt)
	{
		const double w = 2 * kPi * f, k = 1.0 / (1.0 + 2.0 * z * w * dt + w * w * dt * dt); v = (v + (t - x) * (dt * w * w)) * k; x += v * dt;
	}
	void Set(const V3& t) { x = t; v = {}; }
};
inline double Approach(double v, double target, double rate) { return v + Clamp(target - v, -rate, rate); }
inline double Ease(double v, double target, double tau, double dt) { return target + (v - target) * std::exp(-dt / std::max(1e-4, tau)); }

struct Rng
{
	uint32_t s = 1234567u;
	uint32_t Next() { s ^= s << 13; s ^= s >> 17; s ^= s << 5; return s; }
	double U() { return (Next() & 0xffffff) / double(0x1000000); }
	double R(double a, double b) { return a + (b - a) * U(); }
};
inline double Hash1(int i, int seed) { uint32_t h = uint32_t(i) * 374761393u + uint32_t(seed) * 668265263u; h = (h ^ (h >> 13)) * 1274126177u; h ^= h >> 16; return (h & 0xffffff) / double(0x800000) - 1.0; }
/** smooth noise -1..1 */
inline double Noise(double t, int seed) { const double f = std::floor(t); const int i = int(f); return Lerp(Hash1(i, seed), Hash1(i + 1, seed), Smooth(t - f)); }

/** Keys (time, value), monotone cubic between them: poses are eased, never overshoot. */
struct Curve
{
	std::vector<std::pair<double, double>> k; std::vector<double> m;
	void Build()
	{
		const int n = int(k.size()); m.assign(n, 0.0);
		for (int i = 1; i + 1 < n; ++i)
		{
			const double d0 = (k[i].second - k[i - 1].second) / std::max(1e-6, k[i].first - k[i - 1].first), d1 = (k[i + 1].second - k[i].second) / std::max(1e-6, k[i + 1].first - k[i].first);
			m[i] = d0 * d1 <= 0 ? 0.0 : 2.0 * d0 * d1 / (d0 + d1);
		}
	}
	double At(double t) const
	{
		if (k.empty()) return 0;
		if (t <= k.front().first) return k.front().second;
		if (t >= k.back().first) return k.back().second;
		size_t i = 1; while (k[i].first < t) ++i;
		const double h = k[i].first - k[i - 1].first, u = (t - k[i - 1].first) / std::max(1e-6, h), u2 = u * u, u3 = u2 * u;
		return k[i - 1].second * (2 * u3 - 3 * u2 + 1) + m[i - 1] * h * (u3 - 2 * u2 + u) + k[i].second * (3 * u2 - 2 * u3) + m[i] * h * (u3 - u2);
	}
};

/** Tiny JSON reader (allows // comments and trailing commas). */
struct Json
{
	enum T { Null, Num, Str, Arr, Obj, Bool } t = Null;
	double n = 0; std::string s; std::vector<Json> a; std::vector<std::pair<std::string, Json>> o;
	const Json* Get(const char* key) const { for (auto& e : o) if (e.first == key) return &e.second; return nullptr; }
	double Get(const char* key, double def) const { const Json* j = Get(key); return j && (j->t == Num || j->t == Bool) ? j->n : def; }
	V3 Vec() const { return a.size() >= 3 ? V3(a[0].n, a[1].n, a[2].n) : V3(); }
	static bool Parse(const std::string& txt, Json& out, std::string* err = nullptr)
	{
		const char* p = txt.c_str(); if (txt.size() > 3 && uint8_t(p[0]) == 0xEF) p += 3;
		const char* b = p; const bool ok = Val(p, out); if (ok) Ws(p);
		if ((!ok || *p) && err) { *err = "json error near: " + std::string(p).substr(0, 60); (void)b; }
		return ok && !*p;
	}
private:
	static void Ws(const char*& p) { for (;;) { while (*p == ' ' || *p == '\n' || *p == '\r' || *p == '\t') ++p; if (p[0] == '/' && p[1] == '/') { while (*p && *p != '\n') ++p; } else break; } }
	static bool StrV(const char*& p, std::string& r)
	{
		if (*p != '"') return false; ++p;
		while (*p && *p != '"') { if (*p == '\\' && p[1]) { ++p; r += *p == 'n' ? '\n' : *p == 't' ? '\t' : *p; ++p; } else r += *p++; }
		if (*p != '"') return false; ++p; return true;
	}
	static bool Val(const char*& p, Json& v)
	{
		Ws(p);
		if (*p == '{')
		{
			v.t = Obj; ++p; Ws(p);
			while (*p != '}') { std::pair<std::string, Json> e; Ws(p); if (!StrV(p, e.first)) return false; Ws(p); if (*p != ':') return false; ++p; if (!Val(p, e.second)) return false; v.o.push_back(std::move(e)); Ws(p); if (*p == ',') { ++p; Ws(p); } else if (*p != '}') return false; }
			++p; return true;
		}
		if (*p == '[')
		{
			v.t = Arr; ++p; Ws(p);
			while (*p != ']') { Json e; if (!Val(p, e)) return false; v.a.push_back(std::move(e)); Ws(p); if (*p == ',') { ++p; Ws(p); } else if (*p != ']') return false; }
			++p; return true;
		}
		if (*p == '"') { v.t = Str; return StrV(p, v.s); }
		if (!strncmp(p, "true", 4)) { v.t = Bool; v.n = 1; p += 4; return true; }
		if (!strncmp(p, "false", 5)) { v.t = Bool; v.n = 0; p += 5; return true; }
		if (!strncmp(p, "null", 4)) { p += 4; return true; }
		char* e = nullptr; v.n = strtod(p, &e); if (e == p) return false; v.t = Num; p = e; return true;
	}
};
} // namespace dino
