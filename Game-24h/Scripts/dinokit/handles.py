"""Locate short non-contractible loops in a closed triangular surface.
A primal tree of shortest paths and a complementary dual tree leave
two edges per handle. Used to diagnose touching details before UVs."""
import sys
import numpy as np
from scipy import sparse
from scipy.sparse.csgraph import dijkstra,minimum_spanning_tree

def loops(P,T,near=(0.,0.,2.)):
    E=np.sort(T[:,[[0,1],[1,2],[2,0]]].reshape(-1,2),1).astype(np.int64)
    keys,idx,count=np.unique(E[:,0]*len(P)+E[:,1],return_inverse=True,return_counts=True)
    chi=len(P)-len(keys)+len(T)
    print("Euler",chi,"bad edges",sum(count!=2))
    if chi==2 or np.any(count!=2):return
    F=(np.argsort(idx,kind="stable")//3).reshape(-1,2)
    a,b=np.divmod(keys,len(P))
    ls=np.linalg.norm(P[a]-P[b],axis=1)+1.e-6
    r=np.argmin(np.sum((P-near)**2,axis=1))
    D,p=dijkstra(sparse.csr_matrix((ls,(a,b)),shape=(len(P),len(P))),directed=False,indices=r,return_predecessors=True)
    free=(p[a]!=b)&(p[b]!=a)
    q=np.flatnonzero(free)
    iy=np.argsort(np.argsort(-(D[a[q]]+D[b[q]]+ls[q])))+1
    dual=sparse.csr_matrix((iy,F[q].T),shape=(len(T),len(T)))
    tree=minimum_spanning_tree(dual)
    free[q[np.argsort(iy)[tree.data.astype(int)-1]]]=False
    def path(i):
        result=[]
        while i>=0:
            result.append(i); i=p[i]
        return result[::-1]
    for i in np.flatnonzero(free):
        s,t=path(a[i]),path(b[i])
        j=0
        while j+1<min(len(s),len(t)) and s[j+1]==t[j+1]:j+=1
        yield np.array(s[j:]+t[j+1:][::-1],int)

if __name__=="__main__":
    d=np.load("Work/dinos/"+sys.argv[1]+"/"+(sys.argv[2] if len(sys.argv)>2 else "base")+".npz")
    P,T=d["P"],d["T"]
    for v in loops(P,T):
        u=P[v]; print(len(v),np.round((u[0]+u[-1])*.5,3),np.round(u.mean(0),3),np.round(np.ptp(u,axis=0),3),d["names"][d["L"][v[0]]])

