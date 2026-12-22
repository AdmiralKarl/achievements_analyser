<script setup lang="ts">
/**
 * Syncs: running and planned refresh themselves; ended ones only when a sync ends or with "Reload",
 * so the sorted table does not jump under the pointer.
 */
import { BAlert, BButton } from 'bootstrap-vue-next'
import { computed, ref, shallowRef, watch } from 'vue'

import { errorMessage } from '@/api/errorMessage'
import { importGame, retrySync, type SyncQueued } from '@/api/queue'
import type { ActiveSyncs, QueueSync } from '@/api/types'
import AddAccountButton from '@/components/AddAccountButton.vue'
import AutoRefreshBar from '@/components/AutoRefreshBar.vue'
import EndedSyncsTable from '@/components/EndedSyncsTable.vue'
import ErrorAlert from '@/components/ErrorAlert.vue'
import RunningSyncCard from '@/components/RunningSyncCard.vue'
import SyncCancelDialog from '@/components/SyncCancelDialog.vue'
import SyncLabel from '@/components/SyncLabel.vue'
import SyncTriggerLabel from '@/components/SyncTriggerLabel.vue'
import { useAnswer } from '@/composables/useAnswer'
import { useAutoRefresh } from '@/composables/useAutoRefresh'
import { useDateFormat } from '@/composables/useDateFormat'
import { useSyncName } from '@/composables/useSyncName'
import { languageOf, useI18n } from '@/i18n'
import { someSyncEnded, untargetedTexts } from '@/queueSync'

const { t, locale } = useI18n()
const { formatTime, formatClock } = useDateFormat()

const language = computed(() => `lang=${encodeURIComponent(languageOf(locale.value))}`)
const active = useAnswer<ActiveSyncs>(() => `/api/admin/queue/syncs/active?${language.value}`)
const ended = useAnswer<QueueSync[]>(() => `/api/admin/queue/syncs/ended?${language.value}`)
const auto = useAutoRefresh(active.reload)
// When the data was loaded: the end of a running sync is guessed from it
const activeAt = ref(Date.now())
watch(active.data, () => (activeAt.value = Date.now()))
// Otherwise an ended sync would vanish from the running ones and not show up below
watch(active.data, (after, before) => {
  if (before && after && someSyncEnded(before, after)) ended.reload()
})
const endedAt = ref<string | null>(null)
watch(ended.data, () => (endedAt.value = new Date().toISOString()))

const doneMessage = ref<string | null>(null)
const actionError = ref<string | null>(null)
const busy = ref(false)

const cancelling = shallowRef<QueueSync | null>(null)
const cancelOpen = ref(false)
function askCancel(sync: QueueSync): void {
  cancelling.value = sync
  cancelOpen.value = true
}
/** After cancelling or adding: both lists may have changed */
function cancelled(message: string): void {
  doneMessage.value = message
  active.reload()
  ended.reload()
}

async function queue(step: () => Promise<SyncQueued>, name: string): Promise<void> {
  if (busy.value) return
  busy.value = true
  doneMessage.value = actionError.value = null
  try {
    const queued = await step()
    doneMessage.value = t(queued.sent ? 'queue.syncs.queued' : 'queue.syncs.queuedLater', { name })
    active.reload()
  } catch (caught) {
    actionError.value = errorMessage(caught)
  } finally {
    busy.value = false
  }
}
const nameOf = useSyncName()
const cancelLabel = (sync: QueueSync) => {
  const texts = untargetedTexts(sync)
  return texts ? t(`queue.${texts}.cancel.button`) : t('queue.syncs.cancelOf', { name: nameOf(sync) })
}
const retry = (sync: QueueSync) => queue(() => retrySync(sync.sync_id), nameOf(sync))
const refetch = (appId: number, name: string) => queue(() => importGame(appId), name)
</script>

<template>
  <BAlert :model-value="doneMessage !== null" variant="success" dismissible class="py-2" role="status" @update:model-value="doneMessage = null">
    <i class="bi bi-check-circle me-1" aria-hidden="true"></i>{{ doneMessage }}
  </BAlert>
  <BAlert :model-value="actionError !== null" variant="danger" dismissible class="py-2" @update:model-value="actionError = null">
    {{ actionError }}
  </BAlert>
  <AutoRefreshBar :on="auto.on.value" :loaded-at="active.data.value ? new Date(activeAt).toISOString() : null" @toggle="auto.toggle" />
  <ErrorAlert :message="active.error.value" :retry="active.reload" :busy="active.loading.value" />

  <template v-if="active.data.value">
    <div class="d-flex flex-wrap align-items-center gap-2 mb-2">
      <h2 class="h5 mb-0 me-auto">{{ t('queue.syncs.running') }}</h2>
      <AddAccountButton @done="cancelled" />
    </div>
    <RunningSyncCard v-for="sync in active.data.value.running" :key="sync.sync_id" :sync="sync" :now="activeAt" @cancel="askCancel(sync)" />
    <div v-if="active.data.value.running.length === 0" class="card">
      <div class="card-body text-center text-body-secondary py-3">{{ t('queue.syncs.noneRunning') }}</div>
    </div>

    <h2 class="h5 mt-4">
      {{ t('queue.syncs.waiting') }} <span class="small text-body-secondary fw-normal">{{ t('queue.syncs.waitingOrder') }}</span>
    </h2>
    <div v-if="active.data.value.waiting.length === 0" class="card">
      <div class="card-body text-center text-body-secondary py-3">{{ t('queue.syncs.noneWaiting') }}</div>
    </div>
    <div v-else class="table-responsive">
      <table class="table table-sm align-middle">
        <thead>
          <tr>
            <th scope="col" class="num">#</th>
            <th scope="col">{{ t('queue.syncs.columns.what') }}</th>
            <th scope="col">{{ t('queue.syncs.columns.trigger') }}</th>
            <th scope="col" class="d-none d-sm-table-cell">{{ t('queue.syncs.columns.queued') }}</th>
            <th scope="col"><span class="visually-hidden">{{ t('queue.syncs.columns.actions') }}</span></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(sync, index) in active.data.value.waiting" :key="sync.sync_id">
            <td class="num text-body-secondary">{{ index + 1 }}</td>
            <td><SyncLabel :sync="sync" /></td>
            <td class="small"><SyncTriggerLabel :sync="sync" /></td>
            <td class="small num d-none d-sm-table-cell">{{ formatTime(sync.created_at) }}</td>
            <td class="text-end">
              <BButton size="sm" variant="outline-secondary" :aria-label="cancelLabel(sync)" @click="askCancel(sync)">
                <i class="bi bi-x-lg" aria-hidden="true"></i>
              </BButton>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </template>
  <p v-else-if="active.loading.value" class="text-body-secondary">{{ t('common.loading') }}</p>

  <h2 class="h5 mt-4">
    {{ t('queue.syncs.ended') }} <span class="small text-body-secondary fw-normal">{{ t('queue.syncs.endedHint') }}</span>
  </h2>
  <ErrorAlert :message="ended.error.value" :retry="ended.reload" :busy="ended.loading.value" />
  <EndedSyncsTable v-if="ended.data.value" :syncs="ended.data.value" :busy="busy" @retry="retry" @import-game="refetch">
    <template #toolbar>
      <span v-if="endedAt" class="small text-body-secondary ms-auto">{{ t('queue.live.loadedAt', { time: formatClock(endedAt) }) }}</span>
      <BButton size="sm" variant="outline-secondary" :class="{ 'ms-auto': !endedAt }" :disabled="ended.loading.value" @click="ended.reload">
        <i class="bi bi-arrow-clockwise me-1" aria-hidden="true"></i>{{ t('queue.syncs.reload') }}
      </BButton>
    </template>
  </EndedSyncsTable>
  <p v-else-if="ended.loading.value" class="text-body-secondary">{{ t('common.loading') }}</p>

  <SyncCancelDialog v-if="cancelling" v-model="cancelOpen" :sync="cancelling" @done="cancelled" />
</template>
