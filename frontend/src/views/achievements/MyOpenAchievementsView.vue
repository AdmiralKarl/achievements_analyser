<script setup lang="ts">
/**
 * "What am I missing?" on the achievements page (T6): the open achievements of the active linked account (store
 * activeAccount, chosen with the AccountPicker in the page head). Without a linked account: LinkAccountHint.
 */
import { showsAchievements } from '@/accountVisibility'
import LinkAccountHint from '@/components/LinkAccountHint.vue'
import OpenAchievementList from '@/components/OpenAchievementList.vue'
import { useI18n } from '@/i18n'
import { useActiveAccountStore } from '@/stores/activeAccount'

const { t } = useI18n()
const active = useActiveAccountStore()
</script>

<template>
  <LinkAccountHint v-if="!active.account" />
  <!-- The list alone would call it "nothing open" -->
  <p v-else-if="!showsAchievements(active.account)" class="text-body-secondary">{{ t('openList.notShown') }}</p>
  <OpenAchievementList v-else :account-id="active.account.account_id" />
</template>
