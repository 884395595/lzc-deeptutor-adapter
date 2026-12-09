#!/usr/bin/env bash
# Run from any directory. Registry mode expects two already-published images.
set -euo pipefail
cd "$(dirname "$0")/../.."
mkdir -p dist

if [ "$#" -eq 0 ]; then
    exec lzc-cli project build -o dist/deeptutor.lpk
elif [ "$#" -eq 1 ] && [ "$1" = --source ]; then
    # CLI 2.0.9 inspects the final base in Docker's image store after BuildKit
    # finishes. A BuildKit-only cache is insufficient on a fresh workstation.
    if ! docker image inspect python:3.11-slim-bookworm > /dev/null 2>&1; then
        docker pull python:3.11-slim-bookworm
    fi
    python3 scripts/lazycat/prepare.py --source
    exec lzc-cli project build -f dist/lzc-build.source.yml -o dist/deeptutor-source.lpk
elif [ "$#" -eq 2 ]; then
    python3 scripts/lazycat/prepare.py --main-image "$1" --runner-image "$2"
    exec lzc-cli project build -f dist/lzc-build.registry.yml -o dist/deeptutor.lpk
else
    echo "Usage: bash scripts/lazycat/build.sh [--source | MAIN_IMAGE RUNNER_IMAGE]" >&2
    exit 2
fi
