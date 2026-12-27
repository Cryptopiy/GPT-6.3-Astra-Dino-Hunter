#!/bin/bash
# Scripts/camp/pv.sh '<json>'  one preview picture
cd "$(dirname "$0")/../.."; python Tools/slot.py gpu -- "blender.exe" --factory-startup -b --python Scripts/camp/preview.py -- "$1" 2>&1 | grep -E "Error|error|Traceback|line|Saved" | head
