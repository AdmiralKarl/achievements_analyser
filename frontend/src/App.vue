<script setup lang="ts">
import { BContainer, BNavbar, BNavbarBrand, BNavbarNav } from 'bootstrap-vue-next'
import { useI18n } from 'vue-i18n'
import { RouterView } from 'vue-router'

import LanguageSwitcher from '@/components/LanguageSwitcher.vue'

const { t } = useI18n()
</script>

<template>
  <BNavbar class="bg-body-tertiary mb-4">
    <BContainer>
      <BNavbarBrand :to="{ name: 'home' }">{{ t('app.title') }}</BNavbarBrand>
      <BNavbarNav class="ms-auto">
        <LanguageSwitcher />
      </BNavbarNav>
    </BContainer>
  </BNavbar>
  <BContainer>
    <RouterView />
  </BContainer>
</template>
