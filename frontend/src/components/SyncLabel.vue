<script setup lang="ts">
/** Whom or what a sync is about: an account (marked if it is new) or a single game with its app id. */
import { BBadge } from 'bootstrap-vue-next'

import type { QueueSync } from '@/api/types'
import { useI18n } from '@/i18n'
import { syncName } from '@/queueSync'

const { sync } = defineProps<{ sync: QueueSync }>()

const { t } = useI18n()
</script>

<template>
  <span v-if="sync.kind === 'game'">
    <i class="bi bi-controller me-1 text-body-secondary" aria-hidden="true"></i>{{ syncName(sync) ?? t('queue.app', { appId: sync.app_id ?? '?' }) }}
    <span class="small text-body-secondary num">{{ sync.app_id }}</span>
  </span>
  <span v-else>
    <i class="bi bi-person me-1 text-body-secondary" aria-hidden="true"></i>{{ syncName(sync) }}
    <BBadge v-if="sync.account === null && sync.new_account_name !== null" variant="info" class="ms-1">{{ t('queue.syncs.new') }}</BBadge>
  </span>
</template>
