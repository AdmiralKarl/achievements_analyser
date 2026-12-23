<script setup lang="ts">
/** What was just saved, in the corner of the page for a while, with a button to undo it. Errors stay until closed. */
import { onUnmounted, watch } from 'vue'

import { useI18n } from '@/i18n'
import type { UndoNotice } from '@/undoNotice'

/** Milliseconds */
const SHOWN_FOR = 8_000

const notice = defineModel<UndoNotice | null>({ required: true })
const { t } = useI18n()

let timer: ReturnType<typeof setTimeout> | undefined
const hold = () => clearTimeout(timer)
function countDown(): void {
  hold()
  if (notice.value !== null && !notice.value.failed) timer = setTimeout(() => (notice.value = null), SHOWN_FOR)
}
watch(notice, countDown)
onUnmounted(hold)
</script>

<template>
  <div class="corner" role="status">
    <div
      v-if="notice"
      :class="['alert py-2 mb-0 d-flex align-items-center gap-2', notice.failed ? 'alert-danger' : 'alert-success']"
      @mouseenter="hold"
      @mouseleave="countDown"
      @focusin="hold"
      @focusout="countDown"
    >
      <span class="text-break">{{ notice.text }}</span>
      <button v-if="notice.undo" type="button" class="btn btn-sm btn-link p-0" @click="notice.undo()">{{ t('availableSince.undo') }}</button>
      <button type="button" class="btn-close small" :aria-label="t('common.close')" @click="notice = null"></button>
    </div>
  </div>
</template>

<style scoped>
.corner {
  position: fixed;
  top: 4.5rem;
  right: 1rem;
  z-index: 1030;
  max-width: min(30rem, calc(100vw - 2rem));
}
</style>
