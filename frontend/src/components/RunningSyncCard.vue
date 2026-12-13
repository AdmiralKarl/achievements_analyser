<script setup lang="ts">
/** A running sync: progress, the guessed end and what it did so far, with a button to cancel it. */
import { BButton } from 'bootstrap-vue-next'
import { computed } from 'vue'

import type { QueueSync } from '@/api/types'
import SyncCounters from '@/components/SyncCounters.vue'
import SyncLabel from '@/components/SyncLabel.vue'
import SyncTriggerLabel from '@/components/SyncTriggerLabel.vue'
import { useDateFormat } from '@/composables/useDateFormat'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useI18n } from '@/i18n'
import { syncEta, syncProgress } from '@/queueSync'

const { sync, now } = defineProps<{
  sync: QueueSync
  /** When the data was loaded, in milliseconds: the end is guessed from it */
  now: number
}>()
const emit = defineEmits<{ cancel: [] }>()

const { t } = useI18n()
const { formatNumber } = useNumberFormat()
const { formatTime } = useDateFormat()
const progress = computed(() => syncProgress(sync))
const eta = computed(() => syncEta(sync, now))
</script>

<template>
  <section :class="['card', 'mb-2', { 'border-warning': sync.failed > 0 }]">
    <div class="card-body py-2">
      <div class="d-flex flex-wrap align-items-center gap-2">
        <div class="fw-semibold"><SyncLabel :sync="sync" /></div>
        <div class="small"><SyncTriggerLabel :sync="sync" /></div>
        <div v-if="sync.started_at" class="small text-body-secondary">· {{ t('queue.syncs.startedAt', { time: formatTime(sync.started_at) }) }}</div>
        <BButton size="sm" variant="outline-danger" class="ms-auto" @click="emit('cancel')">
          <i class="bi bi-x-circle me-1" aria-hidden="true"></i>{{ t('queue.syncs.cancel') }}
        </BButton>
      </div>
      <div v-if="sync.kind === 'game'" class="small text-body-secondary mt-1">{{ t('queue.syncs.gameRuns') }}</div>
      <template v-else>
        <div class="d-flex align-items-center gap-2 mt-2">
          <div class="progress flex-grow-1" role="progressbar" :aria-label="t('queue.syncs.progress')" :aria-valuenow="progress" aria-valuemin="0" aria-valuemax="100">
            <div class="progress-bar" :style="{ width: `${progress}%` }"></div>
          </div>
          <span class="num small fw-semibold">{{ progress }} %</span>
        </div>
        <div class="d-flex flex-wrap justify-content-between gap-2 mt-1">
          <span v-if="eta.kind === 'planning'" class="small">{{ t('queue.syncs.planning') }}</span>
          <span v-else class="small">
            {{ t('queue.syncs.gamesDone', { done: formatNumber(sync.done), planned: formatNumber(sync.planned) }) }} ·
            <template v-if="eta.kind === 'at'">
              {{ t('queue.syncs.eta', { time: formatTime(new Date(eta.endsAt).toISOString()) }) }}
              <span class="text-body-secondary">{{ t('queue.syncs.minutesLeft', { minutes: formatNumber(eta.minutesLeft) }) }}</span>
            </template>
            <template v-else>{{ t(`queue.syncs.eta${eta.kind === 'soon' ? 'Soon' : 'Computing'}`) }}</template>
          </span>
          <SyncCounters :sync="sync" />
        </div>
      </template>
    </div>
  </section>
</template>
