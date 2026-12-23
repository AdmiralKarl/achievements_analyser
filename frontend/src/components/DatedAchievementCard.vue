<script setup lang="ts">
/** Achievements that came at the same time as far as we know: one update, one DLC, or a stretch without a date. */
import { computed } from 'vue'

import { dlcBefore, datedAfter, knownDate, unlockedTooEarly, type AchievementCard, type DatedList, type PlacedAchievement } from '@/achievementDates'
import AchievementSetLabel from '@/components/AchievementSetLabel.vue'
import DateBasisBadge from '@/components/DateBasisBadge.vue'
import DatedAchievementItem from '@/components/DatedAchievementItem.vue'
import SourceText from '@/components/SourceText.vue'
import { useDateFormat } from '@/composables/useDateFormat'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useI18n } from '@/i18n'
import { estimatedOf } from '@/updateSelection'

const { card, shown, list, chosen, picking, searching, expanded, openItem, updateSize, updateCards, edited, busy } = defineProps<{
  card: AchievementCard
  /** Those of the card that pass search and filter */
  shown: readonly PlacedAchievement[]
  list: DatedList
  /** api_name of the chosen ones, of all cards */
  chosen: ReadonlySet<string>
  picking: boolean
  searching: boolean
  expanded: boolean
  /** api_name of the one whose dates are shown */
  openItem: string | null
  /** Achievements and cards of the card's update */
  updateSize: number
  updateCards: number
  /** Its update is being edited */
  edited: boolean
  busy: boolean
}>()
const emit = defineEmits<{
  toggle: []
  edit: [updateId: number, button: HTMLElement]
  confirm: [estimated: readonly PlacedAchievement[]]
  chooseAll: [button: HTMLElement]
  choose: [achievement: PlacedAchievement, row: HTMLElement]
  toggleItem: [achievement: PlacedAchievement]
}>()

const { t } = useI18n()
const { formatDay } = useDateFormat()
const { formatNumber } = useNumberFormat()

const first = computed(() => card.achievements[0])
const update = computed(() => first.value.update)
const known = computed(() => knownDate(first.value))
/** An earlier date further back in Steam's list */
const laterDate = computed(() => {
  const last = card.achievements.at(-1)
  if (update.value === null || last === undefined) return null
  const later = datedAfter(last, list)
  const date = later === null ? null : (knownDate(later)?.date ?? null)
  return date !== null && date < update.value.available_since ? date : null
})
const tooEarly = computed(() => card.achievements.filter(unlockedTooEarly).length)
const estimated = computed(() => estimatedOf(card.achievements))
const confirmText = computed(() =>
  estimated.value.length === card.achievements.length
    ? t('availableSince.confirm.all')
    : t('availableSince.confirm.some', { count: formatNumber(estimated.value.length) }, estimated.value.length),
)
const severalSets = computed(() => list.achievements.some((achievement) => achievement.set_id !== list.achievements[0]?.set_id))

const chooseText = computed(() => {
  const count = picking ? shown.length : card.achievements.length
  if (picking && shown.every((achievement) => chosen.has(achievement.api_name))) return t('availableSince.choose.none')
  if (picking && searching) return t('availableSince.choose.hits', { count: formatNumber(count) }, count)
  return t('availableSince.choose.all', { count: formatNumber(count) }, count)
})
</script>

<template>
  <section class="card-box p-2 mb-2" :class="{ entered: update !== null, 'border-primary': edited }">
    <div class="d-flex flex-wrap align-items-center gap-2">
      <h3 class="h6 mb-0 flex-grow-1">
        <button type="button" class="head d-flex flex-wrap align-items-center gap-2 w-100" :aria-expanded="expanded" @click="emit('toggle')">
          <i :class="['bi', expanded ? 'bi-chevron-down' : 'bi-chevron-right']" aria-hidden="true"></i>
          <span v-if="update?.name" class="text-break">
            {{ update.name }} <span v-if="severalSets" class="fw-normal small ms-1"><AchievementSetLabel :set="first.set" /></span>
          </span>
          <AchievementSetLabel v-else :set="first.set" :after="dlcBefore(card, list)" />
          <span class="small fw-normal text-body-secondary me-auto">
            {{ t('availableSince.achievements', { count: formatNumber(card.achievements.length) }, card.achievements.length) }}
          </span>
          <span class="small fw-normal">
            <template v-if="known">
              <time :datetime="known.date">{{ formatDay(known.date) }}</time> <DateBasisBadge :basis="known.basis" :dlc="first.dlc" />
            </template>
            <span v-else class="text-warning-emphasis">{{ t('availableSince.noDate') }}</span>
          </span>
        </button>
      </h3>
      <button v-if="update" type="button" class="btn btn-sm btn-outline-secondary" @click="emit('edit', update.update_id, $event.currentTarget as HTMLElement)">
        <i class="bi bi-pencil me-1" aria-hidden="true"></i>{{ t('availableSince.edit.button') }}
      </button>
      <button v-if="estimated.length > 0" type="button" class="btn btn-sm btn-outline-success" :disabled="busy" @click="emit('confirm', estimated)">
        <i class="bi bi-check-lg me-1" aria-hidden="true"></i>{{ confirmText }}
      </button>
      <button type="button" class="btn btn-sm btn-outline-secondary" @click="emit('chooseAll', $event.currentTarget as HTMLElement)">{{ chooseText }}</button>
    </div>
    <div v-if="update && updateSize > card.achievements.length" class="small text-body-secondary ps-4">
      <i class="bi bi-info-circle me-1" aria-hidden="true"></i>{{ t('availableSince.partOfUpdate', { count: formatNumber(updateSize) }, updateCards - 1) }}
    </div>
    <div v-if="tooEarly > 0" class="small text-warning-emphasis ps-4">
      <i class="bi bi-exclamation-triangle me-1" aria-hidden="true"></i>{{ t('availableSince.unlockedEarlier', { count: formatNumber(tooEarly) }, tooEarly) }}
    </div>
    <div v-if="laterDate" class="small text-warning-emphasis ps-4">
      <i class="bi bi-exclamation-triangle me-1" aria-hidden="true"></i>{{ t('availableSince.laterIsEarlier', { date: formatDay(laterDate) }) }}
    </div>
    <template v-if="expanded">
      <div v-if="update?.source" class="small text-body-secondary ps-4 mt-1">{{ t('availableSince.source') }} <SourceText :source="update.source" /></div>
      <ul class="list-unstyled d-flex flex-column gap-1 mt-2 mb-0">
        <DatedAchievementItem
          v-for="achievement in shown"
          :key="achievement.api_name"
          :achievement="achievement"
          :game-release="list.gameRelease"
          :chosen="chosen.has(achievement.api_name)"
          :picking="picking"
          :expanded="openItem === achievement.api_name"
          @choose="emit('choose', achievement, $event)"
          @toggle="emit('toggleItem', achievement)"
        />
      </ul>
    </template>
  </section>
</template>

<style scoped>
.card-box {
  background-color: var(--bs-tertiary-bg);
  border: 1px solid var(--bs-border-color);
  border-radius: var(--bs-border-radius);
}

.card-box.entered {
  border-left: 3px solid var(--bs-success);
}

.head {
  padding: 0;
  border: 0;
  background: none;
  color: inherit;
  font-weight: inherit;
  text-align: start;
}

.head:focus-visible {
  outline: 2px solid var(--bs-link-color);
  outline-offset: 2px;
}
</style>
