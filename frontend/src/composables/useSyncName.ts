import type { QueueSync } from '@/api/types'
import { useI18n } from '@/i18n'
import { syncName, untargetedTexts } from '@/queueSync'

/** What a sync is about, always with a text: its name, else the app id or a text for its kind */
export function useSyncName(): (sync: QueueSync) => string {
  const { t } = useI18n()
  return (sync) => {
    const texts = untargetedTexts(sync)
    return texts ? t(`queue.${texts}.name`) : (syncName(sync) ?? t('queue.app', { appId: sync.app_id ?? '?' }))
  }
}
