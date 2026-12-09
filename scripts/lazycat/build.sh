#!/usr/bin/env bash
# Run from any directory. Registry mode expects two already-published images.
set -euo pipefail
cd "$(dirname "$0")/../.."

if [ "$#" -eq 0 ]; then
    exec lzc-cli project build -o dist/deeptutor.lpk
elif [ "$#" -eq 2 ]; then
    python3 scripts/lazycat/prepare.py --main-image "$1" --runner-image "$2"
    exec lzc-cli project build -f dist/lzc-build.registry.yml -o dist/deeptutor.lpk
else
    echo "Usage: bash scripts/lazycat/build.sh [MAIN_IMAGE RUNNER_IMAGE]" >&2
    exit 2
fi
