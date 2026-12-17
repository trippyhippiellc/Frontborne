#!/usr/bin/env bash
# Builds and runs the Frontborne research diagnostic harness against the compiled
# OpenSF-Server Shared/ objects. Requires:
#   - _research/OpenSF-Server cloned and built for Linux with Tools/build_linux.py
#     (objects in _research/OpenSF-Server/build-linux/x86_64)
#   - ZIG pointing at a Zig 0.15.x binary (default: /tmp/zig/zig-x86_64-linux-0.15.2/zig)
# Usage: tools/diag/run_diag.sh
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
SRV="$ROOT/_research/OpenSF-Server"
ZIG="${ZIG:-/tmp/zig/zig-x86_64-linux-0.15.2/zig}"
OBJ="$SRV/build-linux/x86_64"
OUT="$ROOT/logs/diag"
mkdir -p "$OUT"

if [ ! -x "$ZIG" ]; then echo "Zig not found at $ZIG (set ZIG=...)"; exit 2; fi
if [ ! -d "$OBJ" ]; then echo "Server objects not found at $OBJ (run Tools/build_linux.py first)"; exit 2; fi

# Link only the Shared/ and SFSDK objects (not Server/Source, not Tools/lsfpack).
OBJS=()
for f in "$OBJ"/*.o; do
    case "$(basename "$f")" in
        *-main.cpp.o|*-Server.cpp.o|*-Accounts.cpp.o|*-Social.cpp.o|*-Shop.cpp.o|*-Staff.cpp.o|*-TvasLink.cpp.o|*-Content.cpp.o|*-Maps.cpp.o|*-Bots.cpp.o|*-Match.cpp.o|*-Modes.cpp.o) ;;
        *) OBJS+=("$f") ;;
    esac
done

"$ZIG" c++ -target x86_64-linux-gnu.2.28 -std=c++23 -O1 -pthread \
    -I "$SRV/Shared" -I "$SRV/vendor/SFSDK/include" -I "$SRV/vendor/stb" \
    "$ROOT/tools/diag/main.cpp" "${OBJS[@]}" -o "$OUT/frontborne_diag" 2> "$OUT/build.log" || {
        echo "Diagnostic build failed; see $OUT/build.log"; tail -30 "$OUT/build.log"; exit 1; }

"$OUT/frontborne_diag" | tee "$OUT/diag-output.txt"
