<script setup lang="ts">
/**
 * Our players in one game (T7): every public owner with progress, playtime and last unlock, sorted by the column
 * heads (useSorting / SortableHeader). Owners without a single unlock (never started, or unknown because never
 * fetched) are folded away behind "+ N owners without achievement". A click on a row opens the game page in that
 * player's view (?account=); the chosen player's row is highlighted.
 * Of a chosen group (T12) the first row is what its members reached together. The page then names the others itself, so
 * there is nothing to unfold.
 */
import { computed, ref } from 'vue'
import { useRouter, type RouteLocationRaw } from 'vue-router'

import type { GameOwner } from '@/api/types'
import GameProgress from '@/components/GameProgress.vue'
import JointProgressBar from '@/components/JointProgressBar.vue'
import JointProgressLegend from '@/components/JointProgressLegend.vue'
import PlayerAvatar from '@/components/PlayerAvatar.vue'
import SortableHeader from '@/components/SortableHeader.vue'
import { useDateFormat } from '@/composables/useDateFormat'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useSorting, type SortValue } from '@/composables/useSorting'
import type { TogetherProgress } from '@/groupGames'
import { useI18n } from '@/i18n'

export interface OwnerProgress {
  owner: GameOwner
  /** null: unknown, never fetched (CONVENTIONS.md §12) */
  unlocked: number | null
  /** ISO 8601 */
  lastUnlockedAt: string | null
}

const { owners, total, selected, together = null, ofGroup = false, accountLink } = defineProps<{
  owners: OwnerProgress[]
  /** Achievements of the game */
  total: number
  selected: number | null
  /** The first row; null without one */
  together?: TogetherProgress | null
  /** The owners are members of a group: nothing to unfold */
  ofGroup?: boolean
  accountLink: (accountId: number) => RouteLocationRaw
}>()

const { t } = useI18n()
const router = useRouter()
const { formatNumber, formatPlaytime, formatShare } = useNumberFormat()
const { formatDate, formatDateTime } = useDateFormat()

const SORT_KEYS = ['name', 'progress', 'playtime', 'lastUnlocked'] as const
type SortKey = (typeof SORT_KEYS)[number]
const sorting = useSorting<SortKey>({
  keys: SORT_KEYS,
  initialKey: 'progress',
  initialDirection: -1,
  firstDirection: (key) => (key === 'name' ? 1 : -1),
})

function sortValue(entry: OwnerProgress, key: SortKey): SortValue {
  switch (key) {
    case 'name':
      return entry.owner.name
    case 'progress':
      return entry.unlocked
    case 'playtime':
      return entry.owner.playtime_minutes
    case 'lastUnlocked':
      return entry.lastUnlockedAt === null ? null : Date.parse(entry.lastUnlockedAt)
  }
}
const compare = sorting.comparator<OwnerProgress>(sortValue, (a, b) => sorting.collator.value.compare(a.owner.name, b.owner.name))

const started = (entry: OwnerProgress) => (entry.unlocked ?? 0) > 0
const withoutUnlock = computed(() => owners.filter((entry) => !started(entry)))
const showAll = ref(false)
const rows = computed(() => {
  const sorted = owners.filter(started).sort(compare)
  // The folded ones keep their own block below, so opening them does not reshuffle the started ones
  return showAll.value ? [...sorted, ...withoutUnlock.value.slice().sort(compare)] : sorted
})

/** What GameProgress needs: the owner's state like a game in a profile's list */
const progressOf = (entry: OwnerProgress) => ({
  achievements: total,
  unlocked: entry.unlocked,
  achievements_status: entry.owner.achievements_status,
})

function open(entry: OwnerProgress, event: MouseEvent): void {
  // The name is a link itself
  if ((event.target as HTMLElement).closest('a')) return
  void router.push(accountLink(entry.owner.account_id))
}
</script>

<template>
  <div>
    <div v-if="rows.length" class="table-responsive">
      <table class="table table-hover align-middle mb-1 owners-table">
        <thead>
          <tr>
            <SortableHeader :sorting="sorting" column="name" :label="t('gamePage.players.name')" />
            <SortableHeader :sorting="sorting" column="progress" :label="t('gamePage.players.progress')" class="progress-column" />
            <SortableHeader :sorting="sorting" column="playtime" :label="t('gamePage.players.playtime')" class="text-end" />
            <SortableHeader :sorting="sorting" column="lastUnlocked" :label="t('gamePage.players.lastUnlocked')" class="text-end" />
          </tr>
        </thead>
        <tbody>
          <tr v-if="together">
            <th scope="row"><i class="bi bi-people-fill me-2" aria-hidden="true"></i>{{ t('group.games.together') }}</th>
            <td>
              <div class="d-flex align-items-center gap-2">
                <JointProgressBar :progress="together.progress" class="flex-grow-1 joint" />
                <span class="small num count">{{ formatNumber(together.unlocked) }} / {{ formatNumber(total) }}</span>
                <span class="small num text-body-secondary percent">{{ formatShare(together.progress.joint) }}</span>
              </div>
            </td>
            <td class="text-end small num">{{ formatPlaytime(together.playtimeMinutes) }}</td>
            <td></td>
          </tr>
          <tr
            v-for="entry in rows"
            :key="entry.owner.account_id"
            class="owner-row"
            :class="{ 'table-active': entry.owner.account_id === selected, 'text-body-secondary': !started(entry) }"
            :title="t('gamePage.players.rowTitle', { name: entry.owner.name })"
            @click="open(entry, $event)"
          >
            <td>
              <span class="d-inline-flex align-items-center gap-2">
                <PlayerAvatar :name="entry.owner.name" :url="entry.owner.avatar_url" :size="24" />
                <RouterLink :to="accountLink(entry.owner.account_id)" class="text-reset text-decoration-none">{{ entry.owner.name }}</RouterLink>
              </span>
            </td>
            <td><GameProgress :game="progressOf(entry)" /></td>
            <td class="text-end small num">{{ formatPlaytime(entry.owner.playtime_minutes) }}</td>
            <td class="text-end small num">
              <span v-if="entry.lastUnlockedAt" :title="formatDateTime(entry.lastUnlockedAt)">{{ formatDate(entry.lastUnlockedAt) }}</span>
              <span v-else class="text-body-secondary">–</span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <p v-else class="small text-body-secondary mb-1">{{ t(ofGroup ? 'gamePage.players.noneStartedOfGroup' : 'gamePage.players.noneStarted') }}</p>
    <JointProgressLegend v-if="together && rows.length" />
    <button v-if="withoutUnlock.length && !ofGroup" type="button" class="btn btn-sm btn-link px-0" @click="showAll = !showAll">
      {{ showAll ? t('gamePage.players.hideWithout') : t('gamePage.players.showWithout', { count: withoutUnlock.length }, withoutUnlock.length) }}
    </button>
  </div>
</template>

<style scoped>
.owner-row {
  cursor: pointer;
}

.progress-column {
  min-width: 16rem;
}

.num {
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

/* In line with the bars of the players (GameProgress) */
.joint {
  min-width: 5rem;
}

.count {
  min-width: 5.5rem;
  text-align: right;
}

.percent {
  min-width: 4.5rem;
  text-align: right;
}
</style>
