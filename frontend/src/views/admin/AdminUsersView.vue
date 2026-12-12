<script setup lang="ts">
/**
 * The web users (T14, variant A of PLAN_frontend/prototyp_T14.html). The server says whom the logged-in user may
 * manage (not_manageable); the page does not repeat the rule. Search and filter live in the URL.
 * Before a dialog opens the password is asked for if needed (variant A); unlocking and activating have no dialog.
 */
import { BAlert, BBadge, BButton, BDropdown, BDropdownDivider, BDropdownItemButton, BSpinner } from 'bootstrap-vue-next'
import { computed, ref, shallowRef } from 'vue'

import { errorMessage } from '@/api/errorMessage'
import type { ManagedUser, UserList } from '@/api/types'
import { changeUser, unlockUser } from '@/api/userAdmin'
import FilterPills from '@/components/FilterPills.vue'
import FuzzySearchInput from '@/components/FuzzySearchInput.vue'
import HighlightedText from '@/components/HighlightedText.vue'
import UserCreateDialog from '@/components/UserCreateDialog.vue'
import UserDeactivateDialog from '@/components/UserDeactivateDialog.vue'
import UserDeleteDialog from '@/components/UserDeleteDialog.vue'
import UserPasswordDialog from '@/components/UserPasswordDialog.vue'
import UserRoleDialog from '@/components/UserRoleDialog.vue'
import UserStatus from '@/components/UserStatus.vue'
import { useAnswer } from '@/composables/useAnswer'
import { useDateFormat } from '@/composables/useDateFormat'
import { useFuzzySearch } from '@/composables/useFuzzySearch'
import { useQueryParams } from '@/composables/useQueryParams'
import { useUrlSearch } from '@/composables/useUrlSearch'
import { useI18n } from '@/i18n'
import { useAuthStore } from '@/stores/auth'
import { useReauthStore } from '@/stores/reauth'
import { searchable, USER_FILTER_KEYS, USER_FILTERS, userActions, type UserAction } from '@/userList'

const { t } = useI18n()
const { formatDate } = useDateFormat()
const auth = useAuthStore()
const reauth = useReauthStore()
const params = useQueryParams()

const { data, error, reload } = useAnswer<UserList>('/api/admin/users')
const grantableRoles = computed(() => data.value?.grantable_roles ?? [])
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

// --- Changes ---

const ICONS: Record<UserAction, string> = {
  unlock: 'bi-unlock',
  password: 'bi-key',
  role: 'bi-person-badge',
  deactivate: 'bi-person-slash',
  activate: 'bi-person-check',
  delete: 'bi-trash',
}
type DialogKind = 'create' | 'password' | 'role' | 'deactivate' | 'delete'

const dialog = ref<DialogKind | null>(null)
// Stays while the dialog fades out
const dialogUser = shallowRef<ManagedUser | null>(null)
const doneMessage = ref<string | null>(null)
const actionError = ref<string | null>(null)
const busy = ref(false)

const dialogOpen = (kind: DialogKind) =>
  computed({
    get: () => dialog.value === kind,
    set: (open) => {
      if (!open && dialog.value === kind) dialog.value = null
    },
  })
const createOpen = dialogOpen('create')
const passwordOpen = dialogOpen('password')
const roleOpen = dialogOpen('role')
const deactivateOpen = dialogOpen('deactivate')
const deleteOpen = dialogOpen('delete')

function done(message: string): void {
  doneMessage.value = message
  reload()
}

/** Runs a step only once at a time; an error is shown above the list */
async function guarded(step: () => Promise<void>): Promise<void> {
  if (busy.value) return
  busy.value = true
  doneMessage.value = actionError.value = null
  try {
    await step()
  } catch (caught) {
    actionError.value = errorMessage(caught)
  } finally {
    busy.value = false
  }
}

function openDialog(kind: DialogKind, user: ManagedUser | null = null): Promise<void> {
  return guarded(async () => {
    if (!(await reauth.ensureFresh())) return
    dialogUser.value = user
    dialog.value = kind
  })
}

function run(action: UserAction, user: ManagedUser): Promise<void> {
  const name = user.username
  switch (action) {
    case 'unlock':
      return guarded(async () => {
        await reauth.withFreshLogin(() => unlockUser(user.user_id))
        done(t('admin.users.done.unlocked', { name }))
      })
    case 'activate':
      return guarded(async () => {
        await reauth.withFreshLogin(() => changeUser(user.user_id, { active: true }))
        done(t('admin.users.done.activated', { name }))
      })
    default:
      return openDialog(action, user)
  }
}
</script>

<template>
  <BAlert :model-value="error !== null" variant="danger">{{ error }}</BAlert>
  <div v-if="data === null && error === null" class="text-center py-4">
    <BSpinner :label="t('common.loading')" />
  </div>

  <template v-if="data">
    <BAlert :model-value="doneMessage !== null" variant="success" dismissible class="py-2" role="status" @update:model-value="doneMessage = null">
      <i class="bi bi-check-circle me-2" aria-hidden="true"></i>{{ doneMessage }}
    </BAlert>
    <BAlert :model-value="actionError !== null" variant="danger" dismissible class="py-2" @update:model-value="actionError = null">
      {{ actionError }}
    </BAlert>

    <div class="d-flex flex-wrap align-items-center gap-2 mb-3">
      <div class="search">
        <FuzzySearchInput v-model="query" :placeholder="t('admin.users.search')" />
      </div>
      <FilterPills v-model="filter" :options="filterOptions" :label="t('admin.users.filters.label')" />
      <BButton variant="primary" size="sm" class="ms-lg-auto" :disabled="busy" @click="openDialog('create')">
        <i class="bi bi-person-plus me-1" aria-hidden="true"></i>{{ t('admin.users.create') }}
      </BButton>
    </div>

    <div v-if="rows.length === 0" class="card">
      <div class="card-body text-center text-body-secondary py-4">{{ t('admin.users.empty') }}</div>
    </div>
    <div v-else class="table-responsive">
      <table class="table table-hover align-middle users">
        <thead>
          <tr>
            <th>{{ t('admin.users.columns.name') }}</th>
            <th>{{ t('admin.users.columns.roles') }}</th>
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
              <BDropdown
                v-else
                size="sm"
                variant="outline-secondary"
                no-caret
                placement="bottom-end"
                teleport-to="body"
                lazy
                :disabled="busy"
                :toggle-attrs="{ 'aria-label': t('admin.users.actions.label', { name: entry.username }) }"
              >
                <template #button-content><i class="bi bi-three-dots" aria-hidden="true"></i></template>
                <template v-for="action in userActions(entry.user, grantableRoles.length > 0)" :key="action">
                  <BDropdownDivider v-if="action === 'delete'" />
                  <BDropdownItemButton :variant="action === 'delete' ? 'danger' : null" @click="run(action, entry.user)">
                    <i :class="['bi', ICONS[action], 'me-2']" aria-hidden="true"></i>{{ t(`admin.users.actions.${action}`) }}
                  </BDropdownItemButton>
                </template>
              </BDropdown>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </template>

  <UserCreateDialog v-model="createOpen" :grantable-roles="grantableRoles" @done="done" />
  <template v-if="dialogUser">
    <UserPasswordDialog v-model="passwordOpen" :user="dialogUser" @done="done" />
    <UserRoleDialog v-model="roleOpen" :user="dialogUser" :grantable-roles="grantableRoles" @done="done" />
    <UserDeactivateDialog v-model="deactivateOpen" :user="dialogUser" @done="done" />
    <UserDeleteDialog v-model="deleteOpen" :user="dialogUser" @done="done" @deactivate-instead="dialog = 'deactivate'" />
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
