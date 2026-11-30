<script setup lang="ts">
/**
 * Profile picture of a player, straight from Steam's CDN (the CSP allows it). Without a picture (not synced since
 * the column exists, or it fails to load) the initials take its place, on a color of their own per name.
 * `missing` greys it out: in the row of an achievement, the players who still lack it.
 */
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import { useImageFallback } from '@/composables/useImageFallback'

const {
  name,
  url = null,
  size = 32,
  missing = false,
} = defineProps<{
  /** Display name: alt text, tooltip and initials */
  name: string
  url?: string | null
  /** Edge length in px; Steam's picture has 184, so it stays sharp up to there */
  size?: number
  missing?: boolean
}>()

const { t } = useI18n()
const { src, onError } = useImageFallback(() => url)

const label = computed(() => (missing ? t('images.playerMissing', { name }) : name))

// Steam names are often one word ("Dave6767") or joined by _ - . ("xX_Pro_Xx"): up to two letters
const initials = computed(() => {
  const words = name.split(/[\s_.-]+/).filter(Boolean)
  const letters = words.slice(0, 2).map((word) => Array.from(word)[0] ?? '')
  return letters.join('').toUpperCase() || '?'
})

// A stable hue per name, so players without a picture still look different from each other
const hue = computed(() => Array.from(name).reduce((sum, char) => (sum * 31 + (char.codePointAt(0) ?? 0)) % 360, 0))
</script>

<template>
  <img
    v-if="src"
    :src="src"
    :alt="label"
    :title="label"
    :width="size"
    :height="size"
    class="player-avatar rounded"
    :class="{ missing }"
    loading="lazy"
    referrerpolicy="no-referrer"
    @error="onError"
  />
  <span
    v-else
    role="img"
    :aria-label="label"
    :title="label"
    class="player-avatar player-initials rounded"
    :class="{ missing }"
    :style="{ width: `${size}px`, height: `${size}px`, fontSize: `${size * 0.42}px`, '--avatar-hue': hue }"
  >
    {{ initials }}
  </span>
</template>

<style scoped>
.player-avatar {
  display: inline-block;
  flex-shrink: 0;
  object-fit: cover;
  vertical-align: middle;
}

.player-initials {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-weight: 600;
  line-height: 1;
  color: #fff;
  background-color: hsl(var(--avatar-hue) 40% 38%);
  user-select: none;
}

.missing {
  filter: grayscale(1);
  opacity: 0.4;
}
</style>
