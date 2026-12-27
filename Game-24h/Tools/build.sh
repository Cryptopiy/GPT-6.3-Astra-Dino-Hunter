#!/bin/bash
if [ "$1" != "Game" ] && [ "$1" != "--direct" ]; then cd "$(dirname "$0")/.."; exec bash Tools/build_sb.sh "${2:-main}"; fi
# [--sb X] = shared farm; Game / --direct = main project itself                     
cd "$(dirname "$0")/.." ; ROOT="$(cygpath -m "$PWD")"; P="$ROOT"; SB=""
if [ "$1" = "--sb" ]; then SB="$2"; P="$ROOT/Work/sb/$2"; shift 2; fi
T=DinoHunterEditor; [ "$1" = "Game" ] && T=DinoHunter
export MSYS_NO_PATHCONV=1
[ "$T" = "DinoHunterEditor" ] && python Tools/ued.py ${SB:+--sb $SB} stop > /dev/null
if [ -n "$SB" ] && [ "$T" = "DinoHunterEditor" ] && python Tools/sb.py bins "$SB"; then echo "exit 0"; exit 0; fi
LOG="$ROOT/Work/build_${SB:-main}_$T.log"
python Tools/slot.py build -- "C:/Program Files/Epic Games/UE_5.8/Engine/Binaries/DotNET/UnrealBuildTool/UnrealBuildTool.exe" $T Win64 Development "-Project=$P/DinoHunter.uproject" -WaitMutex -NoHotReload > "$LOG" 2>&1
RC=$?
grep -E "error|Error C|fatal|warning|Result:|Total execution" "$LOG" | grep -v "UE_5.8.Engine.*warning" | sort -u | head -${2:-40}
echo "exit $RC (log $LOG)"
exit $RC
