<script setup lang="ts">
/**
 * Head of a game's page (T7): picture, name, release, link to the store and the key figures. The default slot comes
 * between them, for whom the figures are about.
 */
import { BBadge } from 'bootstrap-vue-next'
import { computed } from 'vue'

import type { GameHead, GameOwner } from '@/api/types'
import GameImage from '@/components/GameImage.vue'
import PageHeader from '@/components/PageHeader.vue'
import StatCard from '@/components/StatCard.vue'
import { useDateFormat } from '@/composables/useDateFormat'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useI18n } from '@/i18n'

const { game, owners, started, everyone, ofGroup = false } = defineProps<{
  game: GameHead
  /** null while they load */
  owners: GameOwner[] | null
  /** The owners with at least one unlock */
  started: GameOwner[]
  /** How many achievements all of them have; null if unknown or nobody started the game */
  everyone: number | null
  /** The players are the members of a group, not all of ours */
  ofGroup?: boolean
}>()

const { t } = useI18n()
const { formatNumber, formatShare, formatSteamPercent } = useNumberFormat()
const { formatDate } = useDateFormat()

const name = computed(() => game.name ?? t('player.unnamedGame', { appId: game.app_id }))
const storeUrl = computed(() => `https://store.steampowered.com/app/${game.app_id}/`)

const releaseLine = computed(() => {
  if (!game.release_date) return null
  const date = formatDate(game.release_date)
  if (game.is_early_access) return t('gamePage.release.earlyAccess', { date })
  if (game.original_release_date) return t('gamePage.release.afterEarlyAccess', { date, start: formatDate(game.original_release_date) })
  return t('gamePage.release.released', { date })
})

type PlayerFigure = 'owners' | 'ourAverage' | 'everyone'
interface Figure {
  key: 'achievements' | 'average' | 'rarest' | PlayerFigure
  value: string
  sub: string | null
}

function achievementName(apiName: string): string | null {
  for (const achievementSet of game.sets) {
    const found = achievementSet.achievements.find((achievement) => achievement.api_name === apiName)
    if (found) return found.name
  }
  return null
}

const figures = computed<Figure[]>(() => {
  const { total, archived, sets, average_percent: average, rarest } = game.achievements
  const shares = started.map((owner) => Object.keys(owner.unlocks ?? {}).length / total)
  return [
    {
      key: 'achievements',
      value: formatNumber(total),
      sub: archived
        ? t('gamePage.figures.achievements.archived', { count: formatNumber(archived) }, archived)
        : t('gamePage.figures.achievements.sets', { count: formatNumber(sets) }, sets),
    },
    {
      key: 'average',
      value: average === null ? '–' : formatShare(average / 100),
      sub: t('gamePage.figures.average.sub'),
    },
    {
      key: 'rarest',
      value: rarest ? formatSteamPercent(rarest.global_percent) : '–',
      sub: rarest
        ? rarest.api_name !== null
          ? (achievementName(rarest.api_name) ?? rarest.api_name)
          : t('gamePage.figures.rarest.ties', { count: formatNumber(rarest.count) })
        : null,
    },
    {
      key: 'owners',
      value: owners === null ? '…' : formatNumber(owners.length),
      sub: owners === null ? null : t('gamePage.figures.owners.sub', { count: formatNumber(started.length) }),
    },
    {
      key: 'ourAverage',
      value: shares.length ? formatShare(shares.reduce((sum, share) => sum + share, 0) / shares.length) : '–',
      sub: t('gamePage.figures.ourAverage.sub'),
    },
    {
      key: 'everyone',
      value: everyone === null ? '–' : formatNumber(everyone),
      sub: t('gamePage.figures.everyone.sub'),
    },
  ]
})

const isPlayerFigure = (key: Figure['key']): key is PlayerFigure => key === 'owners' || key === 'ourAverage' || key === 'everyone'
/** "Owned by us" does not fit a group */
const textsOf = (key: Figure['key']) =>
  ofGroup && isPlayerFigure(key) ? (`gamePage.groupFigures.${key}` as const) : (`gamePage.figures.${key}` as const)
</script>

<template>
  <PageHeader :title="name">
    <template #image>
      <GameImage :name="name" :url="game.header_url" :width="276" />
    </template>
    <template v-if="game.app_type !== 'game'" #title-extra>
      <span class="badge text-bg-secondary fw-normal align-middle">{{ t(`appType.${game.app_type}`) }}</span>
    </template>
    <template #subtitle>
      <template v-if="releaseLine">{{ releaseLine }}</template>
      <BBadge v-if="game.is_early_access" variant="warning" class="ms-1">{{ t('gamePage.release.badge') }}</BBadge>
      <template v-if="releaseLine"> · </template>{{ t('gamePage.appId', { appId: game.app_id }) }}
    </template>
    <template #actions>
      <a :href="storeUrl" class="btn btn-sm btn-outline-secondary" target="_blank" rel="noopener noreferrer">
        <i class="bi bi-steam me-1" aria-hidden="true"></i>{{ t('gamePage.store') }}
      </a>
    </template>
  </PageHeader>

  <slot />

  <div class="row g-2 mb-3">
    <div v-for="figure in figures" :key="figure.key" class="col-6 col-md-4 col-xl-2">
      <StatCard :label="t(`${textsOf(figure.key)}.label`)" :value="figure.value" :info="t(`${textsOf(figure.key)}.info`)" :sub="figure.sub" />
    </div>
  </div>
</template>
