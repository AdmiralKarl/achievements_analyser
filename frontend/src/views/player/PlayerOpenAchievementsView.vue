<script setup lang="ts">
/**
 * Sub-page "Open achievements" of a profile (T6): the account's to-do list, the most common achievements first.
 * The list itself is OpenAchievementList, shared with "What am I missing?".
 */
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute } from 'vue-router'

import OpenAchievementList from '@/components/OpenAchievementList.vue'
import { usePlayerProfile } from '@/composables/usePlayerProfile'

const { t } = useI18n()
const route = useRoute()
const { account } = usePlayerProfile()

const accountId = computed(() => Number(route.params.id))
</script>

<template>
  <p v-if="account && !account.is_public" class="text-body-secondary">{{ t('openList.private') }}</p>
  <OpenAchievementList v-else :account-id="accountId" />
</template>
