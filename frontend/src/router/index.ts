import { createRouter, createWebHistory, START_LOCATION, type RouteLocationRaw } from 'vue-router'

import { GROUP_PAGES, type GroupPage } from '@/groupChoice'
import type { MessageKey } from '@/i18n'
import { createScrollBehavior } from '@/router/scrollBehavior'
import { useAuthStore } from '@/stores/auth'
import HomeView from '@/views/HomeView.vue'
import LoginView from '@/views/LoginView.vue'
import NotFoundView from '@/views/NotFoundView.vue'

declare module 'vue-router' {
  interface RouteMeta {
    /** Shown without a login (only the login page itself); every other page needs one */
    public?: boolean
    /** Only for user managers and admins; others are sent to the start page. The API checks the role itself. */
    managesUsers?: boolean
    /** Only for queue managers and admins, like managesUsers */
    managesQueue?: boolean
    /** Message key of the page title, for pages that share a view (AchievementsView, GamesView) */
    title?: MessageKey
    /** Message key of the subtitle below it (AchievementsView, GamesView) */
    subtitle?: MessageKey
    /** The page can be limited to a group (?group=, ?members=; AchievementsView); the key of its subtitle then */
    groupSubtitle?: MessageKey
  }
}

const GROUP_PAGE_VIEWS: Record<GroupPage, () => Promise<unknown>> = {
  overview: () => import('@/views/group/GroupOverviewView.vue'),
  players: () => import('@/views/group/GroupPlayersView.vue'),
  games: () => import('@/views/group/GroupGamesView.vue'),
  progress: () => import('@/views/group/GroupProgressView.vue'),
}
/** The sub-pages of a group and of a comparison are the same; groupRoute() leads to them by these names */
const groupPages = (kind: 'group' | 'comparison') =>
  GROUP_PAGES.map((page) => ({ path: page === 'overview' ? '' : page, name: `${kind}-${page}`, component: GROUP_PAGE_VIEWS[page] }))

// HTML5 history: Flask answers every app path with index.html, the router picks the view.
// Every page is a file of its own, loaded when first opened; only those that are tiny or often the first are not.
const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  // eslint-disable-next-line @typescript-eslint/no-deprecated -- its successor (ScrollRestoration) is still experimental
  scrollBehavior: createScrollBehavior(),
  routes: [
    {
      path: '/',
      name: 'home',
      component: HomeView,
    },
    {
      // Analyses over all games with a sidebar; /games/<app_id> below is a page of its own
      path: '/games',
      component: () => import('@/views/GamesView.vue'),
      children: [
        {
          path: '',
          name: 'games',
          component: () => import('@/views/games/AllGamesView.vue'),
          meta: { title: 'games.all.title', subtitle: 'games.all.subtitle' },
        },
        {
          path: 'rates',
          name: 'games-rates',
          component: () => import('@/views/games/GameRatesView.vue'),
          meta: { title: 'games.swarm.title', subtitle: 'games.swarm.subtitle' },
        },
        {
          path: 'distribution',
          name: 'games-distribution',
          component: () => import('@/views/games/AchievementDistributionView.vue'),
          meta: { title: 'games.distribution.title', subtitle: 'games.distribution.subtitle' },
        },
      ],
    },
    {
      // Page of one game; ?account=<id> for one player's point of view, ?filter= and ?sort= for the list
      path: '/games/:appId(\\d+)',
      name: 'game',
      component: () => import('@/views/GameView.vue'),
    },
    {
      path: '/players',
      name: 'players',
      component: () => import('@/views/PlayersView.vue'),
    },
    {
      // Only numeric ids; anything else is the 404 page. The sub-pages are the profile's sidebar.
      path: '/players/:id(\\d+)',
      component: () => import('@/views/PlayerProfileView.vue'),
      children: [
        { path: '', name: 'player-overview', component: () => import('@/views/player/PlayerOverviewView.vue') },
        { path: 'games', name: 'player-games', component: () => import('@/views/player/PlayerGamesView.vue') },
        { path: 'achievements/open', name: 'player-open', component: () => import('@/views/player/PlayerOpenAchievementsView.vue') },
        { path: 'achievements/rarest', name: 'player-rarest', component: () => import('@/views/player/PlayerRarestAchievementsView.vue') },
        { path: 'activity', name: 'player-activity', component: () => import('@/views/player/PlayerActivityView.vue') },
        { path: 'progress', name: 'player-progress', component: () => import('@/views/player/PlayerProgressView.vue') },
        { path: 'groups', name: 'player-groups', component: () => import('@/views/player/PlayerGroupsView.vue') },
      ],
    },
    {
      // Settings of the logged-in user; /settings itself shows the first sub-page
      path: '/settings',
      component: () => import('@/views/SettingsView.vue'),
      children: [
        { path: '', name: 'settings', redirect: { name: 'settings-account' } },
        { path: 'account', name: 'settings-account', component: () => import('@/views/settings/SettingsAccountView.vue') },
        { path: 'linked-accounts', name: 'settings-linked-accounts', component: () => import('@/views/settings/SettingsLinkedAccountsView.vue') },
        { path: 'display', name: 'settings-display', component: () => import('@/views/settings/SettingsDisplayView.vue') },
      ],
    },
    {
      path: '/groups',
      name: 'groups',
      component: () => import('@/views/GroupsView.vue'),
    },
    {
      // A group; a comparison is one that is not stored, its members are only in the address
      path: '/groups/:id(\\d+)',
      component: () => import('@/views/GroupView.vue'),
      props: (route) => ({ groupId: route.params.id }),
      children: groupPages('group'),
    },
    {
      path: '/groups/compare',
      component: () => import('@/views/GroupView.vue'),
      props: (route) => ({ members: typeof route.query.members === 'string' ? route.query.members : '' }),
      children: groupPages('comparison'),
    },
    {
      // Analyses over all players with a sidebar; /achievements itself shows the first one
      path: '/achievements',
      component: () => import('@/views/AchievementsView.vue'),
      children: [
        { path: '', name: 'achievements', redirect: { name: 'achievements-missed' } },
        {
          path: 'missed',
          name: 'achievements-missed',
          component: () => import('@/views/achievements/MissedAchievementsView.vue'),
          meta: {
            title: 'achievements.missed.title',
            subtitle: 'achievements.missed.subtitle',
            groupSubtitle: 'achievements.missed.groupSubtitle',
          },
        },
        {
          path: 'open/mine',
          name: 'achievements-mine',
          component: () => import('@/views/achievements/MyOpenAchievementsView.vue'),
          meta: { title: 'achievements.mine.title', subtitle: 'achievements.mine.subtitle' },
        },
        {
          path: 'rarest',
          name: 'achievements-rarest',
          component: () => import('@/views/achievements/RarestAchievementsView.vue'),
          meta: {
            title: 'achievements.rarest.title',
            subtitle: 'achievements.rarest.subtitle',
            groupSubtitle: 'achievements.rarest.groupSubtitle',
          },
        },
        {
          path: 'recent',
          name: 'achievements-recent',
          component: () => import('@/views/achievements/RecentUnlocksView.vue'),
          meta: {
            title: 'achievements.recent.title',
            subtitle: 'achievements.recent.subtitle',
            groupSubtitle: 'achievements.recent.groupSubtitle',
          },
        },
        {
          path: 'search',
          name: 'achievements-search',
          component: () => import('@/views/achievements/AchievementSearchView.vue'),
          meta: {
            title: 'achievements.search.title',
            subtitle: 'achievements.search.subtitle',
            groupSubtitle: 'achievements.search.groupSubtitle',
          },
        },
      ],
    },
    {
      path: '/admin',
      component: () => import('@/views/AdminView.vue'),
      meta: { managesUsers: true },
      children: [
        { path: '', name: 'admin', redirect: { name: 'admin-users' } },
        { path: 'users', name: 'admin-users', component: () => import('@/views/admin/AdminUsersView.vue') },
      ],
    },
    {
      // The task queue; a navbar entry of its own, not under /admin
      path: '/queue',
      component: () => import('@/views/QueueView.vue'),
      meta: { managesQueue: true },
      children: [
        { path: '', name: 'queue-overview', component: () => import('@/views/queue/QueueOverviewView.vue') },
        { path: 'syncs', name: 'queue-syncs', component: () => import('@/views/queue/QueueSyncsView.vue') },
        { path: 'players', name: 'queue-players', component: () => import('@/views/queue/QueuePlayersView.vue') },
        { path: 'games', name: 'queue-games', component: () => import('@/views/queue/QueueGamesView.vue') },
        {
          path: 'games/:appId(\\d+)',
          name: 'queue-available-since',
          component: () => import('@/views/queue/QueueAvailableSinceView.vue'),
          props: (route) => ({ appId: Number(route.params.appId) }),
        },
        { path: 'hidden-data', name: 'queue-hidden-data', component: () => import('@/views/queue/QueueHiddenDataView.vue') },
      ],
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
  if ((to.meta.managesUsers && !auth.managesUsers) || (to.meta.managesQueue && !auth.managesQueue)) {
    return { name: 'home' }
  }
  return true
})

// After an update the files a still open tab asks for are gone, their names change with their content. Loading the page
// anew gets the current ones. Not if that is what just happened: it would go on forever.
let fileMissing = false
window.addEventListener('vite:preloadError', () => {
  fileMissing = true
})
router.onError((_error, to, from) => {
  if (fileMissing && from !== START_LOCATION) window.location.assign(router.resolve(to).href)
})

export default router
