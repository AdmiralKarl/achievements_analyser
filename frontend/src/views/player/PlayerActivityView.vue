<script setup lang="ts">
/** Sub-page "Activity" of a profile (T10): AccountActivity, which starts anew for another account (key) */
import { computed } from 'vue'
import { useRoute } from 'vue-router'

import AccountActivity from '@/components/AccountActivity.vue'
import { usePlayerProfile } from '@/composables/usePlayerProfile'
import { useI18n } from '@/i18n'

const { t } = useI18n()
const route = useRoute()
const { account, games } = usePlayerProfile()
const profileGames = games()

const accountId = computed(() => Number(route.params.id))
</script>

<template>
  <p v-if="account && !account.data_shown" class="text-body-secondary">{{ t('rarest.notShown') }}</p>
  <AccountActivity v-else :key="accountId" :account-id="accountId" :profile-games="profileGames" />
</template>
