"""Our own book face (Cyrillic + Latin): skeletons + thick stems, thin joins, bracketed serifs, edges rounded like letterpress -> Content/Data/Fonts/DinoPrint.ttf
python Scripts/ui/printfont.py"""
import numpy as np, cv2, math
from pathlib import Path
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import newTable
from fontTools.ttLib.tables._k_e_r_n import KernTable_format_0
ROOT = Path(__file__).resolve().parents[2]; UPM, XH = 1000, 440; CAP, ASC, DESC = 1.50, 1.60, -.50
THICK, THIN = .190, .070; SER = .150      # stem, hairline, half length of a serif
S = 1.5; PX, PY = 260, 1000               # raster scale and origin
class I:
    def __init__(s): s.im = np.zeros((int(1500 * S), int(1700 * S)), np.uint8)
    def poly(s, P): q = np.round((np.array([[x * XH + PX, PY - y * XH] for x, y in P])) * S * 16).astype(np.int32); cv2.fillPoly(s.im, [q], 255, cv2.LINE_AA, 4)
    def dot(s, x, y, r): cv2.circle(s.im, tuple(int(round(v * S * 16)) for v in (x * XH + PX, PY - y * XH)), int(r * XH * S * 16), 255, -1, cv2.LINE_AA, 4)
    # vertical stem; serifs: b bottom both sides, t top both sides, l top left flag, L/R bottom only one side
    def V(s, x, y0, y1, f="bt", w=THICK):
        h = w / 2; s.poly([(x - h, y0), (x + h, y0), (x + h, y1), (x - h, y1)])
        if "b" in f: s.serif(x, y0, 1, w)
        if "t" in f: s.serif(x, y1, -1, w)
        if "l" in f: s.poly([(x - h - .135, y1 - .115), (x - h - .125, y1 - .075), (x + h, y1 + .012), (x + h, y1 - .10), (x - h, y1 - .16)])
        return s
    def serif(s, x, y, up, w, a=SER, b=SER, t=.052):
        """flat slab with brackets; up=1 stands on the line y, -1 hangs from it"""
        L, R = x - w / 2 - a + .03, x + w / 2 + b - .03; s.poly([(L, y), (R, y), (R, y + up * t), (L, y + up * t)])
        for sg, lim in ((-1, L), (1, R)):
            e = x + sg * w / 2; q = [(e, y + up * t)] + [(e + (lim - e) * .9 * k, y + up * (t + .085 * (1 - k) ** 2.2)) for k in np.linspace(0, 1, 9)]; s.poly([(e - sg * .02, y + up * .14), (e, y + up * (t + .085))] + q[1:] + [(e - sg * .02, y)])
    def H(s, x0, x1, y, w=THIN, f=""):
        h = w / 2; s.poly([(x0, y - h), (x1, y - h), (x1, y + h), (x0, y + h)])
        for c, x, sg in (("a", x0, -1), ("z", x1, 1)):      # beaks: A/Z up, a/z down
            if c in f: s.poly([(x - sg * .16, y - h), (x, y - .24), (x + sg * .030, y - .24), (x + sg * .012, y + h)])
            if c.upper() in f: s.poly([(x - sg * .16, y + h), (x, y + .24), (x + sg * .030, y + .24), (x + sg * .012, y - h)])
        return s
    def D(s, x0, y0, x1, y1, w, f=""):
        d = np.array([x1 - x0, y1 - y0]); hx = w / 2 / max(.2, abs(d[1]) / np.linalg.norm(d)); s.poly([(x0 - hx, y0), (x0 + hx, y0), (x1 + hx, y1), (x1 - hx, y1)])
        if "0" in f: s.serif(x0, y0, 1 if y0 < y1 else -1, 2 * hx, .12, .12)
        if "1" in f: s.serif(x1, y1, 1 if y1 < y0 else -1, 2 * hx, .12, .12)
        return s
    def P(s, pts, w0=None, w1=None, k=1.0):
        """free smooth stroke with contrast: thick where it runs vertically"""
        q = spline(pts, 24); d = np.gradient(q, axis=0); d /= np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-6); v = np.abs(d[:, 1]) ** 1.55; w = THIN + (THICK * 1.05 - THIN) * v * k; n = len(q); t = np.linspace(0, 1, n)
        if w0 is not None: w = w * np.clip(t / .25, 0, 1) + w0 * (1 - np.clip(t / .25, 0, 1))
        if w1 is not None: w = w * np.clip((1 - t) / .25, 0, 1) + w1 * (1 - np.clip((1 - t) / .25, 0, 1))
        nn = np.stack([-d[:, 1], d[:, 0]], 1); A, B = q + nn * w[:, None] / 2, q - nn * w[:, None] / 2
        for i in range(n - 1): s.poly([A[i], A[i + 1], B[i + 1], B[i]])
        return s
    def O(s, cx, cy, rx, ry, a0=0, a1=360, w0=None, w1=None, k=1.0):
        a = np.radians(np.linspace(a0, a1, max(5, int(abs(a1 - a0) / 22)))); e = 1 / 1.10; f = lambda v: np.sign(v) * np.abs(v) ** e; return s.P([(cx + rx * f(math.cos(t)), cy + ry * f(math.sin(t))) for t in a], w0, w1, k)
def spline(P, n=14):
    P = np.array(P, float)
    if len(P) == 2: return np.linspace(P[0], P[1], n)
    cl = np.allclose(P[0], P[-1]); Q = np.vstack([P[-2] if cl else 2 * P[0] - P[1], P, P[1] if cl else 2 * P[-1] - P[-2]]); out = []
    for i in range(1, len(Q) - 2):
        p0, p1, p2, p3 = Q[i - 1:i + 3]; t = np.linspace(0, 1, n, endpoint=i == len(Q) - 3)[:, None]; out.append(.5 * (2 * p1 + (p2 - p0) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t ** 2 + (3 * p1 - p0 - 3 * p2 + p3) * t ** 3))
    return np.concatenate(out)

TH, HK = THIN * 1.15, THICK
G = {}
def d(*chs):
    def f(fn):
        for c in chs: G[c] = fn
        return fn
    return f
def bowl(s, x, y0, y1, r): m, h = (y0 + y1) / 2, (y1 - y0) / 2 - THIN / 2; s.H(x - .02, x + r * .45, y1 - THIN / 2).H(x - .02, x + r * .45, y0 + THIN / 2); s.O(x + r * .42, m, r * .58, h, 90, -90); return s
O_ = lambda s, cx, cy, rx, ry, *a, **k: s.O(cx, cy, rx - THICK / 2, ry - THIN / 2 + .008, *a, **k)
# --- capitals
d("А", "A")(lambda s: s.D(.10, 0, .64, CAP + .02, TH, "0").D(1.18, 0, .60, CAP + .02, HK * 1.05, "0").H(.26, .98, .50))
d("Б")(lambda s: bowl(s.V(.20, 0, CAP).H(.2, .98, CAP - THIN / 2, f="z"), .24, 0, .86, .86))
d("В", "B")(lambda s: bowl(bowl(s.V(.20, 0, CAP), .24, .78, CAP, .72), .24, 0, .84, .84))
d("Г")(lambda s: s.V(.20, 0, CAP).H(.2, .96, CAP - THIN / 2, f="z"))
d("Д")(lambda s: s.P([(.24, .04), (.38, .34), (.44, .8), (.46, CAP)], TH, TH * 1.1, .1).V(1.02, 0, CAP, "").H(.30, 1.2, CAP - THIN / 2).H(.0, 1.30, THIN / 2 + .01, f="").V(.04, -.34, .05, "", .075).V(1.26, -.34, .05, "", .075))
d("Е", "E")(lambda s: s.V(.20, 0, CAP).H(.2, .98, CAP - THIN / 2, f="z").H(.2, 1.02, THIN / 2, f="Z").H(.2, .74, .78).V(.76, .62, .94, "", .06))
d("Ё")(lambda s: (G["Е"](s), s.dot(.42, 1.80, .095), s.dot(.80, 1.80, .095))[0])
d("Ж")(lambda s: s.V(.86, 0, CAP).H(.56, 1.16, .78).P([(.12, CAP - .06), (.34, CAP - .10), (.44, 1.02), (.64, .78)], .06, TH).P([(1.60, CAP - .06), (1.38, CAP - .10), (1.28, 1.02), (1.08, .78)], .06, TH).D(.24, 0, .62, .80, HK * .95, "0").D(1.48, 0, 1.10, .80, HK * .95, "0").dot(.13, CAP - .14, .085) or s.dot(1.59, CAP - .14, .085))
d("З")(lambda s: s.P([(.12, 1.22), (.28, CAP - .07), (.56, CAP - .04), (.82, 1.14), (.70, .86), (.42, .79)], TH, TH).P([(.42, .79), (.78, .72), (.92, .42), (.78, .10), (.46, .03), (.18, .12), (.06, .34)], TH, TH).dot(.15, 1.21, .085) or s.dot(.10, .32, .085))
def II(s): return s.V(.20, 0, CAP).V(1.10, 0, CAP).D(.24, .14, 1.06, CAP - .14, TH)
d("И")(II); d("Й")(lambda s: II(s).P([(.42, 1.92), (.52, 1.74), (.66, 1.70), (.80, 1.74), (.90, 1.92)], .10, .10))
d("К", "K")(lambda s: s.V(.20, 0, CAP).P([(1.06, CAP - .05), (.88, CAP - .10), (.74, 1.06), (.50, .80), (.24, .77)], .06, TH, .35).D(1.06, 0, .56, .84, HK, "0").dot(1.05, CAP - .13, .085))
d("Л")(lambda s: s.P([(.06, .13), (.20, .05), (.34, .30), (.42, .9), (.44, CAP)], .10, TH, .15).V(1.06, 0, CAP).H(.30, 1.1, CAP - THIN / 2).dot(.09, .10, .09))
d("М", "M")(lambda s: s.V(.18, 0, CAP, "bt", TH).V(1.34, 0, CAP).D(.24, CAP, .74, .02, HK).D(.76, .02, 1.28, CAP, TH))
d("Н", "H")(lambda s: s.V(.20, 0, CAP).V(1.10, 0, CAP).H(.2, 1.1, .78))
d("О", "O")(lambda s: O_(s, .72, CAP / 2, .66, CAP / 2 + .02))
d("П")(lambda s: s.V(.20, 0, CAP).V(1.10, 0, CAP).H(.2, 1.1, CAP - THIN / 2))
d("Р", "P")(lambda s: bowl(s.V(.20, 0, CAP), .24, .66, CAP, .80))
d("С", "C")(lambda s: O_(s, .72, CAP / 2, .66, CAP / 2 + .02, 42, 322, w0=TH, w1=THIN).V(1.17, 1.06, 1.44, "", .06).dot(1.13, 1.18, .02))
d("Т", "T")(lambda s: s.V(.60, 0, CAP, "b").H(.06, 1.14, CAP - THIN / 2, f="az"))
d("У")(lambda s: s.D(.16, CAP, .66, .46, HK, "0").P([(1.12, CAP), (.80, .72), (.58, .18), (.36, .02), (.18, .12)], TH, .10, .10).serif(1.12, CAP, -1, TH, .12, .12) or s.dot(.19, .13, .09))
d("Ф")(lambda s: s.V(.82, 0, CAP).O(.82, .78, .66, .47))
d("Х", "X")(lambda s: s.D(.16, CAP, 1.08, 0, HK * 1.05, "01").D(1.04, CAP, .18, 0, TH, "01"))
d("Ц")(lambda s: s.V(.20, 0, CAP, "t").V(1.08, 0, CAP, "t").H(.10, 1.34, THIN / 2).V(1.31, -.34, .05, "", .075))
d("Ч")(lambda s: s.V(1.02, 0, CAP).V(.18, .98, CAP, "t").P([(.18, 1.0), (.24, .74), (.46, .64), (.74, .68), (1.02, .80)], THICK, TH))
d("Ш")(lambda s: s.V(.20, 0, CAP).V(.86, 0, CAP).V(1.52, 0, CAP).H(.2, 1.5, THIN / 2))
d("Щ")(lambda s: s.V(.20, 0, CAP, "t").V(.86, 0, CAP, "t").V(1.52, 0, CAP, "t").H(.10, 1.78, THIN / 2).V(1.75, -.34, .05, "", .075))
d("Ъ")(lambda s: bowl(s.V(.42, 0, CAP, "b").H(.04, .46, CAP - THIN / 2, f="a"), .46, 0, .86, .84))
d("Ы")(lambda s: bowl(s.V(.20, 0, CAP).V(1.42, 0, CAP), .24, 0, .86, .80))
d("Ь")(lambda s: bowl(s.V(.20, 0, CAP), .24, 0, .86, .86))
d("Э")(lambda s: O_(s, .54, CAP / 2, .66, CAP / 2 + .02, 138, -142, w0=TH, w1=THIN).H(.44, 1.08, .78).V(.09, 1.06, 1.44, "", .06))
d("Ю")(lambda s: O_(s.V(.20, 0, CAP).H(.2, .62, .78), 1.18, CAP / 2, .62, CAP / 2 + .02))
d("Я")(lambda s: s.V(1.02, 0, CAP).H(.60, 1.02, CAP - THIN / 2).H(.60, 1.02, .70 + THIN / 2).O(.60, 1.10, .40, .365, 90, 270).D(.18, 0, .68, .72, HK * .95, "0"))
d("D")(lambda s: s.V(.20, 0, CAP).P([(.24, CAP - THIN / 2), (.52, CAP - THIN / 2), (.86, 1.375), (1.13, 1.09), (1.21, .75), (1.13, .41), (.86, .125), (.52, THIN / 2), (.24, THIN / 2)], TH, TH))
d("F")(lambda s: s.V(.20, 0, CAP).H(.2, .96, CAP - THIN / 2, f="z").H(.2, .72, .78).V(.74, .62, .94, "", .06))
d("G")(lambda s: O_(s, .72, CAP / 2, .66, CAP / 2 + .02, 42, 330, w0=TH).V(1.17, 1.06, 1.44, "", .06).V(1.16, .10, .64, "t"))
d("I")(lambda s: s.V(.22, 0, CAP)); d("J")(lambda s: s.V(.52, .30, CAP, "t").P([(.52, .34), (.44, .08), (.22, .02), (.08, .18)], THICK, .10).dot(.09, .18, .10))
d("L")(lambda s: s.V(.20, 0, CAP).H(.2, .98, THIN / 2, f="Z")); d("N")(lambda s: s.V(.18, 0, CAP, "bt", TH).V(1.14, 0, CAP, "t", TH).D(.20, CAP, 1.12, 0, HK))
d("Q")(lambda s: O_(s, .72, CAP / 2, .66, CAP / 2 + .02).P([(.62, .16), (.86, .04), (1.10, -.24), (1.40, -.26)], TH, .05)); d("R")(lambda s: s.V(.20, 0, CAP).P([(.24, CAP - THIN / 2), (.50, CAP - THIN / 2), (.80, 1.40), (.94, 1.10), (.80, .80), (.50, .715), (.24, .70)], TH, TH).D(1.20, 0, .62, .76, HK, ""))
d("S")(lambda s: s.P([(.88, 1.16), (.74, 1.42), (.48, 1.47), (.20, 1.32), (.20, .98), (.50, .78), (.82, .60), (.88, .28), (.62, .03), (.32, .06), (.10, .32)], TH, TH, .92).V(.90, 1.10, 1.44, "", .06).V(.10, .06, .40, "", .06))
d("U")(lambda s: s.V(.20, .62, CAP, "t", THICK * 1.05).V(1.10, .62, CAP, "t", THICK * 1.05).P([(.20, .80), (.20, .60), (.235, .30), (.38, .08), (.64, .025), (.90, .09), (1.06, .30), (1.10, .60), (1.10, .80)])); d("V")(lambda s: s.D(.14, CAP, .66, 0, HK * 1.05, "0").D(1.14, CAP, .64, 0, TH, "0"))
d("W")(lambda s: s.D(.14, CAP, .56, 0, HK, "0").D(.92, CAP, .56, 0, TH).D(.88, CAP, 1.30, 0, HK, "0").D(1.68, CAP, 1.30, 0, TH, "0")); d("Y")(lambda s: s.V(.62, 0, .70, "b").D(.12, CAP, .62, .66, HK, "0").D(1.12, CAP, .62, .66, TH, "0"))
d("Z")(lambda s: s.D(.98, CAP - .02, .14, .02, HK).H(.10, 1.04, CAP - THIN / 2, f="a").H(.06, 1.04, THIN / 2, f="Z"))
# --- small letters
d("а", "a")(lambda s: s.V(.68, .12, .70, "").P([(.12, .76), (.24, .94), (.48, .975), (.66, .86), (.68, .62)], .10, THICK).P([(.68, .58), (.36, .52), (.14, .40), (.13, .16), (.32, .025), (.54, .08), (.68, .24)], TH, TH).P([(.68, .16), (.74, .03), (.90, .06)], THICK, .05).dot(.14, .76, .088))
d("б")(lambda s: O_(s, .52, .50, .47, .52).P([(.13, .52), (.16, .96), (.34, 1.24), (.66, 1.32), (.86, 1.50)], THICK, .12, .9))
d("в")(lambda s: bowl(bowl(s.V(.17, 0, 1), .20, .52, 1., .52), .20, 0, .56, .62)); d("г")(lambda s: s.V(.17, 0, 1).H(.17, .72, 1 - THIN / 2, f="z"))
d("д")(lambda s: s.P([(.20, .04), (.31, .3), (.35, .62), (.36, 1)], TH, TH, .1).V(.78, 0, 1, "").H(.22, .94, 1 - THIN / 2).H(.02, 1.00, THIN / 2).V(.05, -.26, .04, "", .07).V(.97, -.26, .04, "", .07))
E_ = lambda s: s.P([(.13, .56), (.85, .56), (.80, .84), (.50, .975), (.20, .80), (.135, .48), (.24, .14), (.54, .025), (.78, .10), (.88, .24)], TH, TH) and s
def e(s): return s.H(.14, .84, .56).O(.50, .50, .37, .475, 6, 318, w0=TH, w1=TH)
d("е", "e")(e); d("ё")(lambda s: (e(s), s.dot(.32, 1.30, .088), s.dot(.68, 1.30, .088))[0])
d("ж")(lambda s: s.V(.70, 0, 1).H(.46, .94, .53).P([(.10, .93), (.28, .88), (.36, .68), (.52, .53)], .05, TH, .4).P([(1.30, .93), (1.12, .88), (1.04, .68), (.88, .53)], .05, TH, .4).D(.18, 0, .50, .56, HK * .92, "0").D(1.22, 0, .90, .56, HK * .92, "0").dot(.12, .88, .072) or s.dot(1.28, .88, .072))
d("з")(lambda s: s.P([(.11, .78), (.26, .95), (.46, .97), (.66, .77), (.56, .56), (.34, .515)], TH, TH).P([(.34, .515), (.64, .47), (.73, .27), (.62, .07), (.38, .025), (.16, .08), (.07, .24)], TH, TH).dot(.13, .78, .075) or s.dot(.09, .22, .075))
def ii(s): return s.V(.17, 0, 1).V(.83, 0, 1).D(.20, .10, .80, .90, TH)
d("и")(ii); d("й")(lambda s: ii(s).P([(.30, 1.44), (.37, 1.28), (.50, 1.23), (.63, 1.28), (.70, 1.44)], .085, .085))
d("к")(lambda s: s.V(.17, 0, 1).P([(.84, .93), (.68, .88), (.58, .70), (.42, .55), (.20, .53)], .05, TH, .35).D(.84, 0, .44, .57, HK * .95, "0").dot(.82, .88, .072))
d("л")(lambda s: s.P([(.05, .11), (.16, .04), (.26, .22), (.32, .6), (.33, 1)], .09, TH, .12).V(.82, 0, 1).H(.22, .85, 1 - THIN / 2).dot(.075, .085, .078))
d("м")(lambda s: s.V(.16, 0, 1, "bt", TH).V(1.06, 0, 1).D(.20, 1, .58, .02, HK * .95).D(.60, .02, 1.00, 1, TH)); d("н")(lambda s: s.V(.17, 0, 1).V(.83, 0, 1).H(.17, .83, .53))
d("о", "o")(lambda s: O_(s, .52, .50, .47, .515)); d("п")(lambda s: s.V(.17, 0, 1).V(.83, 0, 1).H(.17, .83, 1 - THIN / 2))
d("р", "p")(lambda s: s.V(.19, DESC, 1, "bl").P([(.24, .78), (.40, .95), (.60, .965), (.84, .74), (.86, .40), (.68, .07), (.46, .03), (.24, .18)], TH, TH)); d("с", "c")(lambda s: s.O(.50, .50, .37, .475, 48, 320, w0=TH, w1=TH).dot(.75, .79, .088))
d("т")(lambda s: s.V(.45, 0, 1, "b").H(.05, .85, 1 - THIN / 2, f="az"))
def y(s): s.D(.14, 1, .52, .10, HK, "0").D(.86, 1, .52, .06, TH, "0"); return s.P([(.54, .12), (.42, -.22), (.26, -.44), (.10, -.40)], TH, .09, .1).dot(.11, -.38, .085)
d("у", "y")(y); d("ф")(lambda s: s.V(.70, DESC, ASC, "b").P([(.62, .90), (.42, .975), (.18, .82), (.13, .46), (.26, .10), (.46, .025), (.62, .12)], TH, TH).P([(.78, .90), (.98, .975), (1.22, .82), (1.27, .46), (1.14, .10), (.94, .025), (.78, .12)], TH, TH))
d("х", "x")(lambda s: s.D(.14, 1, .84, 0, HK, "01").D(.82, 1, .16, 0, TH, "01")); d("ц")(lambda s: s.V(.17, 0, 1, "t").V(.81, 0, 1, "t").H(.08, 1.02, THIN / 2).V(.99, -.26, .04, "", .07))
d("ч")(lambda s: s.V(.78, 0, 1).V(.16, .66, 1, "t").P([(.16, .68), (.22, .48), (.40, .42), (.60, .45), (.78, .54)], THICK, TH)); d("ш")(lambda s: s.V(.17, 0, 1).V(.68, 0, 1).V(1.19, 0, 1).H(.17, 1.19, THIN / 2))
d("щ")(lambda s: s.V(.17, 0, 1, "t").V(.68, 0, 1, "t").V(1.19, 0, 1, "t").H(.08, 1.40, THIN / 2).V(1.37, -.26, .04, "", .07)); d("ъ")(lambda s: bowl(s.V(.36, 0, 1, "b").H(.04, .40, 1 - THIN / 2, f="a"), .39, 0, .56, .62))
d("ы")(lambda s: bowl(s.V(.17, 0, 1).V(1.06, 0, 1), .20, 0, .56, .58)); d("ь")(lambda s: bowl(s.V(.17, 0, 1), .20, 0, .56, .62)); d("э")(lambda s: s.O(.42, .50, .37, .475, 132, -140, w0=TH, w1=TH).H(.36, .78, .53).dot(.17, .79, .082))
d("ю")(lambda s: O_(s.V(.17, 0, 1).H(.17, .50, .53), .90, .50, .45, .515)); d("я")(lambda s: s.V(.78, 0, 1).H(.44, .78, 1 - THIN / 2).H(.44, .78, .46 + THIN / 2).O(.45, .73, .28, .235, 90, 270).D(.16, 0, .52, .48, HK * .92, "0"))
d("b")(lambda s: s.V(.17, .10, ASC, "l").P([(.22, .78), (.38, .95), (.58, .965), (.82, .74), (.84, .40), (.66, .07), (.44, .03), (.18, .14)], TH, TH)); d("d")(lambda s: s.V(.80, 0, ASC, "l").P([(.76, .80), (.62, .95), (.42, .965), (.17, .74), (.14, .40), (.32, .07), (.52, .03), (.76, .20)], TH, TH).H(.80, 1.02, .026, .052))
d("f")(lambda s: s.V(.30, 0, 1.24, "b").P([(.30, 1.20), (.36, 1.50), (.54, 1.60), (.72, 1.50)], THICK, .10).H(.06, .66, 1 - THIN / 2).dot(.70, 1.46, .085))
d("g")(lambda s: s.O(.42, .66, .27, .295).P([(.24, .40), (.13, .24), (.26, .12), (.64, .08), (.88, -.10), (.74, -.36), (.42, -.43), (.12, -.34), (.10, -.12), (.28, .06)], TH, TH, .55).P([(.62, .86), (.76, .98), (.90, .95)], TH, .08).dot(.88, .92, .07))
d("h")(lambda s: s.V(.17, 0, ASC, "bl").V(.81, 0, .70, "b").P([(.20, .74), (.40, .94), (.60, .96), (.78, .84), (.81, .62)], TH, THICK)); d("i")(lambda s: s.V(.18, 0, 1, "bl").dot(.17, 1.34, .108)); d("j")(lambda s: s.V(.26, -.22, 1, "l").P([(.26, -.18), (.18, -.44), (-.04, -.44)], THICK, .09).dot(.25, 1.34, .108) or s.dot(-.04, -.42, .085))
d("k")(lambda s: s.V(.17, 0, ASC, "bl").D(.74, 1, .22, .44, TH, "0").D(.88, 0, .42, .64, HK, "0")); d("l")(lambda s: s.V(.18, 0, ASC, "bl"))
d("m")(lambda s: s.V(.17, 0, 1, "bl").V(.78, 0, .70, "b").V(1.39, 0, .70, "b").P([(.20, .74), (.40, .94), (.58, .96), (.75, .84), (.78, .62)], TH, THICK).P([(.81, .74), (1.01, .94), (1.19, .96), (1.36, .84), (1.39, .62)], TH, THICK)); d("n")(lambda s: s.V(.17, 0, 1, "bl").V(.81, 0, .70, "b").P([(.20, .74), (.40, .94), (.60, .96), (.78, .84), (.81, .62)], TH, THICK))
d("q")(lambda s: s.V(.80, DESC, 1, "b").P([(.76, .80), (.62, .95), (.42, .965), (.17, .74), (.14, .40), (.32, .07), (.52, .03), (.76, .20)], TH, TH)); d("r")(lambda s: s.V(.17, 0, 1, "bl").P([(.20, .70), (.34, .92), (.50, .97), (.64, .90)], TH, .10).dot(.63, .87, .092))
d("s")(lambda s: s.P([(.64, .76), (.54, .94), (.34, .97), (.15, .84), (.17, .64), (.40, .52), (.64, .38), (.64, .14), (.40, .025), (.20, .06), (.08, .26)], TH, TH, .85).V(.65, .70, .95, "", .055).V(.075, .06, .30, "", .055)); d("t")(lambda s: s.V(.28, .16, 1.0, "").P([(.28, .20), (.34, .04), (.50, .03), (.64, .14)], THICK, .05).H(.04, .60, 1 - THIN / 2).poly([(.10, .96), (.30, 1.30), (.37, 1.30), (.37, .96)]))
d("u")(lambda s: s.V(.17, .30, 1, "l").V(.80, 0, 1, "l").P([(.17, .34), (.24, .08), (.44, .03), (.62, .10), (.80, .26)], THICK, TH).H(.80, 1.02, .026, .052)); d("v")(lambda s: s.D(.14, 1, .52, 0, HK, "0").D(.88, 1, .51, 0, TH, "0")); d("w")(lambda s: s.D(.14, 1, .46, 0, HK, "0").D(.74, 1, .46, 0, TH).D(.70, 1, 1.02, 0, HK, "0").D(1.34, 1, 1.02, 0, TH, "0")); d("z")(lambda s: s.D(.70, .98, .14, .02, HK * .9).H(.10, .76, 1 - THIN / 2, f="a").H(.06, .76, THIN / 2, f="Z"))
# --- figures, signs
N = CAP
d("0")(lambda s: O_(s, .50, N / 2, .46, N / 2 + .02)); d("1")(lambda s: s.V(.44, 0, N, "b").P([(.12, 1.22), (.30, 1.32), (.42, N)], .05, .10)); d("2")(lambda s: s.P([(.12, 1.10), (.22, 1.40), (.50, 1.47), (.80, 1.26), (.72, .86), (.36, .42), (.10, .09)], .10, TH, .95).H(.08, .84, THIN * .9, THIN * 1.8, f="Z").dot(.15, 1.12, .088))
d("3")(lambda s: s.P([(.13, 1.22), (.28, 1.44), (.52, 1.46), (.76, 1.20), (.64, .88), (.36, .79)], TH, TH).P([(.36, .79), (.72, .72), (.84, .42), (.70, .10), (.42, .03), (.16, .12), (.08, .32)], TH, TH).dot(.15, 1.21, .085) or s.dot(.11, .31, .085)); d("4")(lambda s: s.V(.66, 0, N, "b").D(.64, N, .08, .48, TH).H(.06, .92, .46, THIN * 1.2))
d("5")(lambda s: s.P([(.20, .72), (.42, .92), (.68, .82), (.82, .46), (.68, .10), (.40, .03), (.16, .12), (.08, .30)], TH, TH).D(.18, .70, .22, N, TH).H(.18, .78, N - THIN, THIN * 2).dot(.11, .30, .085)); d("6")(lambda s: s.O(.50, .46, .36, .44).P([(.13, .50), (.18, .96), (.40, 1.32), (.76, 1.50)], THICK, .06, .9)); d("7")(lambda s: s.P([(.80, N - .06), (.56, .94), (.38, .46), (.32, 0)], TH, THICK, 1.).H(.08, .84, N - THIN, THIN * 2, f="a"))
d("8")(lambda s: s.O(.50, 1.12, .29, .345).O(.50, .42, .36, .40)); d("9")(lambda s: s.O(.50, 1.04, .36, .44).P([(.87, 1.0), (.82, .54), (.60, .18), (.24, 0)], THICK, .06, .9))
d(".")(lambda s: s.dot(.14, .09, .115)); d(",")(lambda s: s.dot(.14, .09, .115).P([(.20, .10), (.20, -.10), (.08, -.26)], .10, .03, .3)) if False else None
def dot2(s, *a): [s.dot(*p) for p in a]; return s
G["."] = lambda s: dot2(s, (.14, .09, .115)); G[","] = lambda s: dot2(s, (.14, .09, .115)).P([(.21, .08), (.20, -.10), (.08, -.26)], .08, .03, .2); G[":"] = lambda s: dot2(s, (.14, .09, .115), (.14, .80, .115)); G[";"] = lambda s: dot2(s, (.14, .09, .115), (.14, .80, .115)).P([(.21, .08), (.20, -.10), (.08, -.26)], .08, .03, .2)
G["!"] = lambda s: dot2(s.P([(.16, N), (.16, .9), (.16, .44)], .20, .04), (.16, .09, .115)); G["?"] = lambda s: dot2(s.P([(.10, 1.18), (.24, 1.42), (.48, 1.46), (.74, 1.22), (.62, .90), (.40, .70), (.38, .42)], .10, TH), (.38, .09, .115), (.13, 1.18, .088))
G["("] = lambda s: s.P([(.46, 1.66), (.20, 1.2), (.12, .6), (.22, 0.), (.46, -.42)], .04, .04, .8); G[")"] = lambda s: s.P([(.08, 1.66), (.34, 1.2), (.42, .6), (.32, 0.), (.08, -.42)], .04, .04, .8); G["/"] = lambda s: s.D(.06, -.2, .66, 1.62, TH); G["+"] = lambda s: s.H(.08, .88, .62, .09).V(.48, .22, 1.02, "", .09)
G["%"] = lambda s: s.O(.30, 1.12, .20, .34, k=.7).O(1.08, .38, .20, .34, k=.7).D(.28, 0, 1.10, N, .06); G["°"] = lambda s: s.O(.26, 1.24, .17, .20, k=.3); G["-"] = lambda s: s.H(.06, .50, .50, .10); G["–"] = lambda s: s.H(.04, .92, .50, .075); G["—"] = lambda s: s.H(.04, 1.64, .50, .075)
def gu(s, xs, sg): [s.P([(x + sg * .28, .88), (x, .52), (x + sg * .28, .16)], .05, .05, .45) for x in xs]; return s
G["«"] = lambda s: gu(s, (.10, .42), 1); G["»"] = lambda s: gu(s, (.38, .70), -1); G["‹"] = lambda s: gu(s, (.10,), 1); G["›"] = lambda s: gu(s, (.38,), -1); G["№"] = lambda s: G["N"](s).O(1.62, .92, .22, .28, k=.8).H(1.40, 1.86, .42, .07); G["'"] = G["’"] = lambda s: s.P([(.12, N), (.12, 1.1)], .13, .05, .2); G['"'] = lambda s: s.P([(.12, N), (.12, 1.1)], .13, .05, .2).P([(.42, N), (.42, 1.1)], .13, .05, .2)
G["&"] = lambda s: s.P([(1.18, .76), (.96, .30), (.62, .04), (.30, .06), (.14, .34), (.30, .68), (.62, .94), (.70, 1.26), (.52, 1.46), (.34, 1.28), (.40, .98), (.72, .50), (1.02, .10), (1.28, .04)], TH, .06, .9); G["*"] = lambda s: s.V(.34, .92, 1.50, "", .08).D(.10, 1.04, .58, 1.38, .08).D(.58, 1.04, .10, 1.38, .08); G["·"] = lambda s: dot2(s, (.14, .55, .10))

def outline(im):
    im = cv2.GaussianBlur(im, (0, 0), 3.0); big = (im > 124).astype(np.uint8); cs, hi = cv2.findContours(big, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE); out = []
    for i, c in enumerate(cs):
        if cv2.contourArea(c) < 20: continue
        q = c[:, 0].astype(float); k = np.exp(-np.linspace(-2, 2, 9) ** 2); k /= k.sum(); q = np.stack([np.convolve(np.r_[q[-4:, a], q[:, a], q[:4, a]], k, "valid") for a in (0, 1)], 1); q = cv2.approxPolyDP(q.astype(np.float32)[:, None], .5, True)[:, 0]; f = np.stack([q[:, 0] / S - PX, PY - q[:, 1] / S], 1); ar = np.sum(f[:, 0] * np.roll(f[:, 1], -1) - np.roll(f[:, 0], -1) * f[:, 1])
        if (ar < 0) != (hi[0][i][3] < 0): f = f[::-1]
        out.append(np.round(f).astype(int))
    return out, big
def build(name="DinoPrint"):
    names, cmap, gl, adv, prof = [".notdef", "space"], {32: "space", 0xA0: "space"}, {}, {}, {}
    for n in names: gl[n] = TTGlyphPen(None).glyph(); adv[n] = (250, 0)
    ys = np.arange(-160, 700, 20)
    for ch, fn in G.items():
        if fn is None: continue
        s = I(); fn(s); cs, big = outline(s.im); n = f"u{ord(ch):04X}"; a = np.concatenate(cs); x0, x1 = a[:, 0].min(), a[:, 0].max(); lo, hi = [], []
        for yy in ys:
            r = np.flatnonzero(big[int(np.clip((PY - yy) * S, 0, big.shape[0] - 1))]); lo.append(r[0] / S - PX if len(r) else np.nan); hi.append(r[-1] / S - PX if len(r) else np.nan)
        lo, hi = np.array(lo), np.array(hi); top = 660 if ch.isupper() or ch.isdigit() else 440; b = (ys > 0) & (ys < top); dl = np.nan_to_num(np.clip(lo[b] - x0, 0, 90), nan=90).mean(); dr = np.nan_to_num(np.clip(x1 - hi[b], 0, 90), nan=90).mean(); base = 38 if ch.isalnum() else 42; L_, R_ = max(8, base - .42 * dl), max(8, base - .42 * dr); sh = L_ - x0; pen = TTGlyphPen(None)
        for c in cs: pen.moveTo((int(round(c[0][0] + sh)), int(c[0][1]))); [pen.lineTo((int(round(p[0] + sh)), int(p[1]))) for p in c[1:]]; pen.closePath()
        gl[n] = pen.glyph(); names.append(n); w = int(round(x1 - x0 + L_ + R_)); w = 500 if ch.isdigit() and ch != "1" else w; adv[n] = (w, int(round(L_))); cmap[ord(ch)] = n; prof[ch] = (np.nan_to_num(lo + sh, nan=1e3), np.nan_to_num(hi + sh, nan=-1e3), w)
    K = {}; al = [c for c in prof if c.isalpha() or c in ".,"]
    for a in al:                                  # kerning from the outlines: open pairs move together
        for b in al:
            if a.isalpha() and b.isalpha() and (ord(a) > 0x400) != (ord(b) > 0x400): continue
            if a.islower() and b.isupper(): continue
            m = (ys > -20) & (ys < (660 if b.isupper() else 440)); gap = prof[b][0][m] + prof[a][2] - prof[a][1][m]; gap = np.clip(gap, 0, 230); mean = np.minimum(gap, 170).mean(); mn = gap.min(); k = -int(min(max(0, mean - 104) * 1.15, max(0, mn - 26), 110))
            if k < -9: K[(f"u{ord(a):04X}", f"u{ord(b):04X}")] = k
    fb = FontBuilder(UPM, isTTF=True); fb.setupGlyphOrder(names); fb.setupCharacterMap(cmap); fb.setupGlyf(gl); fb.setupHorizontalMetrics(adv); fb.setupHorizontalHeader(ascent=860, descent=-300); fb.setupNameTable({"familyName": "Dino Print", "styleName": "Regular"}); fb.setupOS2(sTypoAscender=860, sTypoDescender=-300, usWinAscent=880, usWinDescent=320); fb.setupPost()
    t = KernTable_format_0(); t.version = 0; t.coverage = 1; t.apple = False; t.tupleIndex = None; t.kernTable = K; kt = newTable("kern"); kt.version = 0; kt.kernTables = [t]; fb.font["kern"] = kt
    f = ROOT / f"Content/Data/Fonts/{name}.ttf"; fb.save(f); print(f, len(names), "glyphs", len(K), "pairs", f.stat().st_size)
def test():
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new("RGB", (2200, 1500), (28, 32, 30)); dr = ImageDraw.Draw(im); y_ = 20; f = lambda s: ImageFont.truetype(str(ROOT / "Content/Data/Fonts/DinoPrint.ttf"), s)
    for t, s in (("Охота  Настройки  Управление  Выход", 96), ("абвгдеёжзийклмнопрстуфхцчшщъыьэюя", 90), ("АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ", 74), ("abcdefghijklmnopqrstuvwxyz 0123456789", 84), ("ABCDEFGHIJKLMNOPQRSTUVWXYZ № «» () !? % °", 70), ("Качество графики   высокое   67 %  Чувствительность в прицеле", 50), ("Ветер несёт ваш запах. Подходите против ветра. Год, Тёмная, Угол, Гага, Рулада", 42), ("The wind carries your scent. Approach against it. 1 234,5 kg", 42), ("Шагом по мху тихо, бегом по гравию слышно издалека.", 32), ("Горный заповедник, северный берег озера", 26)): dr.text((30, y_), t, font=f(s), fill=(235, 226, 206)); y_ += int(s * 1.4)
    im.save(ROOT / "Work/ui/print_test.png")
if __name__ == "__main__":
    build(); test()
    # the text cut for everything under 64 units: stronger hairlines, readable over the picture and at video size
    THIN, THICK = .108, .206; TH, HK = THIN * 1.15, THICK; build("DinoText")
