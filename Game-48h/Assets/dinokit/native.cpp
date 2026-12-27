// Small mesh kernel of dinokit: triangle rasteriser, BVH queries, adaptive isotropic remesher. Built by native.py (cl /O2 /openmp).
#include <algorithm>
#include <array>
#include <atomic>
#include <cfloat>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <numeric>
#include <vector>
#define API extern "C" __declspec(dllexport)
struct V3 { float x, y, z; };
static inline V3 operator+(V3 a, V3 b) { return {a.x + b.x, a.y + b.y, a.z + b.z}; }
static inline V3 operator-(V3 a, V3 b) { return {a.x - b.x, a.y - b.y, a.z - b.z}; }
static inline V3 operator*(V3 a, float s) { return {a.x * s, a.y * s, a.z * s}; }
static inline float dot(V3 a, V3 b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
static inline V3 cross(V3 a, V3 b) { return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x}; }
static inline float len(V3 a) { return std::sqrt(dot(a, a)); }
static inline V3 norm(V3 a) { float l = len(a); return l > 1e-20f ? a * (1 / l) : V3{0, 0, 0}; }

// ---------------------------------------------------------------- rasteriser: v = pixel x, pixel y, depth (small = near)
API void dk_raster(const float* v, const int* t, int nt, int w, int h, int cons, int* tri, float* bary, float* zb,
                   const float* uv, const unsigned char* slots, const unsigned char* opacity, int aw, int ah)
{
	for (int64_t i = 0; i < (int64_t)w * h; ++i) { tri[i] = -1; zb[i] = FLT_MAX; }
	const int Bands = 64;
#pragma omp parallel for schedule(dynamic, 1)
	for (int b = 0; b < Bands; ++b)
	{
		const int y0 = (int)((int64_t)h * b / Bands), y1 = (int)((int64_t)h * (b + 1) / Bands);
		for (int k = 0; k < nt; ++k)
		{
			const float* A = v + 3 * (int64_t)t[3 * k]; const float* B = v + 3 * (int64_t)t[3 * k + 1]; const float* C = v + 3 * (int64_t)t[3 * k + 2];
			const float mny = std::min(A[1], std::min(B[1], C[1])), mxy = std::max(A[1], std::max(B[1], C[1]));
			int iy0 = std::max(y0, (int)std::floor(mny - 0.5f)), iy1 = std::min(y1 - 1, (int)std::ceil(mxy + 0.5f));
			if (iy0 > iy1) continue;
			const float mnx = std::min(A[0], std::min(B[0], C[0])), mxx = std::max(A[0], std::max(B[0], C[0]));
			int ix0 = std::max(0, (int)std::floor(mnx - 0.5f)), ix1 = std::min(w - 1, (int)std::ceil(mxx + 0.5f));
			const double area = (double)(B[0] - A[0]) * (C[1] - A[1]) - (double)(B[1] - A[1]) * (C[0] - A[0]);
			if (std::fabs(area) < 1e-12) continue;
			const double inv = 1 / area;
			// cons: accept pixel centres slightly outside (fills UV charts without pinholes)
			const double e0 = cons ? 0.5 * (std::fabs(C[1] - B[1]) + std::fabs(C[0] - B[0])) * std::fabs(inv) * 0.6 : 1e-7;
			const double e1 = cons ? 0.5 * (std::fabs(A[1] - C[1]) + std::fabs(A[0] - C[0])) * std::fabs(inv) * 0.6 : 1e-7;
			const double e2 = cons ? 0.5 * (std::fabs(B[1] - A[1]) + std::fabs(B[0] - A[0])) * std::fabs(inv) * 0.6 : 1e-7;
			for (int y = iy0; y <= iy1; ++y)
				for (int x = ix0; x <= ix1; ++x)
				{
					const double px = x + 0.5, py = y + 0.5;
					const double w0 = ((B[0] - px) * (C[1] - py) - (B[1] - py) * (C[0] - px)) * inv;
					const double w1 = ((C[0] - px) * (A[1] - py) - (C[1] - py) * (A[0] - px)) * inv;
					const double w2 = 1 - w0 - w1;
					if (w0 < -e0 || w1 < -e1 || w2 < -e2) continue;
					const double out = std::max(0.0, -std::min(w0, std::min(w1, w2)));
					const float z = cons ? (float)(out > 1e-6 ? 1 + out : 0) : (float)(w0 * A[2] + w1 * B[2] + w2 * C[2]);
					const int64_t i = (int64_t)y * w + x;
					if (z < zb[i] && opacity && (slots[k] == 4 || slots[k] == 5))
					{
						const float *a = uv+2*t[3*k], *bUV = uv+2*t[3*k+1], *c = uv+2*t[3*k+2];
						const int u = std::clamp((int)((w0*a[0]+w1*bUV[0]+w2*c[0])*aw),0,aw-1);
						const int v = std::clamp((int)((w0*a[1]+w1*bUV[1]+w2*c[1])*ah),0,ah-1);
						if (opacity[aw*v+u] < 105) continue;
					}
					if (z < zb[i]) { zb[i] = z; tri[i] = k; bary[2 * i] = (float)w0; bary[2 * i + 1] = (float)w1; }
				}
		}
	}
}

// ---------------------------------------------------------------- BVH
struct Node { V3 lo, hi; int left, count; };
struct BVH
{
	std::vector<V3> v; std::vector<int> t, order; std::vector<Node> n;
	void build(const float* pv, int nv, const int* pt, int nt)
	{
		v.assign((const V3*)pv, (const V3*)pv + nv); t.assign(pt, pt + 3 * (size_t)nt);
		order.resize(nt); std::iota(order.begin(), order.end(), 0);
		std::vector<V3> c(nt);
		for (int i = 0; i < nt; ++i) c[i] = (v[t[3 * i]] + v[t[3 * i + 1]] + v[t[3 * i + 2]]) * (1 / 3.f);
		n.reserve(2 * nt / 3 + 16); n.push_back({}); rec(0, 0, nt, c);
	}
	void rec(int id, int a, int b, std::vector<V3>& c)
	{
		V3 lo{FLT_MAX, FLT_MAX, FLT_MAX}, hi{-FLT_MAX, -FLT_MAX, -FLT_MAX}, cl = lo, ch = hi;
		for (int i = a; i < b; ++i)
		{
			for (int k = 0; k < 3; ++k) { const V3& p = v[t[3 * order[i] + k]]; lo = {std::min(lo.x, p.x), std::min(lo.y, p.y), std::min(lo.z, p.z)}; hi = {std::max(hi.x, p.x), std::max(hi.y, p.y), std::max(hi.z, p.z)}; }
			const V3& q = c[order[i]]; cl = {std::min(cl.x, q.x), std::min(cl.y, q.y), std::min(cl.z, q.z)}; ch = {std::max(ch.x, q.x), std::max(ch.y, q.y), std::max(ch.z, q.z)};
		}
		n[id].lo = lo; n[id].hi = hi;
		if (b - a <= 4) { n[id].left = a; n[id].count = b - a; return; }
		const V3 e = ch - cl; const int ax = e.x > e.y ? (e.x > e.z ? 0 : 2) : (e.y > e.z ? 1 : 2);
		const int m = (a + b) / 2;
		std::nth_element(order.begin() + a, order.begin() + m, order.begin() + b, [&](int p, int q) { return ((float*)&c[p])[ax] < ((float*)&c[q])[ax]; });
		const int l = (int)n.size(); n.push_back({}); n.push_back({}); n[id].left = l; n[id].count = 0;
		rec(l, a, m, c); rec(l + 1, m, b, c);
	}
	static float boxd(const Node& a, V3 p)
	{
		const float x = std::max(0.f, std::max(a.lo.x - p.x, p.x - a.hi.x)), y = std::max(0.f, std::max(a.lo.y - p.y, p.y - a.hi.y)), z = std::max(0.f, std::max(a.lo.z - p.z, p.z - a.hi.z));
		return x * x + y * y + z * z;
	}
	static V3 closest(V3 p, V3 a, V3 b, V3 c, float& u, float& w)
	{
		const V3 ab = b - a, ac = c - a, ap = p - a; const float d1 = dot(ab, ap), d2 = dot(ac, ap);
		if (d1 <= 0 && d2 <= 0) { u = 1; w = 0; return a; }
		const V3 bp = p - b; const float d3 = dot(ab, bp), d4 = dot(ac, bp);
		if (d3 >= 0 && d4 <= d3) { u = 0; w = 1; return b; }
		const float vc = d1 * d4 - d3 * d2;
		if (vc <= 0 && d1 >= 0 && d3 <= 0) { const float s = d1 / (d1 - d3); u = 1 - s; w = s; return a + ab * s; }
		const V3 cp = p - c; const float d5 = dot(ab, cp), d6 = dot(ac, cp);
		if (d6 >= 0 && d5 <= d6) { u = 0; w = 0; return c; }
		const float vb = d5 * d2 - d1 * d6;
		if (vb <= 0 && d2 >= 0 && d6 <= 0) { const float s = d2 / (d2 - d6); u = 1 - s; w = 0; return a + ac * s; }
		const float va = d3 * d6 - d5 * d4;
		if (va <= 0 && (d4 - d3) >= 0 && (d5 - d6) >= 0) { const float s = (d4 - d3) / ((d4 - d3) + (d5 - d6)); u = 0; w = 1 - s; return b + (c - b) * s; }
		const float dn = 1 / (va + vb + vc), s = vb * dn, r = vc * dn; u = 1 - s - r; w = s; return a + ab * s + ac * r;
	}
	V3 near(V3 p, int& tri, float& u, float& w, float maxd = FLT_MAX, const V3* nrm = nullptr) const
	{
		float best = maxd; V3 r = p; tri = -1; int st[96], sp = 0; st[sp++] = 0;
		while (sp)
		{
			const Node& a = n[st[--sp]];
			if (boxd(a, p) >= best) continue;
			if (a.count)
				for (int i = a.left; i < a.left + a.count; ++i)
				{
					const int k = order[i]; float uu, ww; const V3 A = v[t[3 * k]], B = v[t[3 * k + 1]], C = v[t[3 * k + 2]];
					const V3 q = closest(p, A, B, C, uu, ww); const float d = dot(q - p, q - p);
					if (d < best && (!nrm || dot(cross(B - A, C - A), *nrm) > 0)) { best = d; r = q; tri = k; u = uu; w = ww; }
				}
			else
			{
				const float dl = boxd(n[a.left], p), dr = boxd(n[a.left + 1], p);
				if (dl < dr) { st[sp++] = a.left + 1; st[sp++] = a.left; } else { st[sp++] = a.left; st[sp++] = a.left + 1; }
			}
		}
		return r;
	}
	bool ray(V3 o, V3 d, float tmax, float& th, int& tri) const
	{
		const V3 inv{1 / (std::fabs(d.x) < 1e-12f ? 1e-12f : d.x), 1 / (std::fabs(d.y) < 1e-12f ? 1e-12f : d.y), 1 / (std::fabs(d.z) < 1e-12f ? 1e-12f : d.z)};
		th = tmax; tri = -1; int st[96], sp = 0; st[sp++] = 0;
		while (sp)
		{
			const Node& a = n[st[--sp]];
			const float x1 = (a.lo.x - o.x) * inv.x, x2 = (a.hi.x - o.x) * inv.x, y1 = (a.lo.y - o.y) * inv.y, y2 = (a.hi.y - o.y) * inv.y, z1 = (a.lo.z - o.z) * inv.z, z2 = (a.hi.z - o.z) * inv.z;
			const float t0 = std::max(std::max(std::min(x1, x2), std::min(y1, y2)), std::max(std::min(z1, z2), 0.f)), t1 = std::min(std::min(std::max(x1, x2), std::max(y1, y2)), std::min(std::max(z1, z2), th));
			if (t0 > t1) continue;
			if (a.count)
				for (int i = a.left; i < a.left + a.count; ++i)
				{
					const int k = order[i]; const V3 A = v[t[3 * k]], e1 = v[t[3 * k + 1]] - A, e2 = v[t[3 * k + 2]] - A, p = cross(d, e2); const float det = dot(e1, p);
					if (std::fabs(det) < 1e-18f) continue;
					const float id = 1 / det; const V3 s = o - A; const float u = dot(s, p) * id; if (u < 0 || u > 1) continue;
					const V3 q = cross(s, e1); const float w = dot(d, q) * id; if (w < 0 || u + w > 1) continue;
					const float tt = dot(e2, q) * id; if (tt > 1e-6f && tt < th) { th = tt; tri = k; }
				}
			else { st[sp++] = a.left; st[sp++] = a.left + 1; }
		}
		return tri >= 0;
	}
};
API void* dk_bvh(const float* v, int nv, const int* t, int nt) { BVH* b = new BVH; b->build(v, nv, t, nt); return b; }
API void dk_bvh_free(void* b) { delete (BVH*)b; }
API void dk_closest(void* b, const float* p, const float* nrm, int64_t n, float* q, int* tri, float* bary)
{
	const BVH& B = *(BVH*)b;
#pragma omp parallel for schedule(dynamic, 1024)
	for (int64_t i = 0; i < n; ++i)
	{
		float u = 0, w = 0; int k; V3 N{}; if (nrm) N = ((const V3*)nrm)[i];
		((V3*)q)[i] = B.near(((const V3*)p)[i], k, u, w, FLT_MAX, nrm ? &N : nullptr); tri[i] = k; bary[2 * i] = u; bary[2 * i + 1] = w;
	}
}
API void dk_ray(void* b, const float* o, const float* d, int64_t n, float tmax, float* th, int* tri)
{
	const BVH& B = *(BVH*)b;
#pragma omp parallel for schedule(dynamic, 1024)
	for (int64_t i = 0; i < n; ++i) B.ray(((const V3*)o)[i], ((const V3*)d)[i], tmax, th[i], tri[i]);
}

// ---------------------------------------------------------------- adaptive isotropic remesher
struct Rem
{
	std::vector<V3> p, nr; std::vector<float> L; std::vector<std::array<int, 3>> t; std::vector<char> td, vd; std::vector<std::vector<int>> vt;
	const BVH* B; const float* SL;
	void add(int f) { for (int k = 0; k < 3; ++k) vt[t[f][k]].push_back(f); }
	void rem(int f) { for (int k = 0; k < 3; ++k) { auto& a = vt[t[f][k]]; a.erase(std::find(a.begin(), a.end(), f)); } }
	int shared(int a, int b, int* f) const { int n = 0; for (int x : vt[a]) { const auto& T = t[x]; if (T[0] == b || T[1] == b || T[2] == b) { if (n < 2) f[n] = x; ++n; } } return n; }
	int opp(int f, int a, int b) const { for (int k = 0; k < 3; ++k) if (t[f][k] != a && t[f][k] != b) return t[f][k]; return -1; }
	V3 fn(int f) const { return cross(p[t[f][1]] - p[t[f][0]], p[t[f][2]] - p[t[f][0]]); }
	void ring(int a, std::vector<int>& r) const { r.clear(); for (int f : vt[a]) for (int k = 0; k < 3; ++k) if (t[f][k] != a) r.push_back(t[f][k]); std::sort(r.begin(), r.end()); r.erase(std::unique(r.begin(), r.end()), r.end()); }
	void split(int a, int b)
	{
		int f[2]; if (shared(a, b, f) != 2) return;
		const int m = (int)p.size(); p.push_back((p[a] + p[b]) * 0.5f); L.push_back((L[a] + L[b]) * 0.5f); vt.push_back({}); vd.push_back(0); nr.push_back(norm(nr[a] + nr[b]));
		for (int i = 0; i < 2; ++i)
		{
			auto T = t[f[i]], U = T; rem(f[i]);
			for (int k = 0; k < 3; ++k) { if (T[k] == b) T[k] = m; if (U[k] == a) U[k] = m; }
			t[f[i]] = T; add(f[i]); t.push_back(U); td.push_back(0); add((int)t.size() - 1);
		}
	}
	bool collapse(int a, int b, std::vector<int>& ra, std::vector<int>& rb)   // b into a
	{
		int f[2]; if (shared(a, b, f) != 2) return false;
		ring(a, ra); ring(b, rb); int c = 0; for (size_t i = 0, j = 0; i < ra.size() && j < rb.size();) { if (ra[i] < rb[j]) ++i; else if (ra[i] > rb[j]) ++j; else { ++c; ++i; ++j; } }
		if (c != 2 || ra.size() + rb.size() < 9) return false;
		const V3 m = (p[a] + p[b]) * 0.5f; const float l = std::min(L[a], L[b]);
		for (int r : ra) if (r != b && len(p[r] - m) > 1.33f * std::max(l, L[r])) return false;
		for (int r : rb) if (r != a && len(p[r] - m) > 1.33f * std::max(l, L[r])) return false;
		for (int s = 0; s < 2; ++s) for (int x : vt[s ? b : a])
		{
			if (x == f[0] || x == f[1]) continue; V3 q[3]; for (int k = 0; k < 3; ++k) q[k] = (t[x][k] == a || t[x][k] == b) ? m : p[t[x][k]];
			const V3 n0 = fn(x), n1 = cross(q[1] - q[0], q[2] - q[0]); if (dot(n0, n1) < 0.5f * len(n0) * len(n1) || len(n1) < 1e-14f) return false;
		}
		rem(f[0]); rem(f[1]); td[f[0]] = td[f[1]] = 1; std::vector<int> fb = vt[b];
		for (int x : fb) { rem(x); for (int k = 0; k < 3; ++k) if (t[x][k] == b) t[x][k] = a; add(x); }
		vd[b] = 1; p[a] = m; L[a] = l; return true;
	}
	void flip(int a, int b)
	{
		int f[2]; if (shared(a, b, f) != 2) return; const int c = opp(f[0], a, b), d = opp(f[1], a, b); if (c == d) return;
		auto dv = [](int v) { return (v - 6) * (v - 6); };
		const int va = (int)vt[a].size(), vb = (int)vt[b].size(), vc = (int)vt[c].size(), vD = (int)vt[d].size();
		if (dv(va) + dv(vb) + dv(vc) + dv(vD) <= dv(va - 1) + dv(vb - 1) + dv(vc + 1) + dv(vD + 1) || va <= 3 || vb <= 3) return;
		int g[2]; if (shared(c, d, g)) return;
		const V3 n0 = norm(fn(f[0])), n1 = norm(fn(f[1])); if (dot(n0, n1) < 0.7f) return;
		// orientation: f0 contains a->b or b->a
		int A = a, Bb = b; for (int k = 0; k < 3; ++k) if (t[f[0]][k] == b && t[f[0]][(k + 1) % 3] == a) { A = b; Bb = a; }
		std::array<int, 3> T0{c, A, d}, T1{c, d, Bb};
		const V3 m0 = cross(p[A] - p[c], p[d] - p[c]), m1 = cross(p[d] - p[c], p[Bb] - p[c]); const V3 nn = norm(n0 + n1);
		if (dot(norm(m0), nn) < 0.6f || dot(norm(m1), nn) < 0.6f) return;
		rem(f[0]); rem(f[1]); t[f[0]] = T0; t[f[1]] = T1; add(f[0]); add(f[1]);
	}
	void normals() { nr.assign(p.size(), {0, 0, 0}); for (size_t f = 0; f < t.size(); ++f) if (!td[f]) { const V3 n = fn((int)f); for (int k = 0; k < 3; ++k) nr[t[f][k]] = nr[t[f][k]] + n; } for (auto& n : nr) n = norm(n); }
	void smooth(float lam, bool project)
	{
		normals(); std::vector<V3> q(p.size());
		std::vector<float> nextL = L; // every thread reads a single iteration of the size field
#pragma omp parallel for schedule(dynamic, 512)
		for (int i = 0; i < (int)p.size(); ++i)
		{
			q[i] = p[i]; if (vd[i]) continue;
			V3 c{0, 0, 0}; float w = 0;
			for (int f : vt[i]) { const float ar = len(fn(f)); const auto& T = t[f]; const float l = (L[T[0]] + L[T[1]] + L[T[2]]) / 3, ww = ar / (l * l * l * l + 1e-20f); c = c + (p[T[0]] + p[T[1]] + p[T[2]]) * (ww / 3); w += ww; }
			if (w <= 0) continue; V3 d = c * (1 / w) - p[i]; d = d - nr[i] * dot(d, nr[i]); V3 x = p[i] + d * lam;
			if (project)
			{
				// A temporarily inverted normal on a thin fold can otherwise
				// find a point across the torso, stretching the entire one-ring.
				int k;
				float u, v;
				const float range = std::max(.003f, .52f * L[i]);
				x = B->near(x, k, u, v, range * range, &nr[i]);
				if (k < 0) x = B->near(x, k, u, v, range * range);
				if (k < 0) x = p[i];
				else nextL[i] = SL[B->t[3 * k]] * u + SL[B->t[3 * k + 1]] * v + SL[B->t[3 * k + 2]] * (1 - u - v);
			}
			q[i] = x;
		}
		p.swap(q); L.swap(nextL);
	}
	void edges(std::vector<std::pair<int, int>>& e) const { e.clear(); for (size_t f = 0; f < t.size(); ++f) if (!td[f]) for (int k = 0; k < 3; ++k) { int a = t[f][k], b = t[f][(k + 1) % 3]; if (a < b) e.push_back({a, b}); } }
	void run(int iters)
	{
		std::vector<std::pair<int, int>> e; std::vector<int> ra, rb;
		for (int it = 0; it < iters; ++it)
		{
			normals(); edges(e);
			std::sort(e.begin(), e.end(), [&](auto& x, auto& y) { const float a = len(p[x.first] - p[x.second]), b = len(p[y.first] - p[y.second]); return a > b; });
			for (auto& x : e) if (len(p[x.first] - p[x.second]) > 1.33f * 0.5f * (L[x.first] + L[x.second])) split(x.first, x.second);
			edges(e);
			std::sort(e.begin(), e.end(), [&](auto& x, auto& y) { const float a = len(p[x.first] - p[x.second]), b = len(p[y.first] - p[y.second]); return a < b; });
			for (auto& x : e) if (!vd[x.first] && !vd[x.second] && len(p[x.first] - p[x.second]) < 0.8f * 0.5f * (L[x.first] + L[x.second])) collapse(x.first, x.second, ra, rb);
			edges(e); for (auto& x : e) flip(x.first, x.second);
			for (int s = 0; s < 3; ++s) smooth(0.6f, true);
		}
	}
};
API int dk_remesh(const float* v, int nv, const int* t, int nt, const float* sv, int snv, const int* st, int snt, const float* size, const float* vsize, int iters, int maxv, int maxt, float* ov, int* ot, int* counts)
{	// v,t: start mesh with sizes vsize; sv,st: dense surface to project on, size per dense vertex
	BVH B; B.build(sv, snv, st, snt); Rem r; r.B = &B; r.SL = size; r.p.assign((V3*)v, (V3*)v + nv); r.L.assign(vsize, vsize + nv); r.vd.assign(nv, 0); r.vt.resize(nv); r.nr.resize(nv);
	r.t.resize(nt); r.td.assign(nt, 0); for (int i = 0; i < nt; ++i) { r.t[i] = {t[3 * i], t[3 * i + 1], t[3 * i + 2]}; r.add(i); }
	r.run(iters); std::vector<int> id(r.p.size(), -1); int n = 0, m = 0;
	for (size_t i = 0; i < r.p.size(); ++i) if (!r.vd[i] && !r.vt[i].empty()) { if (n >= maxv) return 1; ((V3*)ov)[n] = r.p[i]; id[i] = n++; }
	for (size_t f = 0; f < r.t.size(); ++f) if (!r.td[f]) { if (m >= maxt) return 2; for (int k = 0; k < 3; ++k) ot[3 * m + k] = id[r.t[f][k]]; ++m; }
	counts[0] = n; counts[1] = m; return 0;
}
