#!/bin/bash
# build-lavapipe.sh: Mesa 26.2.8's lavapipe (the version Fedora 44 ships) with the four fixes in this
# folder, built alone and installed to /opt/mesa-lvp. The system Mesa is left as is. Run it on the
# server (Fedora 44) with this folder's fix*.py next to it:  bash no-gpu/build-lavapipe.sh
# Then run the phone with:
#   VK_DRIVER_FILES=/opt/mesa-lvp/share/vulkan/icd.d/lvp_icd.x86_64.json LP_NUM_THREADS=8 ./run-vphone.sh ...
set -euxo pipefail
FIXES=${FIXES:-$(cd "$(dirname "$0")" && pwd)}
exec > ~/mesa-build.log 2>&1
sudo dnf install -y --setopt=install_weak_deps=False meson ninja-build gcc gcc-c++ llvm-devel \
  python3-mako python3-pyyaml python3-packaging bison flex glslang libzstd-devel zlib-ng-compat-devel \
  expat-devel libdrm-devel elfutils-libelf-devel spirv-tools-devel systemd-devel
mkdir -p ~/mesa-src && cd ~/mesa-src && rm -rf mesa-26.2.8
[ -f mesa.tar.xz ] || curl -fL -o mesa.tar.xz https://archive.mesa3d.org/mesa-26.2.8.tar.xz
tar xf mesa.tar.xz
cd mesa-26.2.8
python3 "$FIXES/fix1-copy-on-grow.py" src/gallium/drivers/llvmpipe/lp_texture_handle.c
python3 "$FIXES/fix3-lock-registration.py" src/gallium/drivers/llvmpipe/lp_texture_handle.c
python3 "$FIXES/fix4-bound-sampler-index.py" src/gallium/auxiliary/gallivm/lp_bld_jit_sample.c
python3 "$FIXES/fix5-push-keeps-immutable-samplers.py" .
meson setup build -Dprefix=/opt/mesa-lvp -Dbuildtype=release -Db_ndebug=true \
  -Dgallium-drivers=llvmpipe -Dvulkan-drivers=swrast -Dplatforms= \
  -Dglx=disabled -Degl=disabled -Dgbm=disabled -Dgles1=disabled -Dgles2=disabled -Dopengl=false \
  -Dllvm=enabled -Dshared-llvm=enabled -Dvideo-codecs= -Dvulkan-layers= -Dtools= -Dbuild-tests=false
ninja -C build
sudo ninja -C build install
ls -la /opt/mesa-lvp/lib64/libvulkan_lvp.so
echo BUILD_DONE
