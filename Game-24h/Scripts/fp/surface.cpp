// Signed gap from the animated glove to the triangles of one rigid part.
// Model space, mm. BVH built once per object, queried in part coordinates.
#include <cstdint>
#include <cmath>
#include <algorithm>
#include <vector>

struct Vec
{
    float x,y,z;
    float operator[](int i) const { return i==0?x:i==1?y:z; }
    Vec operator+(Vec b)const{return {x+b.x,y+b.y,z+b.z};}
    Vec operator-(Vec b)const{return {x-b.x,y-b.y,z-b.z};}
    Vec operator*(float f)const{return {x*f,y*f,z*f};}
    float dot(Vec b)const{return x*b.x+y*b.y+z*b.z;}
    Vec cross(Vec b)const{return {y*b.z-z*b.y,z*b.x-x*b.z,x*b.y-y*b.x};}
    float norm()const{return dot(*this);}
    Vec unit()const{return *this*(1.f/std::sqrt(std::max(1e-18f,norm())));}
};
struct Tri
{
    Vec a,b,c,n,center;
    int index;
    Vec closest(Vec p)const
    {
        Vec e=b-a,f=c-a,d=p-a;
        float u=e.dot(d),v=f.dot(d);
        if(u<=0 && v<=0)return a;
        Vec x=p-b;
        float u2=e.dot(x),v2=f.dot(x);
        if(u2>=0 && v2<=u2)return b;
        float vc=u*v2-u2*v;
        if(vc<=0 && u>=0 && u2<=0)return a+e*(u/std::max(1e-16f,u-u2));
        Vec y=p-c;
        float u3=e.dot(y),v3=f.dot(y);
        if(v3>=0 && u3<=v3)return c;
        float vb=u3*v-u*v3;
        if(vb<=0 && v>=0 && v3<=0)return a+f*(v/std::max(1e-16f,v-v3));
        float va=u2*v3-u3*v2;
        if(va<=0 && v2>=u2 && u3>=v3)
            return b+(c-b)*((v2-u2)/std::max(1e-16f,(v2-u2)+(u3-v3)));
        float w=1.f/std::max(1e-18f,va+vb+vc);
        return a+e*(vb*w)+f*(vc*w);
    }
    int cross_ray(Vec p, Vec ray)const
    {
        Vec e=b-a,f=c-a,h=ray.cross(f);
        float det=e.dot(h);
        if(std::abs(det)<1e-9f)return 0;
        Vec diff=p-a;
        float u=diff.dot(h)/det;
        if(u<0 || u>1)return 0;
        Vec q=diff.cross(e);
        float v=ray.dot(q)/det;
        if(v<0 || u+v>1 || f.dot(q)/det<=1.e-5f)return 0;
        return det<0?1:-1;
    }
};
struct Box
{
    Vec lo={1e20f,1e20f,1e20f},hi={-1e20f,-1e20f,-1e20f};
    void add(Vec p)
    {
        lo={std::min(lo.x,p.x),std::min(lo.y,p.y),std::min(lo.z,p.z)};
        hi={std::max(hi.x,p.x),std::max(hi.y,p.y),std::max(hi.z,p.z)};
    }
    float d2(Vec p)const
    {
        Vec d={std::max(0.f,std::max(lo.x-p.x,p.x-hi.x)),std::max(0.f,std::max(lo.y-p.y,p.y-hi.y)),std::max(0.f,std::max(lo.z-p.z,p.z-hi.z))};
        return d.norm();
    }
    bool ray_hit(Vec p,Vec inv)const
    {
        float a=0,b=1e12f;
        for(int i=0;i<3;i++)
        {
            float x=(lo[i]-p[i])*inv[i],y=(hi[i]-p[i])*inv[i];
            a=std::max(a,std::min(x,y));b=std::min(b,std::max(x,y));
        }
        return a<=b;
    }
};
struct Hit {float d;Vec q={};Vec n={};int id=-1;};
struct Node
{
    Box box;
    int left=-1,right=-1,begin,end;
};
struct Tree
{
    std::vector<Tri> ts;
    std::vector<Node> nodes;
    int build(int begin,int end)
    {
        int i=int(nodes.size());
        Node n; n.begin=begin;n.end=end;
        for(int k=begin;k<end;k++){n.box.add(ts[k].a);n.box.add(ts[k].b);n.box.add(ts[k].c);}
        nodes.push_back(n);
        if(end-begin>7)
        {
            Vec sizes=n.box.hi-n.box.lo;
            int axis=sizes.y>sizes.x?1:0;
            if(sizes.z>sizes[axis])axis=2;
            int mid=(begin+end)/2;
            std::nth_element(ts.begin()+begin,ts.begin()+mid,ts.begin()+end,[axis](const Tri& a,const Tri& b){return a.center[axis]<b.center[axis];});
            int l=build(begin,mid);int r=build(mid,end);
            nodes[i].left=l; nodes[i].right=r;
        }
        return i;
    }
    void query(int i,Vec p,Hit& out)const
    {
        const Node& n=nodes[i];
        if(n.left<0)
        {
            for(int j=n.begin;j<n.end;j++)
            {
                const Tri& t=ts[j];
                Vec q=t.closest(p);
                float d=(q-p).norm();
                if(d<out.d)out={d,q,t.n,t.index};
            }
            return;
        }
        int a=n.left,b=n.right;
        float da=nodes[a].box.d2(p),db=nodes[b].box.d2(p);
        if(da>db){std::swap(a,b);std::swap(da,db);}
        if(da<out.d)query(a,p,out);
        if(db<out.d)query(b,p,out);
    }
    int crossings(int i,Vec p,Vec r,Vec inv)const
    {
        const Node& n=nodes[i];
        if(!n.box.ray_hit(p,inv))return 0;
        if(n.left>=0)return crossings(n.left,p,r,inv)+crossings(n.right,p,r,inv);
        int hit=0;
        for(int j=n.begin;j<n.end;j++)hit+=ts[j].cross_ray(p,r);
        return hit;
    }
    bool inside(Vec p)const
    {
        int k=0;
        const Vec rays[]={{-.21f,.971f,.153f},{.457f,-.864f,.214f},{-.174f,.36f,-.884f}};
        for(auto r:rays)
        {
            k+=crossings(0,p,r,{1/r.x,1/r.y,1/r.z})>0 ? 1 : -1;
            if(std::abs(k)==2)break;
        }
        return k>0;
    }
};
extern "C" __declspec(dllexport) Tree* surface_make(int n,const Vec* tri)
{
    Tree* t=new Tree;
    t->ts.reserve(n);
    for(int i=0;i<n;++i,tri+=3)
    {
        Vec a=tri[0],b=tri[1],c=tri[2],d=(b-a).cross(c-a);
        if(d.norm()>1e-16f)t->ts.push_back(Tri{a,b,c,d.unit(),(a+b+c)*(1.f/3),i});
    }
    t->build(0,int(t->ts.size()));
    return t;
}
extern "C" __declspec(dllexport) void surface_free(Tree* t){delete t;}
extern "C" __declspec(dllexport) void surface_gap(Tree* t,int n,const Vec* p,float limit,int verify,float* out)
{
    for(int i=0;i<n;++i,out+=5)
    {
        const Vec a=p[i];
        Hit h{limit*limit};
        if(t->nodes[0].box.d2(a)<h.d)t->query(0,a,h);
        Vec v=a-h.q;
        float d=std::sqrt(h.d),side=1;
        if(h.id>=0 && t->nodes[0].box.d2(a)==0)
        {
            bool in=v.dot(h.n)<0;
            if(verify && (in || verify>1 || std::abs(v.dot(h.n))<d*.65f))in=t->inside(a);
            if(in)side=-1;
        }
        out[0]=d*side;
        Vec normal=h.id<0?Vec{}:d<1e-6f?h.n:v*(side/d);
        out[1]=normal.x;out[2]=normal.y;out[3]=normal.z;out[4]=float(h.id);
    }
}
