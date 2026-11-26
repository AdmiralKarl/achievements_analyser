<script setup lang="ts">
/**
 * The user menu at the right of the navbar: settings of the interface and sign-out, in one flat menu
 * (no dropdown inside a dropdown, PLAN_frontend/PLAN.md). "My profile", "My watchlist" and "My Steam accounts"
 * join it with the "me" perspective (T4) and the watchlist (T8).
 */
import { BDropdownDivider, BDropdownHeader, BDropdownItemButton, BNavItemDropdown } from 'bootstrap-vue-next'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'

import ColorModeItems from '@/components/ColorModeItems.vue'
import LanguageItems from '@/components/LanguageItems.vue'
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
      <i class="bi bi-person-circle me-1" aria-hidden="true"></i>{{ auth.user.username }}
    </template>
    <BDropdownHeader>{{ t('language.label') }}</BDropdownHeader>
    <LanguageItems />
    <BDropdownDivider />
    <BDropdownHeader>{{ t('colorMode.label') }}</BDropdownHeader>
    <ColorModeItems />
    <BDropdownDivider />
    <BDropdownItemButton @click="logout">
      <i class="bi bi-box-arrow-right me-2" aria-hidden="true"></i>{{ t('auth.logout') }}
    </BDropdownItemButton>
  </BNavItemDropdown>
</template>
