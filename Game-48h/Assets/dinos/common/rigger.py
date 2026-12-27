"""Axial and limb skinning in drawing space. All widths, anchor points and
skeleton extents are measured from one species, independent of world scale.
"""
import numpy as np
from dinokit import rig as K
from dinokit.sdf import evaluate

FRONT = ("scapula","humerus","forearm","hand","finger")
HIND = ("thigh","shin","meta","foot","toe")
SIDES = ((1,"_l"),(-1,"_r"))


def axis_names(prefix,joints):
    return [f"{prefix}_{i:02}" for i in range(1,len(joints))]


class Rig:
    def __init__(self,*,spine,neck,tail,jaw,snout,eye,axis,radius,fore,hind,belly,chest,throat,helpers,digits):
        self.bones = [("root",None,(0,0,0),(1,0,0),"z")]
        self.spine = list(spine)
        self.neck = [spine[-1]]+list(neck)
        self.tail = list(tail)
        self.fore,self.hind,self.digits = fore,hind,digits
        self.jaw,self.snout = jaw,snout
        self.axial = ["pelvis"]+axis_names("spine",spine[1:])
        self.cervical = axis_names("neck",self.neck)
        self.caudal = axis_names("tail",tail)
        self.scale = hind[0][2]
        self.helpers = helpers
        self.vitals = [("throat",throat),("chest",chest),("belly",belly)]
        self.head_radius = radius
        self.chain("root",self.axial,spine)
        self.chain(self.axial[-1],self.cervical,self.neck)
        self.chain("pelvis",self.caudal,self.tail)
        self.chain(self.cervical[-1],["head"],[neck[-1],snout])
        self.chain("head",["jaw"],jaw)
        self.chain("jaw",["tongue"],[.75*np.array(jaw[0])+.25*np.array(jaw[1]),jaw[1]])
        for name,f in (("eye_l",0),("lid_up_l",.32),("lid_lo_l",-.32)):
            self.chain("head",[name],[eye,eye+(np.array(axis)+[0,0,f])*radius*1.6])
        for name,(parent,a,b,_,_) in self.vitals:
            self.chain(parent,[name],[a,b])
        self.chain(self.axial[-1],[n+"_l" for n in FRONT],fore,"xxxzz")
        self.chain("pelvis",[n+"_l" for n in HIND],hind,"xxxzz")
        for name,(parent,a,b,_) in helpers.items():
            self.chain(parent+"_l",["bulge_"+name+"_l"],[a,b],"x")
        for k,(base,par) in enumerate((("digit","hand_l"),("claw","foot_l"))):
            for i,(a,b) in enumerate(digits[k]):
                self.chain(par,[f"{base}_{i+1}_l"],[a,b])

    def chain(self,parent,names,joints,up=None):
        assert len(names)+1==len(joints)
        for k,name in enumerate(names):
            self.bones.append((name,parent,joints[k],joints[k+1],"z" if up is None else up[k]))
            parent = name

    def axial_weights(self,v,sk):
        line = self.tail[::-1] + self.spine + self.neck[1:] + [self.snout]
        names = self.caudal[::-1] + ["pelvis"] + self.axial + self.cervical + ["head"]
        L = np.linalg.norm(np.diff(line,axis=0),axis=1)
        widths = np.clip(np.sqrt(L[:-1]*L[1:])*.71,.051*self.scale,.142*self.scale)
        weights,_,_ = K.chain(v*[1,0,1],np.asarray(line)*[1,0,1],widths)
        w = np.zeros((len(v),len(sk)),np.float32)
        for i,name in enumerate(names):
            w[:,sk.idx[name]] += weights[:,i]
        return w

    def paint(self,tr,sk,v,head_weights,leg_weight):
        w = self.axial_weights(v,sk)
        h,jaw = head_weights(tr,v)
        w *= (1-h)[:,None]
        w[:,sk.idx["head"]] += h*(1-jaw)
        w[:,sk.idx["jaw"]] += h*jaw
        q = v.copy()
        q[:,1] = np.abs(q[:,1])
        for name,(_,a,b,r,amount) in self.vitals:
            center = np.mean([a,b],axis=0)
            g = np.exp(-(((q-center)/r)**2).sum(1))*amount*(1-h)
            w *= 1-g[:,None]
            w[:,sk.idx[name]] += g
        body = evaluate(tr.body,v)
        for leg,(joints,names,base) in enumerate(((self.fore,FRONT,"digit"),(self.hind,HIND,"claw"))):
            joint = np.asarray(joints)
            lengths = np.linalg.norm(np.diff(joint,axis=0),axis=1)
            blend = np.minimum(.144*self.scale,.48*np.sqrt(lengths[:-1]*lengths[1:]))
            C,_,_ = K.chain(q,joint,blend)
            leg_w = leg_weight(tr,leg,q,body)*(1-h)
            w *= (1-leg_w[:,None])
            for s,side in SIDES:
                on = ((v[:,1]>=0) if s==1 else (v[:,1]<0))
                for i,name in enumerate(names):
                    w[on,sk.idx[name+side]] += leg_w[on]*C[on,i]
                if not self.digits[leg]:
                    continue
                near = on & (leg_w>.93) & (v[:,2]<.155*self.scale)
                if not near.any():
                    continue
                pos = q[near]
                dist = []
                for a,b in self.digits[leg]:
                    u = np.asarray(b)-a
                    t = np.clip((pos-a)@u/(u@u),0,1)[:,None]
                    dist.append(np.linalg.norm(pos-(a+u*t),axis=1))
                d = np.stack(dist,axis=1)
                g = np.exp(-(d-d.min(1,keepdims=True))/(.007*self.scale))
                g /= g.sum(1,keepdims=True)
                contact = K.smooth01((.12*self.scale-pos[:,2])/(.068*self.scale))
                contact *= K.smooth01((pos[:,0]-joints[-2][0]+.025*self.scale)/(.066*self.scale))
                w[near] *= (1-contact[:,None])
                for i in range(g.shape[1]):
                    w[near,sk.idx[f"{base}_{i+1}"+side]] += g[:,i]*contact
        for name,(parent,a,b,r) in self.helpers.items():
            g = .48*np.exp(-(((q-np.mean([a,b],axis=0))/r)**2).sum(1))
            for s,side in SIDES:
                par = sk.idx[parent+side]
                t = g*w[:,par]
                w[:,par] -= t
                w[:,sk.idx["bulge_"+name+side]] += t
        w = np.maximum(w,0)
        return w/w.sum(1,keepdims=True),dict(rigid=h)

    def relax(self,tr,sk,v,t,A,W,rigid):
        # Paired rings of eyelids close by turning around the eye centre.
        hold = rigid[:,None]
        x = W.copy()
        typical = np.median(np.linalg.norm(v[t[:,0]]-v[t[:,1]],axis=1))
        count = int(np.clip((.04*self.scale/typical)**2,5,24))
        for _ in range(count):
            x = (1-hold)*(.4*x+.6*(A@x))+hold*W
        e,a,f,u = tr.eye_frame
        r = self.head_radius
        for side,sfx in SIDES:
            q = (v*[1,side,1]-e)/r
            k = np.where((np.linalg.norm(q,axis=1)<2.57)&(q@a>-.5))[0]
            X,Z = q[k]@f,q[k]@u
            d = np.hypot(X/1.43,Z)
            g = K.smooth01((1.55-d)/.73)*K.smooth01((1.69-np.abs(X))/.82)
            x[k] *= (1-g[:,None])
            x[k,sk.idx["lid_up"+sfx]] += (Z>.06)*g
            x[k,sk.idx["lid_lo"+sfx]] += (Z<=.06)*g
        return x/x.sum(1,keepdims=True)
