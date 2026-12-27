"""Aspens of the lake, river banks and high meadow.

python Assets/trees/aspen.py
python Assets/trees/distant.py --aspen
python Assets/trees/reserve.py

See REFERENCE_MAP.md. Opaque curved blades, wire stems and a separate bare set
on exactly the summer skeleton. No cards in voxel LODs. Units here are metres.
"""
import json
import os
from pathlib import Path
os.environ["OPENBLAS_NUM_THREADS"] = "1"
import numpy as np
import treelib as T
from treelib import ROOT, Mesh, Tree, unit, basis

OUT = ROOT / "Assets/build/trees"
G = "/Game/Foliage/Trees"
# name, seed, height m, trunk diameter at breast height m, start of the crown, crown radius m, branches (References/plants/aspen_turnaround.png)
VAR = [("a", 490, 21., .272, .43, 3.3, 44),
       ("b", 527, 16., .205, .38, 2.7, 37),
       ("y", 87, 7.5, .088, .269, 1.45, 26)]
PARTS = {"aspen_panicle": (304, .902, 7), "aspen_tip": (305, .663, 5),
         "aspen_side": (306, .772, 6), "aspen_bud": (307, .40, 4)}


def blade(m, base, midrib, side, length, rnd, sun):
    # The stem meets the notch. Roll and fold give the blade different appearances from either side.
    up = unit(np.cross(midrib, side))
    side = unit(np.cross(up, midrib))
    width = length * (.88 + .145*rnd)
    t = np.linspace(.016,.984,10)
    q = np.tile(np.array([-1.,0.,1.]),len(t))
    x = np.repeat(t,3)
    y = q * .535 * np.sin(np.pi*x**.77)**.74 * (1.08-.23*x)
    y *= 1 + .044*np.cos(18*np.pi*x+rnd)
    h = .07*np.sin(4*x) - .052*q*q + .16*y*(x-.3) - .11*x**5
    x = x - (q*q)*.033*np.exp(-((x-.12)/.095)**2)
    v = base + (x[:,None]*midrib+h[:,None]*up)*length + y[:,None]*side*width
    normal = unit(up - (.28*np.cos(4*x) + .16*y - .55*x**4)[:,None]*midrib
                  + (.21*q - .16*(x-.3))[:,None]*side)
    # A short petiole is part of the fan. UV0 follows the midrib, UV1 stores individual colour.
    tri = []
    for i in range(len(t)-1):
        for j in range(2):
            k = 3*i+j
            tri.extend(((k,k+3,k+1),(k+1,k+3,k+4)))
    m.add(v,normal,np.stack([.5+y,1-x],1),(rnd,sun),(0,0),tri)


def twig(seed, length, branches):
    r = np.random.default_rng(seed)
    wood, leaves = Mesh(), Mesh()
    stems = []

    def shoot(base, axis, le, size, order, index):
        n = int(np.ceil(le/.095))+3
        s = np.linspace(0,1,n)
        side = basis(axis)[:,1]
        d = unit(axis + s[:,None]*[0,0,.37] + r.normal(0,.091,(n,3)) +
                 side*np.sin(s[:,None]*12+index)*.091)
        pts = base + np.vstack((np.zeros((1,3)),np.cumsum(.5*(d[:-1]+d[1:])*le/(n-1),0)))
        T.tube(wood,pts,size*(1-s*.78),5 if order==0 else 4,(.5,.4),kind_uv2=(1,0))
        stems.append(pts)
        end = pts[-1]
        tip = np.array([end-d[-1]*.005, end+d[-1]*.005, end+d[-1]*.015])
        T.tube(wood,tip,[.0015,.0029,.00032],5,(r.random(),.56),kind_uv2=(2,0))
        if order==0:
            for j in range(branches):
                k = max(1,min(n-2,int((.20+.68*j/(branches-1))*(n-1))))
                turn = (-1)**j
                b = unit(axis*.49+side*r.uniform(.65,1.08)*turn+[0,0,r.uniform(-.35,.49)])
                shoot(pts[k],b,le*(.48-.19*j/branches),size*.52,1,j)
        # Alternate phyllotaxis. Long soft petioles carry blades on both sides of each lateral.
        count = max(6,int(le/.024)) if order else 7
        first = .08 if order else .68
        for j in range(count):
            u = np.clip(first+(1-first)*(j+1)/count,0,1)
            k = min(n-2,int(u*(n-1)))
            start = pts[k]+(pts[k+1]-pts[k])*(u*(n-1)-k)
            angle = j*2.39996323+index*.941
            f = basis(d[k])
            axis2 = unit(f @ np.array([.56+.3*u, np.cos(angle), .78*np.sin(angle)]) + [0,0,.10])
            e = r.uniform(.032,.067)
            b = start + e*axis2 + [0,0,-.011]
            T.tube(leaves,np.array([start,(start+b)*.5+[0,0,.004],b]),[.00094,.00082,.00064],3,
                   (.25,.60),kind_uv2=(3,0))
            t = unit(axis2+[0,0,r.uniform(-.68,.37)])
            basis2 = basis(t,[0,r.uniform(-.42,.42),1])
            roll = r.uniform(-1.35,1.35)
            lside = basis2[:,1]*np.cos(roll)+basis2[:,2]*np.sin(roll)
            blade(leaves,b,t,lside,r.uniform(.055,.105),r.random(),u)
    shoot(np.zeros(3),np.array([1.,0.,.04]),length,.0092,0,1)
    return wood, leaves, np.concatenate(stems)


def combine(a,b):
    m = Mesh()
    for part in (a,b):
        m.add(part.get("pos"),part.get("nrm"),part.get("uv0"),part.get("uv1"),part.get("uv2"),part.tri)
    return m


def make_tree(seed, height, dbh, base, spread, count, relief):
    p = T.Conifer(seed=seed, height=height, dbh=dbh, crown_base=base, crown_radius=spread,
                  taper=.77, flare=.62, flare_h=.62, flutes=5, lean=.022, roots=5, root_len=(.32,1.08),
                  sides=(80 if height>10 else 44,28,12), bark_reps=1, trunk_bones=7, relief=.023)
    rng = np.random.default_rng(seed)
    t = Tree(p, Mesh(), list(PARTS))
    straight, radius, top = T.trunk_curve(p,rng)
    # Slight bends: a slow bow, one elbow where the leader was once broken, small waves (References/world/aspen_summer.png).
    own = np.random.default_rng(seed+5000)
    ph, turn = own.uniform(0,6.28,3), own.uniform(0,6.28,3)
    elbow = own.uniform(.14,.34)*height

    def centre(z):
        q = np.asarray(z,float)
        side = lambda a: np.array([np.cos(a),np.sin(a),0.])
        h = np.clip(q/height,0,1)
        bow = .0135*height*np.sin(np.pi*1.25*h)
        kink = .021*np.maximum(q-elbow,0)*np.exp(-np.maximum(q-elbow,0)/(.16*height))
        wave = .0021*height*(np.sin(q*2.1/height**.5*3+ph[0])-np.sin(ph[0]))*np.clip(q/1.5,0,1)
        return straight(q) + bow[...,None]*side(turn[0]) + kink[...,None]*side(turn[1]) + wave[...,None]*side(turn[2])
    bz = T.trunk(t.base,p,rng,centre,radius,top,relief)
    for i, z in enumerate(bz):
        t.bones.append((f"trunk_{i:02d}", i - 1, centre(z), unit(centre(min(z+.8,height))-centre(z)+[.017,0,0])))
    factor = min(1.,height/11.)

    def attach(pos, axis, parent, size, index):
        twist = rng.uniform(-.72,.72)
        v = basis(axis)
        up = v[:,2]*np.cos(twist)+v[:,1]*np.sin(twist)
        t.node_part.append(index)
        t.node_m.append((basis(axis,up),pos,float(size)))
        t.node_bone.append(parent)

    def form(pos, length, az, pitch, start_r, parent, order, dead=False):
        # A soft elbow leaves the stem, then the main branch grows towards the light.
        n = max(6, int(length/.128)+2)
        q = np.linspace(0,1,n)
        heading = az + q*T.wobble(rng,n,.185,4)
        elev = pitch + .44*np.sin((q-.32)*np.pi*.67) + q*T.wobble(rng,n,.12,3)
        vec = T.direction(heading, elev)
        P = pos + np.vstack((np.zeros((1,3)),np.cumsum((vec[:-1]+vec[1:])*.5*length/(n-1),0)))
        rad = start_r*(1-.96*q)**.91+.0022
        rad[0] *= 1.35
        i = len(t.bones)
        double = order==0 and length>1.45
        t.bones.append((f"limb_{i:03d}_0",parent,P[0],unit(P[n//2]-P[0])))
        if double:
            t.bones.append((f"limb_{i:03d}_1",i,P[n//2],unit(P[-1]-P[n//2])))
        w = T.smooth(q,.32,.61) if double else np.zeros(n)
        bi = np.tile([i,i+int(double)],(n,1))
        weights = (bi,np.stack([1-w,w],1))
        uv = np.stack([P[:,2],np.full(n,3 if dead else 1)],1)
        T.tube(t.base,P,rad,int(np.clip(4+start_r*125,6,14)),uv,bones=weights,v0=rng.random())
        t.limbs.append((P,rad,dead,weights))
        if dead:
            return

        def bone(u):
            return i+int(double and u>.48)

        attach(P[-1],vec[-1],bone(1),rng.uniform(.83,1.12)*factor,1 if order else 0)
        if order==0:
            forks = int(np.clip(length*1.72,2,7))
            for j in range(forks):
                u = .21 + .66*(j+rng.uniform(.25,.78))/forks
                k = max(1,min(n-2,round(u*(n-1))))
                turn = (-1)**j*rng.uniform(.51,1.22)
                size = length*rng.uniform(.25,.51)*(1-.36*u)
                if size>.48*factor:
                    form(P[k],size,heading[k]+turn,rng.uniform(.15,.83),rad[k]*.4,bone(u),order+1)
                else:
                    attach(P[k],T.direction(heading[k]+turn,rng.uniform(.26,.65)),bone(u),rng.uniform(.76,1.10)*factor,2)
        k0 = .48 if order else .57
        nside = min(8,max(1,int((1-k0)*length/(factor*.23))))
        for j in range(nside):
            u = k0+(1-k0)*(j+rng.uniform(.1,.79))/nside
            k = max(1,min(n-2,round(u*(n-1))))
            turn = (-1)**j*rng.uniform(.6,1.33)
            branch = T.direction(heading[k]+turn,rng.uniform(-.43,.57)+elev[k]*.42)
            attach(P[k],branch,bone(u),rng.uniform(.85,1.23)*factor,int(rng.choice([0,1,2,3],p=[.26,.24,.31,.19])))

    bearing = rng.random()*np.pi
    for i in range(count):
        u = (i+rng.uniform(.1,.91))/count
        z = height*(base+(.973-base)*u)
        az = bearing+i*2.39996323+rng.uniform(-.23,.23)
        length = spread*(.41+.75*np.sin(np.pi*np.clip(.125+.87*u,0,1))**.81)*rng.uniform(.74,1.08)
        length = min(length, (height-z)*1.06+.19*factor)
        angle = rng.uniform(.14,.46)+.68*u**2
        k = max(0,int(np.searchsorted(bz,z)-1))
        form(centre(z),length,az,angle,min(.022*length,radius(z)*.46),k,0)
    # Dead side twigs below the crown: short stubs, and a few thin grey ones that reach out.
    for i in range(17 if height>10 else 7):
        z = height*(.085+(base-.06)*(i+rng.random())/(17 if height>10 else 7))
        k = max(0,int(np.searchsorted(bz,z)-1))
        long = rng.uniform(.55,1.55) if i%3==1 else rng.uniform(.06,.34)
        form(centre(z),long*factor,i*2.4+rng.uniform(-.5,.5),rng.uniform(-.12,.40),min(.0065+.0062*long,radius(z)*.27),k,0,dead=True)
    attach(centre(height-.48*factor),unit([.08,.12,1]),len(bz)-1,factor,1)
    return t


def build():
    import textures
    if not (OUT/"T_bark_aspen_M.png").exists():
        textures.make_set(ROOT/"References/textures/bark_aspen.png","bark_aspen",**textures.CFG["bark_aspen"])
    relief = T.Relief(OUT/"T_bark_aspen_M.png")
    nan = {"ShapePreservation":"Voxelize"}
    mats = {"bark":G+"/MI_Bark_Aspen","leaves":G+"/M_AspenFoliage"}
    assets = [dict(type="texture",src="Assets/build/trees/T_bark_aspen_"+s+".png",path=G+"/T_bark_aspen_"+s,kind=k)
              for s,k in (("C","hero"),("N","normal"),("M","masks"))]
    assets += json.loads((ROOT/"Assets/trees/aspen_materials.json").read_text())["assets"]
    for name,args in PARTS.items():
        w,l,_ = twig(*args)
        for suffix, mesh in [("",combine(w,l)),("_bare",w)]:
            k = name+suffix
            faces = T.export_part(mesh,OUT/(k+".dmesh"),"leaves")
            assets.append(dict(type="treepart",src=f"Assets/build/trees/{k}.dmesh",path=G+"/Parts/SKP_"+k,materials=mats,nanite=nan))
            print(k,faces,"triangles")
    for key,*args in VAR:
        t = make_tree(*args,relief)
        k = "aspen_"+key
        for suffix in ("","_bare"):
            name = k+suffix
            parts = [q+suffix for q in t.parts]
            info = T.export_tree(t, OUT/(name+".dmesh"), parts=parts, part_points=1.5)
            item = dict(type="tree",src=f"Assets/build/trees/{name}.dmesh",path=G+"/SK_"+name,materials=mats,nanite=nan,
                        deps=[f"Assets/build/trees/{p}.dmesh" for p in parts],
                        parts={p:G+"/Parts/SKP_"+p for p in parts},wind=dict(trunk=.64,limb=.81,sub=.68))
            if suffix:
                item["skeleton"]=G+"/SK_"+k+"_Skeleton"
            assets.append(item)
            print(name,info)
        if key!="y":
            T.export_part(T.crown_proxy(t,fill=.58),OUT/(k+"_occ.dmesh"),"bark")
            assets.append(dict(type="mesh",src=f"Assets/build/trees/{k}_occ.dmesh",path=G+"/SM_"+k+"_occ",materials=mats,df=.85))
    (ROOT/"Assets/trees/import_aspen.json").write_text(json.dumps(dict(assets=assets),indent=1)+"\n")


if __name__=="__main__":
    build()

