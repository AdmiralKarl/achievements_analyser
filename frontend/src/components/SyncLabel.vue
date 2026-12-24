<script setup lang="ts">
/** Whom or what a sync is about: an account (marked if it is new), a single game with its app id, all games or the percentages. */
import { BBadge } from 'bootstrap-vue-next'

import type { QueueSync } from '@/api/types'
import { useSyncName } from '@/composables/useSyncName'
import { useI18n } from '@/i18n'

const { sync } = defineProps<{ sync: QueueSync }>()

const { t } = useI18n()
const nameOf = useSyncName()
</script>

<template>
  <span v-if="sync.kind === 'game'">
    <i class="bi bi-controller me-1 text-body-secondary" aria-hidden="true"></i>{{ nameOf(sync) }}
    <span class="small text-body-secondary num">{{ sync.app_id }}</span>
  </span>
  <span v-else-if="sync.kind === 'all_games'">
    <i class="bi bi-collection me-1 text-body-secondary" aria-hidden="true"></i>{{ nameOf(sync) }}
  </span>
  <span v-else-if="sync.kind === 'percentages'">
    <i class="bi bi-percent me-1 text-body-secondary" aria-hidden="true"></i>{{ nameOf(sync) }}
  </span>
  <span v-else>
    <i class="bi bi-person me-1 text-body-secondary" aria-hidden="true"></i>{{ nameOf(sync) }}
    <BBadge v-if="sync.account === null && sync.new_account_name !== null" variant="info" class="ms-1">{{ t('queue.syncs.new') }}</BBadge>
  </span>
</template>
