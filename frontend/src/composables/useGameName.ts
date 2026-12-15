import { useI18n } from '@/i18n'

interface NamedGame {
  app_id: number
  name: string | null
  name_english: string | null
}

/** What a list calls a game: its name in the chosen language, else the English one, else "App 123" */
export function useGameName() {
  const { t } = useI18n()
  return (game: NamedGame): string => game.name ?? game.name_english ?? t('player.unnamedGame', { appId: game.app_id })
}
