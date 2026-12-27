// A few Core types so the wound model compiles without the engine (only for Scripts/dino/offline/run.py). Same names and algebra as Unreal.
#pragma once
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cfloat>
#include <string>
#include <vector>
#include <map>
#include <set>
#include <algorithm>
#include <memory>
#include <functional>
typedef int32_t int32; typedef uint8_t uint8; typedef uint16_t uint16; typedef uint32_t uint32; typedef int64_t int64; typedef char TCHAR;
#define TEXT(x) x
#define PI 3.1415926535897932f
#define UENUM(...)
#define USTRUCT(...)
#define UPROPERTY(...)
#define GENERATED_BODY()
#define DINOHUNTER_API
#define INDEX_NONE -1
enum EName { NAME_None };
struct FMath {
	template<class T> static T Min(T a, T b) { return a < b ? a : b; } template<class T> static T Max(T a, T b) { return a > b ? a : b; } template<class T> static T Clamp(T v, T a, T b) { return v < a ? a : v > b ? b : v; }
	template<class T, class U> static T Lerp(const T& a, const T& b, U t) { return a + (b - a) * t; }
	static float Sqrt(float x) { return std::sqrt(x); } static float Pow(float a, float b) { return std::pow(a, b); } static float Exp(float a) { return std::exp(a); } static float Abs(float a) { return std::fabs(a); } static float Tan(float a) { return std::tan(a); } static float Acos(float a) { return std::acos(a); }
	static float Square(float a) { return a * a; } static int32 FloorToInt(float a) { return int32(std::floor(a)); } static float Frac(float a) { return a - std::floor(a); } static float RadiansToDegrees(float a) { return a * 180.f / PI; } static float DegreesToRadians(float a) { return a * PI / 180.f; }
	static int32 DivideAndRoundUp(int32 a, int32 b) { return (a + b - 1) / b; }
	template<class V> static float GetMappedRangeValueClamped(const V& I, const V& O, float x) { return Lerp(float(O.X), float(O.Y), Clamp((x - float(I.X)) / float(I.Y - I.X), 0.f, 1.f)); }
};
template<class R> struct TV3 {
	R X, Y, Z; TV3() : X(0), Y(0), Z(0) {} explicit TV3(R a) : X(a), Y(a), Z(a) {} TV3(R a, R b, R c) : X(a), Y(b), Z(c) {} template<class Q> explicit TV3(const TV3<Q>& o) : X(R(o.X)), Y(R(o.Y)), Z(R(o.Z)) {}
	TV3 operator+(const TV3& b) const { return {X + b.X, Y + b.Y, Z + b.Z}; } TV3 operator-(const TV3& b) const { return {X - b.X, Y - b.Y, Z - b.Z}; } TV3 operator-() const { return {-X, -Y, -Z}; } TV3 operator*(R s) const { return {X * s, Y * s, Z * s}; } TV3 operator/(R s) const { return {X / s, Y / s, Z / s}; }
	TV3 operator*(const TV3& b) const { return {X * b.X, Y * b.Y, Z * b.Z}; } TV3 operator/(const TV3& b) const { return {X / b.X, Y / b.Y, Z / b.Z}; } TV3& operator+=(const TV3& b) { X += b.X; Y += b.Y; Z += b.Z; return *this; }
	R operator|(const TV3& b) const { return X * b.X + Y * b.Y + Z * b.Z; } TV3 operator^(const TV3& b) const { return {Y * b.Z - Z * b.Y, Z * b.X - X * b.Z, X * b.Y - Y * b.X}; }
	R SizeSquared() const { return X * X + Y * Y + Z * Z; } R Size() const { return std::sqrt(SizeSquared()); } TV3 GetSafeNormal() const { R l = Size(); return l > R(1e-8) ? *this / l : TV3(); } TV3 ComponentMax(const TV3& b) const { return {std::max(X, b.X), std::max(Y, b.Y), std::max(Z, b.Z)}; }
	bool ContainsNaN() const { return !(std::isfinite(X) && std::isfinite(Y) && std::isfinite(Z)); }
	static R DistSquared(const TV3& a, const TV3& b) { return (a - b).SizeSquared(); } static TV3 CrossProduct(const TV3& a, const TV3& b) { return a ^ b; } static R DotProduct(const TV3& a, const TV3& b) { return a | b; }
	static const TV3 ZeroVector, UpVector, ForwardVector;
};
template<class R> const TV3<R> TV3<R>::ZeroVector = TV3<R>(); template<class R> const TV3<R> TV3<R>::UpVector = TV3<R>(0, 0, 1); template<class R> const TV3<R> TV3<R>::ForwardVector = TV3<R>(1, 0, 0);
typedef TV3<float> FVector3f; typedef TV3<double> FVector;
struct FVector2f { float X, Y; FVector2f() : X(0), Y(0) {} FVector2f(float a, float b) : X(a), Y(b) {} };
struct FIntPoint { int32 X, Y; FIntPoint(int32 x = 0, int32 y = 0) : X(x), Y(y) {} }; struct FIntVector { int32 X, Y, Z; }; struct FSphere3f { FVector3f Center; float W; FSphere3f() : W(-1) {} FSphere3f(FVector3f c, float r) : Center(c), W(r) {} }; struct FLinearColor { float R, G, B, A; FLinearColor(float r = 1, float g = 1, float b = 1, float a = 1) : R(r), G(g), B(b), A(a) {} static const FLinearColor White; }; inline const FLinearColor FLinearColor::White;
struct FQuat4f { float X, Y, Z, W; static const FQuat4f Identity; FQuat4f(float x = 0, float y = 0, float z = 0, float w = 1) : X(x), Y(y), Z(z), W(w) {} FQuat4f(FVector3f a, float r) { float s = std::sin(r / 2); X = a.X * s; Y = a.Y * s; Z = a.Z * s; W = std::cos(r / 2); }
	FVector3f RotateVector(FVector3f v) const { FVector3f q(X, Y, Z), t = (q ^ v) * 2.f; return v + t * W + (q ^ t); } FVector3f UnrotateVector(FVector3f v) const { return FQuat4f(-X, -Y, -Z, W).RotateVector(v); } }; inline const FQuat4f FQuat4f::Identity;
struct FMatrix44f { float M[3][3]; FVector3f T; static const FMatrix44f Identity; FMatrix44f() { std::memset(M, 0, sizeof M); M[0][0] = M[1][1] = M[2][2] = 1; }   // row vectors: p' = p * M + T
	FVector3f TransformVector(const FVector3f& v) const { return {v.X * M[0][0] + v.Y * M[1][0] + v.Z * M[2][0], v.X * M[0][1] + v.Y * M[1][1] + v.Z * M[2][1], v.X * M[0][2] + v.Y * M[1][2] + v.Z * M[2][2]}; } FVector3f TransformPosition(const FVector3f& v) const { return TransformVector(v) + T; }
	FMatrix44f operator*(const FMatrix44f& B) const { FMatrix44f R; for (int i = 0; i < 3; ++i) for (int j = 0; j < 3; ++j) { R.M[i][j] = 0; for (int k = 0; k < 3; ++k) R.M[i][j] += M[i][k] * B.M[k][j]; } R.T = B.TransformPosition(T); return R; }
	FMatrix44f Inverse() const { FMatrix44f R; /* rotation with uniform scale */ float s2 = M[0][0] * M[0][0] + M[0][1] * M[0][1] + M[0][2] * M[0][2]; for (int i = 0; i < 3; ++i) for (int j = 0; j < 3; ++j) R.M[i][j] = M[j][i] / s2; R.T = -R.TransformVector(T); return R; } float GetMaximumAxisScale() const { return std::sqrt(M[0][0] * M[0][0] + M[0][1] * M[0][1] + M[0][2] * M[0][2]); } }; inline const FMatrix44f FMatrix44f::Identity;
enum class EAllowShrinking { No };
template<class T> struct TArray { std::vector<T> v; TArray() {} TArray(std::initializer_list<T> l) : v(l) {} int32 Num() const { return int32(v.size()); } T& operator[](int32 i) { return v[i]; } const T& operator[](int32 i) const { return v[i]; } int32 Add(const T& x) { v.push_back(x); return Num() - 1; } void Reset() { v.clear(); } void SetNum(int32 n) { v.resize(n); } void SetNumUninitialized(int32 n) { v.resize(n); } void SetNumZeroed(int32 n) { v.assign(n, T()); } void Init(const T& x, int32 n) { v.assign(n, x); } T& Last() { return v.back(); } const T& Last() const { return v.back(); } bool IsValidIndex(int32 i) const { return i >= 0 && i < Num(); } T* GetData() { return v.data(); }
	void Sort() { std::sort(v.begin(), v.end()); } template<class F> void Sort(F f) { std::sort(v.begin(), v.end(), f); } template<class F> int32 RemoveAll(F f) { auto n = v.size(); v.erase(std::remove_if(v.begin(), v.end(), f), v.end()); return int32(n - v.size()); } template<class F> const T* FindByPredicate(F f) const { for (auto& x : v) if (f(x)) return &x; return nullptr; } auto begin() { return v.begin(); } auto end() { return v.end(); } auto begin() const { return v.begin(); } auto end() const { return v.end(); } };
template<class T> struct TSet { std::set<T> s; bool Contains(const T& x) const { return s.count(x) > 0; } void Add(const T& x) { s.insert(x); } }; template<class K, class V> struct TPair { K Key; V Value; };
template<class K, class V> struct TMap { std::map<K, V> m; V& FindOrAdd(const K& k) { return m[k]; } const V* Find(const K& k) const { auto i = m.find(k); return i == m.end() ? nullptr : &i->second; } void Add(const K& k, const V& v) { m[k] = v; } bool Contains(const K& k) const { return m.count(k) > 0; } const V& operator[](const K& k) const { return m.at(k); } };
struct TBitArray_ { std::vector<bool> b; TBitArray_(bool x, int32 n) : b(n, x) {} std::vector<bool>::reference operator[](int32 i) { return b[i]; } }; template<class A = void> using TBitArray = TBitArray_;
struct FString { std::string s; bool IsEmpty() const { return s.empty(); } FString() {} FString(const char* c) : s(c) {} FString(const std::string& c) : s(c) {} bool StartsWith(const char* c) const { return s.rfind(c, 0) == 0; } bool EndsWith(const char* c) const { size_t n = std::strlen(c); return s.size() >= n && s.compare(s.size() - n, n, c) == 0; } const char* operator*() const { return s.c_str(); } FString RightChop(int n) const { return FString(s.substr(std::min<size_t>(n, s.size()))); } FString operator+(const FString& o) const { return FString(s + o.s); } FString& operator+=(const FString& o) { s += o.s; return *this; } };
struct FName { std::string s; FName(EName = NAME_None) {} FName(const char* c) : s(c) {} FName(const std::string& c) : s(c) {} bool operator==(const FName& o) const { return s == o.s; } bool operator==(const char* o) const { return s == o; } bool operator<(const FName& o) const { return s < o.s; } FString ToString() const { return FString(s); } };
struct FRandomStream { uint32 Seed; FRandomStream(int32 s) : Seed(uint32(s)) {} float GetFraction() { Seed = Seed * 196314165u + 907633515u; uint32 r = 0x3F800000u | (Seed >> 9); float f; std::memcpy(&f, &r, 4); return f - 1.f; } float FRand() { return GetFraction(); } float FRandRange(float a, float b) { return a + (b - a) * FRand(); } int32 RandRange(int32 a, int32 b) { return a + int32(FRand() * (b - a + 1)); } FVector VRand() { FVector r; double l; do { r = FVector(FRand() * 2 - 1, FRand() * 2 - 1, FRand() * 2 - 1); l = r.SizeSquared(); } while (l > 1 || l < 1e-4); return r / std::sqrt(l); } };
template<class T> using TSharedPtr = std::shared_ptr<T>;
template<class T> void Swap(T& a, T& b) { std::swap(a, b); }
