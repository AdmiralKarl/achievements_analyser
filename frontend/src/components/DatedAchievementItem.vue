<script setup lang="ts">
/**
 * An achievement on the page of since-when dates. The row chooses it, the button behind it shows every date known.
 */
import { computed, useId } from 'vue'

import { dateInUse, unlockedTooEarly, type DateBasis, type PlacedAchievement } from '@/achievementDates'
import AchievementIcon from '@/components/AchievementIcon.vue'
import DateBasisBadge from '@/components/DateBasisBadge.vue'
import { useDateFormat } from '@/composables/useDateFormat'
import { useI18n } from '@/i18n'

const { achievement, gameRelease, chosen, picking, expanded } = defineProps<{
  achievement: PlacedAchievement
  gameRelease: string | null
  chosen: boolean
  /** Single ones are picked: the row looks like a checkbox */
  picking: boolean
  expanded: boolean
}>()
const emit = defineEmits<{ choose: [row: HTMLElement]; toggle: [] }>()

const { t } = useI18n()
const { formatDay } = useDateFormat()
const detailsId = useId()

const name = computed(() => achievement.name ?? achievement.api_name)
const inUse = computed(() => dateInUse(achievement, gameRelease))

const sources = computed(() => {
  const withDlc = achievement.dlc !== null && achievement.dlc.set_id !== achievement.set_id
  const lines: { basis: DateBasis; date: string | null; none: string }[] = [
    { basis: 'entered', date: achievement.update?.available_since ?? null, none: '–' },
    { basis: withDlc ? 'with_dlc' : 'dlc_release', date: achievement.dlc?.dlc_release ?? null, none: achievement.set.dlc_app_id === null ? t('availableSince.none.dlc') : '–' },
    { basis: 'first_seen', date: achievement.first_seen, none: t('availableSince.none.firstSeen') },
    { basis: 'game_release', date: gameRelease, none: '–' },
    { basis: 'first_unlock', date: achievement.first_unlock, none: t('availableSince.none.firstUnlock') },
  ]
  return lines
})
</script>

<template>
  <li class="item" :class="{ chosen }">
    <div class="d-flex align-items-center">
      <button
        type="button"
        class="choose d-flex align-items-center gap-3 p-2"
        :data-achievement="achievement.api_name"
        :aria-pressed="chosen"
        @click="emit('choose', $event.currentTarget as HTMLElement)"
      >
        <i v-if="picking" :class="['bi', chosen ? 'bi-check-square-fill' : 'bi-square']" aria-hidden="true"></i>
        <AchievementIcon name="" :url="achievement.icon_url" :gray-url="achievement.icon_url" :size="36" class="flex-shrink-0" />
        <span class="text">
          <span class="fw-semibold d-block">{{ name }}</span>
          <span v-if="achievement.description" class="small text-body-secondary d-block">{{ achievement.description }}</span>
          <span v-if="inUse?.basis === 'first_unlock'" class="small d-block">
            <time :datetime="inUse.date">{{ formatDay(inUse.date) }}</time> <DateBasisBadge :basis="inUse.basis" />
          </span>
          <span v-if="unlockedTooEarly(achievement) && achievement.first_unlock" class="small text-warning-emphasis d-block">
            <i class="bi bi-exclamation-triangle me-1" aria-hidden="true"></i>{{ t('availableSince.unlockedOn', { date: formatDay(achievement.first_unlock) }) }}
          </span>
        </span>
      </button>
      <button
        type="button"
        class="btn btn-sm info p-2 me-1"
        :aria-expanded="expanded"
        :aria-controls="expanded ? detailsId : undefined"
        :aria-label="t('availableSince.sourcesOf', { name })"
        @click="emit('toggle')"
      >
        <i class="bi bi-info-circle" aria-hidden="true"></i>
      </button>
    </div>
    <div v-if="expanded" :id="detailsId" class="details p-3">
      <table class="table table-sm small sources mb-0">
        <tbody>
          <tr v-for="line in sources" :key="line.basis" :class="{ 'fw-semibold': line.basis === inUse?.basis }">
            <th scope="row" class="fw-inherit">{{ t(`availableSince.basis.${line.basis}`) }}</th>
            <td class="text-nowrap">
              <time v-if="line.date" :datetime="line.date">{{ formatDay(line.date) }}</time>
              <span v-else class="text-body-secondary">{{ line.none }}</span>
            </td>
            <td>
              <template v-if="line.basis === inUse?.basis"><i class="bi bi-check-lg me-1" aria-hidden="true"></i>{{ t('availableSince.inUse') }}</template>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </li>
</template>

<style scoped>
.item {
  background-color: var(--bs-secondary-bg);
  border-radius: var(--bs-border-radius);
}

.item.chosen {
  background-color: var(--app-sidebar-active-bg);
  box-shadow: inset 4px 0 0 var(--bs-link-color);
}

.choose {
  flex: 1 1 14rem;
  min-width: 0;
  border: 0;
  border-radius: var(--bs-border-radius);
  background: none;
  color: inherit;
  text-align: start;
}

.item:not(.chosen) .choose:hover {
  background-color: color-mix(in srgb, var(--bs-secondary-bg), var(--bs-body-color) 6%);
}

.choose:focus-visible,
.info:focus-visible {
  outline: 2px solid var(--bs-link-color);
  outline-offset: -2px;
}

.text {
  min-width: 0;
  overflow-wrap: break-word;
}

.details {
  border-top: 1px solid var(--bs-border-color);
}

/* The colour of a chosen row shows through */
.sources {
  --bs-table-bg: transparent;

  max-width: 34rem;
}

.fw-inherit {
  font-weight: inherit;
}
</style>
