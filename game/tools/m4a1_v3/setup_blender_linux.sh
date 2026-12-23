#!/usr/bin/env bash
# Blender 5.1.1 setup recipe for Linux (used for the M4A1 V3 export in this workspace).
# Usage: setup_blender_linux.sh /tmp/v3ref
# Not tested on Windows; on Windows use the installed Blender 5.1.1.
set -euo pipefail
PREFIX="${1:-/tmp/v3ref}"
mkdir -p "$PREFIX/bl" "$PREFIX/libs"
cd "$PREFIX/bl"
if [ ! -x "$PREFIX/bl/blender-5.1.1-linux-x64/blender" ]; then
  curl -fSL -o blender.tar.xz "https://download.blender.org/release/Blender5.1/blender-5.1.1-linux-x64.tar.xz"
  tar -xf blender.tar.xz
fi
BL="$PREFIX/bl/blender-5.1.1-linux-x64/blender"
LIBS="$PREFIX/libs/root/usr/lib/x86_64-linux-gnu"
# Blender 5.1.1 on Ubuntu 24.04 needs a few X11/GL libraries that the tarball does not ship.
# The workspace image could not use apt-get download, so the .deb packages were fetched from
# deb.debian.org and extracted with dpkg-deb -x into $PREFIX/libs. This recipe does the same
# when ldd reports missing libraries.
if ldd "$BL" 2>/dev/null | grep -q "not found"; then
  echo "Missing libraries:"; ldd "$BL" | grep "not found" || true
  PKGS="libx11-6 libxrender1 libxfixes3 libxi6 libxkbcommon0 libsm6 libice6 libxext6 libgl1 libglvnd0 libglx0 libegl1 libxxf86vm1 libxau6 libxdmcp6 libbsd0 libmd0 libxcb1"
  mkdir -p "$PREFIX/debs"
  for p in $PKGS; do
    (cd "$PREFIX/debs" && apt-get download "$p" >/dev/null 2>&1) || \
      echo "Could not download $p with apt; fetch the .deb for $p from deb.debian.org/debian/pool and run: dpkg-deb -x <deb> $PREFIX/libs"
  done
  for d in "$PREFIX"/debs/*.deb; do [ -e "$d" ] && dpkg-deb -x "$d" "$PREFIX/libs"; done
fi
export LD_LIBRARY_PATH="$LIBS${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
"$BL" --version | head -1
cat <<EOF
Use:
  export LD_LIBRARY_PATH=$LIBS
  $BL -b --factory-startup --python-exit-code 1 -P game/tools/m4a1_v3/m4v3_export.py -- \\
      --src ref/test1.blend --out game/assets/m4a1_v3/out --evidence docs/evidence/m4a1_v3 --render
EOF
