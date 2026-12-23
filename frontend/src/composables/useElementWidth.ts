import { onBeforeUnmount, ref, watch, type Ref } from 'vue'

/** The width of an element in px, also after it changed. The element may come and go; until it is there: `initial`. */
export function useElementWidth(element: Readonly<Ref<HTMLElement | null>>, initial = 600): Readonly<Ref<number>> {
  const width = ref(initial)
  const observer = new ResizeObserver(([entry]) => {
    if (entry) width.value = entry.contentRect.width
  })
  watch(element, (current, previous) => {
    if (previous) observer.unobserve(previous)
    if (current) observer.observe(current)
  })
  onBeforeUnmount(() => observer.disconnect())
  return width
}
