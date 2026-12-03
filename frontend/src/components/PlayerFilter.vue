<script setup lang="ts">
/**
 * A row of avatars above a list over all players; a click shows only that player's rows, a second one all again.
 * v-model is the account id, null for all. The chosen player is named next to a button that removes the choice.
 */
import { computed } from 'vue'

import type { AccountListEntry } from '@/api/types'
import PlayerAvatar from '@/components/PlayerAvatar.vue'
import { useI18n } from '@/i18n'

const { accounts, label } = defineProps<{
  accounts: readonly AccountListEntry[]
  /** In front of the avatars, e.g. "Nur für:" */
  label: string
}>()

const player = defineModel<number | null>({ required: true })
const { t } = useI18n()

const playerName = computed(() => accounts.find((account) => account.account_id === player.value)?.name ?? null)
</script>

<template>
  <div class="d-flex flex-wrap align-items-center gap-1" role="group" :aria-label="label">
    <span class="small text-body-secondary me-1">{{ label }}</span>
    <button
      v-for="account in accounts"
      :key="account.account_id"
      type="button"
      class="chip"
      :class="{ on: player === account.account_id }"
      :aria-pressed="player === account.account_id"
      @click="player = player === account.account_id ? null : account.account_id"
    >
      <PlayerAvatar :name="account.name" :url="account.avatar_url" :size="24" />
    </button>
    <template v-if="player !== null">
      <span class="small ms-2">{{ playerName }}</span>
      <button type="button" class="btn btn-sm btn-outline-info ms-2 py-0" @click="player = null">
        <i class="bi bi-x-lg me-1" aria-hidden="true"></i>{{ t('missed.showAll') }}
      </button>
    </template>
  </div>
</template>

<style scoped>
.chip {
  all: unset;
  cursor: pointer;
  opacity: 0.55;
  border-radius: var(--bs-border-radius-sm);
  line-height: 0;
}

.chip.on,
.chip:hover {
  opacity: 1;
}

.chip.on {
  outline: 2px solid var(--bs-link-color);
  outline-offset: 1px;
}

.chip:focus-visible {
  outline: 2px solid var(--bs-link-color);
  outline-offset: 1px;
}
</style>
