<script setup lang="ts">
/**
 * Entering since when the achievements of a game are available. Neighbours in Steam's list mostly came with the same
 * update: a click on the first and one on the last chooses them. Where that does not hold, single ones are picked.
 */
import { BButton } from 'bootstrap-vue-next'
import { computed, nextTick, ref, shallowRef, useId, useTemplateRef, watch } from 'vue'

import { arrange, cardsOf, countDates, isOpen, knownDate, matchesSearch, type AchievementCard, type PlacedAchievement } from '@/achievementDates'
import { availableSincePath, changeUpdate, deleteUpdate, saveAvailableSince, type AvailableSinceChanges, type UpdateValues } from '@/api/availableSince'
import { errorMessage } from '@/api/errorMessage'
import type { GameAvailableSince } from '@/api/types'
import DatedAchievementCard from '@/components/DatedAchievementCard.vue'
import ErrorAlert from '@/components/ErrorAlert.vue'
import FuzzySearchInput from '@/components/FuzzySearchInput.vue'
import UndoToast from '@/components/UndoToast.vue'
import UpdateAssigner from '@/components/UpdateAssigner.vue'
import UpdateEditor from '@/components/UpdateEditor.vue'
import { useAnswer } from '@/composables/useAnswer'
import { useDateFormat } from '@/composables/useDateFormat'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { languageOf, useI18n } from '@/i18n'
import type { UndoNotice } from '@/undoNotice'
import { assigning, clickRange, confirming, isSameUpdate, nextOpen, rangeOf, removing, restoring, selectedOf, togglePicks, type Selection } from '@/updateSelection'

const { appId } = defineProps<{ appId: number }>()

const { t, locale } = useI18n()
const { formatNumber } = useNumberFormat()
const { formatDay } = useDateFormat()

/** The list as it was left, with its search, filter and page */
const leftList: unknown = (window.history.state as { back?: unknown } | null)?.back
const listLink = typeof leftList === 'string' && /^\/queue\/games(\?|$)/.test(leftList) ? leftList : { name: 'queue-games' }

const answer = useAnswer<GameAvailableSince>(() => `${availableSincePath(appId)}?lang=${encodeURIComponent(languageOf(locale.value))}`)
const game = answer.data
const list = computed(() => arrange(game.value ?? { app_id: appId, name: null, game_release: null, sets: [], updates: [], achievements: [] }))
const updates = computed(() => game.value?.updates ?? [])
const counts = computed(() => countDates(list.value.achievements))

// --- What is shown ---

const pickingChosen = ref<boolean | null>(null)
/** Single ones are picked; from the start where Steam's order tells nothing */
const picking = computed(() => pickingChosen.value ?? !list.value.ordered)
const search = ref('')
const searching = computed(() => search.value.trim() !== '')
const filter = ref<'all' | 'open' | 'chosen'>('all')
/** Cards without a date are open by default, the others closed; these are the other way round */
const toggled = ref<ReadonlySet<string>>(new Set())
const openItem = ref<string | null>(null)

// --- What is chosen ---

const selection = shallowRef<Selection | null>(null)
const editedId = ref<number | null>(null)
/** Changes when a new selection begins, so the form starts empty */
const selectionNumber = ref(0)

const selected = computed(() => selectedOf(selection.value, list.value.achievements))
const chosenNames = computed(() => new Set(selected.value.map((achievement) => achievement.api_name)))
const pickedCount = computed(() => (selection.value?.kind === 'picks' ? selected.value.length : 0))
const edited = computed(() => updates.value.find((update) => update.update_id === editedId.value) ?? null)
const membersOf = (updateId: number) => list.value.achievements.filter((achievement) => achievement.update?.update_id === updateId)

function select(next: Selection | null): void {
  const old = selection.value
  const goesOn = old?.kind === 'picks' ? next?.kind === 'picks' : next?.kind === 'range' && old?.kind === 'range' && old.pending && old.from === next.from
  if (!goesOn) selectionNumber.value += 1
  selection.value = next
  editedId.value = null
  if (next?.kind !== 'picks' && filter.value === 'chosen') filter.value = 'all'
}

// --- Cards ---

const cards = computed(() => cardsOf(list.value.achievements, picking.value))
const updateSizes = computed(() => {
  const sizes = new Map<number, { achievements: number; cards: number }>()
  for (const { achievements } of cards.value) {
    const id = achievements[0].update?.update_id
    if (id === undefined) continue
    const size = sizes.get(id) ?? { achievements: 0, cards: 0 }
    sizes.set(id, { achievements: size.achievements + achievements.length, cards: size.cards + 1 })
  }
  return sizes
})
const cardOf = (name: string) => cards.value.find((card) => card.achievements.some((achievement) => achievement.api_name === name))
const shownCards = computed(() =>
  cards.value.flatMap((card) => {
    if (filter.value === 'open' && !isOpen(card.achievements[0])) return []
    const shown = card.achievements.filter(
      (achievement) => (!searching.value || matchesSearch(achievement, search.value)) && (filter.value !== 'chosen' || chosenNames.value.has(achievement.api_name)),
    )
    return shown.length === 0 ? [] : [{ card, shown }]
  }),
)
const isExpanded = (card: AchievementCard) =>
  searching.value || filter.value === 'chosen' || toggled.value.has(card.key) !== isOpen(card.achievements[0])

function setExpanded(card: AchievementCard, expanded: boolean): void {
  const next = new Set(toggled.value)
  if (expanded === isOpen(card.achievements[0])) next.delete(card.key)
  else next.add(card.key)
  toggled.value = next
}

// --- Scrolling: what was clicked stays under the pointer when something appears above it ---

const page = useTemplateRef<HTMLElement>('page')
const bar = useTemplateRef<HTMLElement>('bar')

async function keepInPlace(element: HTMLElement, change: () => void): Promise<void> {
  const top = element.getBoundingClientRect().top
  change()
  await nextTick()
  if (element.isConnected) window.scrollBy({ top: element.getBoundingClientRect().top - top, behavior: 'instant' })
}

/** Shows the row of an achievement below the navbar and the form, which stay at the top */
async function reveal(name: string): Promise<void> {
  search.value = ''
  if (filter.value === 'chosen') filter.value = 'all'
  const card = cardOf(name)
  if (card === undefined) return
  if (filter.value === 'open' && !isOpen(card.achievements[0])) filter.value = 'all'
  setExpanded(card, true)
  await nextTick()
  const row = page.value?.querySelector<HTMLElement>(`[data-achievement="${CSS.escape(name)}"]`)
  if (!row) return
  const covered = bar.value === null ? 80 : parseFloat(getComputedStyle(bar.value).top) + bar.value.offsetHeight + 16
  window.scrollBy({ top: row.getBoundingClientRect().top - (Number.isNaN(covered) ? 80 : covered), behavior: 'instant' })
  row.focus({ preventScroll: true })
}

// --- Choosing ---

const assigner = useTemplateRef('assigner')

async function choose(achievement: PlacedAchievement, row: HTMLElement): Promise<void> {
  const name = achievement.api_name
  if (picking.value) {
    await keepInPlace(row, () => select(togglePicks(selection.value, [name])))
    return
  }
  const next = clickRange(selection.value, name, (from) => cardOf(from) === cardOf(name))
  if (searching.value) {
    select(next)
    await reveal(name)
  } else {
    await keepInPlace(row, () => select(next))
  }
}

async function chooseAll(card: AchievementCard, shown: readonly PlacedAchievement[], button: HTMLElement): Promise<void> {
  if (picking.value) {
    await keepInPlace(button, () => select(togglePicks(selection.value, shown.map((achievement) => achievement.api_name))))
    return
  }
  const last = card.achievements.at(-1) ?? card.achievements[0]
  await keepInPlace(button, () => select(rangeOf(card.achievements[0].api_name, last.api_name)))
  assigner.value?.focusDate()
}

function setPicking(on: boolean): void {
  const names = selected.value.map((achievement) => achievement.api_name)
  pickingChosen.value = on
  if (editedId.value === null) select(on && names.length > 0 ? togglePicks(null, names) : null)
}

function edit(updateId: number): void {
  select(null)
  search.value = ''
  editedId.value = updateId
}

function goToNextOpen(): void {
  const from = selected.value.at(-1)?.index ?? -1
  const open = list.value.achievements.filter(isOpen)
  const next = open.find((achievement) => achievement.index > from) ?? open[0]
  if (next !== undefined) void reveal(next.api_name)
}

// --- Saving ---

const busy = ref(false)
const notice = ref<UndoNotice | null>(null)
/** To go to as soon as the new state is there */
let goingTo: string | null = null

/** `before` brings back the state before the change */
async function send(request: () => Promise<unknown>, text: string, before: AvailableSinceChanges | null, next: string | null = null): Promise<void> {
  if (busy.value) return
  busy.value = true
  notice.value = null
  try {
    await request()
    toggled.value = new Set()
    openItem.value = null
    select(next === null ? null : rangeOf(next, next, true))
    goingTo = next
    notice.value = {
      text,
      failed: false,
      undo: before === null ? null : () => void send(() => saveAvailableSince(appId, before), t('availableSince.saved.undone'), null),
    }
  } catch (caught) {
    notice.value = { text: errorMessage(caught), failed: true, undo: null }
  } finally {
    busy.value = false
    // Also after an error: a part may be saved
    answer.reload()
  }
}
watch(
  game,
  () => {
    if (goingTo !== null) void reveal(goingTo)
    goingTo = null
  },
  { flush: 'post' },
)

const labelOf = (values: UpdateValues) =>
  values.name === null ? t('availableSince.saved.unnamed', { date: formatDay(values.available_since) }) : t('availableSince.saved.named', { name: values.name })

async function assign(values: UpdateValues, targets: readonly PlacedAchievement[]): Promise<void> {
  const next = picking.value ? null : nextOpen(targets, list.value)
  const text = t('availableSince.saved.assigned', { count: formatNumber(targets.length), update: labelOf(values) }, targets.length)
  await send(() => saveAvailableSince(appId, assigning(values, targets)), text, restoring(targets), next?.api_name ?? null)
}

async function confirmEstimates(estimated: readonly PlacedAchievement[]): Promise<void> {
  const changes = confirming(estimated, (basis) => t(`availableSince.basis.${basis}`))
  const tooEarly = estimated.filter((achievement) => achievement.first_unlock !== null && achievement.first_unlock < (knownDate(achievement)?.date ?? '')).length
  const texts = [t('availableSince.saved.confirmed', { count: formatNumber(estimated.length) }, estimated.length)]
  if (tooEarly > 0) texts.push(t('availableSince.doubts.unlocked', { count: formatNumber(tooEarly) }, tooEarly))
  await send(() => saveAvailableSince(appId, changes), texts.join(' '), restoring(estimated))
}

async function takeOut(): Promise<void> {
  const members = selected.value.filter((achievement) => achievement.update !== null)
  const text = t('availableSince.saved.removed', { count: formatNumber(members.length) }, members.length)
  await send(() => saveAvailableSince(appId, removing(members)), text, restoring(members))
}

async function saveEdited(updateId: number, values: UpdateValues): Promise<void> {
  const members = membersOf(updateId)
  const merged = updates.value.some((update) => update.update_id !== updateId && isSameUpdate(update, values))
  const text = merged
    ? t('availableSince.saved.merged', { update: labelOf(values) })
    : t('availableSince.saved.changed', { count: formatNumber(members.length), update: labelOf(values) }, members.length)
  await send(() => changeUpdate(appId, updateId, values), text, restoring(members))
}

async function deleteEdited(updateId: number, values: UpdateValues): Promise<void> {
  const members = membersOf(updateId)
  const text = t('availableSince.saved.deleted', { count: formatNumber(members.length), update: labelOf(values) }, members.length)
  await send(() => deleteUpdate(appId, updateId), text, restoring(members))
}

const pickingId = useId()
const saving = computed(() => busy.value || answer.loading.value)
</script>

<template>
  <div ref="page" class="page">
    <RouterLink :to="listLink" class="small"><i class="bi bi-arrow-left me-1" aria-hidden="true"></i>{{ t('queue.nav.games') }}</RouterLink>
    <ErrorAlert :message="answer.error.value" :retry="answer.notFound.value ? undefined : answer.reload" :busy="answer.loading.value" />
    <UndoToast v-model="notice" />
    <template v-if="game">
      <h2 class="h4 mt-2 mb-1">{{ t('availableSince.heading', { game: game.name ?? t('queue.app', { appId }) }) }}</h2>
      <p class="mb-1">
        <strong>{{ t('availableSince.counts.entered', { count: formatNumber(counts.entered), total: formatNumber(list.achievements.length) }) }}</strong>
        <span class="text-body-secondary">
          · {{ t('availableSince.counts.estimated', { count: formatNumber(counts.estimated) }) }} · {{ t('availableSince.counts.open', { count: formatNumber(counts.open) }) }}
        </span>
      </p>
      <p v-if="!list.ordered" class="small mb-2"><i class="bi bi-info-circle me-1" aria-hidden="true"></i>{{ t('availableSince.unordered') }}</p>
      <p class="small text-body-secondary">{{ t(picking ? 'availableSince.help.picking' : 'availableSince.help.range') }}</p>

      <div class="d-flex flex-wrap align-items-center gap-2 mb-3">
        <FuzzySearchInput v-model="search" :placeholder="t('availableSince.search')" />
        <div class="btn-group btn-group-sm" role="group" :aria-label="t('availableSince.filter.label')">
          <BButton :variant="filter === 'all' ? 'primary' : 'outline-secondary'" :aria-pressed="filter === 'all'" @click="filter = 'all'">
            {{ t('availableSince.filter.all') }}
          </BButton>
          <BButton :variant="filter === 'open' ? 'primary' : 'outline-secondary'" :aria-pressed="filter === 'open'" @click="filter = 'open'">
            {{ t('availableSince.filter.open', { count: formatNumber(counts.open) }) }}
          </BButton>
          <BButton v-if="pickedCount > 0" :variant="filter === 'chosen' ? 'primary' : 'outline-secondary'" :aria-pressed="filter === 'chosen'" @click="filter = 'chosen'">
            {{ t('availableSince.filter.chosen', { count: formatNumber(pickedCount) }) }}
          </BButton>
        </div>
        <div class="form-check form-switch mb-0 small">
          <input :id="pickingId" class="form-check-input" type="checkbox" role="switch" :checked="picking" @change="setPicking(!picking)" />
          <label class="form-check-label" :for="pickingId">{{ t('availableSince.picking') }}</label>
        </div>
        <BButton v-if="counts.open > 0" size="sm" variant="outline-primary" @click="goToNextOpen">{{ t('availableSince.nextOpen') }}</BButton>
      </div>

      <div v-if="edited || (selection && selected.length > 0)" ref="bar" class="bar p-2 mb-3">
        <UpdateEditor
          v-if="edited"
          :key="`update-${edited.update_id}`"
          :update="edited"
          :members="membersOf(edited.update_id)"
          :cards="updateSizes.get(edited.update_id)?.cards ?? 1"
          :updates="updates"
          :list="list"
          :busy="saving"
          @save="saveEdited(edited.update_id, $event)"
          @remove="deleteEdited(edited.update_id, edited)"
          @cancel="editedId = null"
        />
        <UpdateAssigner
          v-else-if="selection"
          :key="`selection-${selectionNumber}`"
          ref="assigner"
          :selection="selection"
          :selected="selected"
          :updates="updates"
          :list="list"
          :busy="saving"
          @save="assign"
          @remove="takeOut"
          @edit="edit"
          @cancel="select(null)"
        />
      </div>

      <DatedAchievementCard
        v-for="{ card, shown } in shownCards"
        :key="card.key"
        :card="card"
        :shown="shown"
        :list="list"
        :chosen="chosenNames"
        :picking="picking"
        :searching="searching"
        :expanded="isExpanded(card)"
        :open-item="openItem"
        :update-size="updateSizes.get(card.achievements[0].update?.update_id ?? -1)?.achievements ?? 0"
        :update-cards="updateSizes.get(card.achievements[0].update?.update_id ?? -1)?.cards ?? 0"
        :edited="edited !== null && edited.update_id === card.achievements[0].update?.update_id"
        :busy="saving"
        @confirm="confirmEstimates"
        @toggle="setExpanded(card, !isExpanded(card))"
        @edit="(updateId, button) => keepInPlace(button, () => edit(updateId))"
        @choose-all="chooseAll(card, shown, $event)"
        @choose="choose"
        @toggle-item="openItem = openItem === $event.api_name ? null : $event.api_name"
      />
      <p v-if="shownCards.length === 0" class="text-body-secondary">{{ t('availableSince.nothingFound') }}</p>
    </template>
    <p v-else-if="answer.loading.value" class="text-body-secondary mt-2">{{ t('common.loading') }}</p>
  </div>
</template>

<style scoped>
/* keepInPlace does it here; the browser would move the page a second time */
.page {
  overflow-anchor: none;
}

.bar {
  position: sticky;
  top: 4rem;
  z-index: 10;
  background-color: var(--bs-tertiary-bg);
  border: 2px solid var(--bs-link-color);
  border-radius: var(--bs-border-radius);
  box-shadow: 0 0.5rem 1rem rgb(0 0 0 / 35%);
}

/* On a phone held sideways it would cover the list */
@media (max-height: 30rem) {
  .bar {
    position: static;
  }
}
</style>
