import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import type { RouteLocationNormalizedLoaded } from 'vue-router'

import { getJson } from '@/api/client'
import { createScrollBehavior } from '@/router/scrollBehavior'
import { stubFetch, type FakeRequest } from '@/testHelpers'

const WINDOW_HEIGHT = 800

let requests: FakeRequest[]
let scrolledTo: number[]
let listeners: Map<string, () => void>
let page: { scrollHeight: number }
/** As the browser does when something loads */
let resize: (height: number) => void

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  requests = stubFetch()
  scrolledTo = []
  listeners = new Map()
  page = { scrollHeight: WINDOW_HEIGHT }
  resize = () => undefined
  vi.stubGlobal('window', {
    innerHeight: WINDOW_HEIGHT,
    scrollTo: ({ top }: { top: number }) => scrolledTo.push(top),
    addEventListener: (name: string, listener: () => void) => listeners.set(name, listener),
    removeEventListener: (name: string) => listeners.delete(name),
  })
  vi.stubGlobal('document', { documentElement: page, body: {} })
  vi.stubGlobal(
    'ResizeObserver',
    class {
      constructor(changed: () => void) {
        resize = (height) => {
          page.scrollHeight = height
          changed()
        }
      }
      observe = () => undefined
      disconnect = () => (resize = (height) => (page.scrollHeight = height))
    },
  )
})

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

/** Opens `to` from `from`; `saved` for "back", "forward" and reloading */
function open(to: string, from: string, saved: number | null, behavior = createScrollBehavior()) {
  const location = (path: string) => ({ path }) as RouteLocationNormalizedLoaded
  void behavior(location(to), location(from), saved === null ? null : { left: 0, top: saved })
  return behavior
}

test('another page begins at the top', () => {
  open('/games/620', '/players', null)
  expect(scrolledTo).toEqual([0])
})

test('other settings in the URL leave the page where it is', () => {
  open('/players', '/players', null)
  expect(scrolledTo).toEqual([])
})

describe('back', () => {
  test('waits until the list is there, and corrects when more loads above it', () => {
    open('/players', '/games/620', 5000)
    resize(1200)
    expect(scrolledTo).toEqual([])
    resize(9000)
    expect(scrolledTo).toEqual([5000])
    resize(9400)
    expect(scrolledTo).toEqual([5000, 5000])
  })

  test('does not give up while an answer is still to come', async () => {
    open('/players', '/games/620', 5000)
    const answer = getJson('/api/accounts')
    vi.advanceTimersByTime(10_000)
    expect(scrolledTo).toEqual([])

    vi.useRealTimers()
    await requests[0]?.answer([])
    await answer
    resize(9000)
    expect(scrolledTo).toEqual([5000])
  })

  test('ends once the page is complete; a shorter one is scrolled as far as it goes', () => {
    open('/players', '/games/620', 5000)
    resize(2000)
    vi.advanceTimersByTime(299)
    expect(scrolledTo).toEqual([])
    vi.advanceTimersByTime(1)
    expect(scrolledTo).toEqual([5000])

    resize(9000)
    expect(scrolledTo).toEqual([5000])
    expect(listeners.size).toBe(0)
  })

  test.each(['wheel', 'touchstart', 'pointerdown', 'keydown'])('%s of the user ends it', (name) => {
    open('/players', '/games/620', 5000)
    listeners.get(name)?.()
    resize(9000)
    vi.advanceTimersByTime(1000)
    expect(scrolledTo).toEqual([])
  })

  test('so does going on to another page', () => {
    const behavior = open('/players', '/games/620', 5000)
    open('/games', '/players', null, behavior)
    vi.advanceTimersByTime(1000)
    expect(scrolledTo).toEqual([0])
  })
})
