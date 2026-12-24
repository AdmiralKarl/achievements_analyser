<script setup lang="ts">
/** What speaks against the date being entered, and an update that may be the same one. Nothing here prevents saving. */
import { computed } from 'vue'

import { knownDate } from '@/achievementDates'
import type { GameUpdate } from '@/api/types'
import { useDateFormat } from '@/composables/useDateFormat'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useI18n } from '@/i18n'
import type { DateDoubts } from '@/updateSelection'

const { doubts, similar, editing = false } = defineProps<{
  doubts: DateDoubts
  similar: GameUpdate | null
  /** The values of an existing update are changed */
  editing?: boolean
}>()
const emit = defineEmits<{ take: [updateId: number] }>()

const { t } = useI18n()
const { formatDay } = useDateFormat()
const { formatNumber } = useNumberFormat()

const reasons = computed(() => {
  const texts: string[] = []
  if (doubts.gameRelease !== null) texts.push(t('availableSince.doubts.gameRelease', { date: formatDay(doubts.gameRelease) }))
  const later = doubts.later === null ? null : knownDate(doubts.later)
  if (later !== null) texts.push(t('availableSince.doubts.later', { date: formatDay(later.date) }))
  if (doubts.unlockedEarlier > 0) {
    texts.push(t('availableSince.doubts.unlocked', { count: formatNumber(doubts.unlockedEarlier) }, doubts.unlockedEarlier))
  }
  return texts
})
const similarText = computed(() => {
  if (similar === null) return null
  const date = formatDay(similar.available_since)
  return similar.name === null ? t('availableSince.similar.unnamed', { date }) : t('availableSince.similar.named', { name: similar.name, date })
})
</script>

<template>
  <div class="small text-warning-emphasis mt-1" role="status">
    <div v-if="reasons.length > 0">
      <i class="bi bi-exclamation-triangle me-1" aria-hidden="true"></i>
      <span v-for="reason in reasons" :key="reason">{{ reason }}{{ ' ' }}</span>
      <span>{{ t('availableSince.doubts.saveAnyway') }}</span>
    </div>
    <div v-if="similar">
      <i class="bi bi-info-circle me-1" aria-hidden="true"></i>{{ similarText }}
      <template v-if="editing">{{ t('availableSince.similar.merge') }}</template>
      <button v-else type="button" class="btn btn-sm btn-link p-0 align-baseline" @click="emit('take', similar.update_id)">
        {{ t('availableSince.similar.take') }}
      </button>
    </div>
  </div>
</template>
