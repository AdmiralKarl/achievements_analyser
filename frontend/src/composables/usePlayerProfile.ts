import { inject, provide, ref, watch, type InjectionKey, type Ref, type ShallowRef } from 'vue'

import type { AccountGame, AccountInfo, AccountOverview } from '@/api/types'
import { useAnswer } from '@/composables/useAnswer'
import { languageOf, useI18n } from '@/i18n'

/** The account's games (GET /api/accounts/<id>/games) in the chosen language, loaded once for all sub-pages */
export interface ProfileGames {
  data: Readonly<ShallowRef<AccountGame[] | null>>
  error: Readonly<Ref<string | null>>
}

/** What the profile page (PlayerProfileView) has loaded, for its sub-pages; null while loading or after an error */
export interface PlayerProfile {
  account: Ref<AccountInfo | null>
  overview: Ref<AccountOverview | null>
  /** Loading failed; the profile page shows the message, the sub-pages stop waiting */
  failed: Readonly<Ref<boolean>>
  /** Loaded only once a sub-page asks, then kept while the profile stays open */
  games: () => ProfileGames
}

const KEY: InjectionKey<PlayerProfile> = Symbol('playerProfile')

export function providePlayerProfile(profile: PlayerProfile): void {
  provide(KEY, profile)
}

/** In a sub-page of /players/:id. The sub-pages are only reachable below the profile page, which provides it. */
export function usePlayerProfile(): PlayerProfile {
  const profile = inject(KEY)
  if (profile === undefined) {
    throw new Error('usePlayerProfile() outside of PlayerProfileView')
  }
  return profile
}

/**
 * For the profile page: the games of the account at `accountPath` (/api/accounts/<id>), asked for only once a
 * sub-page calls the returned function, and once per account and language however many sub-pages do.
 */
export function useProfileGames(accountPath: () => string): () => ProfileGames {
  const { locale } = useI18n()
  const wanted = ref(false)
  const { data, error } = useAnswer<AccountGame[]>(() =>
    wanted.value ? `${accountPath()}/games?lang=${encodeURIComponent(languageOf(locale.value))}` : null,
  )
  // Another account: nothing of the last one stays
  watch(accountPath, () => (data.value = null))
  return () => {
    wanted.value = true
    return { data, error }
  }
}
