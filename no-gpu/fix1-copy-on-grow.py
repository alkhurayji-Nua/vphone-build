# lvp-patch.py FILE: backport Mesa main's fix for the sampler-table race into Mesa 26.2.8's
# src/gallium/drivers/llvmpipe/lp_texture_handle.c.
#
# llvmpipe_register_sampler() grew every texture's sample_functions array with realloc() while
# rasterizer threads, running earlier draws, read that array from JIT code without the lock. A
# moved array was freed under them: a rasterizer thread loaded a garbage or NULL entry and called
# through it (SIGSEGV in lp_rast_shade_quads_*). Mesa main publishes a grown copy and keeps the old
# array alive; here the old array is simply leaked (one per new sampler state per texture), which
# is small and keeps the change minimal.
import sys

path = sys.argv[1]
src = open(path).read()

old = """      texture->sampler_count = matrix->sampler_count;
      texture->sample_functions = realloc(texture->sample_functions, matrix->sampler_count * sizeof(void **));

      if (texture->state.static_state.format == PIPE_FORMAT_NONE)  {
         if (matrix->sampler_count == 1) {
            texture->sample_functions[0] = calloc(LP_SAMPLE_KEY_COUNT, sizeof(void *));
            compile_sample_functions(ctx, &texture->state, NULL, texture->sample_functions[0]);
         } else {
            texture->sample_functions[matrix->sampler_count - 1] = texture->sample_functions[0];
         }
         continue;
      }

      texture->sample_functions[matrix->sampler_count - 1] = matrix->jit_sample_functions;
   }
"""

new = """      /* JIT code loads from sample_functions without taking the lock, so the old array has to
       * stay valid: publish a grown copy and leave the old one allocated (backport of Mesa main's
       * fix; main recycles it once no reader is left, this keeps it). */
      uint32_t old_count = texture->sample_functions ? texture->sampler_count : 0;
      void ***functions = calloc(matrix->sampler_count, sizeof(void **));
      if (old_count)
         memcpy(functions, texture->sample_functions,
                MIN2(old_count, matrix->sampler_count - 1) * sizeof(void **));

      if (texture->state.static_state.format == PIPE_FORMAT_NONE)  {
         if (matrix->sampler_count == 1) {
            functions[0] = calloc(LP_SAMPLE_KEY_COUNT, sizeof(void *));
            compile_sample_functions(ctx, &texture->state, NULL, functions[0]);
         } else {
            functions[matrix->sampler_count - 1] = functions[0];
         }
      } else {
         functions[matrix->sampler_count - 1] = matrix->jit_sample_functions;
      }

      __atomic_store_n(&texture->sample_functions, functions, __ATOMIC_RELEASE);
      texture->sampler_count = matrix->sampler_count;
   }
"""

if src.count(old) != 1:
    sys.exit(f"patch does not apply: expected block found {src.count(old)} times")
open(path, "w").write(src.replace(old, new))
print("patched", path)
