<script setup lang="ts">
/** Above the game page while it shows one player's point of view (T7, ?account=): whose, how far they are, and the way back. */
import { BSpinner } from 'bootstrap-vue-next'

import type { AccountInfo, GameOwner } from '@/api/types'
import PlayerAvatar from '@/components/PlayerAvatar.vue'
import type { NoOwnerReason } from '@/composables/useGamePage'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useI18n, type MessageKey } from '@/i18n'

const { owner, otherAccount, reason, missing, total } = defineProps<{
  /** The chosen player, if they own the game */
  owner: GameOwner | null
  /** The chosen account, if it is not among the owners; null while it loads */
  otherAccount: AccountInfo | null
  /** Why it is not; null while that is unknown */
  reason: NoOwnerReason | null
  /** There is no such account */
  missing: boolean
  /** Achievements of the game */
  total: number
}>()

const emit = defineEmits<{ close: [] }>()

const { t } = useI18n()
const { formatNumber, formatPlaytime } = useNumberFormat()
</script>

<template>
  <div class="alert alert-info d-flex flex-wrap align-items-center gap-2 py-2" role="status">
    <template v-if="owner">
      <PlayerAvatar :name="owner.name" :url="owner.avatar_url" :size="32" />
      <div class="me-auto">
        <i18n-t :keypath="'gamePage.view.for' satisfies MessageKey" tag="span" scope="global">
          <template #name>
            <RouterLink :to="{ name: 'player-overview', params: { id: owner.account_id } }" class="fw-semibold">{{ owner.name }}</RouterLink>
          </template>
        </i18n-t>:
        <template v-if="owner.unlocks">
          {{
            t('gamePage.view.progress', {
              unlocked: formatNumber(Object.keys(owner.unlocks).length),
              total: formatNumber(total),
              time: formatPlaytime(owner.playtime_minutes),
            })
          }}
        </template>
        <template v-else>{{ t('gamePage.view.unknown') }}</template>
      </div>
    </template>
    <div v-else-if="otherAccount && reason" class="me-auto">
      <PlayerAvatar :name="otherAccount.name" :url="otherAccount.avatar_url" :size="32" class="me-2" />
      <i18n-t :keypath="`gamePage.view.${reason}` satisfies MessageKey" tag="span" scope="global">
        <template #name>
          <RouterLink :to="{ name: 'player-overview', params: { id: otherAccount.account_id } }" class="fw-semibold">{{ otherAccount.name }}</RouterLink>
        </template>
      </i18n-t>
    </div>
    <div v-else-if="missing" class="me-auto">{{ t('gamePage.view.unknownAccount') }}</div>
    <div v-else class="me-auto"><BSpinner small :label="t('common.loading')" /></div>
    <button type="button" class="btn btn-sm btn-outline-secondary" @click="emit('close')">
      <i class="bi bi-x-lg me-1" aria-hidden="true"></i>{{ t('gamePage.view.everyone') }}
    </button>
  </div>
</template>
