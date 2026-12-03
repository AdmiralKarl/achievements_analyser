<script setup lang="ts">
/** Says why an account has no achievements here: private profile or hidden game details. Nothing for any other. */
import { BBadge } from 'bootstrap-vue-next'

import type { Account } from '@/api/types'
import { useI18n } from '@/i18n'

const { account } = defineProps<{ account: Pick<Account, 'is_public' | 'hides_achievements'> }>()
const { t } = useI18n()
</script>

<template>
  <BBadge v-if="!account.is_public" variant="secondary">{{ t('players.private') }}</BBadge>
  <BBadge v-else-if="account.hides_achievements" variant="secondary" :title="t('players.hiddenTitle')">{{ t('players.hidden') }}</BBadge>
</template>
