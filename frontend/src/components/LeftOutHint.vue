<script setup lang="ts">
/** Names the members of a group whose achievements are not visible: they count nowhere in it. Nothing if there are none. */
import { BAlert } from 'bootstrap-vue-next'
import { computed } from 'vue'

import type { GroupMember, LeftOut } from '@/api/types'
import { useI18n } from '@/i18n'

const { members } = defineProps<{ members: readonly GroupMember[] }>()

const { t, locale } = useI18n()

const hints = computed(() => {
  const list = new Intl.ListFormat(locale.value, { type: 'conjunction' })
  return (['profile_private', 'game_details_hidden', 'unknown'] satisfies LeftOut[]).flatMap((reason) => {
    const names = members.filter((member) => member.left_out === reason).map((member) => member.name)
    return names.length ? [t(`group.leftOut.${reason}`, { names: list.format(names) }, names.length)] : []
  })
})
</script>

<template>
  <BAlert v-if="hints.length" :model-value="true" variant="warning" class="py-2 small">
    <i class="bi bi-exclamation-triangle me-1" aria-hidden="true"></i>{{ hints.join(' ') }}
  </BAlert>
</template>
