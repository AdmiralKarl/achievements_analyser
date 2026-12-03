import { useNumberFormat } from '@/composables/useNumberFormat'
import { useI18n } from '@/i18n'

const MAX_NAMES = 3

/** What a group is called; a comparison after its players: "Alice und Bernd", from four on "Alice, Bernd und 2 weitere" */
export function useGroupTitle() {
  const { t, locale } = useI18n()
  const { formatNumber } = useNumberFormat()

  function groupTitle(group: { name: string | null; members: readonly { name: string }[] }): string {
    if (group.name !== null) return group.name
    const names = group.members.map((member) => member.name)
    if (names.length <= MAX_NAMES) return new Intl.ListFormat(locale.value, { type: 'conjunction' }).format(names)
    const named = names.slice(0, MAX_NAMES - 1)
    return t('group.titleMore', { names: named.join(', '), count: formatNumber(names.length - named.length) })
  }

  return { groupTitle }
}
