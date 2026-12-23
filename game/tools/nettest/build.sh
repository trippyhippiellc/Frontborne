#!/bin/bash
# Builds the real dedicated server core and the network test matrix harness on Linux with g++.
# The same source list as tools/baseline/build_and_run_linux.sh (cmake/Sources.cmake).
#
# Usage: tools/nettest/build.sh [game-tree] [output-dir]
#   game-tree  a prepared tree (Get-Source.ps1 / Apply-Fork completed). Default: game/ itself.
#   output-dir where the binaries go. Default: /tmp/frontborne-nettest
set -u
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
TREE=${1:-$ROOT}
TREE=$(cd "$TREE" && pwd)
OUT=${2:-/tmp/frontborne-nettest}
JOBS=${FB_JOBS:-$(nproc)}
if [ ! -f "$TREE/cmake/Sources.cmake" ]; then
    echo "ERROR: $TREE is not a prepared Frontborne tree (run Get-Source.ps1 first)." >&2
    exit 2
fi
command -v g++ >/dev/null || { echo "ERROR: g++ is required." >&2; exit 2; }
mkdir -p "$OUT/obj"
CXXFLAGS="-std=c++23 -O1 -DNDEBUG -I$TREE/Shared -I$TREE/vendor/SFSDK/include -I$TREE/vendor/stb -I$TREE/Server/Source"
cat > "$OUT/srcs.txt" <<EOF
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
(cd "$TREE" && ls vendor/SFSDK/src/data/*.cpp) >> "$OUT/srcs.txt"
export TREE OUT CXXFLAGS
compile_one() {
    s="$1"
    o="$OUT/obj/$(echo "$s" | tr '/' '_').o"
    if [ -f "$o" ] && [ "$o" -nt "$TREE/$s" ]; then return 0; fi
    g++ $CXXFLAGS -c "$TREE/$s" -o "$o" 2> "$o.err" || { echo "COMPILE FAILED: $s"; head -25 "$o.err"; return 1; }
    rm -f "$o.err"
}
export -f compile_one
if ! xargs -P "$JOBS" -I{} bash -c 'compile_one "$@"' _ {} < "$OUT/srcs.txt"; then exit 3; fi
g++ -std=c++23 -O1 -DNDEBUG -I"$TREE/Shared" -I"$TREE/vendor/SFSDK/include" -I"$TREE/vendor/stb" \
    -c "$ROOT/tools/nettest/matrix_harness.cpp" -o "$OUT/obj/harness.o" || exit 3
g++ -o "$OUT/FrontborneServer" $(ls "$OUT"/obj/*.o | grep -v harness.o) -lpthread || exit 3
g++ -o "$OUT/matrix_harness" "$OUT/obj/harness.o" $(ls "$OUT"/obj/*.o | grep -v 'main\.cpp\.o' | grep -v harness.o) -lpthread || exit 3
echo "Built $OUT/FrontborneServer and $OUT/matrix_harness"
