<script setup lang="ts">
/**
 * The player accounts the user linked, and linking more (PLAN_frontend/PLAN.md, T4, variant A): a list of the
 * accounts in the database with a search and "This is me". New accounts are added by an admin (later T15).
 * A link proves nothing and grants no rights; several users may link the same account.
 * The first linked account becomes the main account; unlinking the main account promotes no other one.
 * The search looks for parts of the names and the Steam id for now; the fault-tolerant search follows with T5.
 */
import { BAlert, BButton, BCard, BFormInput, BSpinner } from 'bootstrap-vue-next'
import { computed, onMounted, ref } from 'vue'

import { getJson } from '@/api/client'
import { errorMessage } from '@/api/errorMessage'
import type { AccountListEntry, LinkedAccount } from '@/api/types'
import PlayerAvatar from '@/components/PlayerAvatar.vue'
import { useI18n } from '@/i18n'
import { useAuthStore } from '@/stores/auth'

const { t, locale } = useI18n()
const auth = useAuthStore()

const accounts = ref<AccountListEntry[] | null>(null)
const loadError = ref<string | null>(null)
const actionError = ref<string | null>(null)
/** Id of the account a request is running for; all buttons wait meanwhile */
const busyId = ref<number | null>(null)
const search = ref('')

onMounted(async () => {
  try {
    accounts.value = await getJson<AccountListEntry[]>('/api/accounts')
  } catch (caught) {
    loadError.value = errorMessage(caught)
  }
})

const linkedIds = computed(() => new Set(auth.linkedAccounts.map((account) => account.account_id)))

const candidates = computed(() => {
  const words = search.value.toLocaleLowerCase(locale.value).split(/\s+/).filter(Boolean)
  return (accounts.value ?? [])
    .filter((account) => !linkedIds.value.has(account.account_id))
    .filter((account) => {
      const text = `${account.name} ${account.display_name} ${account.external_id}`.toLocaleLowerCase(locale.value)
      return words.every((word) => text.includes(word))
    })
    .sort((a, b) => a.name.localeCompare(b.name, locale.value))
})

async function run(accountId: number, action: () => Promise<void>): Promise<void> {
  busyId.value = accountId
  actionError.value = null
  try {
    await action()
  } catch (caught) {
    actionError.value = errorMessage(caught)
  } finally {
    busyId.value = null
  }
}

const link = (account: AccountListEntry) => run(account.account_id, () => auth.linkAccount(account.account_id))
const unlink = (account: LinkedAccount) => run(account.account_id, () => auth.unlinkAccount(account.account_id))
const makeMain = (account: LinkedAccount) => run(account.account_id, () => auth.setMainAccount(account.account_id))
</script>

<template>
  <p class="settings-wide text-body-secondary small mb-3">{{ t('settings.linkedAccounts.intro') }}</p>

  <BAlert :model-value="actionError !== null" variant="danger" class="settings-wide py-2 small" dismissible @close="actionError = null">
    {{ actionError }}
  </BAlert>

  <BCard class="settings-wide mb-3" no-body header-tag="h2" header-class="h6 mb-0">
    <template #header><i class="bi bi-link-45deg me-1" aria-hidden="true"></i>{{ t('settings.linkedAccounts.linked') }}</template>
    <div v-if="auth.linkedAccounts.length === 0" class="card-body text-body-secondary small">
      <i class="bi bi-dash-circle me-1" aria-hidden="true"></i>{{ t('settings.linkedAccounts.none') }}
    </div>
    <ul v-else class="list-unstyled mb-0">
      <li v-for="account in auth.linkedAccounts" :key="account.account_id" class="account-row d-flex flex-wrap align-items-center gap-3 px-3 py-2">
        <PlayerAvatar :name="account.name" :url="account.avatar_url" />
        <div class="me-auto">
          <RouterLink :to="{ name: 'player-overview', params: { id: account.account_id } }" class="fw-semibold text-decoration-none">
            {{ account.name }}
          </RouterLink>
          <span v-if="account.is_main" class="badge text-bg-primary ms-1">{{ t('settings.linkedAccounts.main') }}</span>
          <div class="small text-body-secondary">{{ account.display_name }} · {{ account.external_id }}</div>
        </div>
        <BButton v-if="!account.is_main" size="sm" variant="outline-primary" :disabled="busyId !== null" @click="makeMain(account)">
          <i class="bi bi-star me-1" aria-hidden="true"></i>{{ t('settings.linkedAccounts.makeMain') }}
        </BButton>
        <BButton size="sm" variant="outline-danger" :disabled="busyId !== null" @click="unlink(account)">
          <i class="bi bi-x-lg me-1" aria-hidden="true"></i>{{ t('settings.linkedAccounts.unlink') }}
        </BButton>
      </li>
    </ul>
    <div v-if="auth.linkedAccounts.length > 0 && !auth.mainAccount" class="px-3 py-2 small text-warning border-top">
      <i class="bi bi-exclamation-triangle me-1" aria-hidden="true"></i>{{ t('settings.linkedAccounts.noMain') }}
    </div>
  </BCard>

  <BCard class="settings-wide mb-3" header-tag="h2" header-class="h6 mb-0">
    <template #header><i class="bi bi-plus-circle me-1" aria-hidden="true"></i>{{ t('settings.linkedAccounts.linkTitle') }}</template>
    <BAlert :model-value="loadError !== null" variant="danger" class="py-2 small mb-0">{{ loadError }}</BAlert>
    <div v-if="accounts === null && loadError === null" class="text-center py-3">
      <BSpinner small :label="t('common.loading')" />
    </div>
    <template v-if="accounts !== null">
      <BFormInput
        v-model="search"
        type="search"
        size="sm"
        class="mb-2"
        :placeholder="t('settings.linkedAccounts.search')"
        :aria-label="t('settings.linkedAccounts.search')"
      />
      <ul class="search-results list-unstyled border rounded mb-0">
        <li v-for="account in candidates" :key="account.account_id" class="account-row d-flex align-items-center gap-3 px-3 py-2">
          <PlayerAvatar :name="account.name" :url="account.avatar_url" />
          <div class="me-auto">
            <div>{{ account.name }}</div>
            <div class="small text-body-secondary">{{ account.display_name }}</div>
          </div>
          <BButton size="sm" variant="outline-success" :disabled="busyId !== null" @click="link(account)">
            <i class="bi bi-link me-1" aria-hidden="true"></i>{{ t('settings.linkedAccounts.thisIsMe') }}
          </BButton>
        </li>
        <li v-if="candidates.length === 0" class="p-3 small text-body-secondary">
          {{ accounts.length > linkedIds.size ? t('settings.linkedAccounts.noMatch') : t('settings.linkedAccounts.allLinked') }}
        </li>
      </ul>
      <div class="small text-body-secondary mt-2">{{ t('settings.linkedAccounts.missing') }}</div>
    </template>
  </BCard>

  <BAlert :model-value="true" variant="secondary" class="settings-wide small py-2">
    <i class="bi bi-info-circle me-1" aria-hidden="true"></i>{{ t('settings.linkedAccounts.noRights') }}
  </BAlert>
</template>

<style scoped>
.settings-wide {
  max-width: 720px;
}

.account-row {
  border-bottom: 1px solid var(--bs-border-color);
}

.account-row:last-child {
  border-bottom: none;
}

.search-results {
  max-height: 260px;
  overflow-y: auto;
}
</style>
