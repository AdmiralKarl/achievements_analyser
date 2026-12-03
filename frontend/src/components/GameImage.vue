<script setup lang="ts">
/**
 * Store header of a game (460x215) from Steam's CDN. The URL comes from the database (game.header_url, set by the
 * game import); without one, or if it fails to load, a placeholder with the name keeps the same size.
 */
import { useImageFallback } from '@/composables/useImageFallback'

const {
  name,
  url = null,
  width = null,
} = defineProps<{
  /** Name of the game: alt text and placeholder */
  name: string
  url?: string | null
  /** Width in px; null fills the container. The height follows Steam's aspect ratio. */
  width?: number | null
}>()

/** In a smaller image the name does not fit below the icon */
const MIN_NAMED_WIDTH = 90

const { src, onError } = useImageFallback(() => url)
</script>

<template>
  <img
    v-if="src"
    :src="src"
    :alt="name"
    width="460"
    height="215"
    class="game-image rounded"
    :style="{ width: width === null ? '100%' : `${width}px` }"
    loading="lazy"
    referrerpolicy="no-referrer"
    @error="onError"
  />
  <span
    v-else
    role="img"
    :aria-label="name"
    class="game-image game-image-fallback rounded border bg-body-tertiary text-body-secondary"
    :style="{ width: width === null ? '100%' : `${width}px` }"
  >
    <i v-if="width !== null && width < MIN_NAMED_WIDTH" class="bi bi-controller" aria-hidden="true"></i>
    <template v-else>
      <i class="bi bi-controller fs-2" aria-hidden="true"></i>
      <span class="small text-truncate mw-100 px-2">{{ name }}</span>
    </template>
  </span>
</template>

<style scoped>
.game-image {
  display: block;
  height: auto;
  aspect-ratio: 460 / 215;
  object-fit: cover;
}

.game-image-fallback {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
}
</style>
