<script setup lang="ts">
/** What a since-when date rests on: entered, or by what it is estimated. */
import { BBadge } from 'bootstrap-vue-next'

import type { DateBasis } from '@/achievementDates'
import type { DatedSet } from '@/api/types'
import { useDlcName } from '@/composables/useDlcName'
import { useI18n } from '@/i18n'

const { basis, dlc = null } = defineProps<{
  basis: DateBasis
  /** For with_dlc */
  dlc?: DatedSet | null
}>()

const { t } = useI18n()
const dlcName = useDlcName()
</script>

<template>
  <BBadge v-if="basis === 'entered'" variant="success" class="fw-normal text-wrap">{{ t('availableSince.basis.entered') }}</BBadge>
  <span v-else class="badge fw-normal text-wrap estimate">
    {{
      basis === 'with_dlc' && dlc
        ? t('availableSince.estimatedWith', { name: dlcName(dlc) })
        : t('availableSince.estimated', { basis: t(`availableSince.basis.${basis}`) })
    }}
  </span>
</template>

<style scoped>
.estimate {
  border: 1px dashed var(--bs-secondary-color);
  color: var(--bs-secondary-color);
}
</style>
