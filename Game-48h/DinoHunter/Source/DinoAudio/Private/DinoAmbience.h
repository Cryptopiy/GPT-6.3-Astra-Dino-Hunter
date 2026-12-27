// Wind, rain, water, birds, insects, frogs, creaking wood: everything that sounds without being asked.
#pragma once

#include "CoreMinimal.h"
#include "Async/Future.h"

class UDinoAudioSubsystem;

struct FDinoAmbience
{
	explicit FDinoAmbience(UDinoAudioSubsystem& InA);
	~FDinoAmbience();
	void Tick(float Dt);
	/** Something frightening: 1 everything stops at once. Birds near the hunter fly up. */
	void OnStartle(float Strength);
	int32 NumSingers() const { return Singers.Num(); }
	/** Tests: only these parts sound (bits: 1 wind, 2 rain, 4 water, 8 life, 16 camp). */
	uint32 Mask = 0xffffffff;
	/** Tests: this bird sings now, at that place. */
	void ForceSinger(const TCHAR* Name, const FVector& Pos, float Seconds);
	void ClearSingers() { Singers.Reset(); }

private:
	struct FEmitter { FVector Pos = FVector::ZeroVector; float Conifer = 0.f, Leaf = 0.f, Grass = 0.f, Open = 1.f, Water = 0.f; bool bInit = false; };
	/** Water surface in a square of 16 m. */
	struct FWaterBin { FVector3f Pos; float River = 0.f, Stream = 0.f, Shore = 0.f; };
	struct FWaterSpot { FVector Pos = FVector::ZeroVector; float Db = -40.f; bool bInit = false; };
	struct FSinger
	{
		int32 Kind = 0;
		FVector Pos = FVector::ZeroVector, Vel = FVector::ZeroVector;
		double Next = 0.0, Leave = 0.0;
		float Nerve = 0.5f, Pitch = 1.f, Volume = 1.f;
		int32 Songs[3] = { 0, 0, 0 };
		int32 LastSong = -1, Left = 1;
		bool bForced = false;
	};

	void UpdateEmitters(float Dt);
	void Wind(float Dt);
	void Rain();
	void Water(float Dt);
	void LifeBeds();
	void Birds(float Dt);
	void Events(float Dt);
	bool FindPerch(int32 Kind, FVector& Out);
	void Spot(FWaterSpot& S, const FVector& P, float Db, float Dt);
	static TArray<FWaterBin> ScanWater();

	UDinoAudioSubsystem& A;
	FRandomStream Rng;
	FEmitter Em[4];
	int32 NextEmitter = 0;
	double NextWater = 0.0, NextSinger = 0.0, NextEvent = 3.0, NextFly = 5.0, NextCreak = 4.0, NextIce = 10.0, NextPtero = 90.0, NextDripCheck = 0.0;
	TFuture<TArray<FWaterBin>> WaterJob;
	TArray<FWaterBin> Bins;
	bool bBins = false;
	FWaterSpot RiverL, RiverR, RiverFar, Stream, Shore;
	FVector WantL = FVector::ZeroVector, WantR = FVector::ZeroVector, WantFar = FVector::ZeroVector, WantStream = FVector::ZeroVector, WantShore = FVector::ZeroVector;
	float DbL = -40.f, DbR = -40.f, DbFar = -40.f, DbStream = -40.f, DbShore = -40.f;
	TArray<FSinger> Singers;
};
