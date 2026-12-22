import type { QueueSync } from '@/api/types'
import { useI18n } from '@/i18n'
import { syncName } from '@/queueSync'

/** What a sync is about, always with a text: its name, else the app id or "Import of all games" */
export function useSyncName(): (sync: QueueSync) => string {
  const { t } = useI18n()
  return (sync) => (sync.kind === 'all_games' ? t('queue.allGames.name') : (syncName(sync) ?? t('queue.app', { appId: sync.app_id ?? '?' })))
}
