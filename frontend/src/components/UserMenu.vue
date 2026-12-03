<script setup lang="ts">
/**
 * The user menu at the right of the navbar, one flat menu (no dropdown inside a dropdown, PLAN_frontend/PLAN.md):
 * "My profile" (only with a main account), "Settings" and sign-out. Language, color mode and the linked accounts
 * are on the settings page (T4); whose view a page shows is switched on the page itself (AccountPicker).
 * "My watchlist" joins with the watchlist, postponed to version 2.0 (PLAN_frontend/PLAN.md, T8).
 */
import { BDropdownDivider, BDropdownItem, BDropdownItemButton, BNavItemDropdown } from 'bootstrap-vue-next'
import { useRouter } from 'vue-router'

import PlayerAvatar from '@/components/PlayerAvatar.vue'
import { useI18n } from '@/i18n'
import { useAuthStore } from '@/stores/auth'

const { t } = useI18n()
const auth = useAuthStore()
const router = useRouter()

async function logout(): Promise<void> {
  await auth.logout()
  await router.push({ name: 'login' })
}
</script>

<template>
  <BNavItemDropdown v-if="auth.user" placement="bottom-end">
    <template #button-content>
      <PlayerAvatar
        v-if="auth.mainAccount"
        :name="auth.mainAccount.name"
        :url="auth.mainAccount.avatar_url"
        :size="22"
        class="me-1"
      />
      <i v-else class="bi bi-person-circle me-1" aria-hidden="true"></i>{{ auth.user.username }}
    </template>
    <template v-if="auth.mainAccount">
      <BDropdownItem :to="{ name: 'player-overview', params: { id: auth.mainAccount.account_id } }">
        <i class="bi bi-person-vcard me-2" aria-hidden="true"></i>{{ t('userMenu.profile') }}
        <span class="small text-body-secondary ms-1">({{ auth.mainAccount.name }})</span>
      </BDropdownItem>
      <BDropdownDivider />
    </template>
    <BDropdownItem :to="{ name: 'settings' }">
      <i class="bi bi-gear me-2" aria-hidden="true"></i>{{ t('settings.title') }}
    </BDropdownItem>
    <BDropdownDivider />
    <BDropdownItemButton @click="logout">
      <i class="bi bi-box-arrow-right me-2" aria-hidden="true"></i>{{ t('auth.logout') }}
    </BDropdownItemButton>
  </BNavItemDropdown>
</template>
