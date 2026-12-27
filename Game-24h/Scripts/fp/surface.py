"""Small triangle query helper used by the hand contact tests."""
import ctypes as c
from pathlib import Path
import numpy as np
import os,subprocess
ROOT=Path(__file__).absolute().parents[2]
SRC=ROOT/'Scripts/fp/surface.cpp'
DIR=ROOT/'Work/fp'
BINARY=DIR/'surface.dll'
def build():
    if BINARY.is_file() and BINARY.stat().st_mtime>SRC.stat().st_mtime:return
    VC=Path("C:/Program Files/Microsoft Visual Studio/18/Community/VC/Tools/MSVC/14.51.36231")
    KIT=Path("C:/Program Files (x86)/Windows Kits/10"); KV="10.0.26100.0"
    env=dict(os.environ,TEMP=str(DIR),TMP=str(DIR),
        INCLUDE=";".join(map(str,[VC/"include",KIT/"Include"/KV/"ucrt",KIT/"Include"/KV/"um",KIT/"Include"/KV/"shared"])),
        LIB=";".join(map(str,[VC/"lib/x64", KIT/"Lib"/KV/"ucrt/x64", KIT/"Lib"/KV/"um/x64"])))
    subprocess.run([VC/'bin/Hostx64/x64/cl.exe','/nologo','/std:c++20','/O2','/fp:precise','/EHsc','/LD',SRC,
                    '/Fo'+str(DIR/'surface.obj'),'/Fe'+str(BINARY),'/link','/IMPLIB:'+str(DIR/'surface.lib')],check=True,cwd=ROOT,env=env)
build()
dll=c.CDLL(str(BINARY)); ptr=c.c_void_p
dll.surface_make.argtypes=[c.c_int,ptr];dll.surface_make.restype=ptr
dll.surface_free.argtypes=[ptr];dll.surface_free.restype=None
dll.surface_gap.argtypes=[ptr,c.c_int,ptr,c.c_float,c.c_int,ptr];dll.surface_gap.restype=None
class Surface:
    def __init__(self,triangles):
        a=np.ascontiguousarray(triangles,np.float32)
        assert a.shape[1:]==(3,3) and np.isfinite(a).all()
        self.node=dll.surface_make(len(a),a.ctypes.data)
        self.lo=a.min(axis=(0,1)); self.hi=a.max(axis=(0,1))
    def __del__(self):
        if getattr(self,"node",None):dll.surface_free(self.node)
    def gap(self,p,limit=25.,verify=1):
        p=np.ascontiguousarray(p,np.float32)
        assert p.ndim==2 and p.shape[1]==3
        out=np.empty((len(p),5),np.float32)
        dll.surface_gap(self.node,len(p),p.ctypes.data,limit,verify,out.ctypes.data)
        return out
if __name__=="__main__":
    import trimesh
    shape=Surface(trimesh.creation.box(extents=[10.,10.,10.]).triangles)
    p=np.random.default_rng(42).uniform(-15,15,(10000,3))
    b=np.abs(p)-5; correct=np.linalg.norm(np.maximum(b,0),axis=1)+np.minimum(b.max(1),0)
    actual=shape.gap(p,verify=2)[:,0]
    print('cube test max error',np.abs(actual-correct).max())
    assert np.abs(actual-correct).max()<2.e-5
