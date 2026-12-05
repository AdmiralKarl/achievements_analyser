<script setup lang="ts">
/** Active, locked until when, or deactivated (T14) */
import { BBadge } from 'bootstrap-vue-next'
import { computed } from 'vue'

import type { ManagedUser } from '@/api/types'
import { useDateFormat } from '@/composables/useDateFormat'
import { useI18n } from '@/i18n'
import { userStatus } from '@/userList'

const { user } = defineProps<{ user: ManagedUser }>()

const { t } = useI18n()
const { formatDateTime, formatTime } = useDateFormat()
const status = computed(() => userStatus(user))
</script>

<template>
  <BBadge v-if="status === 'off'" variant="secondary">{{ t('admin.users.status.off') }}</BBadge>
  <BBadge v-else-if="status === 'locked' && user.locked_until" variant="warning" :title="t('admin.users.status.lockedTitle', { time: formatDateTime(user.locked_until) })">
    {{ t('admin.users.status.locked', { time: formatTime(user.locked_until) }) }}
  </BBadge>
  <span v-else class="text-success-emphasis"><i class="bi bi-check-lg" aria-hidden="true"></i> {{ t('admin.users.status.active') }}</span>
</template>
