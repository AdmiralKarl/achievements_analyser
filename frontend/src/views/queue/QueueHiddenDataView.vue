<script setup lang="ts">
/**
 * "Dead data" (T15): accounts that hide their games now, with how much of them is stored but shown nowhere, and the
 * orphans, stored games that no account showing its games owns. Only counts and games every user sees on "All games",
 * so the queue role is enough; who owns an orphan only for admin, as the stored data itself on the player pages.
 */
import { computed } from 'vue'

import type { HiddenDataOverview } from '@/api/types'
import ErrorAlert from '@/components/ErrorAlert.vue'
import OrphanGameList from '@/components/OrphanGameList.vue'
import { useAnswer } from '@/composables/useAnswer'
import { useDateFormat } from '@/composables/useDateFormat'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { languageOf, useI18n } from '@/i18n'

const { t, locale } = useI18n()
const { formatNumber } = useNumberFormat()
const { formatDate, formatRelative, formatDateTime } = useDateFormat()

const { data, error, loading, reload } = useAnswer<HiddenDataOverview>(
  () => `/api/admin/queue/hidden-data?lang=${encodeURIComponent(languageOf(locale.value))}`,
)
const unlocks = computed(() => (data.value?.accounts ?? []).reduce((sum, account) => sum + account.unlocks, 0))
const VISIBILITY_ICONS = { public: 'bi-globe', profile_private: 'bi-lock', game_details_hidden: 'bi-eye-slash', unknown: 'bi-question-circle' } as const
</script>

<template>
  <p class="text-body-secondary">{{ t('queue.hidden.intro') }}</p>
  <ErrorAlert :message="error" :retry="reload" :busy="loading" />

  <template v-if="data">
    <div v-if="data.accounts.length === 0" class="card">
      <div class="card-body text-center text-body-secondary py-3">{{ t('queue.hidden.none') }}</div>
    </div>
    <div v-else class="table-responsive">
      <table class="table table-sm align-middle">
        <thead>
          <tr>
            <th scope="col">{{ t('queue.players.columns.player') }}</th>
            <th scope="col">{{ t('queue.players.columns.visibility') }}</th>
            <th scope="col">{{ t('queue.hidden.columns.since') }}</th>
            <th scope="col" class="text-end">{{ t('queue.hidden.columns.unlocks') }}</th>
            <th scope="col" class="d-none d-md-table-cell">{{ t('queue.hidden.columns.checked') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="account in data.accounts" :key="account.account_id">
            <td class="fw-semibold">{{ account.name }}</td>
            <td class="small" :title="account.visibility === 'public' ? undefined : t(`players.visibilityTitle.${account.visibility}`)">
              <i :class="['bi me-1', VISIBILITY_ICONS[account.visibility]]" aria-hidden="true"></i>
              {{ account.visibility === 'public' ? t('queue.players.public') : t(`players.visibility.${account.visibility}`) }}
            </td>
            <td class="small num">{{ account.hidden_since ? formatDate(account.hidden_since) : t('queue.hidden.unknownSince') }}</td>
            <td class="num text-end">{{ formatNumber(account.unlocks) }}</td>
            <td class="small d-none d-md-table-cell" :title="account.visibility_checked_at ? formatDateTime(account.visibility_checked_at) : undefined">
              {{ account.visibility_checked_at ? formatRelative(account.visibility_checked_at) : t('queue.games.never') }}
            </td>
          </tr>
        </tbody>
        <tfoot>
          <tr class="fw-semibold">
            <td colspan="3">{{ t('queue.hidden.total') }}</td>
            <td class="num text-end">{{ formatNumber(unlocks) }}</td>
            <td class="d-none d-md-table-cell"></td>
          </tr>
        </tfoot>
      </table>
    </div>

    <h2 class="h5 mt-4">{{ t('queue.hidden.orphans.title') }}</h2>
    <p class="text-body-secondary">{{ t('queue.hidden.orphans.intro') }}</p>
    <p v-if="data.orphans.length === 0" class="text-body-secondary">{{ t('queue.hidden.orphans.none') }}</p>
    <OrphanGameList v-else :orphans="data.orphans" :accounts="data.accounts" />
  </template>
  <p v-else-if="loading" class="text-body-secondary">{{ t('common.loading') }}</p>
</template>
