<script setup lang="ts">
/**
 * Adding a Steam account (T15): its first sync is queued at once, without a preview. A profile Steam does not know
 * fails as that sync, with its reason.
 */
import { BAlert, BModal } from 'bootstrap-vue-next'
import { computed, nextTick, ref, useId, useTemplateRef, watch } from 'vue'
import { RouterLink } from 'vue-router'

import { ACCOUNT_NAME_MAX, accountNameProblem, isSteamProfile } from '@/accountRules'
import { ApiError } from '@/api/client'
import { errorMessage } from '@/api/errorMessage'
import { addAccount } from '@/api/queue'
import { useI18n } from '@/i18n'

const open = defineModel<boolean>({ required: true })
const emit = defineEmits<{ done: [message: string] }>()

const { t } = useI18n()
const id = useId()
const profileInput = useTemplateRef<HTMLInputElement>('profileInput')
const nameInput = useTemplateRef<HTMLInputElement>('nameInput')

const profile = ref('')
const name = ref('')
const profileError = ref<string | null>(null)
const nameError = ref<string | null>(null)
const generalError = ref<string | null>(null)
const busy = ref(false)
/** Name of the account the profile belongs to, once the server said it is known */
const knownName = ref<string | null>(null)

watch(
  open,
  (isOpen) => {
    if (!isOpen) return
    profile.value = name.value = ''
    profileError.value = nameError.value = generalError.value = knownName.value = null
  },
  { immediate: true },
)

async function focusFirstError(): Promise<void> {
  await nextTick()
  if (profileError.value) profileInput.value?.focus()
  else if (nameError.value) nameInput.value?.focus()
}

/** The server's refusal at its field; anything else above the buttons */
function showRefusal(caught: unknown): void {
  const parameter = caught instanceof ApiError && caught.code === 'invalid_parameter' ? caught.details.parameter : undefined
  if (caught instanceof ApiError && caught.code === 'account_known') {
    profileError.value = errorMessage(caught)
    knownName.value = caught.details.name ?? null
  }
  else if (parameter === 'profile') profileError.value = t('queue.addDialog.profileInvalid')
  else if (parameter === 'name') nameError.value = t('queue.addDialog.nameInvalid', { max: ACCOUNT_NAME_MAX })
  else generalError.value = errorMessage(caught)
}

async function confirm(): Promise<void> {
  if (busy.value) return
  const problem = accountNameProblem(name.value)
  profileError.value = isSteamProfile(profile.value) ? null : t('queue.addDialog.profileInvalid')
  nameError.value = problem && t(`queue.addDialog.name.${problem}`, { max: ACCOUNT_NAME_MAX })
  generalError.value = null
  if (profileError.value || nameError.value) {
    await focusFirstError()
    return
  }
  const shown = name.value.trim()
  busy.value = true
  try {
    const queued = await addAccount(profile.value.trim(), shown)
    open.value = false
    emit('done', t(queued.sent ? 'queue.addDialog.done' : 'queue.syncs.queuedLater', { name: shown }))
  } catch (caught) {
    showRefusal(caught)
    await focusFirstError()
  } finally {
    busy.value = false
  }
}

const describedBy = (field: string, error: string | null) => (error === null ? `${id}-${field}-help` : `${id}-${field}-error ${id}-${field}-help`)
const profileDescribedBy = computed(() => describedBy('profile', profileError.value))
const nameDescribedBy = computed(() => describedBy('name', nameError.value))
</script>

<template>
  <BModal
    v-model="open"
    :title="t('queue.addDialog.title')"
    title-tag="h2"
    title-class="h5"
    :ok-title="t('queue.addDialog.confirm')"
    :cancel-title="t('common.cancel')"
    cancel-variant="outline-secondary"
    :header-close-label="t('common.close')"
    button-size="sm"
    :busy="busy"
    :no-close-on-backdrop="busy"
    :no-close-on-esc="busy"
    :focus="`#${id}-profile`"
    lazy
    unmount-lazy
    @ok.prevent="confirm"
  >
    <form novalidate @submit.prevent="confirm">
      <div class="mb-3">
        <label class="form-label small mb-1" :for="`${id}-profile`">{{ t('queue.addDialog.profile') }}</label>
        <input
          :id="`${id}-profile`"
          ref="profileInput"
          v-model="profile"
          type="text"
          class="form-control"
          :class="{ 'is-invalid': profileError !== null }"
          :aria-invalid="profileError !== null"
          :aria-describedby="profileDescribedBy"
          :placeholder="t('queue.addDialog.profilePlaceholder')"
          autocomplete="off"
          spellcheck="false"
          @input="profileError = knownName = null"
        />
        <div :id="`${id}-profile-error`" class="invalid-feedback" role="alert">
          {{ profileError }}
          <RouterLink v-if="knownName" :to="{ name: 'queue-players', query: { q: knownName } }" @click="open = false">{{ t('queue.addDialog.toPlayers') }}</RouterLink>
        </div>
        <div :id="`${id}-profile-help`" class="form-text">{{ t('queue.addDialog.profileHelp') }}</div>
      </div>
      <div class="mb-1">
        <label class="form-label small mb-1" :for="`${id}-name`">{{ t('queue.addDialog.nameLabel') }}</label>
        <input
          :id="`${id}-name`"
          ref="nameInput"
          v-model="name"
          type="text"
          class="form-control"
          :class="{ 'is-invalid': nameError !== null }"
          :aria-invalid="nameError !== null"
          :aria-describedby="nameDescribedBy"
          autocomplete="off"
          @input="nameError = null"
        />
        <div :id="`${id}-name-error`" class="invalid-feedback" role="alert">{{ nameError }}</div>
        <div :id="`${id}-name-help`" class="form-text">{{ t('queue.addDialog.nameHelp', { max: ACCOUNT_NAME_MAX }) }}</div>
      </div>
      <!-- With two fields, Enter only submits a form that has a submit button -->
      <button type="submit" class="visually-hidden" tabindex="-1" aria-hidden="true"></button>
    </form>
    <div class="alert alert-secondary small mt-3 mb-0">
      <i class="bi bi-info-circle me-1" aria-hidden="true"></i>{{ t('queue.addDialog.noPreview') }}
    </div>
    <BAlert :model-value="generalError !== null" variant="danger" class="py-2 small mt-3 mb-0" role="alert">{{ generalError }}</BAlert>
  </BModal>
</template>
