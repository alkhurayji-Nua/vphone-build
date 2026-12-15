# Golden image: from QEMU to a VM the hub can deploy

How `vphone-golden-nogpu-v3` (Google Cloud, `me-central2`, no GPU) is put together, written down from the image itself on 2026-12-15. The hub ([vphone-fleet](https://github.com/alkhurayji-Nua/vphone-fleet), `gcp_nogpu_image` in its config) makes one VM per phone from this image, so it has to contain everything below, already built, with a phone created.

This is a **recipe, not a tested script**: the image was built by hand and these steps are what is on it. Nothing here has been run again from scratch. The phone disk, the firmware cache and the QEMU binary are not in this repo.

## 1. VM

| | |
|---|---|
| OS | Fedora 44 Cloud, kernel 7.3.8 |
| Machine | `n4d-*` (AMD EPYC 9B45, no GPU, no KVM: the iPhone runs under QEMU TCG) |
| Boot disk | 150 GB `hyperdisk-balanced` |
| Login | OS Login (`enable-oslogin=TRUE`). Fedora's OS Login is not in PAM, so it gives no sudo: the hub's startup script writes `/etc/sudoers.d/90-vphone-fleet-hub` for its own service account. |

The image still has NVIDIA packages (`akmod-nvidia`, `xorg-x11-drv-nvidia-cuda`) from the GPU image it descends from. They are not needed, and they are why `run-vphone.sh` pins Vulkan to NVIDIA: always start QEMU with `VK_DRIVER_FILES` set to lavapipe (step 5).

## 2. Packages and kernel modules

- `vphone-linux`'s `./setup/setup.sh` installs its own build dependencies.
- Extras on the image: `fuse-sshfs socat tailscale podman java-latest-openjdk-headless android-tools perf vulkan-tools`.
- `/etc/modules-load.d/`: `vhost_vsock`, `loop`, `dm_mod`. `vhci-hcd` (USB/IP) is needed while a phone is being created.

## 3. The `vphone` account

A neutral account, not a person's: `vphone`, uid/gid 2000, home `/home/vphone`, lingering enabled (`loginctl enable-linger vphone`) so phones survive logouts. The engine, the checkout, the phone and the Android SDK all live under it. (The hub config says `engine_user: vphone`.)

Sudo: `/etc/sudoers.d/90-vphone-admin` gives it `NOPASSWD:ALL` on the image. A narrower file for `create-vm.sh` only is `deploy/sudoers.example` in vphone-fleet.

## 4. QEMU, built here

```bash
git clone https://github.com/YahiaAngelo/vphone-linux /home/vphone/vphone-linux
cd /home/vphone/vphone-linux && git checkout 5c4e0ec
git apply /path/to/vphone-build/patches/vphone-linux-speed.patch     # -O3 + LTO, TB cache
git submodule update --init qemu reims-vgpu metal2vulkan
git -C qemu apply /path/to/vphone-build/patches/qemu-apple-gfx-frame-socket.patch   # frame stream
./setup/setup.sh        # also runs build.sh
```

- `qemu-apple-gfx-frame-socket.patch` is the display stream the engine uses for the live view (`VPHONE_FRAME_SOCK`, see the README). It applies cleanly to the pinned `qemu-vphone` commit `be35519d2e`.
- Then the PGO build: `pgo/build-pgo.sh gen`, run and use a phone with that binary, shut it down cleanly, `pgo/build-pgo.sh use`. The result is `qemu/build-pgogen/qemu-system-aarch64`, which the image uses instead of `qemu/build/`. The engine is pointed at it with `"qemu": "..."` in its `config.json` (`deploy/config.example.json`).
- The PGO profile data (`.gcda`) is gone from the image. Retraining gives a slightly different binary; the profile is not reproducible, only the flags are.
- The binary is built with `-march=native` on EPYC 9B45. Do not copy it to another CPU family: rebuild, or use `QEMU_MARCH=x86-64-v3`.

## 5. No-GPU graphics

Install the patched lavapipe from this repo's `no-gpu/` (the release tarball or `no-gpu/build-lavapipe.sh`) to `/opt/mesa-lvp`. The engine sets `VK_DRIVER_FILES=/opt/mesa-lvp/share/vulkan/icd.d/lvp_icd.x86_64.json` for the phone's QEMU.

## 6. Services

| File | Where | What |
|---|---|---|
| `vphone-pin`, `vphone-pin.service` | `/usr/local/sbin/`, `/etc/systemd/system/` (enable it) | Pins vCPU n to physical core n and the helper threads to the sibling hyper-threads, re-applied every 5 s. Needs `tools/pin-threads.sh` from the vphone-linux checkout. |
| `vphone-fleet.service` (vphone-fleet `deploy/`) | `~vphone/.config/systemd/user/` | The engine. |
| drop-in `vphone-fleet.service.d/*.conf` | next to it | `VPHONE_FLEET_QMP_FAST_SCREEN=1`, `VPHONE_FLEET_STREAM_SCREEN=1`, `VPHONE_FLEET_SCREEN_MAX_INFLIGHT=1`, `VPHONE_FLEET_SCREEN_MAX_FPS=4`. |

Huge pages for guest RAM (`/dev/shm` with `huge=advise`) are not baked in: the hub's startup script remounts it and adds it to `/etc/fstab` at deploy time.

The image also carries `vphone-budget.timer` (a $50 cost guard inherited from the first GPU VM, its rates are for g2 machines). It is not needed and not included here.

## 7. The phone and the seal

1. `./setup/create-vm.sh --list`, then `./setup/create-vm.sh --frida` (or without `--frida`): iPhone 16 `iPhone17,3`, iOS 26.6.2. It downloads ~12 GB of firmware and takes a long time. The image's phone is `First-vPhone` in `/home/vphone/vphone-setup-work/devices/`, and the hub starts that name.
2. Android phones are not in the image: the hub deploys them from the Android SDK on the VM (`system-images;android-N;google_apis_playstore;x86_64`).
3. Seal it before taking the image: remove the engine's token and SSH host keys, so every VM made from it generates its own (`rm -f /etc/ssh/ssh_host_*`, delete the engine's state token). The hub's `ondemand.py` assumes both are absent.
4. Create the image from the stopped VM's disk, in the family `vphone-golden-nogpu`.
