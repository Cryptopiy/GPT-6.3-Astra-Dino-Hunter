#pragma once
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"

// Pick one language at launch so cached Slate labels stay consistent throughout play.
inline bool DinoEnglishUI()
{
    static const bool UseEnglish = FParse::Param(FCommandLine::Get(), TEXT("English"));
    return UseEnglish;
}
#define DINO_LABEL(RU, EN) (DinoEnglishUI() ? (EN) : (RU))
#define DINO_MESSAGE(RU, EN, ...) (DinoEnglishUI() ? FString::Printf(EN, __VA_ARGS__) : FString::Printf(RU, __VA_ARGS__))
