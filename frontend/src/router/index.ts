import { createRouter, createWebHistory, type RouteLocationRaw } from 'vue-router'

import { useAuthStore } from '@/stores/auth'
import GamesView from '@/views/GamesView.vue'
import HomeView from '@/views/HomeView.vue'
import LoginView from '@/views/LoginView.vue'

declare module 'vue-router' {
  interface RouteMeta {
    /** Shown without a login (only the login page itself); every other page needs one */
    public?: boolean
  }
}

// HTML5 history: Flask answers every app path with index.html, the router picks the view
const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    {
      path: '/',
      name: 'home',
      component: HomeView,
    },
    {
      path: '/games',
      name: 'games',
      component: GamesView,
    },
    {
      path: '/login',
      name: 'login',
      component: LoginView,
      meta: { public: true },
    },
  ],
})

router.beforeEach(async (to): Promise<RouteLocationRaw | true> => {
  const auth = useAuthStore()
  await auth.ensureChecked()
  if (!to.meta.public && !auth.loggedIn) {
    return { name: 'login', query: { next: to.fullPath } }
  }
  if (to.name === 'login' && auth.loggedIn) {
    return { name: 'home' }
  }
  return true
})

export default router
