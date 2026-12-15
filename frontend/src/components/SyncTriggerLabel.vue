<script setup lang="ts">
/** Who started a sync: a user by hand, or the schedule. */
import type { QueueSync } from '@/api/types'
import { useI18n } from '@/i18n'

const { sync } = defineProps<{ sync: QueueSync }>()

const { t } = useI18n()
</script>

<template>
  <span v-if="sync.trigger === 'manual'" :title="t('queue.syncs.byHand')">
    <i class="bi bi-hand-index me-1" aria-hidden="true"></i>{{ sync.requested_by ?? t('queue.syncs.deletedUser') }}
  </span>
  <span v-else class="text-body-secondary"><i class="bi bi-clock me-1" aria-hidden="true"></i>{{ t('queue.syncs.schedule') }}</span>
</template>
