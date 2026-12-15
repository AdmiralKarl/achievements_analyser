<script setup lang="ts">
/** What the two colors of JointProgressBar mean */
import { useI18n } from '@/i18n'

const { t } = useI18n()
</script>

<template>
  <span class="small text-body-secondary d-inline-flex flex-wrap column-gap-3">
    <span><span class="color best" aria-hidden="true"></span>{{ t('group.joint.best') }}</span>
    <span><span class="color others" aria-hidden="true"></span>{{ t('group.joint.others') }}</span>
  </span>
</template>

<style scoped>
.color {
  display: inline-block;
  width: 0.8rem;
  height: 0.8rem;
  margin-right: 0.3rem;
  border-radius: 2px;
  vertical-align: -1px;
}

.best {
  background-color: var(--app-progress-color);
}

.others {
  background-color: var(--app-group-color);
}
</style>
