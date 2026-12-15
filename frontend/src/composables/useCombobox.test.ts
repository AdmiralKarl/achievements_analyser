import { beforeEach, describe, expect, test, vi } from 'vitest'
import { ref } from 'vue'

import { useCombobox } from '@/composables/useCombobox'

const query = ref('')
const hits = ref<string[]>([])
const onPick = vi.fn()
let combobox: ReturnType<typeof useCombobox<string>>

beforeEach(() => {
  query.value = 'o'
  hits.value = ['Portal', 'Doom', 'Osmos']
  onPick.mockReset()
  combobox = useCombobox(query, hits, onPick)
  combobox.focused.value = true
})

/** Returns whether the combobox kept the key for itself */
function press(key: string): boolean {
  const event = { key, preventDefault: vi.fn(), stopPropagation: vi.fn() }
  combobox.onKeydown(event as unknown as KeyboardEvent)
  return event.preventDefault.mock.calls.length > 0 && event.stopPropagation.mock.calls.length > 0
}

test('the list is open while the field has the focus and a text', () => {
  expect(combobox.open.value).toBe(true)
  combobox.focused.value = false
  expect(combobox.open.value).toBe(false)
  combobox.focused.value = true
  query.value = '  '
  expect(combobox.open.value).toBe(false)
})

test('the arrow keys go round, and another text begins with the first hit', () => {
  const visited = ['ArrowDown', 'ArrowDown', 'ArrowDown', 'ArrowUp', 'ArrowUp'].map((key) => {
    press(key)
    return combobox.active.value
  })
  expect(visited).toEqual([1, 2, 0, 2, 1])
  query.value = 'os'
  expect(combobox.active.value).toBe(0)
})

test('Enter picks the active hit and empties the field', () => {
  press('ArrowDown')
  expect(press('Enter')).toBe(true)
  expect(onPick.mock.calls).toEqual([['Doom']])
  expect(query.value).toBe('')
})

test('Escape empties the field without picking', () => {
  expect(press('Escape')).toBe(true)
  expect(query.value).toBe('')
  expect(onPick).not.toHaveBeenCalled()
})

describe('without hits', () => {
  test.each(['ArrowDown', 'ArrowUp', 'Enter'])('%s does nothing', (key) => {
    hits.value = []
    press(key)
    expect(combobox.active.value).toBe(0)
    expect(onPick).not.toHaveBeenCalled()
  })
})

test('other keys, and all keys while the list is closed, stay with the browser', () => {
  expect(press('Tab')).toBe(false)
  expect(press('a')).toBe(false)
  query.value = ''
  expect(press('Escape')).toBe(false)
  expect(press('Enter')).toBe(false)
})
