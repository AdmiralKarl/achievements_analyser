<script setup lang="ts">
/** Sub-page "Activity" of a profile (T10): AccountActivity, which starts anew for another account (key) */
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute } from 'vue-router'

import AccountActivity from '@/components/AccountActivity.vue'
import { usePlayerProfile } from '@/composables/usePlayerProfile'

const { t } = useI18n()
const route = useRoute()
const { account } = usePlayerProfile()

const accountId = computed(() => Number(route.params.id))
</script>

<template>
  <p v-if="account && !account.is_public" class="text-body-secondary">{{ t('rarest.private') }}</p>
  <AccountActivity v-else :key="accountId" :account-id="accountId" />
</template>
