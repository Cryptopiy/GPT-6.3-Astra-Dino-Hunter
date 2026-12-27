"""picture: curled hand without and with the corrective shapes"""
import numpy as np, rig, skin, pose_out, rast; from PIL import Image
d = np.load("Work/hands/glove_cut.npz"); P, T = d["P"], d["T"]; W = np.load("Work/hands/glove_skin.npz")["W"]; C = np.load("Work/hands/correctives.npz"); ims = []
for f in (.55, 1.0):
    q = {k: 0. for k in pose_out.RELAX}; q.update({n + "_1": 74 * f for n in rig.FN}, **{n + "_2": 92 * f for n in rig.FN}, **{n + "_3": 58 * f for n in rig.FN}); q.update(t_z=-12, t_y=14 * f, t_x=-10, t_2=30 * f, t_3=60 * f); pz = rig.fk(pose_out.joints(q)); Q = P + sum(C[c] * pose_out.weight(c, q) for c in C.files)
    for v, u in (((-.45, -.75, -.45), (0, 0, 1)), ((-.8, .3, -.5), (0, 0, 1))): ims += [rast.view(skin.lbs(X, W, pz), T, v, u, (70, 2, -12), 190, (900, 620)) for X in (P, Q)]
Image.fromarray(rast.sheet(ims, 2)).save("Work/hands/pv_fix.png")
