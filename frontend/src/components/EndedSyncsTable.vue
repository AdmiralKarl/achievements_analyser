<script setup lang="ts">
/**
 * The ended syncs, sorted in the browser (docs/conventions.md §12; the server keeps history_days of them). A row opens to
 * the error, a button to start it again and the failed games.
 */
import { BButton } from 'bootstrap-vue-next'
import { computed, ref } from 'vue'

import type { QueueSync } from '@/api/types'
import SortableHeader from '@/components/SortableHeader.vue'
import SyncCounters from '@/components/SyncCounters.vue'
import SyncLabel from '@/components/SyncLabel.vue'
import SyncResultBadge from '@/components/SyncResultBadge.vue'
import SyncTriggerLabel from '@/components/SyncTriggerLabel.vue'
import { useDateFormat } from '@/composables/useDateFormat'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useOpenRow } from '@/composables/useOpenRow'
import { useSyncName } from '@/composables/useSyncName'
import { useSorting, type SortValue } from '@/composables/useSorting'
import { useI18n } from '@/i18n'
import {
  ENDED_FILTERS,
  type EndedFilter,
  FAILED_GAMES_SHOWN,
  hasProblem,
  matchesEndedFilter,
  shownFailedGames,
  SYNC_RESULTS,
  syncResult,
} from '@/queueSync'

const { syncs, busy } = defineProps<{
  syncs: readonly QueueSync[]
  /** An action runs: its buttons wait */
  busy: boolean
}>()
const emit = defineEmits<{ retry: [sync: QueueSync]; importGame: [appId: number, name: string] }>()

const { t } = useI18n()
const { formatNumber } = useNumberFormat()
const { formatDateTime } = useDateFormat()
const nameOf = useSyncName()
const gameNameOf = (game: { app_id: number; name: string | null }) => game.name ?? t('queue.app', { appId: game.app_id })

const filter = ref<EndedFilter>('all')
const countOf = (key: EndedFilter) => syncs.filter((sync) => matchesEndedFilter(sync, key)).length
const counts = computed(() => ({ all: countOf('all'), problems: countOf('problems'), percentages: countOf('percentages') }))

const COLUMNS = ['what', 'result', 'finished', 'duration', 'games', 'failed'] as const
type Column = (typeof COLUMNS)[number]
const sorting = useSorting<Column>({
  keys: COLUMNS,
  initialKey: 'finished',
  initialDirection: -1,
  firstDirection: (key) => (key === 'what' || key === 'result' ? 1 : -1),
})

function duration(sync: QueueSync): number | null {
  return sync.started_at === null || sync.finished_at === null ? null : Date.parse(sync.finished_at) - Date.parse(sync.started_at)
}

function value(sync: QueueSync, column: Column): SortValue {
  switch (column) {
    case 'what':
      return nameOf(sync)
    case 'result':
      return SYNC_RESULTS.indexOf(syncResult(sync))
    case 'finished':
      return sync.finished_at === null ? null : Date.parse(sync.finished_at)
    case 'duration':
      return duration(sync)
    case 'games':
      return sync.kind === 'game' ? null : sync.planned
    case 'failed':
      return sync.failed
  }
}

const rows = computed(() =>
  syncs
    .filter((sync) => matchesEndedFilter(sync, filter.value))
    .sort(sorting.comparator(value, (a, b) => b.sync_id - a.sync_id)),
)
const { isOpen, toggleRow } = useOpenRow(filter)
/** Syncs whose failed games are all listed */
const allFailedShown = ref(new Set<number>())
const rowClass = (sync: QueueSync) => ({ failed: 'table-danger', aborted: 'table-danger', gamesFailed: 'table-warning' })[syncResult(sync) as string]

function formatDuration(sync: QueueSync): string {
  const millis = duration(sync)
  if (millis === null) return '–'
  const minutes = Math.round(millis / 60_000)
  return minutes < 1 ? t('queue.syncs.underAMinute') : t('queue.syncs.minutes', { minutes: formatNumber(minutes) })
}
</script>

<template>
  <div class="d-flex flex-wrap align-items-center gap-2 mb-2">
    <div class="btn-group btn-group-sm" role="group" :aria-label="t('queue.syncs.filter')">
      <BButton
        v-for="key in ENDED_FILTERS"
        :key="key"
        :variant="filter === key ? 'primary' : 'outline-secondary'"
        :aria-pressed="filter === key"
        @click="filter = key"
      >
        {{ t(`queue.syncs.filters.${key}`) }} <span class="num opacity-75">{{ formatNumber(counts[key]) }}</span>
      </BButton>
    </div>
    <slot name="toolbar" />
  </div>
  <div v-if="rows.length === 0" class="card">
    <div class="card-body text-center text-body-secondary py-3">{{ t('queue.syncs.noneEnded') }}</div>
  </div>
  <div v-else class="table-responsive">
    <table class="table table-sm table-hover align-middle">
      <thead>
        <tr>
          <SortableHeader :sorting="sorting" column="what" :label="t('queue.syncs.columns.what')" />
          <SortableHeader :sorting="sorting" column="result" :label="t('queue.syncs.columns.result')" />
          <SortableHeader :sorting="sorting" column="finished" :label="t('queue.syncs.columns.finished')" />
          <SortableHeader :sorting="sorting" column="duration" :label="t('queue.syncs.columns.duration')" class="d-none d-md-table-cell" />
          <SortableHeader :sorting="sorting" column="games" :label="t('queue.syncs.columns.games')" class="d-none d-sm-table-cell" />
          <SortableHeader :sorting="sorting" column="failed" :label="t('queue.syncs.columns.failed')" class="d-none d-sm-table-cell" />
          <th scope="col"><span class="visually-hidden">{{ t('queue.syncs.columns.details') }}</span></th>
        </tr>
      </thead>
      <tbody>
        <template v-for="sync in rows" :key="sync.sync_id">
          <tr :class="rowClass(sync)">
            <td><SyncLabel :sync="sync" /></td>
            <td><SyncResultBadge :sync="sync" /></td>
            <td class="small num">{{ sync.finished_at ? formatDateTime(sync.finished_at) : '–' }}</td>
            <td class="small num d-none d-md-table-cell">{{ formatDuration(sync) }}</td>
            <td class="small num d-none d-sm-table-cell">
              {{ sync.kind === 'game' ? '–' : `${formatNumber(sync.done)} / ${formatNumber(sync.planned)}` }}
            </td>
            <td :class="['small num d-none d-sm-table-cell', sync.failed ? 'text-warning-emphasis fw-semibold' : 'text-body-secondary']">
              {{ sync.failed ? formatNumber(sync.failed) : '–' }}
            </td>
            <td class="text-end">
              <BButton
                size="sm"
                variant="outline-secondary"
                :aria-expanded="isOpen(String(sync.sync_id))"
                :aria-label="t('queue.syncs.details', { id: sync.sync_id })"
                @click="toggleRow(String(sync.sync_id))"
              >
                <i :class="['bi', isOpen(String(sync.sync_id)) ? 'bi-chevron-up' : 'bi-chevron-down']" aria-hidden="true"></i>
              </BButton>
            </td>
          </tr>
          <tr v-if="isOpen(String(sync.sync_id))">
            <td colspan="7" class="small">
              <div v-if="sync.error" class="text-danger-emphasis mb-1"><i class="bi bi-x-octagon me-1" aria-hidden="true"></i>{{ sync.error }}</div>
              <div v-if="sync.kind !== 'game'" class="mb-1"><SyncCounters :sync="sync" /></div>
              <div class="text-body-secondary">
                {{ t('queue.syncs.number', { id: sync.sync_id }) }} · {{ t('queue.syncs.queuedAt', { time: formatDateTime(sync.created_at) }) }} ·
                <SyncTriggerLabel :sync="sync" />
                <template v-if="sync.external_id && sync.account === null"> · {{ sync.external_id }}</template>
              </div>
              <!-- Above the failed games, which can be many -->
              <BButton v-if="hasProblem(sync)" size="sm" variant="outline-primary" class="mt-2" :disabled="busy" @click="emit('retry', sync)">
                <i class="bi bi-arrow-clockwise me-1" aria-hidden="true"></i>{{ t(sync.kind === 'game' ? 'queue.syncs.importGameAgain' : 'queue.syncs.retry') }}
              </BButton>
              <template v-if="sync.failed_games.length">
                <div class="mt-2 mb-1">{{ t('queue.syncs.failedGames') }}</div>
                <ul class="mb-1">
                  <li v-for="game in shownFailedGames(sync, allFailedShown.has(sync.sync_id))" :key="game.app_id">
                    {{ gameNameOf(game) }} <span class="text-body-secondary num">{{ game.app_id }}</span>: {{ game.reason }}
                    <BButton variant="link" size="sm" class="p-0 ms-1 align-baseline" :disabled="busy" @click="emit('importGame', game.app_id, gameNameOf(game))">
                      {{ t('queue.syncs.importGame') }}
                    </BButton>
                  </li>
                </ul>
                <a
                  v-if="sync.failed_games.length > FAILED_GAMES_SHOWN && !allFailedShown.has(sync.sync_id)"
                  href="#"
                  @click.prevent="allFailedShown.add(sync.sync_id)"
                >
                  {{ t('queue.syncs.allFailedGames', { count: formatNumber(sync.failed_games.length) }) }}
                </a>
              </template>
            </td>
          </tr>
        </template>
      </tbody>
    </table>
  </div>
</template>
