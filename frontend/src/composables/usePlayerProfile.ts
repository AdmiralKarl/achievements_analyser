import { inject, provide, type InjectionKey, type Ref } from 'vue'

import type { AccountDetail, AccountOverview } from '@/api/types'

/** What the profile page (PlayerProfileView) has loaded, for its sub-pages; null while loading or after an error */
export interface PlayerProfile {
  account: Ref<AccountDetail | null>
  overview: Ref<AccountOverview | null>
  /** Loading failed; the profile page shows the message, the sub-pages stop waiting */
  failed: Readonly<Ref<boolean>>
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
