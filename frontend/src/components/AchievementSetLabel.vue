<script setup lang="ts">
/** Which part of a game achievements belong to: a DLC, a category or the base game. */
import { BBadge } from 'bootstrap-vue-next'

import { BASE_SET } from '@/achievementDates'
import type { DatedSet } from '@/api/types'
import { useDlcName } from '@/composables/useDlcName'
import { useI18n } from '@/i18n'

const { set, after = null } = defineProps<{
  set: DatedSet
  /** The DLC before it in Steam's list, for the base game */
  after?: DatedSet | null
}>()

const { t } = useI18n()
const dlcName = useDlcName()
</script>

<template>
  <span v-if="set.dlc_app_id !== null"><BBadge variant="info" class="me-1">{{ t('availableSince.dlc') }}</BBadge>{{ dlcName(set) }}</span>
  <BBadge v-else-if="set.set_id !== BASE_SET && set.name" variant="secondary">{{ set.name }}</BBadge>
  <span v-else>
    {{ t('availableSince.baseGame') }}
    <span v-if="after" class="fw-normal text-body-secondary">{{ t('availableSince.afterDlc', { name: dlcName(after) }) }}</span>
  </span>
</template>
