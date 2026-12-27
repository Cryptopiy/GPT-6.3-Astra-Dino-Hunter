"""Shape of the two test patches (pure python, used in the editor and offline). python Scripts/ue/plants_ground.py writes Work/plants/soil_*.dmesh"""
import math, random
def noise(x, y, s, k):
    def h(i, j): return random.Random((i * 73856093) ^ (j * 19349663) ^ (k * 83492791)).random()
    x, y = x / s, y / s; i, j = math.floor(x), math.floor(y); u, v = x - i, y - j; u, v = u * u * (3 - 2 * u), v * v * (3 - 2 * v)
    return (h(i, j) * (1 - u) + h(i + 1, j) * u) * (1 - v) + (h(i, j + 1) * (1 - u) + h(i + 1, j + 1) * u) * v
def hill(x, y): return .10 * noise(x, y, 2.6, 1) + .035 * noise(x, y, .7, 2) + .012 * noise(x, y, .22, 3)
W = .55
def trail(x): return .55 * math.sin(x * .42 + .5) + .05 * x
def z_forest(x, y): return hill(x, y) * min(1, max(0, abs(y - trail(x)) - W * .6) * 1.4 + .25) + .10 * min(1, max(0, abs(y - trail(x)) - W) * .8) - .02
def z_meadow(x, y): return hill(x, y) * .8
if __name__ == "__main__":
    import sys, os; R = os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")); sys.path.insert(0, R + "/Tools"); import numpy as np, dmesh
    for name, f, size in (("forest", z_forest, 24), ("meadow", z_meadow, 36)):
        n = 200; g = [-size / 2 + 2 + size * i / n for i in range(n + 1)]; P = np.array([[x, -(y - 2), f(x, y - 2)] for y in g for x in g]); I = np.arange((n + 1) ** 2).reshape(n + 1, n + 1); a, b, c, d = I[:-1, :-1].ravel(), I[:-1, 1:].ravel(), I[1:, :-1].ravel(), I[1:, 1:].ravel()
        T = np.concatenate([np.stack([a, c, d], 1), np.stack([a, d, b], 1)]); nz = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])[:, 2].mean()
        if nz < 0: T = T[:, [0, 2, 1]]
        dmesh.save(f"{R}/Work/plants/soil_{name}.dmesh", P, T, UV0=P[:, :2] / 1.6, materials=["Soil"]); print(name, nz)
