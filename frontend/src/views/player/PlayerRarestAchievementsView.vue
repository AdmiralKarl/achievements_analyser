<script setup lang="ts">
/**
 * Sub-page "Rarity" of a profile (T9): how the account's achievements are spread over Steam's percentages, and below
 * it every unlocked one, the rarest first. Both start anew for another account (key).
 * Where no game counts yet (e.g. all achievements hidden), there is no chart: "0 achievements" would claim more than we know.
 */
import { computed } from 'vue'
import { useRoute } from 'vue-router'

import AccountPercentageHistogram from '@/components/AccountPercentageHistogram.vue'
import AccountRarestList from '@/components/AccountRarestList.vue'
import { usePlayerProfile } from '@/composables/usePlayerProfile'
import { useI18n } from '@/i18n'

const { t } = useI18n()
const route = useRoute()
const { account, overview, games } = usePlayerProfile()
const profileGames = games()

const accountId = computed(() => Number(route.params.id))
const nothingKnown = computed(() => overview.value?.games?.counted === 0)
</script>

<template>
  <p v-if="account && !account.data_shown" class="text-body-secondary">{{ t('rarest.notShown') }}</p>
  <div v-else :key="accountId">
    <AccountPercentageHistogram v-if="!nothingKnown" :account-id="accountId" class="mb-4" />
    <AccountRarestList :account-id="accountId" :profile-games="profileGames" />
  </div>
</template>
