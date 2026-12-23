<script setup lang="ts">
/**
 * The completion history of a group: a line per member and one for the group as if it were one person, only over the
 * games of the group. The legend shows and hides them; at first the group and the first few members are shown, the user's
 * own accounts before the others.
 */
import { computed, ref } from 'vue'

import type { CompletionHistory, GroupMember } from '@/api/types'
import { historyLine } from '@/completionHistory'
import CompletionHistoryPanel from '@/components/CompletionHistoryPanel.vue'
import LineKey from '@/components/LineKey.vue'
import { MOST_LINES, useLineChoice } from '@/composables/useLineChoice'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useI18n } from '@/i18n'
import { useAuthStore } from '@/stores/auth'

const { history, members } = defineProps<{
  /** With a line for the group */
  history: CompletionHistory
  /** The counted ones; they stay the same while this is shown */
  members: readonly GroupMember[]
}>()

const { t, locale } = useI18n()
const { formatNumber } = useNumberFormat()
const auth = useAuthStore()

const GROUP_COLOR = 'var(--bs-body-color)'

const linesById = computed(() => new Map(history.lines.map((line) => [line.account_id, line])))
const hasLine = ({ account_id: accountId }: GroupMember): boolean => (linesById.value.get(accountId)?.games.length ?? 0) > 0

const own = new Set(auth.linkedAccounts.map((account) => account.account_id))
const isOwn = ({ account_id: accountId }: GroupMember): boolean => own.has(accountId)
const drawn = members.filter(hasLine)
const ordered = [...drawn.filter(isOwn), ...drawn.filter((member) => !isOwn(member))]
const { isShown, colorOf, full, toggle } = useLineChoice(ordered.map((member) => member.account_id))
const groupShown = ref(true)

const memberLines = computed(() =>
  ordered.flatMap(({ account_id: accountId, name }) => {
    const line = linesById.value.get(accountId)
    return line ? [{ accountId, name, line: historyLine(line) }] : []
  }),
)
const groupLine = computed(() => {
  const line = linesById.value.get(null)
  return line ? [{ ...historyLine(line), name: t('progress.members.group'), color: GROUP_COLOR }] : []
})

const allLines = computed(() => [...memberLines.value.map(({ line }) => line), ...groupLine.value])
/** The group's is the last one: it is drawn on top */
const lines = computed(() => [
  ...memberLines.value.filter(({ accountId }) => isShown(accountId)).map(({ accountId, name, line }) => ({ ...line, name, color: colorOf(accountId) })),
  ...(groupShown.value ? groupLine.value : []),
])

/** Why some members have no line */
const hints = computed(() => {
  const list = new Intl.ListFormat(locale.value, { type: 'conjunction' })
  const without = members.filter((member) => !hasLine(member))
  const hasUnlocks = ({ account_id: accountId }: GroupMember) => (linesById.value.get(accountId)?.unlocks ?? 0) > 0
  return (['undated', 'withoutUnlocks'] as const).flatMap((reason) => {
    const names = without.filter((member) => hasUnlocks(member) === (reason === 'undated')).map((member) => member.name)
    return names.length ? [t(`progress.members.${reason}`, { names: list.format(names) })] : []
  })
})
</script>

<template>
  <CompletionHistoryPanel :history="history" :lines="lines" :all-lines="allLines" group>
    <template #legend>
      <div class="d-flex flex-wrap align-items-center gap-2 mb-3" role="group" :aria-label="t('progress.members.label')">
        <button
          v-for="{ accountId, name } in memberLines"
          :key="accountId"
          type="button"
          class="line-choice"
          :aria-pressed="isShown(accountId)"
          :disabled="full && !isShown(accountId)"
          @click="toggle(accountId)"
        >
          <LineKey :color="colorOf(accountId)" />{{ name }}
        </button>
        <button type="button" class="line-choice" :aria-pressed="groupShown" @click="groupShown = !groupShown">
          <LineKey :color="GROUP_COLOR" thick />{{ t('progress.members.group') }}
        </button>
        <span v-if="full && memberLines.length > MOST_LINES" class="small text-body-secondary">
          {{ t('progress.members.most', { count: formatNumber(MOST_LINES) }) }}
        </span>
      </div>
    </template>
    <template #hint>
      <p v-for="hint in hints" :key="hint" class="small text-body-secondary mt-2 mb-0">
        <i class="bi bi-info-circle me-1" aria-hidden="true"></i>{{ hint }}
      </p>
    </template>
  </CompletionHistoryPanel>
</template>

<style scoped>
.line-choice {
  padding: 0.2rem 0.6rem;
  border: 1px solid var(--bs-border-color);
  border-radius: 1rem;
  background: none;
  color: inherit;
  font-size: 0.87rem;
}
/* Hidden lines */
.line-choice[aria-pressed='false'] {
  opacity: 0.6;
  text-decoration: line-through;
}
.line-choice:focus-visible {
  outline: 2px solid var(--bs-link-color);
  outline-offset: 1px;
}
</style>
