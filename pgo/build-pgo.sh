#!/bin/bash
# Profile-guided QEMU build, the steps README section 2 describes, as a script.
#
#   pgo/build-pgo.sh gen    build an instrumented QEMU in $VPHONE_LINUX/qemu/build-pgogen
#   (run a phone with it, use it, shut it down cleanly: see README section 2)
#   pgo/build-pgo.sh use    reconfigure the same folder with the profile and rebuild: the final binary
#
# Same configure flags as vphone-linux's build.sh (checked against 5c4e0ec) plus the speed flags of
# patches/vphone-linux-speed.patch. Run vphone-linux's ./build.sh once first: it builds reims-vgpu, which this links.
# Run as a script for vphone-golden-nogpu-v3 on 2026-12-30 (gen, training, use, on c4d-highcpu-32 / EPYC 9B45).
# The earlier binary came from these exact flags, run by hand on 2026-12-09/10.
set -euo pipefail
MODE=${1:?usage: build-pgo.sh gen|use}
VPHONE_LINUX=${VPHONE_LINUX:-$HOME/vphone-linux}
PGO_DIR=${PGO_DIR:-$HOME/vphone-pgo}                 # where the .gcda profile is written and read
B=$VPHONE_LINUX/qemu/build-pgogen
OPT="-O3 -march=${QEMU_MARCH:-native} -mtune=native -fno-plt -fno-semantic-interposition"
case $MODE in
  gen) PGO="-fprofile-generate -fprofile-update=prefer-atomic -fprofile-dir=$PGO_DIR"; mkdir -p "$PGO_DIR" ;;
  use) [ -d "$PGO_DIR" ] && [ -n "$(find "$PGO_DIR" -name '*.gcda' -print -quit)" ] \
         || { echo "no .gcda files in $PGO_DIR: run the instrumented build and shut it down cleanly first" >&2; exit 1; }
       PGO="-fprofile-use -fprofile-partial-training -fprofile-correction -Wno-missing-profile -fprofile-dir=$PGO_DIR" ;;
  *) echo "usage: build-pgo.sh gen|use" >&2; exit 2 ;;
esac
mkdir -p "$B"
cd "$B"
rm -f build.ninja            # reconfigure with the other mode's flags, in the same folder
PKG_CONFIG_PATH="$VPHONE_LINUX/reims-vgpu/target/dist-vulkan/lib/pkgconfig" ../configure \
  --target-list=aarch64-softmmu --enable-pvg --enable-lzfse --enable-slirp --enable-libssh --enable-zstd \
  --enable-nettle --enable-gnutls --enable-gtk --enable-sdl --disable-werror --disable-qom-cast-debug \
  -Dbuildtype=release --enable-lto --disable-pie \
  "--extra-cflags=$OPT $PGO" "--extra-ldflags=$OPT $PGO"
rm -f qemu-system-aarch64     # reims-vgpu is linked statically and ninja may miss a new archive
ninja qemu-system-aarch64
echo "== done: $B/qemu-system-aarch64"
# An if, not `[ ... ] && echo`: as the script's last command that would return 1 in use mode (a good build, exit 1).
if [ "$MODE" = gen ]; then
  echo "Next: QEMU=$B/qemu-system-aarch64 ./run-vphone.sh ..., use the phone, shut it down cleanly, then: $0 use"
fi
