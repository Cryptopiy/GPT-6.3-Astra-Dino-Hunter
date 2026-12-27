#pragma once
#include "CoreMinimal.h"

/** Options of a person. Saved/dino_options.json. The hunter's own options (mouse, bullet camera) are also handed to FHunterConfig. */
struct DINOHUNTER_API FDinoSettings
{
	int32 Quality = 2;            // 0 low .. 3 best
	float Scale = 0.67f;          // render resolution against the screen (TSR rebuilds the rest)
	bool bFullscreen = true;
	float Volume = 0.9f;
	float Sensitivity = 1.f, ScopeSensitivity = 1.f;
	bool bInvert = false, bBulletCamera = true, bHints = true, bAmmo = false, bEnglish = false;

	static FDinoSettings& Get();
	void Load();
	void Save() const;
	/** Puts everything into effect. bGraphics = also quality, resolution scale and window mode (not while recording). */
	void Apply(class UWorld* World, bool bGraphics) const;
};
