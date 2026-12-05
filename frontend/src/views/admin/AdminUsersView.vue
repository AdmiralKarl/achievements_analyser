<script setup lang="ts">
/**
 * The web users (T14, variant A of PLAN_frontend/prototyp_T14.html). The server says whom the logged-in user may
 * manage (not_manageable); the page does not repeat the rule. Search and filter live in the URL.
 */
import { BAlert, BBadge, BSpinner } from 'bootstrap-vue-next'
import { computed } from 'vue'

import type { ManagedUser, UserList } from '@/api/types'
import FilterPills from '@/components/FilterPills.vue'
import FuzzySearchInput from '@/components/FuzzySearchInput.vue'
import HighlightedText from '@/components/HighlightedText.vue'
import UserStatus from '@/components/UserStatus.vue'
import { useAnswer } from '@/composables/useAnswer'
import { useDateFormat } from '@/composables/useDateFormat'
import { useFuzzySearch } from '@/composables/useFuzzySearch'
import { useQueryParams } from '@/composables/useQueryParams'
import { useUrlSearch } from '@/composables/useUrlSearch'
import { useI18n } from '@/i18n'
import { useAuthStore } from '@/stores/auth'
import { searchable, USER_FILTER_KEYS, USER_FILTERS } from '@/userList'

const { t } = useI18n()
const { formatDate } = useDateFormat()
const auth = useAuthStore()
const params = useQueryParams()

const { data, error } = useAnswer<UserList>('/api/admin/users')
const users = computed(() => (data.value?.users ?? []).map(searchable))

const filter = computed({
  get: () => params.getChoice('filter', { choices: USER_FILTER_KEYS, fallback: 'all' }),
  set: (value) => { params.set({ filter: value === 'all' ? undefined : value }) },
})
const filterOptions = computed(() =>
  USER_FILTER_KEYS.map((key) => ({
    key,
    label: t(`admin.users.filters.${key}`),
    count: (data.value?.users ?? []).filter(USER_FILTERS[key]).length,
  })),
)

const query = useUrlSearch()
const { hits, hitOf } = useFuzzySearch(users, ['username', 'accountNames'], query)

// Searching: best hits first, else by name as the server sorts
const rows = computed(() => (hits.value?.map((hit) => hit.item) ?? users.value).filter((entry) => USER_FILTERS[filter.value](entry.user)))

const isMe = (user: ManagedUser) => user.username === auth.user?.username
</script>

<template>
  <BAlert :model-value="error !== null" variant="danger">{{ error }}</BAlert>
  <div v-if="data === null && error === null" class="text-center py-4">
    <BSpinner :label="t('common.loading')" />
  </div>

  <template v-if="data">
    <div class="d-flex flex-wrap align-items-center gap-2 mb-3">
      <div class="search">
        <FuzzySearchInput v-model="query" :placeholder="t('admin.users.search')" />
      </div>
      <FilterPills v-model="filter" :options="filterOptions" :label="t('admin.users.filters.label')" />
    </div>

    <div v-if="rows.length === 0" class="card">
      <div class="card-body text-center text-body-secondary py-4">{{ t('admin.users.empty') }}</div>
    </div>
    <div v-else class="table-responsive">
      <table class="table table-hover align-middle users">
        <thead>
          <tr>
            <th>{{ t('admin.users.columns.name') }}</th>
            <th>{{ t('admin.users.columns.role') }}</th>
            <th class="d-none d-sm-table-cell">{{ t('admin.users.columns.status') }}</th>
            <th class="d-none d-md-table-cell">{{ t('admin.users.columns.accounts') }}</th>
            <th class="d-none d-md-table-cell">{{ t('admin.users.columns.created') }}</th>
            <th><span class="visually-hidden">{{ t('admin.users.columns.actions') }}</span></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="entry in rows" :key="entry.user.user_id" :class="{ off: !entry.user.active }">
            <td>
              <HighlightedText class="fw-semibold" :text="entry.username" :ranges="hitOf.get(entry)?.matches.username" />
              <BBadge v-if="isMe(entry.user)" variant="light" class="border ms-1">{{ t('admin.users.you') }}</BBadge>
              <div class="d-sm-none small"><UserStatus :user="entry.user" /></div>
            </td>
            <td>
              <template v-if="entry.user.roles.length">
                <BBadge v-for="role in entry.user.roles" :key="role" :variant="role === 'admin' ? 'danger' : 'primary'" class="me-1">
                  {{ t(`admin.users.roles.${role}`) }}
                </BBadge>
              </template>
              <span v-else class="text-body-secondary">–</span>
            </td>
            <td class="d-none d-sm-table-cell"><UserStatus :user="entry.user" /></td>
            <td class="d-none d-md-table-cell small">
              <HighlightedText v-if="entry.accountNames" :text="entry.accountNames" :ranges="hitOf.get(entry)?.matches.accountNames" />
              <span v-else class="text-body-secondary">–</span>
            </td>
            <td class="d-none d-md-table-cell small num">{{ formatDate(entry.user.created_at) }}</td>
            <td class="actions">
              <span
                v-if="entry.user.not_manageable"
                class="text-body-secondary px-2"
                role="img"
                :title="t(`admin.users.notManageable.${entry.user.not_manageable}`)"
                :aria-label="t(`admin.users.notManageable.${entry.user.not_manageable}`)"
              >
                <i class="bi bi-lock" aria-hidden="true"></i>
              </span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </template>
</template>

<style scoped>
.search {
  flex: 1 1 16rem;
  max-width: 24rem;
}

.users tr.off td:not(.actions) {
  opacity: 0.6;
}

.users .actions {
  width: 1%;
  white-space: nowrap;
  text-align: right;
}

.num {
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
</style>
