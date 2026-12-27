#pragma once
#include "CoreMinimal.h"

/** Journal of what happens in the hunt. While recording it goes to events.json with time codes of the clip.
 *      FDinoEvents::Add(TEXT("alert"), this, GetActorLocation(), TEXT("{\"level\":2,\"cause\":\"smell\"}"));
 *  Types used by the clip tools: alert, shot, hit, attack, kill, player_death, call, spawn, stage. Any other name is fine too.
 *  Who: the species is filled for ADinosaur and for actors with a species name in Tags.
 *  ExtraJson: a json object or empty. Safe from any thread. */
struct DINOHUNTER_API FDinoEvents
{
	static void Add(const TCHAR* Type, const UObject* Who, const FVector& Location, const FString& ExtraJson = FString());
	/** Same with a name instead of an actor, e.g. LexToString(EDinoSpecies::TRex). */
	static void Add(const TCHAR* Type, const TCHAR* Who, const FVector& Location, const FString& ExtraJson = FString());
};
