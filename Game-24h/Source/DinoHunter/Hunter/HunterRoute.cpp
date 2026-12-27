#include "Hunter/HunterRoute.h"
#include "Hunter/HunterEnv.h"
#include "World/WorldMap.h"
#include "Foliage/DinoForest.h"
#include <queue>

namespace hunter_route
{
constexpr int Side = 48, N = Side * 2 + 1;
constexpr float Pitch = 115.f, MaxDepth = 111.f;
struct FCell
{
    float Alt=0, Depth=0, Cost=1.e20f, Slope=0, Obstacle=0, Leaf=0;
    int32 Prev=INDEX_NONE;
    bool bSampled=false, bClosed=false;
};
struct FOpen
{
    float Rank;
    int32 I;
    bool operator<(const FOpen& R) const { return Rank!=R.Rank ? Rank>R.Rank : I>R.I; }
};
}

void FHunterRoute::Plan(const UWorld* W, const FVector& Start, const FVector& End, bool bStalled)
{
    using namespace hunter_route;
    Nodes.Reset(); NextNode=0; Destination=End; RetryIn=1.6f;
    UWorldMapSubsystem* Map = UWorldMapSubsystem::Get();
    if (!W || !Map || !Map->IsLoaded()) return;
    const FVector2D Origin(Start), Delta=FVector2D(End)-Origin;
    const float Distance=Delta.Size();
    if (Distance<180.f) return;
    const FVector2D Forward=Delta.GetSafeNormal();
    const float Range=FMath::Min(3900.f,Distance);
    const FVector2D Target=Origin+Forward*Range;
    // At most a few dozen cheap map queries on a walk through open, dry forest.
    const ADinoForest* Forest=ADinoForest::Get(W);
    if (Forest && !Forest->IsLoaded()) Forest=nullptr;
    bool Critical=bStalled;
    float Z=Map->HeightAt(Origin);
    for(float D=65.f;D<Range+65.f && !Critical;D+=95.f)
    {
        const FVector2D Q=Origin+Forward*D;
        const float Next=Map->HeightAt(Q);
        Critical=FMath::Abs(Next-Z)>49.f || Map->WaterAt(Q).Depth>22.f;
        if (!Critical && Forest)
        {
            FDinoTrunk Hit;
            // Shoulder room along the straight path, including horizontal logs.
            Critical=Forest->FirstTrunkHit(FVector(Q-Forward*95.,Z+72), FVector(Q,Next+72), Hit, 62.f);
            // Leaves at the height of the eyes: nobody walks with a bush in the face when there is room beside it.
            const FVector2D Aside(-Forward.Y*70., Forward.X*70.);
            if (!Critical) Critical=Forest->CoverAlong(FVector(Q-Forward*95.-Aside,Z+148), FVector(Q+Aside,Next+148))>.10f
                || Forest->CoverAlong(FVector(Q-Forward*95.+Aside,Z+148), FVector(Q-Aside,Next+148))>.10f;
        }
        Z=Next;
    }
    if (!Critical) return;

    TArray<FCell> Cells;
    Cells.SetNum(N*N);
    const int32 First=Side*N+Side;
    auto Pos=[&](int32 I) { return Origin+FVector2D(I/N-Side,I%N-Side)*Pitch; };
    auto Sample=[&](int32 I)->FCell&
    {
        FCell& C=Cells[I];
        if (!C.bSampled)
        {
            C.bSampled=true;
            const FVector2D Q=Pos(I);
            C.Alt=Map->HeightAt(Q);
            float L=0.f,H=0.f; FVector Flow;
            if (FHunterEnv::Water(W,FVector(Q,C.Alt),L,H,Flow))
                C.Depth=FMath::Max(H*100.f,L-C.Alt);
            // Diagonal steps across a steep bank are still unwalkable if the
            // maximum gradient at the feet exceeds the movement component limit.
            const float X=Map->HeightAt(Q+FVector2D(50,0))-Map->HeightAt(Q-FVector2D(50,0));
            const float Y=Map->HeightAt(Q+FVector2D(0,50))-Map->HeightAt(Q-FVector2D(0,50));
            C.Slope=FMath::Sqrt(X*X+Y*Y)/100.f;
            if (Forest)
            {
                // Bushes, saplings, low branches as soft obstacles with 1.2 m of room round the lens.
                const FVector E(Q,C.Alt+148.);
                const float Eye=Forest->CoverAlong(E-FVector(85,85,0),E+FVector(85,85,0))+Forest->CoverAlong(E-FVector(85,-85,0),E+FVector(85,-85,0));
                const float Chest=Forest->CoverAlong(E-FVector(60,0,50),E+FVector(60,0,-50));
                C.Leaf=FMath::Min(6.5f,2.6f*Eye+1.1f*Chest);
            }
        }
        return C;
    };
    if (Forest)
    {
        // Rasterise the actual trunk, rock and fallen log capsules once per plan.
        // Clipping the axis to its bottom two metres avoids blocking space below
        // a leaning canopy. Islands of low brush remain walkable.
        TArray<FDinoTrunk> Near;
        Forest->TrunksInRadius(Start,Range+1400.f,Near,5.f);
        for (const FDinoTrunk& Trunk:Near)
        {
            FVector A=Trunk.Base, B=Trunk.Top;
            if (B.Z<A.Z) Swap(A,B);
            if (B.Z-A.Z>220.+Trunk.Radius)
                B=A+(B-A)*((220.+Trunk.Radius)/(B.Z-A.Z));
            const FVector Offset(Origin,0.);
            A-=Offset; B-=Offset;
            const double Low=A.Z-Trunk.Radius, High=B.Z+Trunk.Radius;
            A.Z=B.Z=0.;
            const double Pad=Trunk.Radius+154.;
            auto Id=[](double D){ return FMath::Clamp(Side+FMath::RoundToInt(D/Pitch),0,N-1); };
            const int X0=Id(FMath::Min(A.X,B.X)-Pad), X1=Id(FMath::Max(A.X,B.X)+Pad);
            const int Y0=Id(FMath::Min(A.Y,B.Y)-Pad), Y1=Id(FMath::Max(A.Y,B.Y)+Pad);
            for (int X=X0;X<=X1;++X) for (int Y=Y0;Y<=Y1;++Y)
            {
                const FVector Q((X-Side)*Pitch,(Y-Side)*Pitch,0.);
                const float Gap=float(FMath::PointDistToSegment(Q,A,B))-Trunk.Radius;
                if (Gap>154.f) continue;
                FCell& C=Sample(X*N+Y);
                if (High<C.Alt+22.f || Low>C.Alt+177.f) continue;
                const float Penalty=Gap<55.f ? 70.f : 3.8f*FMath::Square((154.f-Gap)/99.f);
                C.Obstacle=FMath::Max(C.Obstacle,Penalty);
            }
        }
    }
    auto Heuristic=[&](int32 I){return float((Target-Pos(I)).Size()/Pitch);};
    std::priority_queue<FOpen> Queue;
    Sample(First).Cost=0; Queue.push({Heuristic(First),First});
    int32 Best=First;
    float BestLeft=Heuristic(First);
    while (!Queue.empty())
    {
        const int32 K=Queue.top().I; Queue.pop();
        FCell& A=Cells[K];
        if (A.bClosed) continue;
        A.bClosed=true;
        const float Left=Heuristic(K);
        if (Left<BestLeft) { Best=K; BestLeft=Left; }
        if (Left<.74f) break;
        for(int X=-1;X<=1;++X) for(int Y=-1;Y<=1;++Y)
        {
            if ((!X && !Y) || K/N+X<0 || K/N+X>=N || K%N+Y<0 || K%N+Y>=N) continue;
            const int32 I=K+X*N+Y;
            if (Cells[I].bClosed) continue;
            FCell& B=Sample(I);
            const float Step=X*Y!=0 ? 1.414214f : 1.f;
            const float Rise=(B.Alt-A.Alt)/(Pitch*Step);
            if (B.Depth>MaxDepth && B.Depth>=A.Depth) continue;
            if (B.Slope>.87f && B.Slope>=A.Slope) continue;
            if ((Rise>.82f || Rise<-.96f) && B.Slope>=A.Slope) continue;
            const float SlopeCost=2.f*B.Slope*B.Slope + 4.f*FMath::Max(0.f,B.Slope-.53f);
            const float WaterCost=B.Depth<5.f?0.f:.16f+1.4f*FMath::Square(B.Depth*.01f);
            const float Nudge=bStalled && K==First && FVector2D::DotProduct(Pos(I)-Origin,Forward)>65.f ? 7.f : 0.f;
            const float Cost=A.Cost + Step*(1.f+SlopeCost+WaterCost+B.Obstacle+B.Leaf)+Nudge;
            if (Cost>=B.Cost) continue;
            B.Cost=Cost; B.Prev=K; Queue.push({Cost+Heuristic(I),I});
        }
    }
    for (int32 I=Best; I!=First && I!=INDEX_NONE; I=Cells[I].Prev)
        Nodes.Add(FVector(Pos(I),Cells[I].Alt));
    for (int i=0;i<Nodes.Num()/2;++i) Nodes.Swap(i,Nodes.Num()-1-i);
    RetryIn=Nodes.Num()?5.5f:1.6f;
}

bool FHunterRoute::AimFor(const UWorld* W,const FVector& Me,const FVector& End,float Dt,FVector& Next)
{
    RetryIn-=Dt; ProgressTime+=Dt;
    if (ProgressTime>1.45f)
    {
        if (FVector::Dist2D(Anchor,Me)<68.f) StallTime+=ProgressTime;
        else StallTime=0;
        Anchor=Me; ProgressTime=0;
    }
    if (RetryIn<=0 || FVector::Dist2D(End,Destination)>390 || StallTime>1.45f)
    {
        Plan(W,Me,End,StallTime>1.45f);
        StallTime=0;
    }
    // Keyboard steering can pass slightly beside a node. Once the walker
    // has reached the next segment, turning back to an old node creates
    // a loop around a rock or on a shallow bank.
    if (Nodes.IsValidIndex(NextNode))
    {
        float Best=FVector::Dist2D(Me,Nodes[NextNode]);
        int32 Closest=NextNode;
        for (int32 J=NextNode+1; J<Nodes.Num() && J<=NextNode+4; ++J)
        {
            const float Dist=FVector::Dist2D(Me,Nodes[J]);
            if (Dist+32.f<Best && Dist<185.f) { Best=Dist; Closest=J; }
        }
        NextNode=Closest;
        if (Best>330.f) { RetryIn=0; return false; }
    }
    while (NextNode<Nodes.Num() && FVector::Dist2D(Me,Nodes[NextNode])<111.f) ++NextNode;
    if (!Nodes.IsValidIndex(NextNode)) { if (!Nodes.IsEmpty()) RetryIn=0; return false; }
    Next=Nodes[NextNode];
    if (NextNode+1<Nodes.Num() && FVector::Dist2D(Me,Next)<170.f)
        Next=FMath::Lerp(Next,Nodes[NextNode+1],.36f);
    return true;
}
