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
import { computed, ref } from 'vue'

import { browserTimeZone, today } from '@/activityCalendar'
import type { UnlockFeedPage, UnlockGroup } from '@/api/types'
import GamePicker, { type PickableGame } from '@/components/GamePicker.vue'
import PaginationBar from '@/components/PaginationBar.vue'
import UnlockGroupItem from '@/components/UnlockGroupItem.vue'
import { useDateFormat } from '@/composables/useDateFormat'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useOpenRow } from '@/composables/useOpenRow'
import { usePagedList } from '@/composables/usePagedList'
import { useQueryParams } from '@/composables/useQueryParams'
import { useI18n } from '@/i18n'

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

const { t } = useI18n()
const { formatNumber, formatSteamPercent } = useNumberFormat()
const { formatLongDay } = useDateFormat()
const params = useQueryParams()

/** RARE_BELOW in database/listed_achievements.py */
const RARE = 10

const top = ref<HTMLElement | null>(null)

// --- Settings from the URL ---

const rare = computed(() => params.get('rare') === '1')
const appId = computed<number | null>({
  get: () => params.getPositive('app_id') ?? null,
  set: (id) => setFilters({ app_id: id === null ? undefined : String(id) }),
})
function setRare(on: boolean): void {
  setFilters({ rare: on ? '1' : undefined })
}

// --- Answer of the server ---

const { result, loading, error, url, page, pageCount, pageText, setFilters } = usePagedList<UnlockFeedPage>(() => {
  const query: Record<string, string> = { tz: browserTimeZone(), ...scope }
  if (appId.value !== null) query.app_id = String(appId.value)
  if (rare.value) query.rare = '1'
  return { path: endpoint, query }
}, top)

// --- Rows ---

const { isOpen, toggleRow } = useOpenRow(url)
const rowKey = (group: UnlockGroup) => `${group.account?.account_id ?? ''}/${group.app_id}/${group.day}`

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
  const parts = answer.unlocks === null ? [] : [t('feed.count', { count: formatNumber(answer.unlocks) }, answer.unlocks)]
  if (info !== null) parts.push(info)
  if (pageText.value !== null) parts.push(pageText.value)
  if (answer.undated && !undatedShown) parts.push(t('feed.undatedMissing', { count: formatNumber(answer.undated) }, answer.undated))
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

    <BAlert v-if="result?.not_counted_games" :model-value="true" variant="secondary" class="py-2 small">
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
              :expanded="isOpen(rowKey(group))"
              @toggle="toggleRow(rowKey(group))"
            />
          </div>
        </section>
      </div>
      <div class="mt-3">
        <PaginationBar v-model="page" :page-count="pageCount" />
      </div>
      <slot name="end" :undated="result.undated ?? 0" />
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
