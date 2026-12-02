<script setup lang="ts">
/**
 * The players a row of a list is about, as overlapping pictures at its right end (T6, T9): a click on one emits
 * `pick`, the page then filters by that player. From the sixth on "+N" with the names as tooltip.
 */
import PlayerAvatar from '@/components/PlayerAvatar.vue'
import { useNumberFormat } from '@/composables/useNumberFormat'

export interface StackedAccount {
  account_id: number
  name: string
  avatar_url: string | null
  /** What a screen reader says for the button, e.g. "Alice: show only this player" */
  label: string
}

const { accounts } = defineProps<{ accounts: readonly StackedAccount[] }>()
const emit = defineEmits<{ pick: [accountId: number] }>()

const { formatNumber } = useNumberFormat()

const MAX_SHOWN = 5
</script>

<template>
  <span class="avatar-stack d-none d-sm-inline-flex">
    <button
      v-for="account in accounts.slice(0, MAX_SHOWN)"
      :key="account.account_id"
      type="button"
      class="stacked"
      :aria-label="account.label"
      @click="emit('pick', account.account_id)"
    >
      <PlayerAvatar :name="account.name" :url="account.avatar_url" :size="28" />
    </button>
    <span v-if="accounts.length > MAX_SHOWN" class="stacked more" :title="accounts.slice(MAX_SHOWN).map((account) => account.name).join(', ')">
      +{{ formatNumber(accounts.length - MAX_SHOWN) }}
    </span>
  </span>
</template>

<style scoped>
.avatar-stack {
  flex-shrink: 0;
  align-items: center;
}

.stacked {
  all: unset;
  cursor: pointer;
  line-height: 0;
  margin-left: -6px;
  border: 2px solid var(--bs-secondary-bg);
  border-radius: var(--bs-border-radius-sm);
}

.stacked:first-child {
  margin-left: 0;
}

.stacked:focus-visible {
  outline: 2px solid var(--bs-link-color);
  outline-offset: 1px;
}

.more {
  cursor: default;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  font-size: 0.65rem;
  line-height: 1;
  background-color: var(--bs-tertiary-bg);
}
</style>
