<script setup lang="ts">
/** The days on which a completion changed most, and why. A click asks to show the day. */
import { computed } from 'vue'

import type { Day } from '@/activityCalendar'
import type { CompletionHistory } from '@/api/types'
import { changesOn, largestJumps, type HistoryLine, type Period } from '@/completionHistory'
import { useCompletionTexts } from '@/composables/useCompletionTexts'
import { useDateFormat } from '@/composables/useDateFormat'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useI18n } from '@/i18n'

const { line, period, history } = defineProps<{
  line: HistoryLine
  period: Period
  history: CompletionHistory
}>()
const emit = defineEmits<{ choose: [day: Day] }>()

const { t } = useI18n()
const { formatDifference } = useNumberFormat()
const { formatWrittenDay } = useDateFormat()
const { changeTexts } = useCompletionTexts(() => history.games)

const MOST_JUMPS = 6
const MOST_CHANGES = 3
const jumps = computed(() =>
  largestJumps(line.points, period, MOST_JUMPS).map(({ day, change }) => ({
    day,
    change,
    texts: changesOn(line, day).flatMap((entry) => changeTexts(entry, day)),
  })),
)
</script>

<template>
  <section class="card">
    <h2 class="card-header h6 mb-0">{{ line.accountId === null ? t('progress.jumps.titleGroup') : t('progress.jumps.title') }}</h2>
    <div class="card-body p-2">
      <ul v-if="jumps.length" class="list-unstyled mb-0">
        <li v-for="{ day, change, texts } in jumps" :key="day">
          <button type="button" class="jump rounded" @click="emit('choose', day)">
            <span class="change fw-semibold text-end">{{ formatDifference(change) }}</span>
            <span>
              {{ formatWrittenDay(day) }}
              <span class="d-block small text-body-secondary">{{ texts.slice(0, MOST_CHANGES).join(' · ') }}</span>
            </span>
          </button>
        </li>
      </ul>
      <p v-else class="small text-body-secondary m-2">{{ t('progress.jumps.none') }}</p>
    </div>
  </section>
</template>

<style scoped>
.jump {
  display: flex;
  gap: 0.75rem;
  width: 100%;
  padding: 0.35rem 0.5rem;
  border: 0;
  background: none;
  color: inherit;
  text-align: left;
}
.jump:hover {
  background: var(--bs-tertiary-bg);
}
.jump:focus-visible {
  outline: 2px solid var(--bs-link-color);
}
.change {
  flex: 0 0 3.5rem;
  font-variant-numeric: tabular-nums;
}
</style>
