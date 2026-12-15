import { describe, expect, it } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

import { createLoginRedirect } from '@/router/loginRedirect'
import { settled } from '@/testHelpers'

async function routerOn(...paths: string[]) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', name: 'home', component: {} },
      { path: '/games', name: 'games', component: {} },
      { path: '/login', name: 'login', component: {} },
    ],
  })
  for (const path of paths) await router.push(path)
  return router
}

describe('createLoginRedirect', () => {
  it('leads to the login once, however many requests got a 401', async () => {
    const router = await routerOn('/', '/games?page=2')
    const toLogin = createLoginRedirect(router)

    toLogin()
    toLogin()
    toLogin()
    await settled()

    expect(router.currentRoute.value.fullPath).toBe('/login?next=/games?page=2')
  })

  it('replaces the page, so going back skips it', async () => {
    const router = await routerOn('/', '/games')
    createLoginRedirect(router)()
    await settled()

    router.back()
    await settled()

    expect(router.currentRoute.value.fullPath).toBe('/')
  })

  it('stays on the login page', async () => {
    const router = await routerOn('/login?next=/games')

    createLoginRedirect(router)()
    await settled()

    expect(router.currentRoute.value.fullPath).toBe('/login?next=/games')
  })

  it('leads to the login again after a new login', async () => {
    const router = await routerOn('/games')
    const toLogin = createLoginRedirect(router)
    toLogin()
    await settled()
    await router.push('/')

    toLogin()
    await settled()

    expect(router.currentRoute.value.fullPath).toBe('/login?next=/')
  })
})
