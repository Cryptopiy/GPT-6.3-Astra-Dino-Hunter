#!/bin/bash
# Compile through the shared farm (Tools/farm.py). Called by Tools/build.sh [--sb <name>]; without a sandbox: ready DLLs for the main project.
export MSYS_NO_PATHCONV=1
if [ "$1" = "main" ]; then python Tools/ued.py stop > /dev/null; else python Tools/ued.py --sb "$1" stop > /dev/null; fi
python Tools/farm.py "$1"; exit $?
