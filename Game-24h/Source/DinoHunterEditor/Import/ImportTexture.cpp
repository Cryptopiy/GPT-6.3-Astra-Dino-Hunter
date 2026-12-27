#include "Import/DinoEditorLibrary.h"
#include "Import/ImportCommon.h"
#include "AssetCompilingManager.h"
#include "Async/ParallelFor.h"
#include "Engine/Texture2D.h"
#include "ImageCore.h"
#include "ImageUtils.h"
#include "ImageCoreUtils.h"
#include "Misc/Paths.h"

using namespace DinoImport;

static bool LoadPicture(const FString& File, FImage& Out)
{
	if (File.StartsWith(TEXT("solid:")))  // solid:r,g,b[,a]  numbers 0..1 as they shall stand in the file
	{
		TArray<FString> V; File.RightChop(6).ParseIntoArray(V, TEXT(","));
		uint8 c[4] = { 0, 0, 0, 255 }; for (int k = 0; k < FMath::Min(4, V.Num()); ++k) c[k] = (uint8)FMath::Clamp(FMath::RoundToInt(FCString::Atof(*V[k]) * 255.f), 0, 255);
		Out.Init(8, 8, ERawImageFormat::BGRA8, EGammaSpace::sRGB); for (FColor& P : Out.AsBGRA8()) P = FColor(c[0], c[1], c[2], c[3]);
		return true;
	}
	if (!FPaths::FileExists(Resolve(File))) return Fail(TEXT("no picture ") + File);
	return FImageUtils::LoadImage(*Resolve(File), Out) || Fail(TEXT("cannot decode ") + File);
}

// Fills the colour of transparent pixels from their surroundings (push-pull), so that leaves get no dark or white rim in the mips.
static void BleedColour(FImage& Img)
{
	struct L { int32 W, H; TArray<FVector4f> P; };
	TArray<L> Lv; Lv.AddDefaulted(); Lv[0].W = Img.SizeX; Lv[0].H = Img.SizeY; Lv[0].P.SetNumUninitialized(Img.SizeX * Img.SizeY);
	TArrayView64<FColor> Px = Img.AsBGRA8();
	for (int64 i = 0; i < Px.Num(); ++i) { const float a = Px[i].A / 255.f, w = a > .5f ? 1.f : 0.f; Lv[0].P[i] = FVector4f(Px[i].R * w, Px[i].G * w, Px[i].B * w, w); }
	while (Lv.Last().W > 1 || Lv.Last().H > 1)
	{
		const int32 A = Lv.Num() - 1; L N; N.W = FMath::Max(1, (Lv[A].W + 1) / 2); N.H = FMath::Max(1, (Lv[A].H + 1) / 2); N.P.Init(FVector4f(0, 0, 0, 0), N.W * N.H);
		for (int32 y = 0; y < Lv[A].H; ++y) for (int32 x = 0; x < Lv[A].W; ++x) N.P[(y / 2) * N.W + x / 2] += Lv[A].P[y * Lv[A].W + x];
		for (FVector4f& v : N.P) if (v.W > 1) v = FVector4f(v.X / v.W, v.Y / v.W, v.Z / v.W, 1);
		Lv.Add(MoveTemp(N));
	}
	for (int32 k = Lv.Num() - 2; k >= 0; --k)
		for (int32 y = 0; y < Lv[k].H; ++y) for (int32 x = 0; x < Lv[k].W; ++x)
		{
			FVector4f& v = Lv[k].P[y * Lv[k].W + x]; if (v.W >= 1) continue;
			const FVector4f& c = Lv[k + 1].P[(y / 2) * Lv[k + 1].W + x / 2]; const float cw = FMath::Max(c.W, 1e-6f);
			v = FVector4f(v.X + c.X / cw * (1 - v.W), v.Y + c.Y / cw * (1 - v.W), v.Z + c.Z / cw * (1 - v.W), 1);
		}
	for (int64 i = 0; i < Px.Num(); ++i) if (Px[i].A <= 127) { const FVector4f& v = Lv[0].P[i]; Px[i].R = (uint8)FMath::Clamp(v.X, 0.f, 255.f); Px[i].G = (uint8)FMath::Clamp(v.Y, 0.f, 255.f); Px[i].B = (uint8)FMath::Clamp(v.Z, 0.f, 255.f); }
}

FString UDinoEditorLibrary::ImportTexture(const FString& File, const FString& AssetPath, const FString& OptionsJson)
{
	const double T0 = FPlatformTime::Seconds();
	TSharedPtr<FJsonObject> O; if (!ParseOptions(OptionsJson, O)) return FString();
	static const TSet<FString> Known = { "type","channels","compression","srgb","flip_green","max_size","resize","vt","coverage","bleed","address","mips","composite_normal","composite_power","save","never_stream" };
	if (!CheckKeys(*O, Known)) return FString();
	FString Type = Str(*O, TEXT("type"), TEXT(""));
	if (Type.IsEmpty())
	{
		FString Base = File.StartsWith(TEXT("solid:")) || File.IsEmpty() ? FPackageName::GetShortName(AssetPath) : FPaths::GetBaseFilename(File), L, R;
		Type = Base.Split(TEXT("_"), &L, &R, ESearchCase::IgnoreCase, ESearchDir::FromEnd) ? R.ToUpper() : TEXT("C");
		if (Type != TEXT("C") && Type != TEXT("N") && Type != TEXT("ORM") && Type != TEXT("H") && Type != TEXT("M")) { Fail(FString::Printf(TEXT("cannot tell the texture type from the name %s: end it with _C _N _ORM _H _M or pass \"type\""), *Base)); return FString(); }
	}

	FImage Img;
	const TSharedPtr<FJsonObject>* Ch = nullptr;
	if (O->TryGetObjectField(TEXT("channels"), Ch))
	{
		// {"r": "ao.png", "g": "rough.png", "b": 0.0, "a": "x.png:a"}  a picture's red channel unless ":r|g|b|a" follows
		FImage Src[4]; int Comp[4] = { 0, 0, 0, 0 }; double Const[4] = { 1, 1, 0, 1 }; int32 W = 0, H = 0;
		const TCHAR* Names[4] = { TEXT("r"), TEXT("g"), TEXT("b"), TEXT("a") };
		for (int k = 0; k < 4; ++k)
		{
			FString S; if (!(*Ch)->HasField(Names[k])) continue;
			if ((*Ch)->HasTypedField<EJson::Number>(Names[k])) { Const[k] = (*Ch)->GetNumberField(Names[k]); continue; }
			S = (*Ch)->GetStringField(Names[k]);
			for (int c = 0; c < 4; ++c) if (S.EndsWith(FString(TEXT(":")) + Names[c])) { Comp[k] = c; S = S.LeftChop(2); break; }
			FImage Tmp; if (!LoadPicture(S, Tmp)) return FString();
			Tmp.GammaSpace = EGammaSpace::Linear; Tmp.CopyTo(Src[k], ERawImageFormat::RGBA32F, EGammaSpace::Linear);
			W = FMath::Max<int32>(W, Src[k].SizeX); H = FMath::Max<int32>(H, Src[k].SizeY);
		}
		if (!W) { Fail(TEXT("channels: at least one picture is needed")); return FString(); }
		for (FImage& I : Src) if (I.SizeX && (I.SizeX != W || I.SizeY != H)) { FImage R; I.ResizeTo(R, W, H, ERawImageFormat::RGBA32F, EGammaSpace::Linear); I = MoveTemp(R); }
		Img.Init(W, H, ERawImageFormat::BGRA8, EGammaSpace::Linear); TArrayView64<FColor> D = Img.AsBGRA8();
		ParallelFor(H, [&](int32 y)
		{
			for (int64 i = (int64)y * W; i < (int64)(y + 1) * W; ++i)
			{
				uint8 v[4]; for (int k = 0; k < 4; ++k) v[k] = (uint8)FMath::Clamp(FMath::RoundToInt((Src[k].SizeX ? Src[k].AsRGBA32F()[i].Component(Comp[k]) : (float)Const[k]) * 255.f), 0, 255);
				D[i] = FColor(v[0], v[1], v[2], v[3]);
			}
		});
	}
	else if (!LoadPicture(File, Img)) return FString();

	const int32 Resize = (int32)Num(*O, TEXT("resize"), 0);
	if (Resize > 0 && FMath::Max(Img.SizeX, Img.SizeY) > Resize)
	{
		const float k = (float)Resize / FMath::Max(Img.SizeX, Img.SizeY); FImage R;
		if (Type != TEXT("C")) Img.GammaSpace = EGammaSpace::Linear;
		Img.ResizeTo(R, FMath::RoundToInt(Img.SizeX * k), FMath::RoundToInt(Img.SizeY * k), Img.Format, Img.GammaSpace); Img = MoveTemp(R);
	}
	const bool bGray = Img.Format == ERawImageFormat::G8 || Img.Format == ERawImageFormat::G16;
	const bool b16 = Img.Format == ERawImageFormat::G16 || Img.Format == ERawImageFormat::RGBA16;
	if (Img.Format != ERawImageFormat::G8 && Img.Format != ERawImageFormat::G16 && Img.Format != ERawImageFormat::BGRA8 && Img.Format != ERawImageFormat::RGBA16 && Img.Format != ERawImageFormat::RGBA16F && Img.Format != ERawImageFormat::RGBA32F)
		Img.ChangeFormat(ERawImageFormat::BGRA8, Img.GammaSpace);
	bool bAlpha = false;
	if (Img.Format == ERawImageFormat::BGRA8) for (const FColor& P : Img.AsBGRA8()) if (P.A < 250) { bAlpha = true; break; }
	const float Coverage = Num(*O, TEXT("coverage"), bAlpha && Type == TEXT("C") ? 0.5f : 0.f);
	if (bAlpha && Type == TEXT("C") && Img.Format == ERawImageFormat::BGRA8 && Bool(*O, TEXT("bleed"), true)) BleedColour(Img);

	bool bNew = false;
	UTexture2D* T = FindOrCreate<UTexture2D>(AssetPath, bNew); if (!T) return FString();
	if (!bNew) FAssetCompilingManager::Get().FinishCompilationForObjects({ T });
	T->PreEditChange(nullptr);
	T->Source.Init(FImageView(Img));
	const bool bSRGB = Bool(*O, TEXT("srgb"), Type == TEXT("C"));
	T->SRGB = bSRGB;
	T->LODGroup = Type == TEXT("N") ? TEXTUREGROUP_WorldNormalMap : TEXTUREGROUP_World;
	T->bFlipGreenChannel = Bool(*O, TEXT("flip_green"), Type == TEXT("N"));
	FString Comp = Str(*O, TEXT("compression"), TEXT(""));
	if (Comp.IsEmpty()) Comp = Type == TEXT("C") ? TEXT("bc7") : Type == TEXT("N") ? TEXT("bc5") : Type == TEXT("H") ? (b16 ? TEXT("r16f") : TEXT("bc4")) : bGray ? TEXT("bc4") : bAlpha ? TEXT("bc7") : TEXT("bc1");
	static const TMap<FString, TextureCompressionSettings> CS = { {"bc7", TC_BC7}, {"bc5", TC_Normalmap}, {"bc4", TC_Alpha}, {"bc1", TC_Masks}, {"default", TC_Default}, {"g8", TC_Grayscale}, {"r16f", TC_HalfFloat}, {"rgba8", TC_VectorDisplacementmap}, {"hdr", TC_HDR}, {"bc6h", TC_HDR_Compressed}, {"ui", TC_EditorIcon} };
	if (const auto* C = CS.Find(Comp)) T->CompressionSettings = *C; else { Fail(TEXT("unknown compression ") + Comp + TEXT(" (bc7 bc5 bc4 bc1 default g8 r16f rgba8 hdr bc6h ui)")); return FString(); }
	T->CompressionNoAlpha = !bAlpha;
	T->MaxTextureSize = (int32)Num(*O, TEXT("max_size"), 0);
	T->VirtualTextureStreaming = Bool(*O, TEXT("vt"), false);
	T->NeverStream = Bool(*O, TEXT("never_stream"), false);
	T->bDoScaleMipsForAlphaCoverage = Coverage > 0; T->AlphaCoverageThresholds = FVector4(0, 0, 0, Coverage);
	const FString Mips = Str(*O, TEXT("mips"), TEXT("group"));
	T->MipGenSettings = Mips == TEXT("none") ? TMGS_NoMipmaps : Mips == TEXT("sharpen") ? TMGS_Sharpen4 : Mips == TEXT("simple") ? TMGS_SimpleAverage : TMGS_FromTextureGroup;
	const FString Ad = Str(*O, TEXT("address"), TEXT("wrap")); T->AddressX = T->AddressY = Ad == TEXT("clamp") ? TA_Clamp : Ad == TEXT("mirror") ? TA_Mirror : TA_Wrap;
	const FString CN = Str(*O, TEXT("composite_normal"), TEXT(""));
	if (!CN.IsEmpty()) { UTexture* NT = LoadObject<UTexture>(nullptr, *CN); if (!NT) { Fail(TEXT("composite_normal: no texture ") + CN); return FString(); } T->SetCompositeTexture(NT); T->CompositeTextureMode = CTM_NormalRoughnessToGreen; T->CompositePower = Num(*O, TEXT("composite_power"), 1); }
	else { T->SetCompositeTexture(nullptr); T->CompositeTextureMode = CTM_Disabled; }
	T->PostEditChange();
	return Finish(T, *O, bNew, FString::Printf(TEXT("%lldx%lld type %s, %s, srgb %d, alpha %d, vt %d"), (long long)Img.SizeX, (long long)Img.SizeY, *Type, *Comp, (int)bSRGB, (int)bAlpha, (int)T->VirtualTextureStreaming), T0);
}
