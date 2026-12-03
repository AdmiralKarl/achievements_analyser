<script setup lang="ts">
/**
 * "View for …": switches the point of view of a page with a "me" part between the linked accounts
 * (PLAN_frontend/PLAN.md, T4, variant B). Only on such pages, usually in the actions of the PageHeader, and only
 * with at least two linked accounts; with one there is nothing to choose. The choice holds on every such page.
 */
import { BFormSelect } from 'bootstrap-vue-next'
import { computed, useId } from 'vue'

import { useI18n } from '@/i18n'
import { useActiveAccountStore } from '@/stores/activeAccount'
import { useAuthStore } from '@/stores/auth'

const { t } = useI18n()
const auth = useAuthStore()
const active = useActiveAccountStore()
const id = useId()

const options = computed(() =>
  auth.linkedAccounts.map((account) => ({
    value: account.account_id,
    text: account.is_main ? t('accountPicker.main', { name: account.name }) : account.name,
  })),
)

const selected = computed({
  get: () => active.account?.account_id ?? null,
  set: (value: number | null) => {
    if (value !== null) active.choose(value)
  },
})
</script>

<template>
  <div v-if="auth.linkedAccounts.length >= 2" class="d-flex align-items-center gap-2">
    <label :for="id" class="small text-body-secondary text-nowrap">{{ t('accountPicker.label') }}</label>
    <BFormSelect :id="id" v-model="selected" :options="options" size="sm" class="w-auto" />
  </div>
</template>
