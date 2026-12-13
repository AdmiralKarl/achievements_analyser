<script setup lang="ts">
/**
 * Every stored account with the state of its syncs (T15). Searched in the browser (CONVENTIONS.md §12); `?q=` fills
 * the search, e.g. from "add account" for an account that is known already. An account can be deleted while no sync of
 * it waits or runs.
 */
import { BAlert, BButton } from 'bootstrap-vue-next'
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'

import { errorMessage } from '@/api/errorMessage'
import { syncAccount } from '@/api/queue'
import type { ActiveSyncs, QueuePlayer, QueueSync } from '@/api/types'
import AccountDeleteDialog from '@/components/AccountDeleteDialog.vue'
import AddAccountButton from '@/components/AddAccountButton.vue'
import AutoRefreshBar from '@/components/AutoRefreshBar.vue'
import ErrorAlert from '@/components/ErrorAlert.vue'
import FuzzySearchInput from '@/components/FuzzySearchInput.vue'
import { useAnswer } from '@/composables/useAnswer'
import { useAutoRefresh } from '@/composables/useAutoRefresh'
import { useDateFormat } from '@/composables/useDateFormat'
import { useFuzzySearch } from '@/composables/useFuzzySearch'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useI18n } from '@/i18n'
import { syncProgress } from '@/queueSync'
import { useReauthStore } from '@/stores/reauth'

const { t } = useI18n()
const { formatNumber } = useNumberFormat()
const { formatRelative, formatDateTime } = useDateFormat()
const route = useRoute()

const players = useAnswer<QueuePlayer[]>('/api/admin/queue/accounts')
const active = useAnswer<ActiveSyncs>('/api/admin/queue/syncs/active')
function reload(): void {
  players.reload()
  active.reload()
}
const auto = useAutoRefresh(reload)
const loadedAt = ref<string | null>(null)
watch(active.data, () => (loadedAt.value = new Date().toISOString()))
const error = computed(() => players.error.value ?? active.error.value)

const query = ref('')
watch(
  () => route.query.q,
  (q) => (query.value = typeof q === 'string' ? q : ''),
  { immediate: true },
)
const { hits } = useFuzzySearch(() => players.data.value ?? [], ['name', 'external_id'], query)
const rows = computed(() => hits.value?.map((hit) => hit.item) ?? players.data.value ?? [])

/** The account's sync that runs or waits; at most one (unique index) */
const syncOf = computed(() => {
  const syncs = active.data.value ? [...active.data.value.running, ...active.data.value.waiting] : []
  return new Map<number, QueueSync>(syncs.flatMap((sync) => (sync.account ? [[sync.account.account_id, sync]] : [])))
})
function syncState(player: QueuePlayer): string | null {
  const sync = syncOf.value.get(player.account_id)
  if (sync === undefined) return null
  return sync.status === 'running' ? t('queue.players.running', { percent: syncProgress(sync) }) : t('queue.players.waiting')
}

const doneMessage = ref<string | null>(null)
const actionError = ref<string | null>(null)
const busy = ref(false)
function added(message: string): void {
  doneMessage.value = message
  reload()
}
async function syncNow(player: QueuePlayer): Promise<void> {
  if (busy.value) return
  busy.value = true
  doneMessage.value = actionError.value = null
  try {
    const queued = await syncAccount(player.account_id)
    doneMessage.value = t(queued.sent ? 'queue.syncs.queued' : 'queue.syncs.queuedLater', { name: player.name })
    active.reload()
  } catch (caught) {
    actionError.value = errorMessage(caught)
  } finally {
    busy.value = false
  }
}

// Deleting needs a fresh password; asked before the dialog, so nobody reads it in vain
const reauth = useReauthStore()
const deleting = ref<QueuePlayer | null>(null)
const deleteOpen = ref(false)
async function askDelete(player: QueuePlayer): Promise<void> {
  if (busy.value) return
  busy.value = true
  doneMessage.value = actionError.value = null
  try {
    if (!(await reauth.ensureFresh())) return
    deleting.value = player
    deleteOpen.value = true
  } catch (caught) {
    actionError.value = errorMessage(caught)
  } finally {
    busy.value = false
  }
}
function deleted(message: string): void {
  doneMessage.value = message
  reload()
}

const VISIBILITY_ICONS = { public: 'bi-globe', profile_private: 'bi-lock', game_details_hidden: 'bi-eye-slash', unknown: 'bi-question-circle' } as const
</script>

<template>
  <BAlert :model-value="doneMessage !== null" variant="success" dismissible class="py-2" role="status" @update:model-value="doneMessage = null">
    <i class="bi bi-check-circle me-1" aria-hidden="true"></i>{{ doneMessage }}
  </BAlert>
  <BAlert :model-value="actionError !== null" variant="danger" dismissible class="py-2" @update:model-value="actionError = null">
    {{ actionError }}
  </BAlert>
  <div class="d-flex flex-wrap align-items-center gap-2 mb-3">
    <div class="search"><FuzzySearchInput v-model="query" :placeholder="t('queue.players.search')" /></div>
    <div class="ms-auto"><AddAccountButton @done="added" /></div>
  </div>
  <AutoRefreshBar :on="auto.on.value" :loaded-at="loadedAt" @toggle="auto.toggle" />
  <ErrorAlert :message="error" :retry="reload" :busy="players.loading.value || active.loading.value" />

  <template v-if="players.data.value">
    <div v-if="rows.length === 0" class="card">
      <div class="card-body text-center text-body-secondary py-3">{{ t(query ? 'queue.players.noHits' : 'queue.players.none') }}</div>
    </div>
    <div v-else class="table-responsive">
      <table class="table table-sm align-middle">
        <thead>
          <tr>
            <th scope="col">{{ t('queue.players.columns.player') }}</th>
            <th scope="col">{{ t('queue.players.columns.visibility') }}</th>
            <th scope="col" class="d-none d-md-table-cell text-end">{{ t('queue.players.columns.games') }}</th>
            <th scope="col" class="d-none d-sm-table-cell">{{ t('queue.players.columns.lastFetched') }}</th>
            <th scope="col" class="d-none d-lg-table-cell">{{ t('queue.players.columns.nextSync') }}</th>
            <th scope="col"><span class="visually-hidden">{{ t('queue.syncs.columns.actions') }}</span></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="player in rows" :key="player.account_id">
            <td>
              <div class="fw-semibold">{{ player.name }}</div>
              <div class="small text-body-secondary num">{{ player.external_id }}</div>
            </td>
            <td class="small" :title="player.visibility === 'public' ? undefined : t(`players.visibilityTitle.${player.visibility}`)">
              <i :class="['bi me-1', VISIBILITY_ICONS[player.visibility]]" aria-hidden="true"></i>
              {{ player.visibility === 'public' ? t('queue.players.public') : t(`players.visibility.${player.visibility}`) }}
            </td>
            <td class="small num text-end d-none d-md-table-cell">{{ player.games ? formatNumber(player.games) : '–' }}</td>
            <td class="small d-none d-sm-table-cell" :title="formatDateTime(player.last_fetched_at)">{{ formatRelative(player.last_fetched_at) }}</td>
            <td class="small text-body-secondary d-none d-lg-table-cell">
              {{ player.next_sync_at ? formatDateTime(player.next_sync_at) : t('queue.players.nextRun') }}
            </td>
            <td class="text-end text-nowrap">
              <span v-if="syncState(player)" :class="['small', syncOf.get(player.account_id)?.status === 'running' ? 'text-info-emphasis' : 'text-body-secondary']">
                <i :class="['bi me-1', syncOf.get(player.account_id)?.status === 'running' ? 'bi-arrow-repeat' : 'bi-hourglass']" aria-hidden="true"></i>{{ syncState(player) }}
              </span>
              <template v-else>
                <BButton size="sm" variant="outline-primary" :disabled="busy" @click="syncNow(player)">
                  <i class="bi bi-arrow-repeat me-1" aria-hidden="true"></i>{{ t('queue.players.syncNow') }}
                </BButton>
                <BButton
                  size="sm"
                  variant="outline-danger"
                  class="ms-1"
                  :disabled="busy"
                  :title="t('queue.players.delete.button', { name: player.name })"
                  :aria-label="t('queue.players.delete.button', { name: player.name })"
                  @click="askDelete(player)"
                >
                  <i class="bi bi-trash" aria-hidden="true"></i>
                </BButton>
              </template>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <p class="small text-body-secondary">{{ t('queue.players.hint') }}</p>
  </template>
  <p v-else-if="players.loading.value" class="text-body-secondary">{{ t('common.loading') }}</p>
  <AccountDeleteDialog v-if="deleting" :key="deleting.account_id" v-model="deleteOpen" :account-id="deleting.account_id" :name="deleting.name" @done="deleted" />
</template>

<style scoped>
.search {
  flex: 1 1 14rem;
  max-width: 22rem;
}
</style>
