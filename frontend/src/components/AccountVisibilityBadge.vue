<script setup lang="ts">
/** Says why an account shows no achievements: private profile, hidden game details or not checked yet. Nothing if public. */
import { BBadge } from 'bootstrap-vue-next'
import { computed } from 'vue'

import type { AccountInfo } from '@/api/types'
import { useI18n } from '@/i18n'

const { account } = defineProps<{ account: Pick<AccountInfo, 'visibility'> }>()
const { t } = useI18n()

const hidden = computed(() => (account.visibility === 'public' ? null : account.visibility))
</script>

<template>
  <BBadge v-if="hidden" variant="secondary" :title="t(`players.visibilityTitle.${hidden}`)">{{ t(`players.visibility.${hidden}`) }}</BBadge>
</template>
