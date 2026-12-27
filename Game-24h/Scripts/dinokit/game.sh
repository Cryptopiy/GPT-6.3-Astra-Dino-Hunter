#!/bin/bash
# game mesh of one species: game.sh <species> [stages before the unwrap, default retopo,parts,uvin] [verts]
cd "$(dirname "$0")/../.."; S=$1; W="$PWD/Work/dinos/$S"; W=$(cygpath -m "$W"); ST=${2:-retopo,parts,uvin}; V=${3:-110000}; R="bash Scripts/dinokit/run.sh"
$R "Work/dinos/$S/log_game.txt" cpu Scripts/dinokit/game.py $S --stage $ST --verts $V || { tail -5 "Work/dinos/$S/log_game.txt"; exit 1; }
python Tools/slot.py blender -- blender.exe --factory-startup -b -t 4 --python Scripts/dinokit/uvmap_bl.py -- "$W/uvin.npz" "$W/uvout.npz" > "Work/dinos/$S/log_unwrap.txt" 2>&1 || { tail -5 "Work/dinos/$S/log_unwrap.txt"; exit 1; }
$R "Work/dinos/$S/log_pack.txt" cpu Scripts/dinokit/game.py $S --stage uvout; grep -hv "slot\]" "Work/dinos/$S/log_game.txt"; grep -h "^uv" "Work/dinos/$S/log_unwrap.txt"; grep -hv "slot\]" "Work/dinos/$S/log_pack.txt"
