# lvp-patch4.py FILE: bounds-check the sampler index lavapipe's JIT code uses to pick a sampling
# function (src/gallium/auxiliary/gallivm/lp_bld_jit_sample.c, Mesa 26.2.8 and main).
#
# The code loads sampler_index from the sampler descriptor and indexes the texture's
# sample_functions table with it, unchecked, then calls through the entry. A sampler descriptor
# holding other data (seen: values like 0x198000, a buffer's size) makes that call jump through
# garbage or NULL (SIGSEGV in lp_rast_shade_quads_*). A GPU samples with a wrong sampler instead.
# Here an index at or past the texture's sampler_count falls back to sampler 0: that texture may
# sample with the wrong filtering, the process lives.
import sys

path = sys.argv[1]
src = open(path).read()

anchor = ('         LLVMValueRef sampler_index = LLVMBuildLoad2(builder, sampler_index_type, '
          'sampler_index_ptr, "");\n')
guard = anchor + '''
         /* A sampler index past this texture's sample_functions table (a sampler descriptor that
          * holds other data) would make the call below jump through garbage: use sampler 0. */
         LLVMValueRef sampler_count_ptr = load_texture_functions_ptr(
            gallivm, params->texture_resource, offsetof(struct lp_image_descriptor, functions),
            offsetof(struct lp_texture_functions, sampler_count));
         sampler_count_ptr = LLVMBuildIntToPtr(builder, sampler_count_ptr, sampler_index_ptr_type, "");
         LLVMValueRef sampler_count = LLVMBuildLoad2(builder, sampler_index_type, sampler_count_ptr, "");
         LLVMValueRef sampler_in_range = LLVMBuildICmp(builder, LLVMIntULT, sampler_index, sampler_count, "");
         sampler_index = LLVMBuildSelect(builder, sampler_in_range, sampler_index,
                                         LLVMConstInt(sampler_index_type, 0, false), "");
'''
if src.count(anchor) != 1:
    sys.exit(f"patch4 does not apply ({src.count(anchor)} anchors)")
open(path, "w").write(src.replace(anchor, guard))
print("patched (sampler index bounded)", path)
