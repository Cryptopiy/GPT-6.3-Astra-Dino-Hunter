#!/bin/bash
# everything after the painted views: full.sh <species> <picture tag> [first stages, default "refine vertex"]
cd "$(dirname "$0")/../.."; S=$1; TAG=$2; L=Work/dinos/$S; W=$(cygpath -m "$PWD")/$L; R="bash Scripts/dinokit/run.sh"; ok() { echo "FAILED $1"; grep -v "slot\]" "$1" | tail -8; exit 1; }
$R $L/log_a.txt gpu Scripts/dinokit/chain.py $S ${3:-refine vertex} || ok $L/log_a.txt
$R $L/log_b.txt cpu Scripts/dinokit/chain.py $S ${4:-retopo parts uvin} || ok $L/log_b.txt
python Tools/slot.py blender -- blender.exe --factory-startup -b -t 4 --python Scripts/dinokit/uvmap_bl.py -- "$W/uvin.npz" "$W/uvout.npz" > $L/log_unwrap.txt 2>&1 || ok $L/log_unwrap.txt
$R $L/log_c.txt - Scripts/dinokit/game.py $S --stage uvout || ok $L/log_c.txt
$R $L/log_d.txt gpu Scripts/dinokit/chain.py $S tex small mesh || ok $L/log_d.txt
python Scripts/dinokit/render.py $S --set compare --tag $TAG --samples 48 && python Scripts/dinokit/render.py $S --set head --tag $TAG --samples 48
python Scripts/dinokit/anatomy.py $S; grep -hv "slot\]" $L/log_a.txt $L/log_b.txt $L/log_c.txt $L/log_d.txt | grep -v "no painted\|gain"
