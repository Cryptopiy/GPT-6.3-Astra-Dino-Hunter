#!/bin/sh
# Repeat the build until it is through: finished parts are cached, and the shared machine sometimes has no memory left.
cd "$(dirname "$0")/../.." || exit 1
for i in 1 2 3 4 5 6 7 8; do python Tools/guard.py 3 -- python Assets/rifle/build.py "$@" && exit 0; sleep 15; done; exit 1
