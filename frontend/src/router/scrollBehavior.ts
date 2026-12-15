import type { RouterScrollBehavior } from 'vue-router'

import { isWaiting } from '@/api/client'

/** The page counts as complete once its height has not changed for this long (ms) and no request is running */
const QUIET = 300
/** Whoever does one of these wants to go somewhere else */
const USER_INPUT = ['wheel', 'touchstart', 'pointerdown', 'keydown'] as const

/**
 * Where a page is scrolled to when it opens: another page at the top, and "back", "forward" and reloading to where it
 * was. Other settings in the URL (filters) leave it alone; a list that goes to its top for another page does so itself
 * (usePagedList).
 */
export function createScrollBehavior(): RouterScrollBehavior {
  let stopRestoring = (): void => undefined
  return (to, from, saved) => {
    stopRestoring()
    if (saved !== null) stopRestoring = restoreScroll(saved.top)
    else if (to.path !== from.path) window.scrollTo({ top: 0, behavior: 'instant' })
    return false
  }
}

/**
 * Scrolls to `top` although the lists of the page only load after it opened: as soon as the page is long enough, and
 * again with every change of its height until it is complete (more may load above the list). Returns how to stop.
 */
function restoreScroll(top: number): () => void {
  const page = document.documentElement
  // Instant: Bootstrap scrolls smoothly by default, here that would be a long ride through the list
  const scroll = () => window.scrollTo({ top, behavior: 'instant' })
  const scrollIfLongEnough = () => {
    if (page.scrollHeight - window.innerHeight >= top) scroll()
  }

  let timer = setTimeout(finishWhenIdle, QUIET)
  const waitAgain = () => {
    clearTimeout(timer)
    timer = setTimeout(finishWhenIdle, QUIET)
  }
  const observer = new ResizeObserver(() => {
    scrollIfLongEnough()
    waitAgain()
  })
  const stop = () => {
    clearTimeout(timer)
    observer.disconnect()
    for (const name of USER_INPUT) window.removeEventListener(name, stop)
  }
  function finishWhenIdle(): void {
    if (isWaiting()) {
      waitAgain()
      return
    }
    // Shorter than before (e.g. fewer rows by now): as far down as it goes
    scroll()
    stop()
  }

  scrollIfLongEnough()
  observer.observe(document.body)
  for (const name of USER_INPUT) window.addEventListener(name, stop, { passive: true })
  return stop
}
