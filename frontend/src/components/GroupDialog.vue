<script setup lang="ts">
/**
 * Choosing 2 to 10 players: for a new group, for changing one, or only to compare them (T12). v-model opens it.
 * - A group is saved here; `saved` then has it. `compared` has the chosen account ids, nothing is stored.
 * - Players without visible achievements are grey and cannot be added (useMemberChoice).
 * - Whether a name is free, only the server knows; its answer is shown below the field.
 */
import { BAlert, BModal, BSpinner } from 'bootstrap-vue-next'
import { computed, ref, useId, watch } from 'vue'

import { ApiError, postJson, putJson } from '@/api/client'
import { errorMessage } from '@/api/errorMessage'
import type { AccountInfo, Group } from '@/api/types'
import AccountVisibilityBadge from '@/components/AccountVisibilityBadge.vue'
import FuzzySearchInput from '@/components/FuzzySearchInput.vue'
import HighlightedText from '@/components/HighlightedText.vue'
import PlayerAvatar from '@/components/PlayerAvatar.vue'
import { useAnswer } from '@/composables/useAnswer'
import { useFuzzySearch } from '@/composables/useFuzzySearch'
import { MAX_MEMBERS, useMemberChoice } from '@/composables/useMemberChoice'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useI18n } from '@/i18n'

export type GroupDialogMode = 'new' | 'edit' | 'compare'

const {
  mode,
  group = null,
  members = [],
} = defineProps<{
  mode: GroupDialogMode
  /** The group to change, for mode "edit" */
  group?: Group | null
  /** The account ids chosen when it opens */
  members?: readonly number[]
}>()

const emit = defineEmits<{ saved: [group: Group]; compared: [accountIds: number[]] }>()
const open = defineModel<boolean>({ required: true })

const { t, locale } = useI18n()
const { formatNumber } = useNumberFormat()

// As in GroupService (services/group_service.py)
const MAX_NAME_LENGTH = 50

const id = useId()
const name = ref('')
const query = ref('')
const busy = ref(false)
const nameError = ref<string | null>(null)
const saveError = ref<string | null>(null)

// Asked for anew every time it opens: an account may have become visible
const { data: answer, error: loadError } = useAnswer<AccountInfo[]>(() => (open.value ? '/api/accounts' : null))
const accounts = computed(() => [...(answer.value ?? [])].sort((a, b) => a.name.localeCompare(b.name, locale.value)))
const { hits, hitOf } = useFuzzySearch(accounts, ['name', 'display_name'], query)
const shown = computed(() => hits.value?.map((hit) => hit.item) ?? accounts.value)

const { chosen, full, enough, isChosen, canToggle, start, toggle } = useMemberChoice(accounts)

watch(
  open,
  (isOpen) => {
    if (!isOpen) return
    name.value = mode === 'edit' ? (group?.name ?? '') : ''
    query.value = ''
    nameError.value = saveError.value = null
    start(members, mode !== 'new')
  },
  { immediate: true },
)

const needsName = computed(() => mode !== 'compare')
const complete = computed(() => enough.value && (!needsName.value || name.value.trim() !== ''))

async function confirm(): Promise<void> {
  if (!complete.value || busy.value) return
  const accountIds = chosen.value.map((account) => account.account_id)
  if (mode === 'compare') {
    open.value = false
    emit('compared', accountIds)
    return
  }
  busy.value = true
  nameError.value = saveError.value = null
  try {
    const body = { name: name.value, members: accountIds }
    const saved = mode === 'edit' && group ? await putJson<Group>(`/api/groups/${group.group_id}`, body) : await postJson<Group>('/api/groups', body)
    open.value = false
    emit('saved', saved)
  } catch (caught) {
    if (caught instanceof ApiError && caught.code === 'name_taken') nameError.value = t('groupDialog.nameTaken')
    else saveError.value = errorMessage(caught)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <BModal
    v-model="open"
    :title="t(`groupDialog.${mode}.title`)"
    title-tag="h2"
    title-class="h5"
    :ok-title="t(`groupDialog.${mode}.confirm`)"
    :ok-disabled="!complete"
    :cancel-title="t('common.cancel')"
    cancel-variant="outline-secondary"
    :header-close-label="t('common.close')"
    button-size="sm"
    :busy="busy"
    :no-close-on-backdrop="busy"
    :no-close-on-esc="busy"
    :focus="needsName ? `#${id}-name` : `#${id}-search input`"
    lazy
    unmount-lazy
    @ok.prevent="confirm"
  >
    <form v-if="needsName" class="mb-3" @submit.prevent="confirm">
      <label class="form-label small mb-1" :for="`${id}-name`">{{ t('groupDialog.name') }}</label>
      <input
        :id="`${id}-name`"
        v-model="name"
        type="text"
        class="form-control"
        :class="{ 'is-invalid': nameError !== null }"
        :maxlength="MAX_NAME_LENGTH"
        :aria-describedby="`${id}-name-error`"
        autocomplete="off"
        @input="nameError = null"
      />
      <div :id="`${id}-name-error`" class="invalid-feedback">{{ nameError }}</div>
    </form>

    <div class="d-flex justify-content-between small mb-1">
      <span>{{ t('groupDialog.players') }}</span>
      <span class="text-body-secondary">{{ t('groupDialog.count', { count: formatNumber(chosen.length), max: formatNumber(MAX_MEMBERS) }) }}</span>
    </div>
    <div class="d-flex flex-wrap gap-1 mb-2">
      <span v-for="account in chosen" :key="account.account_id" class="member-chip">
        <PlayerAvatar :name="account.name" :url="account.avatar_url" :size="24" />
        {{ account.name }}
        <button type="button" class="remove" :aria-label="t('groupDialog.remove', { name: account.name })" @click="toggle(account)">
          <i class="bi bi-x" aria-hidden="true"></i>
        </button>
      </span>
      <span v-if="chosen.length === 0" class="small text-body-secondary">{{ t('groupDialog.nobody') }}</span>
    </div>

    <FuzzySearchInput :id="`${id}-search`" v-model="query" :placeholder="t('groupDialog.search')" class="search mb-2" />
    <BAlert :model-value="loadError !== null" variant="danger" class="py-2 small">{{ loadError }}</BAlert>
    <div v-if="answer === null && loadError === null" class="text-center py-3"><BSpinner small :label="t('common.loading')" /></div>
    <div v-else class="pick-list">
      <label v-for="account in shown" :key="account.account_id" class="pick" :class="{ off: !canToggle(account) }">
        <input
          class="form-check-input mt-0 flex-shrink-0"
          type="checkbox"
          :checked="isChosen(account)"
          :disabled="!canToggle(account)"
          @change="toggle(account)"
        />
        <PlayerAvatar :name="account.name" :url="account.avatar_url" :size="24" />
        <span class="names">
          <HighlightedText :text="account.name" :ranges="hitOf.get(account)?.matches.name" />
          <span class="small text-body-secondary ms-2">
            <HighlightedText :text="account.display_name" :ranges="hitOf.get(account)?.matches.display_name" />
          </span>
        </span>
        <AccountVisibilityBadge :account="account" class="ms-auto" />
      </label>
      <p v-if="shown.length === 0" class="small text-body-secondary p-3 mb-0">{{ t('groupDialog.noMatch') }}</p>
    </div>
    <p v-if="full" class="small text-body-secondary mt-2 mb-0">{{ t('groupDialog.full', { max: formatNumber(MAX_MEMBERS) }) }}</p>
    <BAlert :model-value="saveError !== null" variant="danger" class="py-2 small mt-3 mb-0">{{ saveError }}</BAlert>
  </BModal>
</template>

<style scoped>
.member-chip {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  padding: 0.1rem 0.25rem 0.1rem 0.1rem;
  font-size: 0.85rem;
  border: 1px solid var(--bs-border-color);
  border-radius: var(--bs-border-radius-sm);
}

.remove {
  all: unset;
  cursor: pointer;
  line-height: 1;
  border-radius: var(--bs-border-radius-sm);
}

.remove:hover {
  color: var(--bs-danger-text-emphasis);
}

.remove:focus-visible {
  outline: 2px solid var(--bs-link-color);
}

.search {
  max-width: none;
}

.pick-list {
  max-height: 17rem;
  overflow-y: auto;
  border: 1px solid var(--bs-border-color);
  border-radius: var(--bs-border-radius);
}

.pick {
  display: flex;
  align-items: center;
  gap: 0.6rem;
  padding: 0.35rem 0.6rem;
  cursor: pointer;
}

/* Bootstrap's border can hardly be seen on the dark page */
.pick input:not(:checked) {
  border-color: var(--bs-secondary-color);
}

.pick:hover {
  background-color: var(--bs-secondary-bg);
}

.pick.off {
  opacity: 0.5;
  cursor: default;
}

.names {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
