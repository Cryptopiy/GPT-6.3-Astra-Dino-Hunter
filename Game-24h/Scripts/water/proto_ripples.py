"""Numpy twin of the ripple simulation in Shaders/WaterSim.usf, to tune strengths without the editor. -> Work/water/proto_*.png"""
import numpy as np, scipy.fft as sf, cv2, sys
N, L = 512, 25.6; C = L / N; x = (np.arange(N) + .5) * C; X, Y = np.meshgrid(x, x, indexing="ij")
k1 = np.fft.fftfreq(N, C) * 2 * np.pi; K = np.hypot(*np.meshgrid(k1, k1, indexing="ij")); K0 = np.where(K == 0, 1, K)
def prop(h, p, dt, depth=.6):
    a = K * np.tanh(K * depth); b = 9.81 + 7.3e-5 * K * K; w = np.sqrt(np.maximum(a * b, 1e-9)); c, s = np.cos(w * dt), np.sin(w * dt)
    t = np.clip((K - 60) / 50, 0, 1); D = np.exp(-dt * (.10 + .7e-4 * K * K) - dt * 30 * t * t * (3 - 2 * t)); D[0, 0] = 0
    H, P = sf.fft2(h, workers=4), sf.fft2(p, workers=4)
    return sf.ifft2((H * c + P * a / w * s) * D, workers=4).real, sf.ifft2((P * c - H * b / w * s) * D, workers=4).real
def body(h, px, py, R, S, vx, vy, dt, ca, cb):
    dx, dy = X - px, Y - py; r2 = (dx * dx + dy * dy) / R ** 2; g = np.exp(-1.4 * r2); h += S * dt * (vx * dx + vy * dy) / R * g * ca + S * dt * (1 - 1.4 * r2) * g * cb
def shade(h, up=2):
    sx, sy = np.gradient(h, C); return np.clip(.5 + 2.2 * (sx * .8 + sy * .6), 0, 1), np.hypot(sx, sy)
def run(name, T, move, flow=(0, 0), ca=1.6, cb=.02):
    h = np.zeros((N, N)); p = np.zeros((N, N)); dt = 1 / 60; out = []
    for i in range(int(T * 60)):
        t = i * dt; move(h, t, dt, ca, cb); h, p = prop(h, p, dt)
        if flow[0]:
            sh = np.exp(-1j * k1[:, None] * flow[0] * dt); h, p = sf.ifft(sf.fft(h, axis=0) * sh, axis=0).real, sf.ifft(sf.fft(p, axis=0) * sh, axis=0).real
        e = np.maximum(np.abs(X - L / 2), np.abs(Y - L / 2)) / (L / 2); q = np.exp(-dt * 18 * np.clip((e - .86) / .12, 0, 1)); h *= q; p *= q
        if (i + 1) % int(T * 20) == 0: a, s = shade(h); out.append(a); print(name, "t %.1f" % (t + dt), "h max %.1f cm" % (100 * np.abs(h).max()), "slope p99 %.3f max %.2f" % (np.percentile(s, 99), s.max()))
    cv2.imwrite(f"Work/water/proto_{name}.png", (np.hstack(out) * 255).astype(np.uint8))
def leg(v):
    def f(h, t, dt, ca, cb): body(h, 6 + v * t, 12.8, .22, 1, v, 0, dt, ca, cb)
    return f
def step(h, t, dt, ca, cb):          # an animal shifting its weight: a leg moves 15 cm and back every 2 s
    v = .25 * np.sin(2 * np.pi * t / 1.6) * (t % 3.2 < 1.6); body(h, 12.8 + .1 * np.sin(t), 12.8, .22, 1, v, 0, dt, ca, cb)
def drop(h, t, dt, ca, cb):
    if t < dt * .5: r2 = ((X - 12.8) ** 2 + (Y - 12.8) ** 2) / .2 ** 2; h += -.05 * (1 - 1.4 * r2) * np.exp(-1.4 * r2)
def stand(h, t, dt, ca, cb):
    for k, (a, b) in enumerate(((11.6, 12.3), (11.8, 13.3), (13.9, 12.4), (14.1, 13.4))):
        ph = k * 1.7; r2 = ((X - a) ** 2 + (Y - b) ** 2) / .22 ** 2; env = .22 + np.clip(np.sin(t * .83 + ph) * np.sin(t * .31 + ph * 2.3) * 1.7, 0, 1)
        h += dt * (1 - 2.6 * r2) * np.exp(-2.6 * r2) * .13 * env * np.sin(t * (15.5 + 3 * np.sin(t * .23 + ph)))
run("stand", 9, stand); run("walk", 6, leg(1.2), ca=.55)
