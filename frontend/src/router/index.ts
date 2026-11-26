import { createRouter, createWebHistory, type RouteLocationRaw } from 'vue-router'

import { useAuthStore } from '@/stores/auth'
import ComingSoonView from '@/views/ComingSoonView.vue'
import GamesView from '@/views/GamesView.vue'
import HomeView from '@/views/HomeView.vue'
import LoginView from '@/views/LoginView.vue'
import NotFoundView from '@/views/NotFoundView.vue'
import PlayerOverviewView from '@/views/player/PlayerOverviewView.vue'
import PlayerProfileView from '@/views/PlayerProfileView.vue'
import PlayersView from '@/views/PlayersView.vue'

declare module 'vue-router' {
  interface RouteMeta {
    /** Shown without a login (only the login page itself); every other page needs one */
    public?: boolean
    /** Only for admins; others are sent to the start page. The API checks the role itself. */
    admin?: boolean
    /** Message key of the page title, for pages that share a view (ComingSoonView) */
    title?: string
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
      path: '/players',
      name: 'players',
      component: PlayersView,
    },
    {
      // Only numeric ids; anything else is the 404 page. The sub-pages are the profile's sidebar (T5, T6, T8, T10, T11).
      path: '/players/:id(\\d+)',
      component: PlayerProfileView,
      children: [{ path: '', name: 'player-overview', component: PlayerOverviewView }],
    },
    // Areas of the navbar that come with later sub-plans (PLAN_frontend/PLAN.md)
    {
      path: '/groups',
      name: 'groups',
      component: ComingSoonView,
      meta: { title: 'nav.groups' },
    },
    {
      path: '/achievements',
      name: 'achievements',
      component: ComingSoonView,
      meta: { title: 'nav.achievements' },
    },
    {
      path: '/admin',
      name: 'admin',
      component: ComingSoonView,
      meta: { title: 'nav.admin', admin: true },
    },
    {
      path: '/login',
      name: 'login',
      component: LoginView,
      meta: { public: true },
    },
    {
      path: '/:pathMatch(.*)*',
      name: 'not-found',
      component: NotFoundView,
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
  if (to.meta.admin && !auth.isAdmin) {
    return { name: 'home' }
  }
  return true
})

export default router
