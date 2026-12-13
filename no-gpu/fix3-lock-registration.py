# lvp-patch3.py FILE: backport Mesa main's locking of lavapipe's sampler matrix (after lvp-patch.py).
#
# In Mesa 26.2.8, llvmpipe_register_texture() and llvmpipe_register_sampler() take the matrix lock
# only for their second half: the search, the texture list's and sampler list's realloc and the
# sampler_count increment run unlocked. Two threads creating views or samplers at once then leave the
# counts and the per-texture sample_functions arrays out of step, with NULL entries that a draw
# later calls through (SIGSEGV at 0x100 in a rasterizer thread), and get_sample_function() reads
# matrix->samplers under the lock while an unlocked realloc moves it. Mesa main holds the lock
# across each registration and the lookup that follows; this does the same.
import sys

path = sys.argv[1]
src = open(path).read()

edits = [
    # The registration functions no longer lock: their callers hold the lock.
    ("   simple_mtx_lock(&matrix->lock);\n\n   if (entry->sampled) {",
     "   if (entry->sampled) {"),
    ("   simple_mtx_unlock(&matrix->lock);\n}\n\nstatic void\nllvmpipe_register_sampler(",
     "}\n\nstatic void\nllvmpipe_register_sampler("),
    ("   matrix->samplers[matrix->sampler_count - 1] = *state;\n\n   simple_mtx_lock(&matrix->lock);\n",
     "   matrix->samplers[matrix->sampler_count - 1] = *state;\n\n"),
    ("   simple_mtx_unlock(&matrix->lock);\n}\n\nstatic void\nregister_sample_key(",
     "}\n\nstatic void\nregister_sample_key("),
    # llvmpipe_create_texture_handle: lock across register + lookup, for the view and the sampler.
    ("      llvmpipe_register_texture(ctx, &state, true);\n",
     "      simple_mtx_lock(&matrix->lock);\n      llvmpipe_register_texture(ctx, &state, true);\n"),
    ("      assert(found);\n   }\n\n   if (sampler) {",
     "      simple_mtx_unlock(&matrix->lock);\n      assert(found);\n   }\n\n   if (sampler) {"),
    ("      llvmpipe_register_sampler(ctx, &state);\n",
     "      simple_mtx_lock(&matrix->lock);\n      llvmpipe_register_sampler(ctx, &state);\n"),
    ("      assert(found);\n   }\n\n   return (uint64_t)(uintptr_t)handle;\n}\n\nstatic void\nllvmpipe_delete_texture_handle",
     "      simple_mtx_unlock(&matrix->lock);\n      assert(found);\n   }\n\n"
     "   return (uint64_t)(uintptr_t)handle;\n}\n\nstatic void\nllvmpipe_delete_texture_handle"),
    # llvmpipe_create_image_handle: the same around its registration and lookup.
    ("   llvmpipe_register_texture(ctx, &state, false);\n",
     "   simple_mtx_lock(&matrix->lock);\n   llvmpipe_register_texture(ctx, &state, false);\n"),
    ("   assert(found);\n\n   return (uint64_t)(uintptr_t)handle;\n}\n\nstatic void\nllvmpipe_delete_image_handle",
     "   simple_mtx_unlock(&matrix->lock);\n   assert(found);\n\n"
     "   return (uint64_t)(uintptr_t)handle;\n}\n\nstatic void\nllvmpipe_delete_image_handle"),
]
for old, new in edits:
    n = src.count(old)
    if n != 1:
        sys.exit(f"patch3 does not apply ({n} matches): {old[:70]!r}")
    src = src.replace(old, new)
open(path, "w").write(src)
print("patched (registration locked)", path)
