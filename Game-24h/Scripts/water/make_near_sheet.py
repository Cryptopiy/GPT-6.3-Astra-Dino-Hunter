"""Fine flat mesh round the camera, 51.2 m wide: cells of 0.1 m to 6.4 m, 0.2 m to 12.8 m, 0.4 m to 25.6 m, closed joints. -> Source_Assets/water/near_sheet.dmesh (+ fx_quad.dmesh)"""
import sys, numpy as np; sys.path.insert(0, "Tools"); import dmesh
s0, H = 0.1, 256                                     # half size in smallest cells
V = {}; F = []
def v(i, j): return V.setdefault((i, j), len(V))
for step, r0, r1 in ((1, 0, 64), (2, 64, 128), (4, 128, 256)):
    for i in range(-r1, r1, step):
        for j in range(-r1, r1, step):
            if r0 and -r0 <= i < r0 and -r0 <= j < r0: continue
            c = [(i, j), (i + step, j), (i + step, j + step), (i, j + step)]
            ring = []
            for a, b in zip(c, c[1:] + c[:1]):      # a vertex in the middle of an edge that touches the finer ring
                ring.append(a); m = ((a[0] + b[0]) // 2, (a[1] + b[1]) // 2)
                if step > 1 and max(abs(m[0]), abs(m[1])) == r0 and max(abs(a[0]), abs(a[1])) <= r0 and max(abs(b[0]), abs(b[1])) <= r0: ring.append(m)
            k = [v(*q) for q in ring]
            if len(k) == 4 and (i // step + j // step) & 1: k = k[1:] + k[:1]
            st = 1 if len(k) == 5 and len(ring) == 5 else 0
            if len(k) > 4:                                    # fan from the corner opposite to the split edge
                mids = [n for n, q in enumerate(ring) if q not in c]; far = max(range(len(ring)), key=lambda n: min(abs(ring[n][0] - ring[x][0]) + abs(ring[n][1] - ring[x][1]) for x in mids) if n not in mids else -1); k = k[far:] + k[:far]
            for n in range(1, len(k) - 1): F.append((k[0], k[n], k[n + 1]))
P = np.array(list(V)) * s0; P = np.c_[P, np.zeros(len(P))]
F = np.array(F); a = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])[:, 2]; print(len(P), "verts", len(F), "tris, area", a.sum() / 2, "min", a.min()); F = F[a > 1e-9]
r = np.abs(P[:, :2]).max(1); sp = np.where(r < 6.41, .1, np.where(r < 12.81, .2, .4))
dmesh.save("Source_Assets/water/near_sheet.dmesh", P, F, UV0=P[:, :2], COL=np.c_[sp, np.clip((25.6 - r) / 3.0, 0, 1), np.zeros(len(P)), np.ones(len(P))], materials=["Water"])
Q = np.array([[-.5, -.5, 0], [.5, -.5, 0], [.5, .5, 0], [-.5, .5, 0]]); dmesh.save("Source_Assets/water/fx_quad.dmesh", Q, [[0, 1, 2], [0, 2, 3]], UV0=[[0, 1], [1, 1], [1, 0], [0, 0]], materials=["Fx"])
