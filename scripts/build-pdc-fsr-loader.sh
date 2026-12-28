#!/usr/bin/env bash
# Build the stand-in for AMD's FSR Vulkan loader that gives the SDK the GPU family under Proton
# (native/pdc-fsr-loader) as a Windows x64 DLL at <outdir>/pdc-fsr-loader.dll. Cross-compiles with `zig cc`.
#
# Usage: build-pdc-fsr-loader.sh [outdir]
set -euo pipefail
command -v zig >/dev/null 2>&1 || { echo "missing required tool: zig" >&2; exit 1; }
here="$(cd "$(dirname "$0")/.." && pwd)"
mkdir -p "${1:-bin}"
outdir="$(cd "${1:-bin}" && pwd)"
# -s also leaves out the build timestamp: Panel compares the DLL by hash, so the same source must give the same file.
zig cc -target x86_64-windows-gnu -O2 -shared -s -Wall -Werror -Wno-unused-function \
  -o "$outdir/pdc-fsr-loader.dll" "$here/native/pdc-fsr-loader/pdc_fsr_loader.c"
rm -f "$outdir"/pdc*fsr*loader.lib "$outdir"/pdc*fsr*loader.pdb
