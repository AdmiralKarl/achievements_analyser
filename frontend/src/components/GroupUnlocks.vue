<script setup lang="ts">
/**
 * Who of a group has an achievement, as on Steam (T12): everyone who started the game as a picture, grey for those who
 * lack it, with the date as tooltip. A group has at most ten members, so all of them fit; "k of n" (WhoCounter) is for
 * the pages about all our players.
 */
import { computed } from 'vue'

import type { GameOwner } from '@/api/types'
import PlayerAvatar from '@/components/PlayerAvatar.vue'
import { useDateFormat } from '@/composables/useDateFormat'
import { useI18n } from '@/i18n'
import { hasUnlocked } from '@/unlocks'

const { owners, apiName } = defineProps<{
  owners: readonly GameOwner[]
  apiName: string
}>()

const { t } = useI18n()
const { formatDate } = useDateFormat()

const entries = computed(() =>
  owners.map((owner) => {
    const has = hasUnlocked(owner.unlocks, apiName)
    const at = has ? owner.unlocks?.[apiName] : null
    const date = at ? formatDate(at) : t('whoHasIt.unknownDate')
    return { owner, has, title: has ? `${owner.name}: ${date}` : t('images.playerMissing', { name: owner.name }) }
  }),
)
</script>

<template>
  <span class="group-unlocks">
    <PlayerAvatar
      v-for="{ owner, has, title } in entries"
      :key="owner.account_id"
      :name="owner.name"
      :url="owner.avatar_url"
      :size="24"
      :missing="!has"
      :title="title"
    />
  </span>
</template>

<style scoped>
/* At most five in a row: 5 × 24 px and the gaps */
.group-unlocks {
  display: flex;
  flex-wrap: wrap;
  flex-shrink: 0;
  gap: 4px;
  max-width: 136px;
  line-height: 0;
}
</style>
