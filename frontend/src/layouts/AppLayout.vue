<script setup lang="ts">
/**
 * Frame of every page after the login. The navigation style (top bar or dashboard with a sidebar) is not
 * decided yet; switching it only touches this file.
 */
import { BContainer, BDropdownItemButton, BNavbar, BNavbarBrand, BNavbarNav, BNavItemDropdown } from 'bootstrap-vue-next'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'

import ColorModeSwitcher from '@/components/ColorModeSwitcher.vue'
import LanguageSwitcher from '@/components/LanguageSwitcher.vue'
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
  <BNavbar class="bg-body-tertiary mb-4">
    <BContainer>
      <BNavbarBrand :to="{ name: 'home' }">{{ t('app.title') }}</BNavbarBrand>
      <BNavbarNav class="ms-auto">
        <LanguageSwitcher />
        <ColorModeSwitcher />
        <BNavItemDropdown v-if="auth.user" :text="auth.user.username" placement="bottom-end">
          <BDropdownItemButton @click="logout">{{ t('auth.logout') }}</BDropdownItemButton>
        </BNavItemDropdown>
      </BNavbarNav>
    </BContainer>
  </BNavbar>
  <BContainer>
    <slot />
  </BContainer>
</template>
