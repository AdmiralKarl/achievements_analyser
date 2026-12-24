<script setup lang="ts">
/** What the queue does now: running and waiting syncs, the last day, the workers and the calls to Steam. */
import { BAlert } from 'bootstrap-vue-next'
import { computed, ref, watch } from 'vue'

import type { ActiveSyncs, QueueOverview, QueueWorkers } from '@/api/types'
import AddAccountButton from '@/components/AddAccountButton.vue'
import AutoRefreshBar from '@/components/AutoRefreshBar.vue'
import DatabaseSizeCard from '@/components/DatabaseSizeCard.vue'
import ErrorAlert from '@/components/ErrorAlert.vue'
import StatCard from '@/components/StatCard.vue'
import { useAnswer } from '@/composables/useAnswer'
import { useAutoRefresh } from '@/composables/useAutoRefresh'
import { useDateFormat } from '@/composables/useDateFormat'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useSyncName } from '@/composables/useSyncName'
import { languageOf, useI18n } from '@/i18n'

/** Steam's limit per key and day; the warning threshold comes from the config file */
const STEAM_DAILY_LIMIT = 100_000

const { t, locale } = useI18n()
const { formatNumber } = useNumberFormat()
const { formatTime } = useDateFormat()

const overview = useAnswer<QueueOverview>('/api/admin/queue/overview')
// Apart from the overview: asking the workers can take seconds, the rest of the page does not wait for it
const queue = useAnswer<QueueWorkers>('/api/admin/queue/workers')
const syncs = useAnswer<ActiveSyncs>(() => `/api/admin/queue/syncs/active?lang=${encodeURIComponent(languageOf(locale.value))}`)
function reload(): void {
  overview.reload()
  queue.reload()
  syncs.reload()
}
const auto = useAutoRefresh(reload)
const doneMessage = ref<string | null>(null)
function added(message: string): void {
  doneMessage.value = message
  syncs.reload()
}
const loadedAt = ref<string | null>(null)
watch(overview.data, () => (loadedAt.value = new Date().toISOString()))

const error = computed(() => overview.error.value ?? queue.error.value ?? syncs.error.value)
const loading = computed(() => overview.loading.value || queue.loading.value || syncs.loading.value)
const nameOf = useSyncName()

/** No answer about the workers yet; until then nothing is said about them */
const asking = computed(() => queue.data.value === null)
const workers = computed(() => queue.data.value?.workers ?? null)
const steam = computed(() => overview.data.value?.steam ?? null)
const cooldown = computed(() => {
  const until = steam.value?.cooldown_until ?? null
  return until !== null && new Date(until).getTime() > Date.now() ? until : null
})
const overWarning = computed(() => steam.value !== null && steam.value.calls_today >= steam.value.daily_warning)

const running = computed(() => syncs.data.value?.running ?? [])
const waiting = computed(() => syncs.data.value?.waiting ?? [])
const lastDay = computed(() => overview.data.value?.last_day ?? null)
const busy = computed(() => {
  const list = workers.value ?? []
  return { busy: list.reduce((sum, worker) => sum + worker.busy, 0), slots: list.reduce((sum, worker) => sum + worker.slots, 0) }
})
const waitingTasks = computed(() =>
  Object.entries(queue.data.value?.waiting_tasks ?? {})
    .map(([queue, count]) => `${queue} ${formatNumber(count)}`)
    .join(' · '),
)
</script>

<template>
  <BAlert :model-value="doneMessage !== null" variant="success" dismissible class="py-2" role="status" @update:model-value="doneMessage = null">
    <i class="bi bi-check-circle me-1" aria-hidden="true"></i>{{ doneMessage }}
  </BAlert>
  <ErrorAlert :message="error" :retry="reload" :busy="loading" />
  <div class="d-flex flex-wrap align-items-start gap-2">
    <AutoRefreshBar :on="auto.on.value" :loaded-at="loadedAt" class="flex-grow-1" @toggle="auto.toggle" />
    <div class="mb-3"><AddAccountButton @done="added" /></div>
  </div>

  <template v-if="overview.data.value">
    <BAlert :model-value="!asking && workers === null" variant="danger">
      <i class="bi bi-exclamation-octagon me-1" aria-hidden="true"></i>{{ t('queue.overview.unreachable') }}
    </BAlert>
    <BAlert :model-value="workers !== null && workers.length === 0" variant="danger">
      <i class="bi bi-exclamation-octagon me-1" aria-hidden="true"></i>{{ t('queue.overview.noWorker') }}
    </BAlert>
    <BAlert :model-value="cooldown !== null" variant="warning">
      <i class="bi bi-hourglass-split me-1" aria-hidden="true"></i>
      {{ t('queue.overview.cooldown', { time: cooldown ? formatTime(cooldown) : '' }) }}
    </BAlert>

    <div class="row g-3 mb-4">
      <div class="col-sm-6 col-xl-3">
        <StatCard
          :label="t('queue.overview.running')"
          :value="formatNumber(running.length)"
          :sub="running.length ? running.map(nameOf).join(', ') : t('queue.overview.nothing')"
        />
      </div>
      <div class="col-sm-6 col-xl-3">
        <StatCard
          :label="t('queue.overview.waiting')"
          :value="formatNumber(waiting.length)"
          :sub="t('queue.overview.byHand', { count: formatNumber(waiting.filter((sync) => sync.trigger === 'manual').length) })"
        />
      </div>
      <div v-if="lastDay" class="col-sm-6 col-xl-3">
        <StatCard
          :label="t('queue.overview.lastDay')"
          :value="formatNumber(lastDay.ended)"
          :sub="t('queue.overview.lastDayProblems', { withFailedGames: formatNumber(lastDay.with_failed_games), failed: formatNumber(lastDay.failed) })"
        />
      </div>
      <div class="col-sm-6 col-xl-3">
        <StatCard
          :label="t('queue.overview.workers')"
          :value="workers === null ? '–' : formatNumber(workers.length)"
          :sub="
            asking
              ? t('queue.overview.asking')
              : workers === null
              ? t('queue.overview.unknown')
              : workers.length === 0
                ? t('queue.overview.noneAnswers')
                : t('queue.overview.slots', { busy: formatNumber(busy.busy), slots: formatNumber(busy.slots) })
          "
        />
      </div>
    </div>

    <div class="row g-3">
      <div class="col-lg-7">
        <section class="card h-100">
          <div class="card-body">
            <h2 class="h6">{{ t('queue.overview.steam.title') }}</h2>
            <template v-if="steam">
              <div class="d-flex flex-wrap justify-content-between gap-2 small mb-1">
                <span class="num">{{ formatNumber(steam.calls_today) }}</span>
                <span class="text-body-secondary">
                  {{ t('queue.overview.steam.limits', { warning: formatNumber(steam.daily_warning), limit: formatNumber(STEAM_DAILY_LIMIT) }) }}
                </span>
              </div>
              <div
                class="progress mb-2"
                role="img"
                :aria-label="t('queue.overview.steam.bar', { calls: formatNumber(steam.calls_today), limit: formatNumber(STEAM_DAILY_LIMIT) })"
              >
                <div
                  :class="['progress-bar', { 'bg-warning': overWarning }]"
                  :style="{ width: `${Math.min(100, (steam.calls_today / STEAM_DAILY_LIMIT) * 100)}%` }"
                ></div>
              </div>
              <div v-if="overWarning" class="small text-warning-emphasis">
                <i class="bi bi-exclamation-triangle me-1" aria-hidden="true"></i>{{ t('queue.overview.steam.overWarning') }}
              </div>
              <div class="small mt-2">
                <span v-if="cooldown" class="text-warning-emphasis">
                  <i class="bi bi-hourglass-split me-1" aria-hidden="true"></i>{{ t('queue.overview.steam.pause', { time: formatTime(cooldown) }) }}
                </span>
                <span v-else class="text-success-emphasis">
                  <i class="bi bi-check-lg me-1" aria-hidden="true"></i>{{ t('queue.overview.steam.noPause') }}
                </span>
              </div>
            </template>
            <p v-else class="small text-body-secondary mb-0">{{ t('queue.overview.steam.unreachable') }}</p>
          </div>
        </section>
      </div>
      <div class="col-lg-5">
        <section class="card h-100">
          <div class="card-body">
            <h2 class="h6">{{ t('queue.overview.workers') }}</h2>
            <p v-if="workers === null" class="small text-body-secondary mb-0">
              {{ asking ? t('queue.overview.asking') : t('queue.overview.unknown') }}
            </p>
            <ul v-else class="list-unstyled mb-0">
              <li v-for="worker in workers" :key="worker.name" class="d-flex gap-2 py-1">
                <i class="bi bi-circle-fill small mt-1 text-success" aria-hidden="true"></i>
                <div>
                  <code>{{ worker.name }}</code>
                  <div class="small text-body-secondary">
                    {{ t('queue.overview.queues', { queues: worker.queues.join(', ') }) }} ·
                    {{ t('queue.overview.slots', { busy: formatNumber(worker.busy), slots: formatNumber(worker.slots) }) }}
                  </div>
                </div>
              </li>
            </ul>
            <div v-if="waitingTasks" class="small text-body-secondary mt-2">
              {{ t('queue.overview.waitingTasks', { list: waitingTasks }) }}
            </div>
          </div>
        </section>
      </div>
      <div class="col-lg-7"><DatabaseSizeCard /></div>
    </div>
  </template>
  <p v-else-if="loading" class="text-body-secondary">{{ t('common.loading') }}</p>
</template>
