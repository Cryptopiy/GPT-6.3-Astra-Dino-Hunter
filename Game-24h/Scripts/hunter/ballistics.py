"""Reference ballistic solver (same maths as Source/DinoHunter/Hunter/HunterBallistics.cpp) against published tables.
python Scripts/hunter/ballistics.py"""
import numpy as np
G7=np.array([0,.1198,.05,.1197,.1,.1196,.15,.1194,.2,.1193,.25,.1194,.3,.1194,.35,.1194,.4,.1193,.45,.1193,.5,.1194,.55,.1193,.6,.1194,.65,.1197,.7,.1202,.725,.1207,.75,.1215,.775,.1226,.8,.1242,.825,.1266,.85,.1306,.875,.1368,.9,.1464,.925,.166,.95,.2054,.975,.2993,1,.3803,1.025,.4015,1.05,.4043,1.075,.4034,1.1,.4014,1.125,.3987,1.15,.3955,1.2,.3884,1.25,.381,1.3,.3732,1.35,.3657,1.4,.358,1.5,.344,1.55,.3376,1.6,.3315,1.65,.326,1.7,.3209,1.75,.316,1.8,.3117,1.85,.3078,1.9,.3042,1.95,.301,2,.298,2.05,.2951,2.1,.2922,2.15,.2892,2.2,.2864,2.25,.2835,2.3,.2807,2.35,.2779,2.4,.2752,2.45,.2725,2.5,.2697,2.55,.267,2.6,.2643,2.65,.2615,2.7,.2588,2.75,.2561,2.8,.2533,2.85,.2506,2.9,.2479,2.95,.2451,3,.2424]).reshape(-1,2)
G1=np.array([0,.2629,.05,.2558,.1,.2487,.15,.2413,.2,.2344,.25,.2278,.3,.2214,.35,.2155,.4,.2104,.45,.2061,.5,.2032,.55,.202,.6,.2034,.7,.2165,.75,.2313,.8,.2546,.85,.2901,.9,.3415,.95,.4084,1,.4805,1.05,.5427,1.1,.5883,1.15,.6191,1.2,.6393,1.3,.6589,1.4,.6625,1.5,.6573,1.6,.6474,1.7,.6347,1.8,.621,1.9,.6072,2,.5934,2.1,.5804,2.2,.5685,2.3,.5577,2.4,.5481,2.5,.5397,2.6,.5325,2.7,.5264,2.8,.5211,2.9,.5168,3,.5133]).reshape(-1,2)
def fly(v0,bc,tab,ranges,zero,sight,wind=0.,rho=1.225,c=340.3,dt=.0005,elev=0.):
    p=np.array([0.,0.,-sight]);v=v0*np.array([np.cos(elev),0,np.sin(elev)]);w=np.array([0,wind,0.]);t=0;out=[];ranges=list(ranges)
    def acc(v):
        r=v-w;s=np.linalg.norm(r);return -rho*np.pi*s*np.interp(s/c,tab[:,0],tab[:,1])/(8*703.07*bc)*r+np.array([0,0,-9.80665])
    while ranges:
        a=acc(v);vm=v+a*dt/2;am=acc(vm);q=p+vm*dt;v2=v+am*dt
        while ranges and q[0]>=ranges[0]:
            f=(ranges[0]-p[0])/(q[0]-p[0]);r=p+(q-p)*f;out.append((ranges[0],r[2],r[1],np.linalg.norm(v+(v2-v)*f),t+dt*f));ranges.pop(0)
        p,v,t=q,v2,t+dt
    return out
def solve(v0,bc,tab,ranges,zero,sight,wind=0.,**k):
    e=0.
    for _ in range(6): e-=fly(v0,bc,tab,[zero],zero,sight,elev=e,**k)[0][1]/zero
    return e,fly(v0,bc,tab,ranges,zero,sight,wind,elev=e,**k)
if __name__=="__main__":
    yd=.9144;fps=.3048;inch=.0254
    for name,bc in(("Federal 180 TBT G1 .500 (published v 2771 2591 2417 2250 2089; wind 0.6 2.5 5.7 10.5 17.1; drop .500: -2.8 -10.4 -23.2)",.5),("180 SP G1 .439 (published drop 0 -3.1 -11.7 -26.6 -49.1; wind - 2.9 6.7 12.5 20.3)",.439)):
        print(name)
        for r in solve(2960*fps,bc,G1,[100*yd*i for i in range(1,6)],100*yd,1.5*inch,10*.44704)[1]: print("  %3.0f yd drop %6.1f in  wind %5.1f in  v %5.0f fps"%(r[0]/yd,r[1]/inch,r[2]/inch,r[3]/fps))
    e,o=solve(890,.28,G7,[50,100,150,200,250,300,350,400,500],150,.045,4.)
    print("GAME: 890 m/s G7 .28 zero 150 m, elevation %.3f mrad"%(e*1e3))
    for r in o: print("  %3.0f m drop %6.1f cm (%.2f mrad)  drift 4 m/s %5.1f cm  v %4.0f  E %4.0f J  t %.3f"%(r[0],r[1]*100,-r[1]/r[0]*1e3,r[2]*100,r[3],.5*.0117*r[3]**2,r[4]))
