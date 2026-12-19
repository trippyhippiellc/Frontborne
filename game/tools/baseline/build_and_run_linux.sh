#!/bin/bash
# Phase 1 baseline check on Linux: builds the real dedicated server core and the two-client
# protocol harness with g++, starts the server offline, runs the harness and stops the server.
#
# Usage: tools/baseline/build_and_run_linux.sh [game-tree]
#   game-tree: a prepared tree (Get-Source.ps1 equivalent done). Default: the game/ folder itself.
# Env: FB_DATA  data folder with maps (default: <tree>/baseline-data, generated with mapgen if empty)
#      FB_PORT  server port (default 27240)
#      FB_JOBS  parallel compile jobs (default nproc)
set -u
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
TREE=${1:-$ROOT}
TREE=$(cd "$TREE" && pwd)
PORT=${FB_PORT:-27240}
JOBS=${FB_JOBS:-$(nproc)}
WORK=$(mktemp -d /tmp/frontborne-baseline-XXXXXX)
mkdir -p "$WORK/obj"
trap 'kill ${SERVER_PID:-0} 2>/dev/null; rm -rf "$WORK"' EXIT

if [ ! -f "$TREE/cmake/Sources.cmake" ]; then
    echo "ERROR: $TREE is not a prepared Frontborne tree (run Get-Source.ps1 first)." >&2
    exit 2
fi
command -v g++ >/dev/null || { echo "ERROR: g++ is required." >&2; exit 2; }

# ---- data folder ----
DATA=${FB_DATA:-$TREE/baseline-data}
if [ ! -f "$DATA/area/area_900.sff" ]; then
    echo "Generating synthetic map data in $DATA (mapgen, about 3 minutes)..."
    mkdir -p "$DATA/area" "$DATA/lobby" "$DATA/weapon"
    (cd "$TREE" && python3 tools/mapgen.py --all --install "$DATA") || { echo "mapgen failed" >&2; exit 2; }
fi

# ---- build the server and the harness (same sources as cmake/Sources.cmake) ----
CXXFLAGS="-std=c++23 -O1 -DNDEBUG -I$TREE/Shared -I$TREE/vendor/SFSDK/include -I$TREE/vendor/stb -I$TREE/Server/Source"
cat > "$WORK/srcs.txt" <<EOF
Shared/Engine/Core/Log.cpp
Shared/Engine/Core/Time.cpp
Shared/Engine/Core/Strings.cpp
Shared/Engine/Core/FileSystem.cpp
Shared/Engine/Core/Config.cpp
Shared/Engine/Core/CrashHandler.cpp
Shared/Engine/Core/Xml.cpp
Shared/Engine/Core/Crypto.cpp
Shared/Engine/Core/Ed25519.cpp
Shared/Engine/Core/Json.cpp
Shared/Engine/Physics/CollisionMesh.cpp
Shared/Engine/Asset/ImageDecode.cpp
Shared/Engine/Asset/ModelFile.cpp
Shared/Engine/Asset/TextureFile.cpp
Shared/Engine/Net/Socket.cpp
Shared/Engine/Net/Connection.cpp
Shared/Engine/Net/NetHost.cpp
Shared/Engine/Net/Https.cpp
Shared/SF/Data.cpp
Shared/SF/Image.cpp
Shared/SF/Lma.cpp
Shared/SF/Level.cpp
Shared/SF/Model.cpp
Shared/SF/UiData.cpp
Shared/SF/ClanMarks.cpp
Shared/SF/Tables.cpp
Shared/SF/SoundTables.cpp
Shared/Game/Rules.cpp
Shared/Game/Events.cpp
Shared/Game/Modes.cpp
Shared/Game/Items.cpp
Shared/Game/Protocol.cpp
Shared/Game/Replay.cpp
Shared/Game/Navigation.cpp
Shared/Game/Movement.cpp
Shared/Game/Ballistics.cpp
Shared/Game/SoldierHit.cpp
Shared/Game/Wear.cpp
Shared/Game/Shop.cpp
Shared/Game/Registry.cpp
Shared/Game/DevContent.cpp
Shared/Game/TvasJson.cpp
Shared/Game/TvasProto.cpp
Shared/Game/Tvas.cpp
Shared/Game/Pack.cpp
Shared/Game/PackMount.cpp
Server/Source/Accounts.cpp
Server/Source/Server.cpp
Server/Source/Social.cpp
Server/Source/Shop.cpp
Server/Source/Staff.cpp
Server/Source/TvasLink.cpp
Server/Source/Content.cpp
Server/Source/Maps.cpp
Server/Source/Bots.cpp
Server/Source/Match.cpp
Server/Source/Modes.cpp
Server/Source/main.cpp
EOF
(cd "$TREE" && ls vendor/SFSDK/src/data/*.cpp) >> "$WORK/srcs.txt"
export TREE WORK CXXFLAGS
compile_one() {
    s="$1"
    o="$WORK/obj/$(echo "$s" | tr '/' '_').o"
    g++ $CXXFLAGS -c "$TREE/$s" -o "$o" 2> "$o.err" || { echo "COMPILE FAILED: $s"; head -15 "$o.err"; return 1; }
}
export -f compile_one
if ! xargs -P "$JOBS" -I{} bash -c 'compile_one "$@"' _ {} < "$WORK/srcs.txt"; then exit 3; fi
echo "Compiled the shared/server core with g++ $(g++ -dumpversion)."

g++ -std=c++23 -O1 -DNDEBUG -I"$TREE/Shared" -I"$TREE/vendor/SFSDK/include" -I"$TREE/vendor/stb" \
    -c "$ROOT/tools/baseline/protocol_harness.cpp" -o "$WORK/obj/harness.o" || exit 3
g++ -o "$WORK/FrontborneServer" $(ls "$WORK"/obj/*.o | grep -v harness.o) -lpthread || exit 3
g++ -o "$WORK/harness" "$WORK/obj/harness.o" $(ls "$WORK"/obj/*.o | grep -v 'main\.cpp\.o' | grep -v harness.o) -lpthread || exit 3

# ---- run the server offline and the harness against it ----
RUNDIR="$WORK/run"
mkdir -p "$RUNDIR"
ln -s "$DATA" "$RUNDIR/data"
printf 'name = Baseline Server\nport = %s\n' "$PORT" > "$RUNDIR/server.cfg"
"$WORK/FrontborneServer" --dir "$RUNDIR" --offline > "$WORK/server.log" 2>&1 &
SERVER_PID=$!
for i in $(seq 1 50); do
    grep -q 'Running on UDP' "$WORK/server.log" && break
    sleep 0.1
done
if ! grep -q 'Running on UDP' "$WORK/server.log"; then
    echo "Server did not start:"; cat "$WORK/server.log"; exit 4
fi
"$WORK/harness" "$PORT"
RC=$?
kill "$SERVER_PID" 2>/dev/null
wait "$SERVER_PID" 2>/dev/null
echo "Harness exit code: $RC"
exit $RC
