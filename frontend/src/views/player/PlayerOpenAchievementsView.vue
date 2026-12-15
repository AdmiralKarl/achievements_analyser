<script setup lang="ts">
/**
 * Sub-page "Open achievements" of a profile (T6): the account's to-do list, the most common achievements first.
 * The list itself is OpenAchievementList, shared with "What am I missing?".
 */
import { computed } from 'vue'
import { useRoute } from 'vue-router'

import OpenAchievementList from '@/components/OpenAchievementList.vue'
import { usePlayerProfile } from '@/composables/usePlayerProfile'
import { useI18n } from '@/i18n'

const { t } = useI18n()
const route = useRoute()
const { account, games } = usePlayerProfile()
const profileGames = games()

const accountId = computed(() => Number(route.params.id))
</script>

<template>
  <p v-if="account && !account.data_shown" class="text-body-secondary">{{ t('openList.notShown') }}</p>
  <OpenAchievementList v-else :account-id="accountId" :profile-games="profileGames" />
</template>
