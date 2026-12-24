#!/bin/bash

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
BUILD_DIR="$REPO_ROOT/src/cpp/thruster/build"

"$SCRIPT_DIR/compile_protos.sh"
cmake -S "$REPO_ROOT/src/cpp/thruster" -B "$BUILD_DIR"
cmake --build "$BUILD_DIR" -j"$(nproc)"
