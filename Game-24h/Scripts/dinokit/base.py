"""Stage 1: base volume of a species -> Work/dinos/<species>/base.npz  (P verts, Q quads, L part index, names)
    python Scripts/dinokit/base.py triceratops [--h 0.012]"""
import sys, os, argparse, importlib, time
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path[:0] = [HERE, os.path.join(HERE, "species"), os.path.join(ROOT, "Tools")]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("species"); ap.add_argument("--h", type=float, default=.012); a = ap.parse_args()
    import mesh, sdf
    sp = importlib.import_module(a.species); t = time.time()
    M = sp.build(a.h); P, Q, L = M.mesh(); names = M.names
    T = sdf.quads_to_tris(P, Q)
    P, T, u = mesh.biggest_component(P, T); L = L[u]
    out = os.path.join(ROOT, "Work", "dinos", a.species); os.makedirs(out, exist_ok=True)
    np.savez(os.path.join(out, "base.npz"), P=P, T=T, L=L, names=np.array(names))
    print(f"base {len(P)} verts {len(T)} tris {time.time()-t:.1f}s", mesh.topology(T, len(P)), "min", P.min(0).round(2), "max", P.max(0).round(2))


if __name__ == "__main__": main()
