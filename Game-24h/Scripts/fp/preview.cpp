// Small z-buffer renderer for posing the rifle without the engine. View space: x forward, y right, z up, cm.
#include <algorithm>
#include <cmath>
#include <cstring>
#include <vector>
struct V{float x,y,z;};
static V sub(V a,V b){return{a.x-b.x,a.y-b.y,a.z-b.z};}
static float dot(V a,V b){return a.x*b.x+a.y*b.y+a.z*b.z;}
static V nrm(V a){float l=1.f/std::sqrt(std::max(1e-12f,dot(a,a)));return{a.x*l,a.y*l,a.z*l};}
extern "C" __declspec(dllexport) void raster(int nt,const int*T,const V*P,const V*N,const float*UV,const unsigned char*tex,int ts,
    float gloss,float metal,int W,int H,float f,float*Z,unsigned char*out)
{
    const V L=nrm({-.25f,-.75f,.62f});
    struct S{float x,y,w;};
    for(int t=0;t<nt;++t)
    {
        const int*i=T+3*t; const V a=P[i[0]],b=P[i[1]],c=P[i[2]];
        if(a.x<2||b.x<2||c.x<2)continue;
        auto pr=[&](V p){return S{W*.5f+p.y*f/p.x,H*.5f-p.z*f/p.x,1.f/p.x};};
        S A=pr(a),B=pr(b),C=pr(c);
        float ar=(B.x-A.x)*(C.y-A.y)-(B.y-A.y)*(C.x-A.x); if(std::fabs(ar)<1e-9f)continue; ar=1/ar;
        int x0=std::max(0,(int)std::floor(std::min({A.x,B.x,C.x}))),x1=std::min(W-1,(int)std::ceil(std::max({A.x,B.x,C.x})));
        int y0=std::max(0,(int)std::floor(std::min({A.y,B.y,C.y}))),y1=std::min(H-1,(int)std::ceil(std::max({A.y,B.y,C.y})));
        for(int y=y0;y<=y1;++y)for(int x=x0;x<=x1;++x)
        {
            float px=x+.5f,py=y+.5f;
            float u=((C.x-B.x)*(py-B.y)-(C.y-B.y)*(px-B.x))*ar,v=((A.x-C.x)*(py-C.y)-(A.y-C.y)*(px-C.x))*ar,w=1-u-v;
            if(u<0||v<0||w<0)continue;
            float q=u*A.w+v*B.w+w*C.w; int k=y*W+x; if(q<=Z[k])continue; Z[k]=q;
            float d=1/q; u*=A.w*d;v*=B.w*d;w*=C.w*d;
            V n=nrm({N[i[0]].x*u+N[i[1]].x*v+N[i[2]].x*w,N[i[0]].y*u+N[i[1]].y*v+N[i[2]].y*w,N[i[0]].z*u+N[i[1]].z*v+N[i[2]].z*w});
            V e=nrm({-d,-(px-W*.5f)*d/f,(py-H*.5f)*d/f});
            if(dot(n,e)<0)n={-n.x,-n.y,-n.z};
            const float tu=UV[2*i[0]]*u+UV[2*i[1]]*v+UV[2*i[2]]*w,tv=1-(UV[2*i[0]+1]*u+UV[2*i[1]+1]*v+UV[2*i[2]+1]*w);
            const unsigned char*c3=tex+3*(std::clamp((int)(tv*ts),0,ts-1)*ts+std::clamp((int)(tu*ts),0,ts-1));
            V h=nrm({L.x+e.x,L.y+e.y,L.z+e.z});
            float sun=std::max(0.f,dot(n,L)),sky=.5f+.5f*n.z,sp=std::pow(std::max(0.f,dot(n,h)),gloss)*gloss*.02f;
            float refl=std::pow(1-std::max(0.f,dot(n,e)),4.f);
            for(int j=0;j<3;++j)
            {
                float al=std::pow(c3[j]/255.f,2.2f),s=metal>0?al:.04f;
                float o=al*(1-metal*.6f)*(2.3f*sun+1.05f*sky)+s*(sp*2.3f)+refl*(.10f+.2f*sky);
                out[3*k+j]=(unsigned char)(255*std::pow(std::clamp(o/(1+o*.35f),0.f,1.f),1/2.2f));
            }
        }
    }
}
