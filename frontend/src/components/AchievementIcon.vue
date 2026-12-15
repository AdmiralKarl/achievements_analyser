<script setup lang="ts">
/**
 * Icon of an achievement from Steam's CDN: colored when unlocked, Steam's grey version when not.
 * If the picture fails to load, a trophy takes its place.
 */
import { useImageFallback } from '@/composables/useImageFallback'

const {
  name,
  url,
  grayUrl,
  unlocked = true,
  size = 64,
} = defineProps<{
  /** Display name of the achievement: alt text */
  name: string
  url: string
  grayUrl: string
  unlocked?: boolean
  /** Edge length in px; Steam's icons have 64 */
  size?: number
}>()

const { src, onError } = useImageFallback(() => (unlocked ? url : grayUrl))
</script>

<template>
  <img
    v-if="src"
    :src="src"
    :alt="name"
    :width="size"
    :height="size"
    class="achievement-icon rounded"
    loading="lazy"
    referrerpolicy="no-referrer"
    @error="onError"
  />
  <span
    v-else
    role="img"
    :aria-label="name"
    class="achievement-icon achievement-icon-fallback rounded border bg-body-tertiary"
    :class="{ 'text-body-secondary': !unlocked }"
    :style="{ width: `${size}px`, height: `${size}px`, fontSize: `${size * 0.5}px` }"
  >
    <i class="bi bi-trophy" aria-hidden="true"></i>
  </span>
</template>

<style scoped>
.achievement-icon {
  display: inline-block;
  flex-shrink: 0;
  vertical-align: middle;
}

.achievement-icon-fallback {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  color: var(--app-figure-color);
}
</style>
