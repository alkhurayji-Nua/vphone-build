# vphone-build

My build of [vphone-linux](https://github.com/YahiaAngelo/vphone-linux) (virtual iPhone in QEMU on Linux), tuned for speed. This repo has no firmware, phone disks or snapshots, only the changes to the build.

| | |
|---|---|
| `patches/vphone-linux-speed.patch` | Faster QEMU build (`build.sh`) and a RAM-aware translation cache (`run-vphone.sh`) |
| `patches/qemu-apple-gfx-frame-socket.patch` | QEMU display stream: the newest frame to a unix socket (`VPHONE_FRAME_SOCK`), for the hub's live view |
| `pgo/build-pgo.sh` | Profile-guided QEMU build (section 2) as a script |
| `no-gpu/` | Patched Mesa lavapipe, to run the phone on a machine without a GPU |
| `golden-image/` | How the Google Cloud golden image is put together, from QEMU to a VM the hub can deploy |

Tested on vphone-linux `5c4e0ec` (upstream `main` as of 2026-12-13), Fedora 44, x86_64.

## 1. Get vphone-linux and apply the patch

```bash
git clone https://github.com/YahiaAngelo/vphone-linux ~/vphone-linux
```

```bash
cd ~/vphone-linux && git apply ~/vphone-build/patches/vphone-linux-speed.patch
```

```bash
./setup/setup.sh
```

What the patch changes:

- **`build.sh`** builds QEMU as a release build with `-O3 -march=native -mtune=native`, LTO, no PIE, `-fno-plt -fno-semantic-interposition`. The vCPU threads spend about half their time in QEMU's own C, so this shows directly in guest speed: about 23% faster on compute. (`-O2` gave nothing.) It reconfigures by itself when the flags change.
  - `QEMU_OPT=0` gives QEMU's stock flags.
  - `QEMU_MARCH=x86-64-v3` builds for a CPU baseline instead of `native`, to copy the binary to other machines.
- **`run-vphone.sh`** uses a 1 GiB TCG translation cache instead of 2 GiB on hosts with less than 12 GiB RAM, which avoids swapping. `TB_SIZE=...` still overrides it. It also names QEMU's threads (`debug-threads=on`), so `top -H` shows which thread is busy.

Then create a phone as usual:

```bash
./setup/create-vm.sh --list
```

```bash
./setup/create-vm.sh
```

## 1b. Frame stream (live view)

`patches/qemu-apple-gfx-frame-socket.patch` is for vphone-linux's `qemu` submodule (`qemu-vphone`, commit `be35519d2e`): `git -C ~/vphone-linux/qemu apply ~/vphone-build/patches/qemu-apple-gfx-frame-socket.patch`, then rebuild. With `VPHONE_FRAME_SOCK=/path/frames.sock` set, QEMU listens on that unix socket (`<path>.<n>` for display n; mode 0600). A client sends one byte for each frame it wants; QEMU waits for a frame newer than the last it sent (1 s at most), renders it on its own thread without the main loop and replies with a header of `u32 magic 'VFR1', u32 width, u32 height, u32 stride, u64 guest presents, u64 0`, then `height` rows of `stride` bytes of BGRA8. Unset, nothing changes. The hub's engine is the client (vphone-fleet `engine.py`).

## 2. Optional: profile-guided build (PGO)

`pgo/build-pgo.sh gen` and `pgo/build-pgo.sh use` do steps 1 and 3 below (same flags as the by-hand build; used as a script for the 2026-12-30 golden image).


About the same gain again on top of `-O3`/LTO. I did this by hand. These are the steps and flags, not a script. Run them from `~/vphone-linux/qemu` with the same `PKG_CONFIG_PATH` that `build.sh` uses for reims-vgpu.

1. Configure an instrumented build in `build-pgogen/`. Use `build.sh`'s configure flags, and add these to `--extra-cflags`: `-fprofile-generate -fprofile-update=prefer-atomic -fprofile-dir=$HOME/vphone-pgo`. Also pass `--extra-ldflags=-fprofile-generate`. Then build it with `ninja -C build-pgogen`.
2. Run the phone with that binary: `QEMU=~/vphone-linux/qemu/build-pgogen/qemu-system-aarch64 ./run-vphone.sh ...`. Boot it, scroll, and open and use some apps. Then **shut it down cleanly**: the profile is written when QEMU exits.
3. Reconfigure the same folder with `-fprofile-use -fprofile-partial-training -fprofile-correction -Wno-missing-profile -fprofile-dir=$HOME/vphone-pgo` in both cflags and ldflags, in place of the generate flags. Rebuild it, and run the phone with `QEMU=` pointing at that binary from now on.

## 3. Host tuning

- **CPU power profile.** Make sure the host isn't in power-saver mode. Mine was capped at 2.5 GHz without turbo, and that cost more than any build flag.
- **Huge pages for guest RAM:** `sudo mount -o remount,huge=advise /dev/shm`. This is lost on reboot.
- **Single-core speed matters most.** The iPhone runs under QEMU TCG (no KVM on x86), and tap and app-launch speed is bound by one emulated core. A faster CPU beats more cores.
- **Benchmark carefully.** iOS background work makes results vary by ±30% between boots, so compare over several reboots before trusting a difference.


## 4. No GPU

See [no-gpu/README.md](no-gpu/README.md). In short: run `bash no-gpu/build-lavapipe.sh` on the host (Fedora 44), then start the phone with this:

```bash
VK_DRIVER_FILES=/opt/mesa-lvp/share/vulkan/icd.d/lvp_icd.x86_64.json LP_NUM_THREADS=8 ./run-vphone.sh
```

A ready-made build for Fedora 44 is attached to this repo's release.
