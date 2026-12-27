// Sample cutouts against the skinned mesh during offline grooming.
#include <cstdint>
#include <algorithm>
#include <cmath>
struct V {float x,y,z,u,v,lit,r,g,b;};
extern "C" __declspec(dllexport) void draw(int w, int h, int n, int size, const V* a, const int* ids,
  const uint8_t* tex, float* depth, uint8_t* out){
 for(int i=0;i<n;++i){
  auto& A=a[ids[3*i]];auto& B=a[ids[3*i+1]];auto& C=a[ids[3*i+2]];
  const float bx=B.x-A.x,by=B.y-A.y,cx=C.x-A.x,cy=C.y-A.y;
  const float det=bx*cy-cx*by;
  if(std::abs(det)<1.e-7f)continue;
  const float inv=1.f/det;
  int x0=std::max(0,(int)std::floor(std::min({A.x,B.x,C.x})));
  int y0=std::max(0,(int)std::floor(std::min({A.y,B.y,C.y})));
  int x1=std::min(w,(int)std::ceil(std::max({A.x,B.x,C.x})));
  int y1=std::min(h,(int)std::ceil(std::max({A.y,B.y,C.y})));
  for(int y=y0;y<y1;++y)for(int x=x0;x<x1;++x){
   float px=x+.5f-A.x,py=y+.5f-A.y;
   float b=(px*cy-py*cx)*inv,c=(bx*py-by*px)*inv,l=1.f-b-c;
   if(b<0||c<0||l<0)continue;
   auto f=[&](float V::*m){return A.*m*l+B.*m*b+C.*m*c;};
   int j=y*w+x;
   float z=f(&V::z);
   if(z>depth[j])continue;
   const uint8_t* sample=nullptr;
   if(size>0){
    int sx=std::clamp(int(f(&V::u)*size),0,size-1);
    int sy=std::clamp(int((1.f-f(&V::v))*size),0,size-1);
    sample=tex+4*(sy*size+sx);
    if(sample[3]<96)continue;
   }
   depth[j]=z;
   float light=f(&V::lit);
   auto rgb=[](float v){return uint8_t(std::clamp(v,0.f,255.f));};
   out[3*j]=rgb(light*(sample?sample[0]:f(&V::r)));
   out[3*j+1]=rgb(light*(sample?sample[1]:f(&V::g)));
   out[3*j+2]=rgb(light*(sample?sample[2]:f(&V::b)));
  }
 }
}
