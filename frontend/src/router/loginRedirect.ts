import type { Router } from 'vue-router'

/**
 * What to do when the session ended on the server (e.g. after 12 hours): back to the login, then to where the user was.
 *
 * All requests of a page get the 401 at once. Only the first one leads to the login: the others would take the login
 * page itself as the place to go back to (/login?next=/login?next=...) and leave several login pages in the history.
 * `replace`, so the back button skips the page that could not load anyway.
 */
export function createLoginRedirect(router: Router): () => void {
  let redirecting: Promise<unknown> | null = null
  return () => {
    // Until the first navigation has ended, the current route is still the old page
    if (redirecting !== null || router.currentRoute.value.name === 'login') return
    redirecting = router.replace({ name: 'login', query: { next: router.currentRoute.value.fullPath } }).finally(() => {
      redirecting = null
    })
  }
}
