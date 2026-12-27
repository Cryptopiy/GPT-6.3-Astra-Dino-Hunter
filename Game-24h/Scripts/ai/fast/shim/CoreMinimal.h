#pragma once
// A small stand-in for the parts of Unreal that Source/DinoHunter/AI uses, so the minds compile in seconds as a console program and
// run without an editor. Only for the fast simulation (Scripts/ai/fast.py), never included by the game.
#include <algorithm>
#include <cctype>
#include <chrono>
#include <cmath>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <functional>
#include <map>
#include <memory>
#include <string>
#include <thread>
#include <type_traits>
#include <typeindex>
#include <vector>

using int8 = int8_t; using uint8 = uint8_t; using int16 = int16_t; using uint16 = uint16_t; using int32 = int32_t; using uint32 = uint32_t; using int64 = int64_t; using uint64 = uint64_t; using TCHAR = char;
#define TEXT(x) x
#define DINOHUNTER_API
#define FORCEINLINE inline
#define UENUM(...)
#define USTRUCT(...)
#define UCLASS(...)
#define UPROPERTY(...)
#define UFUNCTION(...)
#define UMETA(...)
#define ENABLE_DRAW_DEBUG 0
#define PI 3.14159265358979f
struct FFieldStub {}; struct FStructStub { const FFieldStub* FindPropertyByName(const class FName&) const { static FFieldStub F; return &F; } };
struct UClass {};
#define GENERATED_BODY() public: static UClass* StaticClass() { static UClass C; return &C; } static FStructStub* StaticStruct() { static FStructStub S; return &S; }
template<class T> constexpr std::remove_reference_t<T>&& MoveTemp(T&& V) noexcept { return static_cast<std::remove_reference_t<T>&&>(V); }

// ---------------------------------------------------------------- numbers
template<class A, class B> struct TMixCheck { static_assert(std::is_floating_point_v<A> == std::is_floating_point_v<B>, "int and float mixed"); using T = std::common_type_t<A, B>; };
struct FVector2D;
struct FMath
{
	template<class A, class B> static constexpr auto Max(A a, B b) { using T = typename TMixCheck<A, B>::T; return T(a) > T(b) ? T(a) : T(b); }
	template<class A, class B> static constexpr auto Min(A a, B b) { using T = typename TMixCheck<A, B>::T; return T(a) < T(b) ? T(a) : T(b); }
	template<class T> static T Abs(T a) { return a < T(0) ? -a : a; }
	template<class T> static T Square(T a) { return a * a; }
	template<class X, class A, class B> static constexpr auto Clamp(X x, A a, B b) { return Max(a, Min(x, b)); }
	template<class A, class B, class C> static auto Lerp(const A& a, const B& b, const C& t) { if constexpr (std::is_arithmetic_v<A>) { using T = std::common_type_t<A, B>; return T(a + t * (b - a)); } else return A(a + (b - a) * t); }
	template<class T> static T Sqrt(T a) { return std::sqrt(a); }
	static int64 FloorToInt64(double a) { return int64(std::floor(a)); }
	template<class T> static T Exp(T a) { return std::exp(a); }
	template<class T> static T Sin(T a) { return std::sin(a); }
	template<class T> static T Cos(T a) { return std::cos(a); }
	template<class T> static T Atan(T a) { return std::atan(a); }
	template<class T> static T Acos(T a) { return std::acos(a); }
	template<class A, class B> static auto Atan2(A a, B b) { return std::atan2(a, b); }
	template<class A, class B> static auto Pow(A a, B b) { using T = std::common_type_t<A, B>; return T(std::pow(T(a), T(b))); }
	template<class T> static T Loge(T a) { return std::log(a); }
	template<class T> static T Log2(T a) { return std::log2(a); }
	static float LogX(float B, float V) { return std::log(V) / std::log(B); }
	static double LogX(double B, double V) { return std::log(V) / std::log(B); }
	template<class A, class B> static auto Fmod(A a, B b) { using T = std::common_type_t<A, B>; return T(std::fmod(T(a), T(b))); }
	template<class T> static T RadiansToDegrees(T a) { return a * T(180.0 / 3.14159265358979323846); }
	template<class T> static T DegreesToRadians(T a) { return a * T(3.14159265358979323846 / 180.0); }
	template<class T> static int32 FloorToInt32(T a) { return int32(std::floor(a)); }
	template<class T> static int32 CeilToInt32(T a) { return int32(std::ceil(a)); }
	template<class T> static int32 RoundToInt32(T a) { return int32(std::floor(a + T(0.5))); }
	static float FloorToFloat(float a) { return std::floor(a); }
	static float Frac(float a) { return a - std::floor(a); }
	static float SmoothStep(float A, float B, float X) { if (X < A) return 0; if (X >= B) return 1; const float F = (X - A) / (B - A); return F * F * (3 - 2 * F); }
	static float FindDeltaAngleDegrees(float A, float B) { float D = std::fmod(B - A, 360.f); if (D > 180) D -= 360; else if (D < -180) D += 360; return D; }
	static float FInterpTo(float C, float T, float Dt, float S) { if (S <= 0) return T; const float D = T - C; if (D * D < 1e-8f) return T; return C + D * Clamp(Dt * S, 0.f, 1.f); }
	static float PerlinNoise1D(float X); static float PerlinNoise2D(const FVector2D& L);
};
inline uint32 GetTypeHash(int32 A) { return uint32(A); }
inline uint32 HashCombineFast(uint32 A, uint32 B) { return A ^ (B + 0x9e3779b9u + (A << 6) + (A >> 2)); }
struct FCrc { static uint32 StrCrc32(const TCHAR* S) { uint32 H = ~0u; while (*S) { uint32 Ch = uint8(*S++); for (int i = 0; i < 4; ++i) { uint32 X = (H ^ Ch) & 0xFF; for (int k = 0; k < 8; ++k) X = (X >> 1) ^ (0xEDB88320u & (0u - (X & 1))); H = (H >> 8) ^ X; Ch >>= 8; } } return ~H; } };   // as the engine: the same seed gives the same streams
struct FMemory { template<class T, size_t N> static void Memzero(T (&A)[N]) { std::memset(A, 0, sizeof(A)); } };

struct FVector;
struct FVector2D
{
	double X = 0, Y = 0; constexpr FVector2D() {} constexpr FVector2D(double x, double y) : X(x), Y(y) {} explicit FVector2D(const FVector& V);
	static const FVector2D ZeroVector;
	FVector2D operator+(const FVector2D& B) const { return { X + B.X, Y + B.Y }; } FVector2D operator-(const FVector2D& B) const { return { X - B.X, Y - B.Y }; } FVector2D operator-() const { return { -X, -Y }; }
	FVector2D operator*(double S) const { return { X * S, Y * S }; } FVector2D operator/(double S) const { return { X / S, Y / S }; } FVector2D& operator+=(const FVector2D& B) { X += B.X; Y += B.Y; return *this; } FVector2D& operator*=(double S) { X *= S; Y *= S; return *this; }
	double SizeSquared() const { return X * X + Y * Y; } double Size() const { return std::sqrt(SizeSquared()); }
	FVector2D GetSafeNormal(double Tol = 1e-8) const { const double S = SizeSquared(); if (S < Tol) return {}; const double I = 1 / std::sqrt(S); return { X * I, Y * I }; }
	FVector2D GetRotated(double Deg) const { const double A = Deg * 3.14159265358979323846 / 180, C = std::cos(A), S = std::sin(A); return { C * X - S * Y, S * X + C * Y }; }
	bool IsZero() const { return X == 0 && Y == 0; } bool IsNearlyZero(double T = 1e-4) const { return std::abs(X) <= T && std::abs(Y) <= T; }
	FVector2D GetClampedToMaxSize(double M) const { const double S = Size(); return S > M ? *this * (M / S) : *this; }
	static double Distance(const FVector2D& A, const FVector2D& B) { return (A - B).Size(); } static double DistSquared(const FVector2D& A, const FVector2D& B) { return (A - B).SizeSquared(); }
	static double DotProduct(const FVector2D& A, const FVector2D& B) { return A.X * B.X + A.Y * B.Y; } static double CrossProduct(const FVector2D& A, const FVector2D& B) { return A.X * B.Y - A.Y * B.X; }
};
inline const FVector2D FVector2D::ZeroVector{};
struct FVector
{
	double X = 0, Y = 0, Z = 0; constexpr FVector() {} constexpr FVector(double x, double y, double z) : X(x), Y(y), Z(z) {} FVector(const FVector2D& V, double z) : X(V.X), Y(V.Y), Z(z) {}
	static const FVector ZeroVector, UpVector, ForwardVector;
	FVector operator+(const FVector& B) const { return { X + B.X, Y + B.Y, Z + B.Z }; } FVector operator-(const FVector& B) const { return { X - B.X, Y - B.Y, Z - B.Z }; } FVector operator*(double S) const { return { X * S, Y * S, Z * S }; } FVector operator/(double S) const { return { X / S, Y / S, Z / S }; }
	FVector& operator+=(const FVector& B) { X += B.X; Y += B.Y; Z += B.Z; return *this; }
	double Size() const { return std::sqrt(X * X + Y * Y + Z * Z); } double Size2D() const { return std::sqrt(X * X + Y * Y); }
	FVector GetSafeNormal() const { const double S = Size(); return S < 1e-4 ? FVector() : *this / S; } FVector GetSafeNormal2D() const { const double S = Size2D(); return S < 1e-4 ? FVector() : FVector(X / S, Y / S, 0); }
	static double Dist(const FVector& A, const FVector& B) { return (A - B).Size(); } static double Dist2D(const FVector& A, const FVector& B) { return (A - B).Size2D(); } static double DistSquared(const FVector& A, const FVector& B) { const double S = Dist(A, B); return S * S; }
	static double DistSquared2D(const FVector& A, const FVector& B) { const double x = A.X - B.X, y = A.Y - B.Y; return x * x + y * y; } static double DotProduct(const FVector& A, const FVector& B) { return A.X * B.X + A.Y * B.Y + A.Z * B.Z; } static FVector CrossProduct(const FVector& A, const FVector& B) { return { A.Y * B.Z - A.Z * B.Y, A.Z * B.X - A.X * B.Z, A.X * B.Y - A.Y * B.X }; }
};
inline const FVector FVector::ZeroVector{}; inline const FVector FVector::UpVector{ 0, 0, 1 }; inline const FVector FVector::ForwardVector{ 1, 0, 0 };
inline FVector operator*(double S, const FVector& V) { return V * S; }
inline FVector2D::FVector2D(const FVector& V) : X(V.X), Y(V.Y) {}
struct FRotator { double Pitch = 0, Yaw = 0, Roll = 0; FRotator() {} FRotator(double P, double Y, double R) : Pitch(P), Yaw(Y), Roll(R) {} static double NormalizeAxis(double A) { A = std::fmod(A, 360.0); if (A < 0) A += 360; if (A > 180) A -= 360; return A; } static const FRotator ZeroRotator; };
inline const FRotator FRotator::ZeroRotator{};
struct FTransform {};
struct FColor { uint8 R, G, B, A = 255; FColor(uint8 r = 0, uint8 g = 0, uint8 b = 0, uint8 a = 255) : R(r), G(g), B(b), A(a) {} };

namespace ShimNoise { inline const int32* Perm() { static int32 P[512]; static bool b = [] { for (int i = 0; i < 256; ++i) P[i] = i; uint32 s = 12345; for (int i = 255; i > 0; --i) { s = s * 196314165u + 907633515u; std::swap(P[i], P[(s >> 8) % uint32(i + 1)]); } for (int i = 0; i < 256; ++i) P[256 + i] = P[i]; return true; }(); (void)b; return P; }
	inline float Fade(float x) { return x * x * x * (x * (x * 6 - 15) + 10); } inline float G2(int32 h, float x, float y) { switch (h & 7) { case 0: return x; case 1: return x + y; case 2: return y; case 3: return -x + y; case 4: return -x; case 5: return -x - y; case 6: return -y; default: return x - y; } } }
inline float FMath::PerlinNoise1D(float X) { const int32* P = ShimNoise::Perm(); const float F = std::floor(X); const int32 I = int32(F) & 255; X -= F; auto G = [](int32 H, float x) { H &= 15; return (H < 8 ? -(8 - H) / 8.f : (H - 7) / 8.f) * x; }; return 2 * Lerp(G(P[I], X), G(P[I + 1], X - 1), ShimNoise::Fade(X)); }
inline float FMath::PerlinNoise2D(const FVector2D& L) { const int32* P = ShimNoise::Perm(); float x = float(L.X), y = float(L.Y); const float fx = std::floor(x), fy = std::floor(y); const int32 I = int32(fx) & 255, J = int32(fy) & 255; x -= fx; y -= fy; const int32 A = P[I] + J, B = P[I + 1] + J; const float u = ShimNoise::Fade(x), v = ShimNoise::Fade(y); return Lerp(Lerp(ShimNoise::G2(P[A], x, y), ShimNoise::G2(P[B], x - 1, y), u), Lerp(ShimNoise::G2(P[A + 1], x, y - 1), ShimNoise::G2(P[B + 1], x - 1, y - 1), u), v); }

struct FRandomStream
{
	mutable uint32 Seed = 0; FRandomStream(int32 S = 0) : Seed(uint32(S)) {}
	float FRand() const { Seed = Seed * 196314165u + 907633515u; uint32 B = 0x3F800000u | (Seed >> 9); float F; std::memcpy(&F, &B, 4); return F - 1.f; }
	double FRandRange(double A, double B) const { return A + (B - A) * FRand(); } float FRandRange(float A, float B) const { return A + (B - A) * FRand(); } float FRandRange(int A, int B) const { return FRandRange(float(A), float(B)); }
	int32 RandHelper(int32 A) const { return A > 0 ? int32(FRand() * float(A)) : 0; } int32 RandRange(int32 A, int32 B) const { return A + RandHelper(B - A + 1); }
};

// ---------------------------------------------------------------- containers
enum class EAllowShrinking { No, Yes }; template<int N> struct TInlineAllocator {}; struct FDefaultAlloc {};
template<class T, class Alloc = FDefaultAlloc> class TArray
{
public:
	std::vector<std::conditional_t<std::is_same_v<T, bool>, uint8, T>> V; TArray() {} TArray(std::initializer_list<T> L) : V(L) {}
	int32 Num() const { return int32(V.size()); } bool IsValidIndex(int32 I) const { return I >= 0 && I < Num(); } T* GetData() { return V.data(); } const T* GetData() const { return V.data(); }
	T& operator[](int32 I) { Check(I); return V[size_t(I)]; } const T& operator[](int32 I) const { Check(I); return V[size_t(I)]; }
	void Check(int32 I) const { if (!IsValidIndex(I)) { std::fprintf(stderr, "array index %d of %d\n", I, Num()); std::abort(); } }
	int32 Add(const T& X) { V.push_back(X); return Num() - 1; } int32 Add(T&& X) { V.push_back(std::move(X)); return Num() - 1; } int32 AddDefaulted() { V.emplace_back(); return Num() - 1; } T& AddDefaulted_GetRef() { V.emplace_back(); return V.back(); }
	void Append(const T* D, int32 N) { V.insert(V.end(), D, D + N); } void Reset(int32 = 0) { V.clear(); } void Empty() { V.clear(); } void Reserve(int32 N) { V.reserve(size_t(N)); }
	void SetNum(int32 N) { V.resize(size_t(N)); } void SetNumUninitialized(int32 N) { V.resize(size_t(N)); } void SetNumZeroed(int32 N) { V.assign(size_t(N), T{}); } void Init(const T& X, int32 N) { V.assign(size_t(N), X); }
	void RemoveAt(int32 I, int32 N = 1) { Check(I); V.erase(V.begin() + I, V.begin() + I + N); } void RemoveAtSwap(int32 I, EAllowShrinking = EAllowShrinking::No) { Check(I); if (I != Num() - 1) V[size_t(I)] = std::move(V.back()); V.pop_back(); }
	template<class F> int32 RemoveAll(F&& f) { const int32 N = Num(); V.erase(std::remove_if(V.begin(), V.end(), f), V.end()); return N - Num(); }
	T Pop(EAllowShrinking = EAllowShrinking::No) { T X = std::move(V.back()); V.pop_back(); return X; } T& Last() { return V.back(); } const T& Last() const { return V.back(); } bool IsEmpty() const { return V.empty(); }
	template<class F> T* FindByPredicate(F&& f) { for (auto& X : V) if (f(X)) return &X; return nullptr; } template<class F> const T* FindByPredicate(F&& f) const { for (auto& X : V) if (f(X)) return &X; return nullptr; }
	template<class F> bool ContainsByPredicate(F&& f) const { return FindByPredicate(f) != nullptr; } template<class F> int32 IndexOfByPredicate(F&& f) const { for (int32 i = 0; i < Num(); ++i) if (f(V[size_t(i)])) return i; return -1; }
	void HeapPush(const T& X) { V.push_back(X); std::push_heap(V.begin(), V.end(), [](const T& A, const T& B) { return B < A; }); } void HeapPop(T& X, EAllowShrinking = EAllowShrinking::No) { std::pop_heap(V.begin(), V.end(), [](const T& A, const T& B) { return B < A; }); X = V.back(); V.pop_back(); }
	auto begin() { return V.begin(); } auto end() { return V.end(); } auto begin() const { return V.begin(); } auto end() const { return V.end(); }
};
namespace Algo { template<class C> void Reverse(C& A) { std::reverse(A.V.begin(), A.V.end()); } }
template<class A = FDefaultAlloc> struct TBitArray { std::vector<uint8> V; TBitArray(bool b = false, int32 N = 0) : V(size_t(N), b) {} void Init(bool b, int32 N) { V.assign(size_t(N), b); } uint8& operator[](int32 I) { return V[size_t(I)]; } bool operator[](int32 I) const { return V[size_t(I)] != 0; } };
template<class A = FDefaultAlloc> struct TConstSetBitIterator { const TBitArray<>& B; int32 I = -1; TConstSetBitIterator(const TBitArray<>& b) : B(b) { ++*this; } TConstSetBitIterator& operator++() { do ++I; while (I < int32(B.V.size()) && !B.V[size_t(I)]); return *this; } explicit operator bool() const { return I < int32(B.V.size()); } int32 GetIndex() const { return I; } };

class FString
{
public:
	std::string S; FString() {} FString(const char* c) : S(c ? c : "") {} FString(const std::string& s) : S(s) {}
	const char* operator*() const { return S.c_str(); } bool IsEmpty() const { return S.empty(); } int32 Len() const { return int32(S.size()); } void Reserve(int32 N) { S.reserve(size_t(N)); }
	FString& operator+=(const FString& B) { S += B.S; return *this; } friend FString operator+(const FString& A, const FString& B) { return FString(A.S + B.S); } friend FString operator+(const char* A, const FString& B) { return FString(A + B.S); } friend FString operator/(const FString& A, const FString& B) { return FString(A.S + "/" + B.S); }
	bool operator==(const FString& B) const { return Same(S, B.S); } bool operator==(const char* B) const { return Same(S, B); } bool Equals(const FString& B, int = 0) const { return Same(S, B.S); }
	static bool Same(const std::string& A, const std::string& B) { return A.size() == B.size() && std::equal(A.begin(), A.end(), B.begin(), [](char a, char b) { return std::tolower(uint8(a)) == std::tolower(uint8(b)); }); }
	bool StartsWith(const FString& B) const { return S.rfind(B.S, 0) == 0; } FString Replace(const char* A, const char* B) const { std::string R = S; size_t p = 0, n = std::strlen(A); while ((p = R.find(A, p)) != std::string::npos) { R.replace(p, n, B); p += std::strlen(B); } return R; }
	int32 ParseIntoArray(TArray<FString>& Out, const char* D) const { Out.Reset(); size_t p = 0; while (p <= S.size()) { size_t q = S.find(D, p); if (q == std::string::npos) q = S.size(); if (q > p) Out.Add(FString(S.substr(p, q - p))); p = q + std::strlen(D); } return Out.Num(); }
	static FString Printf(const char* F, ...) { va_list a; va_start(a, F); va_list b; va_copy(b, a); const int n = std::vsnprintf(nullptr, 0, F, a); va_end(a); std::string R(size_t(n), 0); std::vsnprintf(R.data(), size_t(n) + 1, F, b); va_end(b); return FString(R); }
};
namespace ESearchCase { enum { IgnoreCase, CaseSensitive }; }
class FName { public: int32 I = 0; static std::vector<std::string>& Tab() { static std::vector<std::string> T{ "None" }; return T; } FName() {} FName(const char* c) { auto& T = Tab(); for (size_t i = 0; i < T.size(); ++i) if (FString::Same(T[i], c)) { I = int32(i); return; } T.push_back(c); I = int32(T.size()) - 1; } bool operator==(const FName& B) const { return I == B.I; } bool operator!=(const FName& B) const { return I != B.I; } bool IsNone() const { return I == 0; } FString ToString() const { return FString(Tab()[size_t(I)]); } };
inline const FName NAME_None;

class UActorComponent;
struct FVTableHelper {};
struct FMatrix44f { float M[4][4]; };
struct FIntPoint
{
    int32 X, Y;
    constexpr FIntPoint(int32 XIn=0, int32 YIn=0) : X(XIn), Y(YIn) {}
};
template<class T> struct TSet
{
    std::vector<T> Nodes;
    bool Contains(const T& V) const { return std::find(Nodes.begin(), Nodes.end(), V)!=Nodes.end(); }
    void Add(const T& V) { if (!Contains(V)) Nodes.push_back(V); }
};
template<class K, class Vt> class TMap
{
public:
	struct TPair { K Key; Vt Value; }; std::vector<TPair> V; int32 Num() const { return int32(V.size()); } void Reset() { V.clear(); }
	Vt* Find(const K& k) { for (auto& p : V) if (p.Key == k) return &p.Value; return nullptr; } const Vt* Find(const K& k) const { for (auto& p : V) if (p.Key == k) return &p.Value; return nullptr; }
	template<class Q> const Vt* Find(const Q& k) const { return Find(K(k)); } template<class Q> Vt* Find(const Q& k) { return Find(K(k)); }
	Vt& Add(const K& k, const Vt& v) { if (Vt* p = Find(k)) { *p = v; return *p; } V.push_back({ k, v }); return V.back().Value; } Vt& FindOrAdd(const K& k, const Vt& v = Vt{}) { if (Vt* p = Find(k)) return *p; V.push_back({ k, v }); return V.back().Value; }
	struct TIt { TMap& M; size_t I = 0; explicit operator bool() const { return I < M.V.size(); } TIt& operator++() { ++I; return *this; } K& Key() { return M.V[I].Key; } Vt& Value() { return M.V[I].Value; } void RemoveCurrent() { M.V.erase(M.V.begin() + int64(I)); --I; } }; TIt CreateIterator() { return TIt{ *this }; }
	auto begin() const { return V.begin(); } auto end() const { return V.end(); }
};

// ---------------------------------------------------------------- pointers, functions, delegates
enum class ESPMode { NotThreadSafe, ThreadSafe };
template<class T> class TUniquePtr { public: std::unique_ptr<T> P; TUniquePtr() {} TUniquePtr(std::nullptr_t) {} TUniquePtr(std::unique_ptr<T>&& p) : P(std::move(p)) {} template<class U> TUniquePtr(TUniquePtr<U>&& B) : P(std::move(B.P)) {} TUniquePtr(TUniquePtr&&) = default; TUniquePtr& operator=(TUniquePtr&&) = default; T* Get() const { return P.get(); } T* operator->() const { return P.get(); } T& operator*() const { return *P; } explicit operator bool() const { return bool(P); } };
template<class T, class... A> TUniquePtr<T> MakeUnique(A&&... a) { return TUniquePtr<T>(std::make_unique<T>(std::forward<A>(a)...)); }
template<class T, ESPMode M = ESPMode::ThreadSafe> class TSharedPtr { public: std::shared_ptr<T> P; TSharedPtr() {} TSharedPtr(std::nullptr_t) {} TSharedPtr(std::shared_ptr<T> p) : P(std::move(p)) {} template<class U, ESPMode N> TSharedPtr(const TSharedPtr<U, N>& B) : P(B.P) {} T* Get() const { return P.get(); } T* operator->() const { return P.get(); } T& operator*() const { return *P; } bool IsValid() const { return bool(P); } explicit operator bool() const { return bool(P); } void Reset() { P.reset(); } const TSharedPtr& ToSharedRef() const { return *this; } };
template<class T, ESPMode M = ESPMode::ThreadSafe, class... A> TSharedPtr<T, M> MakeShared(A&&... a) { return TSharedPtr<T, M>(std::make_shared<T>(std::forward<A>(a)...)); }
template<class T> class TObjectPtr { public: T* P = nullptr; TObjectPtr() {} TObjectPtr(T* p) : P(p) {} T* operator->() const { return P; } operator T*() const { return P; } T* Get() const { return P; } };
template<class F> class TFunction : public std::function<F> { public: using std::function<F>::function; TFunction() {} };
template<class F> using TFunctionRef = const std::function<F>&;
struct FDelegateHandle { int32 I = 0; bool IsValid() const { return I != 0; } void Reset() { I = 0; } };
template<class... A> class TShimMulticast { public: struct E { int32 I; std::function<void(A...)> F; }; std::vector<E> V; int32 N = 0; template<class F> FDelegateHandle AddLambda(F&& f) { V.push_back({ ++N, f }); return { N }; } template<class O, class M> FDelegateHandle AddUObject(O* o, M m) { V.push_back({ ++N, [o, m](A... a) { (o->*m)(a...); } }); return { N }; } void Remove(FDelegateHandle H) { for (size_t i = 0; i < V.size(); ++i) if (V[i].I == H.I) { V.erase(V.begin() + int64(i)); return; } } void Clear() { V.clear(); } void Broadcast(A... a) const { auto C = V; for (auto& e : C) e.F(a...); } };
#define DECLARE_MULTICAST_DELEGATE(N) using N = TShimMulticast<>
#define DECLARE_MULTICAST_DELEGATE_OneParam(N, ...) using N = TShimMulticast<__VA_ARGS__>
#define DECLARE_MULTICAST_DELEGATE_TwoParams(N, ...) using N = TShimMulticast<__VA_ARGS__>
#define DECLARE_MULTICAST_DELEGATE_ThreeParams(N, ...) using N = TShimMulticast<__VA_ARGS__>
#define DECLARE_MULTICAST_DELEGATE_FiveParams(N, ...) using N = TShimMulticast<__VA_ARGS__>

// ---------------------------------------------------------------- objects, world
class UWorld; class AActor;
class UObject { public: UWorld* World = nullptr; virtual ~UObject() {} virtual UWorld* GetWorld() const { return World; } void AddToRoot() {} void RemoveFromRoot() {} };
class USceneComponent : public UObject { public: void RegisterComponent() {} void SetupAttachment(USceneComponent*) {} };
enum class ETeleportType { None, TeleportPhysics }; namespace EEndPlayReason { enum Type { Quit }; }
struct FTickStub { bool bCanEverTick = false; };
class AActor : public UObject { public: FVector L; bool bGone = false; FTickStub PrimaryActorTick; TObjectPtr<USceneComponent> RootComponent; FVector GetActorLocation() const { return L; } FRotator GetActorRotation() const { return {}; } bool SetActorLocation(const FVector& P) { L = P; return true; } bool SetActorLocationAndRotation(const FVector& P, const FRotator&, bool = false, void* = nullptr, ETeleportType = ETeleportType::None) { L = P; return true; } void SetRootComponent(USceneComponent* C) { RootComponent = C; } void Destroy() { bGone = true; } virtual void Tick(float) {} virtual void EndPlay(const EEndPlayReason::Type) {} };
template<class T> class TWeakObjectPtr { public: T* P = nullptr; TWeakObjectPtr() {} TWeakObjectPtr(T* p) : P(p) {} template<class U> TWeakObjectPtr(const TWeakObjectPtr<U>& B) : P(B.P) {} T* Get() const { if constexpr (std::is_base_of_v<AActor, T>) return P && !P->bGone ? P : nullptr; else return P; } bool IsValid() const { return Get() != nullptr; } T* operator->() const { return Get(); } bool operator==(const TWeakObjectPtr& B) const { return P == B.P; } };
template<class T> T* NewObject(UObject* O) { T* N = new T; N->World = O->GetWorld(); return N; }
struct FSubsystemCollectionBase {}; struct TStatId {};
#define RETURN_QUICK_DECLARE_CYCLE_STAT(...) return TStatId()
namespace EWorldType { enum Type { None, Game, Editor, PIE }; }
class UTickableWorldSubsystem : public UObject { public: using Super = UTickableWorldSubsystem; virtual void Initialize(FSubsystemCollectionBase&) {} virtual void Deinitialize() {} virtual void Tick(float) {} virtual bool DoesSupportWorldType(const EWorldType::Type) const { return true; } virtual TStatId GetStatId() const { return {}; } };
enum class ESpawnActorCollisionHandlingMethod { AlwaysSpawn }; struct FActorSpawnParameters { ESpawnActorCollisionHandlingMethod SpawnCollisionHandlingOverride; bool bDeferConstruction = false; };
class APlayerController : public AActor { public: void GetPlayerViewPoint(FVector&, FRotator&) const {} };
struct FURL {};
class UWorld : public UObject
{
public:
	double TimeSeconds = 0, UnpausedTimeSeconds = 0, RealTimeSeconds = 0; std::map<std::type_index, UTickableWorldSubsystem*> Subs; std::vector<AActor*> Actors;
	static UWorld* CreateWorld(EWorldType::Type, bool, const char*) { UWorld* W = new UWorld; W->World = W; return W; } UWorld* GetWorld() const override { return const_cast<UWorld*>(this); }
	double GetTimeSeconds() const { return TimeSeconds; } void InitializeActorsForPlay(const FURL&) {} void BeginPlay() {} APlayerController* GetFirstPlayerController() const { return nullptr; }
	template<class T> T* GetSubsystem() const { auto& M = const_cast<UWorld*>(this)->Subs; auto& P = M[typeid(T)]; if (!P) { P = new T; P->World = const_cast<UWorld*>(this); FSubsystemCollectionBase C; P->Initialize(C); } return static_cast<T*>(P); }
	template<class T> T* SpawnActor() { if constexpr (std::is_same_v<T, AActor>) { T* A = new T; A->World = this; Actors.push_back(A); return A; } else return nullptr; } template<class T> T* SpawnActor(UClass*, const FVector&, const FRotator&, const FActorSpawnParameters&) { return nullptr; }
	void DestroyWorld(bool) { for (auto& p : Subs) { p.second->Deinitialize(); delete p.second; } for (AActor* A : Actors) delete A; Subs.clear(); Actors.clear(); }
};
struct FWorldContext { void SetCurrentWorld(UWorld*) {} }; enum class EGetWorldErrorMode { ReturnNull };
class UEngine { public: FWorldContext C; UWorld* GetWorldFromContextObject(const UObject* O, EGetWorldErrorMode) const { return O ? O->GetWorld() : nullptr; } FWorldContext& CreateNewWorldContext(EWorldType::Type) { return C; } void DestroyWorldContext(UWorld*) {} }; inline UEngine* GEngine = new UEngine;
#define RF_NoFlags 0
inline void CollectGarbage(int) {}
class UCommandlet : public UObject { public: virtual int32 Main(const FString&) { return 0; } }; class UBlueprintFunctionLibrary : public UObject {};

// ---------------------------------------------------------------- services
#define DECLARE_LOG_CATEGORY_EXTERN(N, ...) struct N##_Shim {}
#define UE_LOG(Cat, Verb, Fmt, ...) do { std::printf(#Verb ": " Fmt "\n", ##__VA_ARGS__); } while (0)
template<class T> struct TAutoConsoleVariable { T V; TAutoConsoleVariable(const char*, T d, const char*) : V(d) {} T GetValueOnGameThread() const { return V; } };
struct FPlatformTime { static double Seconds() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); } };
template<class F> void ParallelFor(int32 N, F&& f) { const int32 T = 6; std::vector<std::thread> W; std::vector<int32> D; for (int32 t = 0; t < T; ++t) W.emplace_back([&, t] { for (int32 i = t; i < N; i += T) f(i); }); for (auto& w : W) w.join(); }
namespace UE::Tasks { enum class ETaskPriority { BackgroundHigh }; template<class R> struct TTask { std::shared_ptr<R> V; bool IsCompleted() const { return true; } R& GetResult() { return *V; } }; template<class F> auto Launch(const char*, F&& f, ETaskPriority = ETaskPriority::BackgroundHigh) { using R = decltype(f()); return TTask<R>{ std::make_shared<R>(f()) }; } }
struct FParse { static const char* At(const char* S, const char* M) { const size_t n = std::strlen(M); for (; *S; ++S) if (std::equal(M, M + n, S, [](char a, char b) { return b && std::tolower(uint8(a)) == std::tolower(uint8(b)); })) return S + n; return nullptr; } static bool Value(const char* S, const char* M, FString& O, bool = true) { const char* p = At(S, M); if (!p) return false; const bool q = *p == '"'; if (q) ++p; const char* e = p; while (*e && (q ? *e != '"' : !std::isspace(uint8(*e)) && *e != ',')) ++e; O = FString(std::string(p, e)); return true; } static bool Value(const char* S, const char* M, int32& O) { FString F; if (!Value(S, M, F)) return false; O = std::atoi(*F); return true; } static bool Value(const char* S, const char* M, float& O) { FString F; if (!Value(S, M, F)) return false; O = float(std::atof(*F)); return true; } };
inline std::string GShimRoot = ".";
struct FPaths { static FString ProjectContentDir() { return FString(GShimRoot + "/Content"); } static FString ProjectSavedDir() { return FString(GShimRoot + "/Work/ai"); } static FString Combine(const FString& A, const FString& B, const FString& C) { return A / B / C; } static FString GetPath(const FString& F) { return FString(F.S.substr(0, F.S.find_last_of("/\\"))); } };
struct FFileHelper { struct EEncodingOptions { enum T { ForceUTF8WithoutBOM }; }; static bool LoadFileToString(FString& O, const char* F) { FILE* f = std::fopen(F, "rb"); if (!f) return false; char b[4096]; size_t n; while ((n = std::fread(b, 1, sizeof b, f)) > 0) O.S.append(b, n); std::fclose(f); return true; } static bool Put(const void* D, size_t N, const char* F) { FILE* f = std::fopen(F, "wb"); if (!f) { std::printf("Error: cannot write %s\n", F); return false; } std::fwrite(D, 1, N, f); std::fclose(f); return true; } static bool SaveStringToFile(const FString& S, const char* F, EEncodingOptions::T) { return Put(S.S.data(), S.S.size(), F); } static bool SaveArrayToFile(const TArray<uint8>& A, const char* F) { return Put(A.V.data(), A.V.size(), F); } };
struct IFileManager { static IFileManager& Get() { static IFileManager M; return M; } bool MakeDirectory(const char*, bool) { return true; } };

// ---------------------------------------------------------------- json (flat objects of numbers, strings, bools, one level of arrays and maps)
struct FJsonValue { enum K { Num, Str, Bool, Arr, Obj } Kind = Num; double N = 0; FString S; bool B = false; std::vector<FJsonValue> A; std::vector<std::pair<FString, FJsonValue>> O; };
struct FJsonObject { TMap<FString, FJsonValue> Values; };
struct FShimJson { const char* p; void W() { while (std::isspace(uint8(*p))) ++p; } bool V(FJsonValue& o) { W(); if (*p == '{') { o.Kind = FJsonValue::Obj; ++p; W(); while (*p != '}') { FJsonValue k, v; if (!V(k)) return false; W(); if (*p++ != ':') return false; if (!V(v)) return false; o.O.push_back({ k.S, v }); W(); if (*p == ',') { ++p; W(); } else if (*p != '}') return false; } ++p; return true; } if (*p == '[') { o.Kind = FJsonValue::Arr; ++p; W(); while (*p != ']') { FJsonValue v; if (!V(v)) return false; o.A.push_back(v); W(); if (*p == ',') { ++p; W(); } else if (*p != ']') return false; } ++p; return true; } if (*p == '"') { o.Kind = FJsonValue::Str; ++p; while (*p && *p != '"') o.S.S += *p++; ++p; return true; } if (!std::strncmp(p, "true", 4)) { o.Kind = FJsonValue::Bool; o.B = true; p += 4; return true; } if (!std::strncmp(p, "false", 5)) { o.Kind = FJsonValue::Bool; p += 5; return true; } char* e; o.N = std::strtod(p, &e); if (e == p) return false; p = e; return true; } };
template<class C = TCHAR> struct TJsonReaderFactory { static FString Create(const FString& S) { return S; } };
struct FJsonSerializer { static bool Deserialize(const FString& T, TSharedPtr<FJsonObject>& O) { FJsonValue v; FShimJson J{ *T }; if (!J.V(v) || v.Kind != FJsonValue::Obj) return false; O = MakeShared<FJsonObject>(); for (auto& p : v.O) O->Values.Add(p.first, p.second); return true; } };
inline void ShimRead(const FJsonValue& V, float& O) { O = float(V.N); } inline void ShimRead(const FJsonValue& V, int32& O) { O = int32(V.N); } inline void ShimRead(const FJsonValue& V, bool& O) { O = V.B; } inline void ShimRead(const FJsonValue& V, FString& O) { O = V.S; }
inline void ShimRead(const FJsonValue& V, TMap<FString, float>& O) { O.Reset(); for (auto& p : V.O) O.Add(p.first, float(p.second.N)); }
template<class T> void ShimRead(const FJsonValue& V, TArray<T>& O) { O.Reset(); for (auto& a : V.A) { T X{}; ShimRead(a, X); O.Add(X); } }
template<class T> void ShimField(T& O, const FString& Key, const FJsonValue& V);            // generated by fast.py from DinoAIParams.h
template<class T> void ShimStruct(const FJsonValue& V, T& O) { for (auto& p : V.O) ShimField(O, p.first, p.second); }
struct FJsonObjectConverter { template<class T> static bool JsonObjectToUStruct(const TSharedPtr<FJsonObject>& J, T* O) { for (auto& p : J->Values) ShimField(*O, p.Key, p.Value); return true; } };
