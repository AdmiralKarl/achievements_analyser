<script setup lang="ts">
/** Progress of a group in two colors: what its best member has alone, and what the others add (JointProgressLegend) */
import { computed } from 'vue'

import { useNumberFormat } from '@/composables/useNumberFormat'
import type { JointProgress } from '@/groupGames'
import { useI18n } from '@/i18n'

const { progress } = defineProps<{ progress: JointProgress }>()

const { t } = useI18n()
const { formatShare } = useNumberFormat()

const title = computed(() => t('group.joint.title', { best: formatShare(progress.best), joint: formatShare(progress.joint) }))
</script>

<template>
  <div class="joint-bar" role="img" :title="title" :aria-label="title">
    <div class="best" :style="{ width: `${progress.best * 100}%` }"></div>
    <div class="others" :style="{ width: `${(progress.joint - progress.best) * 100}%` }"></div>
  </div>
</template>

<style scoped>
.joint-bar {
  display: flex;
  height: 8px;
  overflow: hidden;
  background-color: var(--bs-tertiary-bg);
  border: 1px solid var(--bs-border-color);
  border-radius: 4px;
}

.best {
  background-color: var(--app-progress-color);
}

.others {
  background-color: var(--app-group-color);
}
</style>
