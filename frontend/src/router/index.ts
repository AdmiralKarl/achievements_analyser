import { createRouter, createWebHistory, type RouteLocationRaw } from 'vue-router'

import type { MessageKey } from '@/i18n'
import { useAuthStore } from '@/stores/auth'
import AchievementsView from '@/views/AchievementsView.vue'
import MissedAchievementsView from '@/views/achievements/MissedAchievementsView.vue'
import MyOpenAchievementsView from '@/views/achievements/MyOpenAchievementsView.vue'
import RarestAchievementsView from '@/views/achievements/RarestAchievementsView.vue'
import RecentUnlocksView from '@/views/achievements/RecentUnlocksView.vue'
import ComingSoonView from '@/views/ComingSoonView.vue'
import GamesView from '@/views/GamesView.vue'
import GameView from '@/views/GameView.vue'
import HomeView from '@/views/HomeView.vue'
import LoginView from '@/views/LoginView.vue'
import NotFoundView from '@/views/NotFoundView.vue'
import PlayerActivityView from '@/views/player/PlayerActivityView.vue'
import PlayerGamesView from '@/views/player/PlayerGamesView.vue'
import PlayerOpenAchievementsView from '@/views/player/PlayerOpenAchievementsView.vue'
import PlayerOverviewView from '@/views/player/PlayerOverviewView.vue'
import PlayerRarestAchievementsView from '@/views/player/PlayerRarestAchievementsView.vue'
import PlayerProfileView from '@/views/PlayerProfileView.vue'
import PlayersView from '@/views/PlayersView.vue'
import SettingsAccountView from '@/views/settings/SettingsAccountView.vue'
import SettingsDisplayView from '@/views/settings/SettingsDisplayView.vue'
import SettingsLinkedAccountsView from '@/views/settings/SettingsLinkedAccountsView.vue'
import SettingsView from '@/views/SettingsView.vue'

declare module 'vue-router' {
  interface RouteMeta {
    /** Shown without a login (only the login page itself); every other page needs one */
    public?: boolean
    /** Only for admins; others are sent to the start page. The API checks the role itself. */
    admin?: boolean
    /** Message key of the page title, for pages that share a view (ComingSoonView, AchievementsView) */
    title?: MessageKey
    /** Message key of the subtitle below it (AchievementsView) */
    subtitle?: MessageKey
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
      // Page of one game (T7); ?account=<id> for one player's point of view, ?filter= and ?sort= for the list
      path: '/games/:appId(\\d+)',
      name: 'game',
      component: GameView,
    },
    {
      path: '/players',
      name: 'players',
      component: PlayersView,
    },
    {
      // Only numeric ids; anything else is the 404 page. The sub-pages are the profile's sidebar (T5, T6, T9, T10, T11).
      path: '/players/:id(\\d+)',
      component: PlayerProfileView,
      children: [
        { path: '', name: 'player-overview', component: PlayerOverviewView },
        { path: 'games', name: 'player-games', component: PlayerGamesView },
        { path: 'achievements/open', name: 'player-open', component: PlayerOpenAchievementsView },
        { path: 'achievements/rarest', name: 'player-rarest', component: PlayerRarestAchievementsView },
        { path: 'activity', name: 'player-activity', component: PlayerActivityView },
      ],
    },
    {
      // Settings of the logged-in user (T4); /settings itself shows the first sub-page
      path: '/settings',
      component: SettingsView,
      children: [
        { path: '', name: 'settings', redirect: { name: 'settings-account' } },
        { path: 'account', name: 'settings-account', component: SettingsAccountView },
        { path: 'linked-accounts', name: 'settings-linked-accounts', component: SettingsLinkedAccountsView },
        { path: 'display', name: 'settings-display', component: SettingsDisplayView },
      ],
    },
    // Areas of the navbar that come with later sub-plans (PLAN_frontend/PLAN.md)
    {
      path: '/groups',
      name: 'groups',
      component: ComingSoonView,
      meta: { title: 'nav.groups' },
    },
    {
      // Analyses over all players with a sidebar (T6, T9, T10); /achievements itself shows the first one
      path: '/achievements',
      component: AchievementsView,
      children: [
        { path: '', name: 'achievements', redirect: { name: 'achievements-missed' } },
        {
          path: 'missed',
          name: 'achievements-missed',
          component: MissedAchievementsView,
          meta: { title: 'achievements.missed.title', subtitle: 'achievements.missed.subtitle' },
        },
        {
          path: 'open/mine',
          name: 'achievements-mine',
          component: MyOpenAchievementsView,
          meta: { title: 'achievements.mine.title', subtitle: 'achievements.mine.subtitle' },
        },
        {
          path: 'rarest',
          name: 'achievements-rarest',
          component: RarestAchievementsView,
          meta: { title: 'achievements.rarest.title', subtitle: 'achievements.rarest.subtitle' },
        },
        {
          path: 'recent',
          name: 'achievements-recent',
          component: RecentUnlocksView,
          meta: { title: 'achievements.recent.title', subtitle: 'achievements.recent.subtitle' },
        },
      ],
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
