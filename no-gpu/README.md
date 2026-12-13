# vphone without a GPU: lavapipe fixes

To run the virtual iPhone on a machine with no GPU, its screen has to be drawn with Mesa's CPU Vulkan driver, lavapipe. I tested this on an AMD Turin, 32 vCPUs. Out of the box there are three problems:

1. **It does not start.** `run-vphone.sh` pins Vulkan to the NVIDIA driver whenever that driver is installed, even with no NVIDIA card. QEMU then fails with "the host Vulkan driver failed". Fix: set `VK_DRIVER_FILES` to the lavapipe ICD.
2. **It crashes ~2-3 minutes after every boot.** This is a SIGSEGV in a lavapipe rasterizer thread: `lp_rast_shade_quads_mask_sample` calls through a bad pointer. Fedora's Mesa 26.2.8 and Mesa `main` (2026-12-10) both crash.
3. **With only a crash guard, some iOS 26 "glass" panels draw as flat grey slabs.**

## The fixes (all in lavapipe, Mesa 26.2.8)

| Script | What it fixes |
|---|---|
| `fix5-push-keeps-immutable-samplers.py` | **The root cause of the crash and the grey glass.** A pushed descriptor set (`vkCmdPushDescriptorSet`) starts as a byte copy of the set bound before it. That copy overwrote the immutable samplers the new set's layout had written, and descriptor writes never rewrite those. So sampling read a garbage sampler index and jumped through it. The fix writes the immutable samplers back after the copy. Mesa `main` has the same bug. |
| `fix4-bound-sampler-index.py` | A guard: an out-of-range sampler index uses sampler 0 instead of jumping through garbage. With fix 5 it no longer triggers; it's kept as a safety net. |
| `fix1-copy-on-grow.py` | `llvmpipe_register_sampler` grew a table with `realloc` while drawing threads were reading it without a lock. Mesa `main` fixed this the same way. |
| `fix3-lock-registration.py` | Texture and sampler registration ran partly outside the lock. Mesa `main` also locks this. |

With all four fixes there are no crashes, and the screens match what a real GPU draws (mean difference under 1 of 255 grey levels).

## Build

On the host (Fedora 44), run this from the repo root:

```bash
bash no-gpu/build-lavapipe.sh
```

It takes about a minute on 32 vCPUs, plus package installs. It installs to `/opt/mesa-lvp` and leaves the system Mesa alone. The log goes to `~/mesa-build.log`.

Or use the ready-made Fedora 44 build from the release (`mesa-lvp-26.2.8-fixed-fedora44.tgz`):

```bash
sudo tar xzf mesa-lvp-26.2.8-fixed-fedora44.tgz -C /opt
```

Then run the phone with:

```bash
VK_DRIVER_FILES=/opt/mesa-lvp/share/vulkan/icd.d/lvp_icd.x86_64.json LP_NUM_THREADS=8 ./run-vphone.sh
```
