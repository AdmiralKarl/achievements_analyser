<script setup lang="ts">
/**
 * One achievement in a flat list (T6, PLAN_frontend/prototyp_T6_V2.html): the game's header large on the left (on a
 * phone the game's name below the description instead), the grey icon, name, description and Steam's percentage.
 *
 * - A hidden achievement keeps its description covered until clicked, as on Steam.
 * - A set with a DLC gets the badge "DLC: name"; any other named set (a category such as "Coop") a neutral badge
 *   with its name. The default set gets none.
 * - Slots: `extra` between text and percentage (e.g. avatars), `sub` below the description (e.g. who lacks it),
 *   `below-name` right below the name (e.g. its English name).
 * - A search marks what it looked for (`marked`), in the description only with `markDescription`.
 *
 * On the game page (T7) the row shows no game (`showGame`), and `unlocked` tells one player's state: true colors
 * the icon and marks the row with a green edge (a hidden description is shown then), null colors it without a mark
 * (nobody chosen). `expandable` turns the row into the head of a panel below it, like an FAQ: the arrow on the right
 * is the button that emits `toggle`, and so does a click anywhere else on the row (isRowClick). The slot `details`
 * fills the panel while `expanded`. The panel is the place for more about the achievement later (T16).
 */
import { BBadge } from 'bootstrap-vue-next'
import { computed, ref } from 'vue'

import { nameRanges, rangesOf } from '@/achievementSearch'
import type { ListedAchievement } from '@/api/types'
import AchievementIcon from '@/components/AchievementIcon.vue'
import GameImage from '@/components/GameImage.vue'
import HighlightedText from '@/components/HighlightedText.vue'
import { useGameLink } from '@/composables/useGameLink'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useI18n } from '@/i18n'
import { isRowClick } from '@/rowClick'

const {
  achievement,
  rank = null,
  showGame = true,
  forAccount = null,
  unlocked = false,
  showBar = true,
  iconSize = 48,
  marked = '',
  markDescription = false,
  expandable = false,
  expanded = false,
  detailsId = undefined,
} = defineProps<{
  achievement: ListedAchievement
  /** Place in a top list; null shows none */
  rank?: number | null
  /** The game's header and name; off where the page is about one game */
  showGame?: boolean
  /** The game page opens in this player's view (?account=) */
  forAccount?: number | null
  /** false: grey icon (open); true: unlocked by the chosen player; null: colored, nobody chosen */
  unlocked?: boolean | null
  /** The progress bar below Steam's percentage; off in the lists of rare achievements, where it is always as good as empty */
  showBar?: boolean
  /** Edge length in px; smaller for a row inside a panel */
  iconSize?: number
  /** Text of a search, marked in the name */
  marked?: string
  /** Also in the description */
  markDescription?: boolean
  expandable?: boolean
  expanded?: boolean
  /** id of the panel, for aria-controls of the arrow */
  detailsId?: string
}>()

const emit = defineEmits<{ toggle: [] }>()

const { t } = useI18n()
const linkTo = useGameLink()
const { formatSteamPercent, formatNumber } = useNumberFormat()

const revealed = ref(false)
// Whoever unlocked it has seen the description on Steam anyway
const covered = computed(() => achievement.hidden && !revealed.value && unlocked !== true)

const gameName = computed(() => achievement.game_name ?? t('player.unnamedGame', { appId: achievement.app_id }))
const name = computed(() => achievement.name ?? achievement.api_name)
const percent = computed(() => formatSteamPercent(achievement.global_percent))
const gameLink = computed(() => linkTo(achievement.app_id, forAccount))

function onRowClick(event: MouseEvent): void {
  if (expandable && isRowClick(event)) emit('toggle')
}

const setBadge = computed(() => {
  const set = achievement.achievement_set
  if (!set) return null
  if (set.dlc_app_id !== null) return { dlc: true, text: t('achievementRow.dlc', { name: set.name || t('achievementRow.dlcUnnamed') }) }
  return set.name ? { dlc: false, text: set.name } : null
})
</script>

<template>
  <div class="achievement-item" :class="{ expanded }">
    <div
      class="achievement-row d-flex align-items-center gap-3 p-2"
      :class="{ done: unlocked === true, expandable }"
      @click="onRowClick"
    >
      <span v-if="rank !== null" class="rank num">{{ formatNumber(rank) }}</span>
      <RouterLink v-if="showGame" :to="gameLink" class="d-none d-md-block flex-shrink-0" :title="gameName">
        <GameImage :name="gameName" :url="achievement.header_url" :width="120" />
      </RouterLink>
      <AchievementIcon :name="name" :url="achievement.icon_url" :gray-url="achievement.icon_gray_url" :unlocked="unlocked !== false" :size="iconSize" />
      <div class="flex-grow-1 text">
        <div class="fw-semibold">
          <HighlightedText :text="name" :ranges="nameRanges(name, marked)" />
          <BBadge v-if="achievement.hidden" variant="secondary" class="ms-1 align-text-top">
            <i class="bi bi-eye-slash me-1" aria-hidden="true"></i>{{ t('achievementRow.hidden') }}
          </BBadge>
          <BBadge v-if="setBadge" :variant="setBadge.dlc ? 'info' : 'secondary'" class="ms-1 align-text-top set-badge">{{ setBadge.text }}</BBadge>
        </div>
        <slot name="below-name" />
        <button v-if="covered" type="button" class="covered small" @click="revealed = true">
          <i class="bi bi-eye-slash me-1" aria-hidden="true"></i>{{ t('achievementRow.reveal') }}
        </button>
        <div v-else-if="achievement.description" class="small text-body-secondary">
          <HighlightedText :text="achievement.description" :ranges="markDescription ? rangesOf(achievement.description, marked) : undefined" />
        </div>
        <div v-if="showGame" class="small text-body-secondary d-md-none">
          <RouterLink :to="gameLink" class="text-reset">{{ gameName }}</RouterLink>
        </div>
        <slot name="sub" />
      </div>
      <slot name="extra" />
      <div class="percent-column" :class="{ 'without-bar': !showBar }">
        <div class="d-flex small" :class="showBar ? 'justify-content-between' : 'justify-content-end gap-1'">
          <span class="num fw-semibold">{{ percent }}</span>
          <span class="text-body-secondary d-none d-sm-inline">{{ t('achievementRow.atSteam') }}</span>
        </div>
        <div v-if="showBar" class="progress" role="progressbar" :aria-label="t('achievementRow.percentLabel', { percent })">
          <div class="progress-bar" :style="{ width: `${achievement.global_percent}%` }"></div>
        </div>
      </div>
      <button
        v-if="expandable"
        type="button"
        class="expand"
        :aria-label="t('achievementRow.details', { name })"
        :aria-expanded="expanded"
        :aria-controls="expanded ? detailsId : undefined"
        @click="emit('toggle')"
      >
        <i class="bi bi-chevron-down chevron" :class="{ turned: expanded }" aria-hidden="true"></i>
      </button>
    </div>
    <div v-if="expandable && expanded" :id="detailsId" class="details p-3">
      <slot name="details" />
    </div>
  </div>
</template>

<style scoped>
.achievement-row {
  background-color: var(--bs-secondary-bg);
  border-radius: var(--bs-border-radius);
}

/* Unlocked by the chosen player: a green edge on the left, as the prototype of T7 */
.achievement-row.done {
  box-shadow: inset 3px 0 0 var(--bs-success);
}

.achievement-row.expandable {
  cursor: pointer;
}

.achievement-row.expandable:hover,
.expanded .achievement-row {
  background-color: color-mix(in srgb, var(--bs-secondary-bg), var(--bs-body-color) 6%);
}

.expanded .achievement-row {
  border-radius: var(--bs-border-radius) var(--bs-border-radius) 0 0;
}

.details {
  background-color: var(--bs-body-bg);
  border: 1px solid var(--bs-border-color);
  border-top: 0;
  border-radius: 0 0 var(--bs-border-radius) var(--bs-border-radius);
}

/* The margins keep the row as wide and high as with the arrow alone, but there is more to hit */
.expand {
  flex-shrink: 0;
  width: 2rem;
  height: 2rem;
  margin: -0.25rem -0.5rem;
  padding: 0;
  border: 0;
  border-radius: var(--bs-border-radius-sm);
  background: none;
  color: var(--bs-secondary-color);
}

.expand:hover,
.expand:focus-visible {
  color: var(--bs-body-color);
}

.expand:focus-visible {
  outline: 2px solid var(--bs-link-color);
  outline-offset: -2px;
}

.chevron {
  display: inline-block;
  transition: transform 0.15s;
}

.chevron.turned {
  transform: rotate(180deg);
}

.rank {
  width: 2.2rem;
  flex-shrink: 0;
  text-align: right;
  color: var(--bs-secondary-color);
}

/* There are texts without any space, e.g. one of 48 digits */
.text {
  min-width: 0;
  overflow-wrap: break-word;
}

.covered {
  all: unset;
  cursor: pointer;
  font-style: italic;
  color: var(--bs-secondary-color);
}

.covered:hover,
.covered:focus-visible {
  color: var(--bs-link-color);
}

.covered:focus-visible {
  outline: 2px solid var(--bs-link-color);
  outline-offset: 2px;
}

/* Names of DLCs can be wider than a phone; a badge would not wrap by itself */
.set-badge {
  font-weight: normal;
  white-space: normal;
  text-align: start;
}

.percent-column {
  width: 9rem;
  flex-shrink: 0;
}

.percent-column.without-bar {
  width: 7.5rem;
}

.progress {
  height: 6px;
}

.progress-bar {
  background-color: var(--app-progress-color);
}

.num {
  font-variant-numeric: tabular-nums;
}

@media (max-width: 575.98px) {
  .percent-column {
    width: 5.5rem;
  }

  .percent-column.without-bar {
    width: 3.5rem;
  }
}
</style>
