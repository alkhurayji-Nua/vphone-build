# fix5-push-keeps-immutable-samplers.py MESA_ROOT: lavapipe's push descriptors clobbered their
# set layout's immutable (baked) samplers (src/gallium/frontends/lavapipe/lvp_execute.c,
# Mesa 26.2.8).
#
# vkCmdPushDescriptorSet makes a new descriptor set, which lvp_descriptor_set_create fills with the
# layout's immutable samplers, then copies the previously bound set's bytes over all of it (so an
# incremental push keeps the descriptors it does not rewrite). Writes never touch an immutable
# sampler, so after the copy the sampler half of a COMBINED_IMAGE_SAMPLER binding holds whatever the
# old set had there: when the old set had another layout, an image descriptor. Sampling through it
# reads a garbage sampler_index (values like 0x198000) and calls through
# texture_functions[sampler_index]: SIGSEGV in lp_rast_shade_quads_* (fix4 stops the crash but
# samples with sampler 0: wrong filtering/addressing, seen as flat grey iOS glass panels).
#
# Fix: after the copy, write the layout's immutable samplers back, as set creation does.
import sys, os

path = os.path.join(sys.argv[1], "src/gallium/frontends/lavapipe/lvp_execute.c")
src = open(path).read()

helper_anchor = "static void handle_push_descriptor_set(struct vk_cmd_queue_entry *cmd,\n"
helper = '''/* A pushed set starts as a copy of the set bound before it, which overwrote the immutable
 * samplers its creation wrote, and no write rewrites them: write them back. */
static void
restore_immutable_samplers(struct lvp_descriptor_set *set)
{
   const struct lvp_descriptor_set_layout *layout = set->layout;
   for (uint32_t b = 0; b < layout->binding_count; b++) {
      const struct lvp_descriptor_set_binding_layout *bind_layout = &layout->binding[b];
      if (!bind_layout->immutable_samplers)
         continue;
      uint8_t *desc = (uint8_t *)set->map + bind_layout->offset;
      for (uint32_t i = 0; i < bind_layout->array_size; i++) {
         for (uint32_t s = 0; s < bind_layout->max_plane_count; s++) {
            memcpy(desc + i * bind_layout->stride + s * lvp_get_descriptor_size(bind_layout->type) +
                   lvp_get_sampler_descriptor_offset(bind_layout->type),
                   &bind_layout->immutable_samplers[i], sizeof(struct lp_sampler_descriptor));
         }
      }
   }
}

'''

push_copy = ('      if (base)\n'
             '         memcpy(set->map, base->map, MIN2(set->bo->width0, base->bo->width0));\n')
push_fixed = ('      if (base) {\n'
              '         memcpy(set->map, base->map, MIN2(set->bo->width0, base->bo->width0));\n'
              '         restore_immutable_samplers(set);\n'
              '      }\n')
templ_copy = ('   if (base)\n'
              '      memcpy(set->map, base->map, MIN2(set->bo->width0, base->bo->width0));\n')
templ_fixed = ('   if (base) {\n'
               '      memcpy(set->map, base->map, MIN2(set->bo->width0, base->bo->width0));\n'
               '      restore_immutable_samplers(set);\n'
               '   }\n')

for old in (helper_anchor, push_copy, templ_copy):
    if src.count(old) != 1:
        sys.exit(f"fix5 does not apply ({src.count(old)} matches for {old.splitlines()[0]!r})")
src = src.replace(helper_anchor, helper + helper_anchor)
src = src.replace(push_copy, push_fixed)
src = src.replace(templ_copy, templ_fixed)
open(path, "w").write(src)
print("patched (push descriptors keep immutable samplers)", path)
