#!/usr/bin/env bash
# Build the MHGU Recomp engine module that gives AMD's FSR SDK the GPU family under Proton
# (native/pdc-gpuinfo) as a Windows x64 DLL at <outdir>/pdc-gpuinfo.dll. Cross-compiles with `zig cc`.
#
# Usage: build-pdc-gpuinfo.sh [outdir]
set -euo pipefail
command -v zig >/dev/null 2>&1 || { echo "missing required tool: zig" >&2; exit 1; }
here="$(cd "$(dirname "$0")/.." && pwd)"
mkdir -p "${1:-bin}"
outdir="$(cd "${1:-bin}" && pwd)"
# -s also leaves out the build timestamp: Panel compares the DLL by hash, so the same source must give the same file.
zig cc -target x86_64-windows-gnu -O2 -shared -s -Wall -Werror -Wno-unused-function \
  -o "$outdir/pdc-gpuinfo.dll" "$here/native/pdc-gpuinfo/pdc_gpuinfo.c"
rm -f "$outdir"/pdc*gpuinfo.lib "$outdir"/pdc*gpuinfo.pdb
