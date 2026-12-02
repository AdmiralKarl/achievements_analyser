<script setup lang="ts">
/**
 * Unlocks over time, latest first, with a heading per day (T10, PLAN_frontend/prototyp_T10.html): the list of both
 * "Recently unlocked" (all players) and the activity of a profile. The page says which unlocks (`endpoint`, `scope`).
 *
 * - One row per player, game and day (UnlockGroupItem), grouped by the server. A page counts these rows, 50 each.
 * - Days are those of the browser's time zone (tz), like the calendar of the profile.
 * - The heading of a day counts everything unlocked on it that matches the filters, also what is on another page.
 * - Filters in the URL: app_id, rare=1 (below 10 %), page. They apply to the list only, not to the calendar.
 * - Unlocks without a time cannot be in here. `undatedShown` says whether the page shows them itself (slot `end`);
 *   otherwise the line above the list says how many are missing.
 */
import { BAlert, BSpinner } from 'bootstrap-vue-next'
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { browserTimeZone, today } from '@/activityCalendar'
import type { UnlockFeedPage, UnlockGroup } from '@/api/types'
import GamePicker, { type PickableGame } from '@/components/GamePicker.vue'
import PaginationBar from '@/components/PaginationBar.vue'
import UnlockGroupItem from '@/components/UnlockGroupItem.vue'
import { useAnswer } from '@/composables/useAnswer'
import { useDateFormat } from '@/composables/useDateFormat'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useQueryParams } from '@/composables/useQueryParams'
import { languageOf } from '@/i18n'

const {
  endpoint,
  scope = {},
  games,
  forAccount = null,
  undatedShown = false,
  info = null,
} = defineProps<{
  /** Path of the API without the query */
  endpoint: string
  /** More query parameters, e.g. the player or the year */
  scope?: Record<string, string>
  /** For the filter by game */
  games: readonly PickableGame[]
  /** The feed of this account alone; null: of all players, then each row names its player */
  forAccount?: number | null
  undatedShown?: boolean
  /** One more part of the line above the list, e.g. how old the data is */
  info?: string | null
}>()

const { t, locale } = useI18n()
const { formatNumber, formatSteamPercent } = useNumberFormat()
const { formatLongDay } = useDateFormat()
const params = useQueryParams()

const PAGE_SIZE = 50
/** RARE_BELOW in database/listed_achievements.py */
const RARE = 10

const top = ref<HTMLElement | null>(null)

// --- Settings from the URL; every other setting goes back to page 1 ---

const rare = computed(() => params.get('rare') === '1')
const appId = computed<number | null>({
  get: () => params.getPositive('app_id') ?? null,
  set: (id) => params.set({ app_id: id === null ? undefined : String(id), page: undefined }),
})
const page = computed<number>({
  get: () => params.getPositive('page') ?? 1,
  set: (value) => {
    params.set({ page: value === 1 ? undefined : String(value) })
    top.value?.scrollIntoView()
  },
})
function setRare(on: boolean): void {
  params.set({ rare: on ? '1' : undefined, page: undefined })
}

// --- Answer of the server ---

const request = computed(() => {
  const query = new URLSearchParams({
    lang: languageOf(locale.value),
    tz: browserTimeZone(),
    page: String(page.value),
    page_size: String(PAGE_SIZE),
    ...scope,
  })
  if (appId.value !== null) query.set('app_id', String(appId.value))
  if (rare.value) query.set('rare', '1')
  return `${endpoint}?${query}`
})
const { data: result, loading, error } = useAnswer<UnlockFeedPage>(request)
const pageCount = computed(() => (result.value ? Math.max(1, Math.ceil(result.value.total / result.value.page_size)) : 1))
// A link to a page that does not exist (any more): show the last one
watch(result, (answer) => {
  if (answer && answer.page > pageCount.value) page.value = pageCount.value
})

// --- Rows ---

/** The row whose panel is open; another page or filter closes it */
const openRow = ref<string | null>(null)
watch(request, () => (openRow.value = null))
const rowKey = (group: UnlockGroup) => `${group.account?.account_id ?? ''}/${group.app_id}/${group.day}`
const toggleRow = (key: string) => (openRow.value = openRow.value === key ? null : key)

/** The rows of the page by day; the server sends them in this order */
const days = computed(() =>
  (result.value?.days ?? []).map(({ day, count }) => ({ day, count, groups: (result.value?.items ?? []).filter((group) => group.day === day) })),
)

function dayTitle(day: string): string {
  if (day === today()) return t('feed.today')
  if (day === today(-1)) return t('feed.yesterday')
  return formatLongDay(day)
}

const summary = computed(() => {
  const answer = result.value
  if (!answer) return null
  const parts = [t('feed.count', { count: formatNumber(answer.unlocks) }, answer.unlocks)]
  if (info !== null) parts.push(info)
  if (pageCount.value > 1) parts.push(t('openList.page', { page: formatNumber(page.value), pages: formatNumber(pageCount.value) }))
  if (answer.undated > 0 && !undatedShown) parts.push(t('feed.undatedMissing', { count: formatNumber(answer.undated) }, answer.undated))
  return parts.join(' · ')
})

/** Of one account or of all players */
const notCountedText = computed(() => {
  const count = result.value?.not_counted_games ?? 0
  return t(forAccount === null ? 'missed.notCounted' : 'openList.notCounted', { count: formatNumber(count) }, count)
})
</script>

<template>
  <div ref="top" class="feed">
    <div class="d-flex flex-wrap align-items-center gap-3 mb-2">
      <GamePicker v-model="appId" :games="games" :placeholder="t('openList.gameFilter')" />
      <div class="form-check form-switch mb-0">
        <input id="feed-rare" class="form-check-input" type="checkbox" :checked="rare" @change="setRare(($event.target as HTMLInputElement).checked)" />
        <label class="form-check-label small" for="feed-rare">{{ t('feed.rareOnly', { limit: formatSteamPercent(RARE) }) }}</label>
      </div>
    </div>
    <slot name="filters" />

    <p v-if="summary" class="small text-body-secondary mb-2" aria-live="polite"><slot name="chosen" />{{ summary }}</p>

    <BAlert v-if="result && result.not_counted_games > 0" :model-value="true" variant="secondary" class="py-2 small">
      <i class="bi bi-info-circle me-1" aria-hidden="true"></i>{{ notCountedText }}
    </BAlert>
    <BAlert :model-value="error !== null" variant="danger">{{ error }}</BAlert>

    <div v-if="result === null && error === null" class="text-center py-4">
      <BSpinner :label="t('common.loading')" />
    </div>
    <template v-else-if="result">
      <div v-if="result.total === 0" class="card">
        <div class="card-body text-center text-body-secondary py-4">{{ t('feed.empty') }}</div>
      </div>
      <div v-else :class="{ 'opacity-50': loading }">
        <section v-for="entry in days" :key="entry.day" class="day">
          <h2 class="day-head d-flex justify-content-between align-items-baseline gap-3">
            <span>{{ dayTitle(entry.day) }}</span>
            <span class="small text-body-secondary fw-normal text-nowrap">{{ t('feed.count', { count: formatNumber(entry.count) }, entry.count) }}</span>
          </h2>
          <div class="d-flex flex-column gap-1">
            <UnlockGroupItem
              v-for="group in entry.groups"
              :key="rowKey(group)"
              :group="group"
              :for-account="forAccount"
              :expanded="openRow === rowKey(group)"
              @toggle="toggleRow(rowKey(group))"
            />
          </div>
        </section>
      </div>
      <div class="mt-3">
        <PaginationBar v-model="page" :page-count="pageCount" />
      </div>
      <slot name="end" :undated="result.undated" />
    </template>
  </div>
</template>

<style scoped>
.feed {
  scroll-margin-top: 5rem;
}

.day + .day {
  margin-top: 1.25rem;
}

.day-head {
  font-size: 0.95rem;
  font-weight: 600;
  margin-bottom: 0.5rem;
  padding-bottom: 0.25rem;
  border-bottom: 1px solid var(--bs-border-color);
}
</style>
