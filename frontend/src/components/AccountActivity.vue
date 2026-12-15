<script setup lang="ts">
/**
 * The activity of one account (T10): the calendar (ActivityCalendar) and below it the unlocks over time
 * (UnlockFeed), at the very end those Steam gives no time for (UndatedUnlocks).
 *
 * - The year and a field chosen in the calendar filter the list. They live in the URL: year=2026, with a day of it
 *   day=2026-12-01, or for a field of all years week=52&weekday=6. Values that do not fit count as missing.
 * - The calendar comes as one answer over all years, so choosing a year asks only for the list.
 * - The list waits for the calendar: only then is it clear which years there are.
 * - Without any unlock with a time there is no calendar, and without any unlock at all no list either: where the
 *   achievements are hidden, "0 achievements" would claim more than we know.
 */
import { BAlert, BSpinner } from 'bootstrap-vue-next'
import { computed } from 'vue'

import { browserTimeZone, fixedWeekBounds, isDay, today, unlocksPerYear, WEEKDAYS, WEEKS, yearOf, type CalendarPick } from '@/activityCalendar'
import type { UnlocksPerDay } from '@/api/types'
import ActivityCalendar from '@/components/ActivityCalendar.vue'
import UndatedUnlocks from '@/components/UndatedUnlocks.vue'
import UnlockFeed from '@/components/UnlockFeed.vue'
import { useAnswer } from '@/composables/useAnswer'
import { useDateFormat } from '@/composables/useDateFormat'
import { useNumberFormat } from '@/composables/useNumberFormat'
import type { ProfileGames } from '@/composables/usePlayerProfile'
import { useQueryParams } from '@/composables/useQueryParams'
import { useI18n } from '@/i18n'

const { accountId, profileGames } = defineProps<{
  accountId: number
  /** The account's games, loaded once by the profile page */
  profileGames: ProfileGames
}>()

const { t } = useI18n()
const { formatLongDay, formatDayOfYear } = useDateFormat()
const { formatNumber } = useNumberFormat()
const params = useQueryParams()

const base = computed(() => `/api/accounts/${accountId}`)

const { data: perDay, error } = useAnswer<UnlocksPerDay>(() => `${base.value}/stats/unlocks/per-day?tz=${encodeURIComponent(browserTimeZone())}`)
const games = computed(() => profileGames.data.value)
const gamesError = computed(() => profileGames.error.value)
const pickerGames = computed(() => (games.value ?? []).filter((game) => (game.unlocked ?? 0) > 0))
const shownError = computed(() => error.value ?? gamesError.value)

const days = computed(() => perDay.value?.days ?? [])
const years = computed(() => unlocksPerYear(days.value, today()))
const undated = computed(() => perDay.value?.undated ?? 0)
const notCounted = computed(() => perDay.value?.not_counted_games ?? 0)
const severalYears = computed(() => years.value.length > 1)

// --- What is chosen, from the URL ---

const pick = computed<CalendarPick | null>({
  get: () => {
    const day = params.get('day')
    if (day !== undefined && isDay(day) && years.value.some(({ year }) => year === yearOf(day))) return { day }
    const week = params.getPositive('week')
    const weekday = WEEKDAYS.find((value) => value === params.getPositive('weekday'))
    if (severalYears.value && week !== undefined && week <= WEEKS && weekday !== undefined) return { week, weekday }
    return null
  },
  set: (chosen) =>
    params.set({
      day: chosen && 'day' in chosen ? chosen.day : undefined,
      week: chosen && 'week' in chosen ? String(chosen.week) : undefined,
      weekday: chosen && 'week' in chosen ? String(chosen.weekday) : undefined,
      page: undefined,
    }),
})
const year = computed<number | null>({
  get: () => {
    if (pick.value) return 'day' in pick.value ? yearOf(pick.value.day) : null
    if (!severalYears.value) return years.value[0]?.year ?? null
    const wanted = params.getPositive('year')
    return years.value.some((entry) => entry.year === wanted) ? (wanted ?? null) : null
  },
  set: (chosen) =>
    params.set({ year: chosen === null ? undefined : String(chosen), day: undefined, week: undefined, weekday: undefined, page: undefined }),
})

const scope = computed((): Record<string, string> => {
  if (pick.value) {
    return 'day' in pick.value ? { day: pick.value.day } : { week: String(pick.value.week), weekday: String(pick.value.weekday) }
  }
  return severalYears.value && year.value !== null ? { year: String(year.value) } : {}
})
/** Unlocks without a time are in no year and no field: they are listed where the list is about everything */
const undatedShown = computed(() => Object.keys(scope.value).length === 0)

const pickText = computed(() => {
  if (!pick.value) return null
  if ('day' in pick.value) return formatLongDay(pick.value.day)
  const { first, last } = fixedWeekBounds(pick.value.week)
  return t('activity.pickedWeek', { weekdays: t(`activity.weekdays.${pick.value.weekday}`), from: formatDayOfYear(first), to: formatDayOfYear(last) })
})
</script>

<template>
  <div>
    <BAlert :model-value="shownError !== null" variant="danger">{{ shownError }}</BAlert>
    <div v-if="perDay === null && error === null" class="text-center py-4">
      <BSpinner :label="t('common.loading')" />
    </div>
    <template v-else-if="perDay">
      <ActivityCalendar v-if="days.length" v-model:year="year" v-model:pick="pick" :days="days" :undated="undated" :years="years" class="mb-4" />
      <p v-else class="text-body-secondary">{{ t('activity.empty') }}</p>

      <BAlert v-if="!days.length && !undated" :model-value="notCounted > 0" variant="secondary" class="py-2 small">
        <i class="bi bi-info-circle me-1" aria-hidden="true"></i>{{ t('openList.notCounted', { count: formatNumber(notCounted) }, notCounted) }}
      </BAlert>
      <UnlockFeed
        v-else
        :endpoint="`${base}/stats/unlocks/recent`"
        :scope="scope"
        :games="pickerGames"
        :for-account="accountId"
        :undated-shown="undatedShown"
        :info="pick === null && severalYears && year !== null ? t('activity.inYear', { year: String(year) }) : null"
      >
        <template v-if="pickText" #chosen>
          <span class="badge text-bg-info fw-normal me-2 picked">
            {{ pickText }}
            <button type="button" class="clear" :aria-label="t('activity.clearPick')" :title="t('activity.clearPick')" @click="pick = null">
              <i class="bi bi-x-lg" aria-hidden="true"></i>
            </button>
          </span>
        </template>
        <template #end="{ undated: matching }">
          <UndatedUnlocks v-if="undatedShown && matching > 0" :account-id="accountId" :count="matching" />
        </template>
      </UnlockFeed>
    </template>
  </div>
</template>

<style scoped>
.picked {
  font-size: 0.875rem;
  white-space: normal;
}

.clear {
  all: unset;
  cursor: pointer;
  margin-left: 0.25rem;
}

.clear:focus-visible {
  outline: 2px solid currentcolor;
}
</style>
