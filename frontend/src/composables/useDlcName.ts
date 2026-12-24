import type { DatedSet } from '@/api/types'
import { useI18n } from '@/i18n'

export function useDlcName() {
  const { t } = useI18n()
  return (set: DatedSet): string => set.name || t('achievementRow.dlcUnnamed')
}
