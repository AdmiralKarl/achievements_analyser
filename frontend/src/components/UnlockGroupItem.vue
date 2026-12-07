<script setup lang="ts">
/**
 * What one player unlocked in one game on one day, as one row of the feed (T10, PLAN_frontend/prototyp_T10.html,
 * variant A). A single achievement is simply its AchievementRow; several are one row with their icons, the time span and
 * the rarest percentage, which opens a panel with the single achievements, latest first.
 * The server sends at most 100 of a group, the panel says how many more there are.
 */
import { computed, useId } from 'vue'

import type { UnlockGroup } from '@/api/types'
import AchievementIcon from '@/components/AchievementIcon.vue'
import AchievementRow from '@/components/AchievementRow.vue'
import GameImage from '@/components/GameImage.vue'
import PlayerAvatar from '@/components/PlayerAvatar.vue'
import { useDateFormat } from '@/composables/useDateFormat'
import { useGameLink } from '@/composables/useGameLink'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useI18n, type MessageKey } from '@/i18n'
import { isRowClick } from '@/rowClick'
import { withGame } from '@/unlockGroup'

const {
  group,
  forAccount = null,
  expanded = false,
} = defineProps<{
  group: UnlockGroup
  /** The game page opens in this player's view (?account=) */
  forAccount?: number | null
  expanded?: boolean
}>()

const emit = defineEmits<{ toggle: [] }>()

const { t } = useI18n()
const linkTo = useGameLink()
const { formatTime } = useDateFormat()
const { formatNumber, formatSteamPercent } = useNumberFormat()
const panelId = useId()

const MAX_ICONS = 8

// The server names the game only once, at the group
const achievements = computed(() => group.achievements.map((achievement) => withGame(group, achievement)))
const single = computed(() => (group.count === 1 ? (achievements.value[0] ?? null) : null))
const icons = computed(() => group.achievements.slice(0, MAX_ICONS))
const gameName = computed(() => group.game_name ?? t('player.unnamedGame', { appId: group.app_id }))
const gameLink = computed(() => linkTo(group.app_id, forAccount))

const time = computed(() => {
  const [from, to] = [formatTime(group.first_unlocked_at), formatTime(group.last_unlocked_at)]
  return from === to ? t('feed.time', { time: to }) : t('feed.timeRange', { from, to })
})

function onRowClick(event: MouseEvent): void {
  if (isRowClick(event)) emit('toggle')
}
</script>

<template>
  <AchievementRow v-if="single" :achievement="single" :for-account="forAccount" :unlocked="null" :show-bar="false">
    <template #sub>
      <div class="small mt-1">
        <template v-if="group.account">
          <PlayerAvatar :name="group.account.name" :url="group.account.avatar_url" :size="24" />
          <strong class="ms-1">{{ group.account.name }}</strong> ·
        </template>
        {{ time }}
      </div>
    </template>
  </AchievementRow>

  <div v-else class="group" :class="{ expanded }">
    <div class="group-row d-flex align-items-center gap-3 p-2" @click="onRowClick">
      <RouterLink :to="gameLink" class="d-none d-md-block flex-shrink-0" :title="gameName">
        <GameImage :name="gameName" :url="group.header_url" :width="120" />
      </RouterLink>
      <div class="flex-grow-1 text">
        <button type="button" class="headline" :aria-expanded="expanded" :aria-controls="expanded ? panelId : undefined" @click="emit('toggle')">
          <i18n-t :keypath="'feed.inGame' satisfies MessageKey" scope="global">
            <template #achievements>
              <span class="fw-semibold">{{ t('feed.count', { count: formatNumber(group.count) }, group.count) }}</span>
            </template>
            <template #game>{{ gameName }}</template>
          </i18n-t>
        </button>
        <div class="d-flex flex-wrap align-items-center gap-1 my-1">
          <AchievementIcon
            v-for="item in icons"
            :key="item.api_name"
            :name="item.name ?? item.api_name"
            :title="item.name ?? item.api_name"
            :url="item.icon_url"
            :gray-url="item.icon_gray_url"
            :size="26"
          />
          <span v-if="group.count > icons.length" class="small text-body-secondary ms-1">+{{ formatNumber(group.count - icons.length) }}</span>
        </div>
        <div class="small">
          <template v-if="group.account">
            <PlayerAvatar :name="group.account.name" :url="group.account.avatar_url" :size="24" />
            <strong class="ms-1">{{ group.account.name }}</strong> ·
          </template>
          {{ time }}
        </div>
      </div>
      <div class="rarest small text-end">
        <span class="text-body-secondary d-none d-sm-inline">{{ t('feed.rarest') }}</span>
        {{ ' ' }}<span class="num fw-semibold">{{ formatSteamPercent(group.rarest_percent) }}</span>
      </div>
      <i class="bi bi-chevron-down chevron" :class="{ turned: expanded }" aria-hidden="true"></i>
    </div>
    <div v-if="expanded" :id="panelId" class="details p-2 d-flex flex-column gap-1">
      <AchievementRow
        v-for="item in achievements"
        :key="item.api_name"
        :achievement="item"
        :show-game="false"
        :unlocked="null"
        :show-bar="false"
        :icon-size="32"
      >
        <template #extra>
          <span class="small text-body-secondary num">{{ formatTime(item.unlocked_at) }}</span>
        </template>
      </AchievementRow>
      <div v-if="group.count > group.achievements.length" class="small text-body-secondary px-2">
        {{ t('feed.more', { count: formatNumber(group.count - group.achievements.length) }, group.count - group.achievements.length) }}
      </div>
    </div>
  </div>
</template>

<style scoped>
/* The same surfaces as an expandable AchievementRow */
.group-row {
  background-color: var(--bs-secondary-bg);
  border-radius: var(--bs-border-radius);
  cursor: pointer;
}

.group-row:hover,
.expanded .group-row {
  background-color: color-mix(in srgb, var(--bs-secondary-bg), var(--bs-body-color) 6%);
}

.expanded .group-row {
  border-radius: var(--bs-border-radius) var(--bs-border-radius) 0 0;
}

.details {
  background-color: var(--bs-body-bg);
  border: 1px solid var(--bs-border-color);
  border-top: 0;
  border-radius: 0 0 var(--bs-border-radius) var(--bs-border-radius);
}

.headline {
  all: unset;
  cursor: pointer;
  color: var(--bs-secondary-color);
}

.headline .fw-semibold {
  color: var(--bs-body-color);
}

.headline:focus-visible {
  outline: 2px solid var(--bs-link-color);
  outline-offset: 2px;
}

.chevron {
  color: var(--bs-secondary-color);
  transition: transform 0.15s;
}

.chevron.turned {
  transform: rotate(180deg);
}

.text {
  min-width: 0;
  overflow-wrap: break-word;
}

.rarest {
  width: 9rem;
  flex-shrink: 0;
}

.num {
  font-variant-numeric: tabular-nums;
}

@media (max-width: 575.98px) {
  .rarest {
    width: 3.5rem;
  }
}
</style>
