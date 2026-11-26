import { computed, ref, watch, type ComputedRef } from 'vue'

/**
 * The URL to show, or null once the picture failed to load (or there is none), so the caller shows its fallback.
 * Steam's CDN answers most requests, but a picture can vanish or the network can be down.
 * A new URL gets a new try.
 */
export function useImageFallback(url: () => string | null): {
  src: ComputedRef<string | null>
  onError: () => void
} {
  const failed = ref(false)
  watch(url, () => {
    failed.value = false
  })
  const src = computed(() => (failed.value ? null : url() || null))
  return {
    src,
    onError: () => {
      failed.value = true
    },
  }
}
