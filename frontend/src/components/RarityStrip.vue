<script setup lang="ts">
/**
 * Above the list of the rarest achievements (T9, PLAN_frontend/prototyp_T9_V2.html): per player how many of their
 * unlocks lie below a limit (1, 5 or 10 %) and their rarest one. A click shows only that player's achievements.
 *
 * - The limit only changes the numbers here, not the list: the rarest are at its top anyway.
 * - Players without an unlock below the limit are left out, except the chosen one: they could not be unchosen otherwise.
 */
import { computed, useId } from 'vue'
import { useI18n } from 'vue-i18n'

import type { AccountRareUnlocks, RareLimit } from '@/api/types'
import PlayerAvatar from '@/components/PlayerAvatar.vue'
import { useNumberFormat } from '@/composables/useNumberFormat'

const { accounts, limits } = defineProps<{
  accounts: readonly AccountRareUnlocks[]
  limits: readonly RareLimit[]
}>()
/** Id of the only player shown in the list; null: all */
const player = defineModel<number | null>('player', { required: true })
const limit = defineModel<RareLimit>('limit', { required: true })

const { t, locale } = useI18n()
const { formatNumber, formatSteamPercent } = useNumberFormat()
const id = useId()

const limitText = computed(() => formatSteamPercent(Number(limit.value)))
/** Above every percentage, so accounts without an unlock come last */
const lowest = (account: AccountRareUnlocks) => account.lowest_percent ?? 101

/** Most rare achievements first, then the rarest one, then by name */
const shown = computed(() =>
  accounts
    .filter((account) => account.below[limit.value] > 0 || account.account_id === player.value)
    .sort(
      (a, b) => b.below[limit.value] - a.below[limit.value] || lowest(a) - lowest(b) || a.name.localeCompare(b.name, locale.value),
    ),
)
const chosenName = computed(() => accounts.find((account) => account.account_id === player.value)?.name ?? null)

function toggle(accountId: number): void {
  player.value = player.value === accountId ? null : accountId
}
</script>

<template>
  <div>
    <div class="d-flex flex-wrap align-items-center gap-2 mb-2">
      <span :id="`${id}-title`" class="small text-body-secondary">{{ t('rarest.strip.title') }}</span>
      <div class="btn-group btn-group-sm" role="group" :aria-labelledby="`${id}-title`">
        <template v-for="option in limits" :key="option">
          <input :id="`${id}-${option}`" v-model="limit" type="radio" class="btn-check" :value="option" :name="`${id}-limit`" />
          <label class="btn btn-outline-secondary py-0" :for="`${id}-${option}`">{{ formatSteamPercent(Number(option)) }}</label>
        </template>
      </div>
      <template v-if="player !== null">
        <span v-if="chosenName" class="small ms-2">{{ t('rarest.strip.onlyOf', { name: chosenName }) }}</span>
        <button type="button" class="btn btn-sm btn-outline-info py-0" @click="player = null">
          <i class="bi bi-x-lg me-1" aria-hidden="true"></i>{{ t('rarest.strip.showAll') }}
        </button>
      </template>
    </div>
    <div v-if="shown.length > 0" class="strip">
      <button
        v-for="account in shown"
        :key="account.account_id"
        type="button"
        class="strip-card"
        :class="{ on: player === account.account_id }"
        :aria-pressed="player === account.account_id"
        @click="toggle(account.account_id)"
      >
        <PlayerAvatar :name="account.name" :url="account.avatar_url" :size="32" />
        <span>
          <span class="small d-block">{{ account.name }}</span>
          <span class="figure">{{ formatNumber(account.below[limit]) }}</span>
          <span v-if="account.lowest_percent !== null" class="small text-body-secondary ms-1">
            {{ t('rarest.strip.lowest', { percent: formatSteamPercent(account.lowest_percent) }) }}
          </span>
        </span>
      </button>
    </div>
    <p v-else class="small text-body-secondary mb-2">{{ t('rarest.strip.empty', { limit: limitText }) }}</p>
  </div>
</template>

<style scoped>
/* One line, also on a phone: it scrolls sideways */
.strip {
  display: flex;
  gap: 0.5rem;
  overflow-x: auto;
  padding: 3px 3px 0.5rem;
}

.strip-card {
  all: unset;
  box-sizing: border-box;
  cursor: pointer;
  display: flex;
  align-items: center;
  gap: 0.6rem;
  flex-shrink: 0;
  min-width: 11rem;
  padding: 0.45rem 0.7rem;
  background-color: var(--bs-secondary-bg);
  border: 1px solid var(--bs-border-color);
  border-radius: var(--bs-border-radius);
}

.strip-card:hover {
  border-color: var(--bs-link-color);
}

.strip-card.on,
.strip-card:focus-visible {
  outline: 2px solid var(--bs-link-color);
}

.figure {
  font-size: 1.15rem;
  font-weight: 600;
  line-height: 1.1;
  font-variant-numeric: tabular-nums;
  color: var(--app-figure-color);
}
</style>
