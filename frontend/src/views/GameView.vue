<script setup lang="ts">
/**
 * Page of one game (T7, PLAN_frontend/prototyp_T7_V2.html, variant A): head with key figures, our players in the
 * game, and every achievement by set with who of us has it.
 *
 * - Everything of the game comes at once (even 5000 achievements, useGamePage); filter, search and sorting happen here
 *   (CONVENTIONS.md §12, useAchievementFilter). Rows are drawn step by step per set (100, then "100 more · all"); from
 *   300 achievements on, every set but the first starts folded.
 * - ?account=<id> shows the page from one player's point of view: their achievements colored with date and a green
 *   edge, open ones grey, and the filter "open for X". A click on a player (table, panel) sets it.
 * - A click on an achievement's row (or its counter "k of n") opens a panel below it with who has it and who lacks
 *   it; only one is open at a time. T16 adds more to that panel later.
 * - ?group= or ?members= limits the page to the members of a group or comparison (T12, useChosenGroup): what they
 *   reached together, a filter by who has an achievement, and all of them at every achievement.
 * - Filter and sorting live in the URL as well (useQueryParams), so a link shows the same list.
 * - Only owners with fetched unlocks count (CONVENTIONS.md §12); "started" means at least one unlock.
 */
import { BAlert, BSpinner } from 'bootstrap-vue-next'
import { computed, ref, watch } from 'vue'
import { useRoute, type RouteLocationRaw } from 'vue-router'

import AchievementSetCard from '@/components/AchievementSetCard.vue'
import AchievementToolbar from '@/components/AchievementToolbar.vue'
import GameAchievementItem from '@/components/GameAchievementItem.vue'
import GameOwnersTable from '@/components/GameOwnersTable.vue'
import GamePageHead from '@/components/GamePageHead.vue'
import GamePlayerBar from '@/components/GamePlayerBar.vue'
import GroupBar from '@/components/GroupBar.vue'
import { useAchievementFilter } from '@/composables/useAchievementFilter'
import { provideChosenGroup } from '@/composables/useChosenGroup'
import { useGamePage } from '@/composables/useGamePage'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useOpenRow } from '@/composables/useOpenRow'
import { useQueryParams } from '@/composables/useQueryParams'
import { useI18n } from '@/i18n'
import { hasUnlocked } from '@/unlocks'

/** Rows drawn per set at first and per "more" (PLAN.md T7) */
const STEP = 100
/** From this many achievements on, every set but the first starts folded */
const FOLD_FROM = 300

const { t, locale } = useI18n()
const route = useRoute()
const params = useQueryParams()
const { formatNumber } = useNumberFormat()

const appId = computed(() => Number(route.params.appId))
const chosen = provideChosenGroup()
const page = useGamePage(appId, chosen)
const { head, sets, owners, error, ownerProgress, started, haveOf, compareMode, together, membersWithout } = page
const { selectedId, selectedOwner, selectedUnlocks } = page
const { filter, filterOptions, search, searching, sorting, filteredSets } = useAchievementFilter(appId, page)

const hasGroup = computed(() => compareMode.value !== 'none')
/** The owners, and the members of the group if there is one */
const playersLoaded = computed(() => owners.value !== null && (!hasGroup.value || chosen.group.value !== null))
const playersTitle = computed(() => {
  if (!hasGroup.value) return t('gamePage.players.title')
  return t(chosen.group.value?.group_id == null ? 'gamePage.players.titleOfComparison' : 'gamePage.players.titleOfGroup')
})
/** Without the members of the group there is nothing to show but the game; GroupBar says why */
const groupMissing = computed(() => chosen.error.value !== null)
const failed = computed(() => error.value !== null || groupMissing.value)

/** Members of the group that are in no row of the table */
const withoutText = computed(() => {
  const list = new Intl.ListFormat(locale.value, { type: 'conjunction' })
  const { unlocks, game } = membersWithout.value
  return [
    unlocks.length ? t('gamePage.players.withoutUnlocks', { names: list.format(unlocks.map((member) => member.name)) }) : null,
    game.length ? t('gamePage.players.withoutGame', { names: list.format(game.map((member) => member.name)) }, game.length) : null,
  ]
    .filter(Boolean)
    .join(' ')
})

/** How many achievements everyone who started the game has */
const everyone = computed(() =>
  sets.value === null || started.value.length === 0
    ? null
    : sets.value.reduce((sum, set) => sum + set.achievements.filter((item) => page.everyoneHas(item.api_name)).length, 0),
)

// --- The chosen player (?account=) ---

function accountLink(accountId: number): RouteLocationRaw {
  return { query: { ...route.query, account: String(accountId) } }
}

function showForEveryone(): void {
  params.set({ account: undefined, filter: filter.value === 'open' ? undefined : params.get('filter') })
}

/** By api_name */
const { isOpen, toggleRow } = useOpenRow(() => [page.ownersPath.value, selectedId.value])

// A new point of view: back to the top, where the bar says whose view it is
watch(selectedId, () => { window.scrollTo({ top: 0 }) })

// --- Sets: folded, step by step ---

/** The user's own clicks on a set's head; they win over the defaults until filter or search change */
const setChoice = ref(new Map<number, boolean>())
/** Rows to draw per set, beyond STEP */
const limits = ref(new Map<number, number>())
watch([filter, search, sorting.param, appId], () => {
  setChoice.value = new Map()
  limits.value = new Map()
})

const bigGame = computed(() => (head.value?.achievements.total ?? 0) >= FOLD_FROM)

const setViews = computed(() =>
  filteredSets.value
    .map(({ set, matching }, position) => {
      if (!matching.length && (filter.value !== 'all' || searching.value)) return null
      // While searching or filtering to a few rows, a folded set would hide what was asked for
      const openByDefault = !bigGame.value || position === 0 || searching.value || (filter.value !== 'all' && matching.length <= STEP)
      const open = setChoice.value.get(set.set_id) ?? openByDefault
      const limit = limits.value.get(set.set_id) ?? STEP
      const unlocks = selectedUnlocks.value
      const ofOurs = started.value
      return {
        set,
        open,
        matching: matching.length,
        rows: open ? matching.slice(0, limit) : [],
        player: unlocks && selectedOwner.value ? { name: selectedOwner.value.name, unlocked: set.achievements.filter((a) => hasUnlocked(unlocks, a.api_name)).length } : null,
        complete: ofOurs.length
          ? { count: ofOurs.filter((owner) => set.achievements.every((a) => hasUnlocked(owner.unlocks, a.api_name))).length, of: ofOurs.length }
          : null,
      }
    })
    .filter((view) => view !== null),
)

function toggleSet(setId: number, open: boolean): void {
  setChoice.value = new Map(setChoice.value).set(setId, !open)
}
function showMore(setId: number, count: number): void {
  limits.value = new Map(limits.value).set(setId, (limits.value.get(setId) ?? STEP) + count)
}
</script>

<template>
  <BAlert :model-value="error !== null" variant="danger">{{ error }}</BAlert>
  <div v-if="head === null && error === null" class="text-center py-5">
    <BSpinner :label="t('common.loading')" />
  </div>

  <template v-if="head">
    <GamePageHead :game="head" :owners="owners" :started="started" :everyone="everyone" :of-group="hasGroup">
      <GroupBar />
    </GamePageHead>

    <GamePlayerBar
      v-if="selectedId !== null && owners !== null"
      :owner="selectedOwner"
      :other-account="page.otherAccount.value"
      :reason="page.noOwnerReason.value"
      :missing="page.otherMissing.value"
      :total="head.achievements.total"
      @close="showForEveryone"
    />

    <h2 v-if="!groupMissing" class="h5 mt-4 mb-2">
      {{ playersTitle }}
      <small v-if="owners" class="text-body-secondary fs-6">
        {{ t('gamePage.players.count', { owners: formatNumber(owners.length), started: formatNumber(started.length) }, owners.length) }}
      </small>
    </h2>
    <div v-if="owners === null || !playersLoaded" class="py-2"><BSpinner v-if="!failed" small :label="t('common.loading')" /></div>
    <p v-else-if="owners.length === 0" class="text-body-secondary">{{ t(hasGroup ? 'gamePage.players.noneOfGroup' : 'gamePage.players.none') }}</p>
    <template v-else>
      <GameOwnersTable
        :owners="ownerProgress"
        :total="head.achievements.total"
        :selected="selectedId"
        :together="together"
        :of-group="hasGroup"
        :account-link="accountLink"
      />
      <p v-if="withoutText" class="small text-body-secondary mt-1 mb-0">{{ withoutText }}</p>
    </template>

    <h2 v-if="!groupMissing" class="h5 mt-4 mb-2">{{ t('gamePage.achievements.title') }}</h2>
    <p v-if="head.achievements.total === 0" class="text-body-secondary">{{ t('gamePage.achievements.none') }}</p>
    <div v-else-if="sets === null || !playersLoaded" class="text-center py-4">
      <BSpinner v-if="!failed" :label="t('common.loading')" />
    </div>
    <template v-else>
      <AchievementToolbar
        v-model:filter="filter"
        v-model:search="search"
        :sorting="sorting"
        :options="filterOptions"
        :compare-mode="compareMode"
        :player-name="selectedOwner?.name ?? null"
        :open-disabled="selectedUnlocks === null"
      />

      <div v-if="setViews.length === 0" class="card">
        <div class="card-body text-center text-body-secondary py-4">{{ t('gamePage.achievements.noMatch') }}</div>
      </div>
      <AchievementSetCard
        v-for="view in setViews"
        :key="view.set.set_id"
        :achievement-set="view.set"
        :open="view.open"
        :matching="view.matching"
        :shown="view.rows.length"
        :step="STEP"
        :player="view.player"
        :complete="view.complete"
        @toggle="toggleSet(view.set.set_id, view.open)"
        @more="showMore(view.set.set_id, STEP)"
        @all="showMore(view.set.set_id, view.matching)"
      >
        <GameAchievementItem
          v-for="item in view.rows"
          :key="item.achievement.api_name"
          :achievement="item.listed"
          :have="haveOf(item.achievement.api_name)"
          :started="started"
          :player="selectedUnlocks ? selectedOwner : null"
          :expanded="isOpen(item.achievement.api_name)"
          :show-members="hasGroup"
          :account-link="accountLink"
          @toggle="toggleRow(item.achievement.api_name)"
        />
      </AchievementSetCard>
    </template>
  </template>
</template>
