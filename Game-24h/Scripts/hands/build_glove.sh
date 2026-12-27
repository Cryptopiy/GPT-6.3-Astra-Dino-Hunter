#!/bin/bash
# base mesh of the glove, from the field to uv and skin weights (run from the game folder)
set -e
R="python Scripts/hands/run.py"; B="blender.exe"
[ "$1" = full ] && { $R cpu Scripts/hands/mesh.py; python Tools/slot.py blender -- "$B" --factory-startup -b --python Scripts/hands/retopo.py -- Work/hands/glove_dense.npz Work/hands/glove_quads.npz 17000 | tail -3; }
$R cpu Scripts/hands/cut.py
python Tools/slot.py blender -- "$B" --factory-startup -b --python Scripts/hands/unwrap.py -- Work/hands/glove_cut.npz Work/hands/glove_uv.npz | tail -3
$R cpu Scripts/hands/skin.py
