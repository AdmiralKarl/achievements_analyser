import { computed, ref, toValue, watch, type MaybeRefOrGetter } from 'vue'

/**
 * State and keyboard of a search field with a list of hits below it, after the ARIA pattern "combobox with list
 * autocomplete": the focus stays in the field, `active` is the hit the arrow keys are on. Arrow keys move through the
 * hits, Enter picks, Escape empties the field. The list is only open while the field has the focus. See SearchPicker.
 */
export function useCombobox<T>(query: { value: string }, hits: MaybeRefOrGetter<readonly T[]>, onPick: (hit: T) => void) {
  const focused = ref(false)
  const active = ref(0)
  const open = computed(() => focused.value && query.value.trim() !== '')
  watch(() => query.value, () => (active.value = 0), { flush: 'sync' })

  function pick(hit: T): void {
    query.value = ''
    onPick(hit)
  }

  function onKeydown(event: KeyboardEvent): void {
    if (!open.value) return
    const shown = toValue(hits)
    const hit = shown[active.value]
    switch (event.key) {
      case 'Escape':
        query.value = ''
        break
      case 'ArrowDown':
        active.value = (active.value + 1) % Math.max(1, shown.length)
        break
      case 'ArrowUp':
        active.value = (active.value || shown.length || 1) - 1
        break
      case 'Enter':
        if (hit !== undefined) pick(hit)
        break
      default:
        return
    }
    // While the list is open these keys are its own: they neither send a form nor close a dialog around it
    event.preventDefault()
    event.stopPropagation()
  }

  return { open, active, focused, pick, onKeydown }
}
