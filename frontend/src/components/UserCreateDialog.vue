<script setup lang="ts">
/** Adding a web user with a start password the creator makes up (T14). The rules are checked here first. */
import { BAlert, BModal } from 'bootstrap-vue-next'
import { computed, nextTick, ref, useId, useTemplateRef, watch } from 'vue'

import { PASSWORD_MAX, PASSWORD_MIN, passwordProblem, USERNAME_MAX, USERNAME_MIN, usernameProblem } from '@/accountRules'
import { ApiError } from '@/api/client'
import { errorMessage } from '@/api/errorMessage'
import type { Role } from '@/api/types'
import { createUser } from '@/api/userAdmin'
import StartPasswordField from '@/components/StartPasswordField.vue'
import UserRoleChecks from '@/components/UserRoleChecks.vue'
import { useUserChange } from '@/composables/useUserChange'
import { useI18n } from '@/i18n'
import { refusedField } from '@/userList'

const { grantableRoles } = defineProps<{ grantableRoles: readonly Role[] }>()
const open = defineModel<boolean>({ required: true })
const emit = defineEmits<{ done: [message: string] }>()

const { t } = useI18n()
const id = useId()
const usernameInput = useTemplateRef<HTMLInputElement>('usernameInput')
const passwordField = useTemplateRef<InstanceType<typeof StartPasswordField>>('passwordField')

const username = ref('')
const password = ref('')
const roles = ref<Role[]>([])
const usernameError = ref<string | null>(null)
const passwordError = ref<string | null>(null)
const { busy, error, send } = useUserChange(
  open,
  (message) => emit('done', message),
  () => {
    username.value = password.value = ''
    roles.value = []
    usernameError.value = passwordError.value = null
  },
)

const FIELDS = ['username', 'password'] as const
const generalError = computed(() => (error.value === null || refusedField(error.value, FIELDS) ? null : errorMessage(error.value)))

watch(error, (refused) => {
  const field = refusedField(refused, FIELDS)
  if (field === 'username') {
    usernameError.value = t(refused instanceof ApiError && refused.code === 'name_taken' ? 'settings.account.username.taken' : 'admin.dialogs.usernameRefused')
  }
  if (field === 'password') passwordError.value = t('admin.dialogs.passwordRefused')
  void focusFirstError()
})

async function focusFirstError(): Promise<void> {
  await nextTick()
  if (usernameError.value) usernameInput.value?.focus()
  else if (passwordError.value) passwordField.value?.focus()
}

async function confirm(): Promise<void> {
  const name = username.value.trim()
  const nameIssue = usernameProblem(name)
  usernameError.value = nameIssue && t(`settings.account.username.${nameIssue}`, { min: USERNAME_MIN, max: USERNAME_MAX })
  const passwordIssue = passwordProblem(password.value)
  passwordError.value = passwordIssue && t(`admin.dialogs.startPasswordLength.${passwordIssue}`, { min: PASSWORD_MIN, max: PASSWORD_MAX })
  if (usernameError.value || passwordError.value) {
    await focusFirstError()
    return
  }
  await send(() => createUser(name, password.value, roles.value), () => t('admin.users.done.created', { name }))
}
</script>

<template>
  <BModal
    v-model="open"
    :title="t('admin.dialogs.create.title')"
    title-tag="h2"
    title-class="h5"
    :ok-title="t('admin.dialogs.create.confirm')"
    :cancel-title="t('common.cancel')"
    cancel-variant="outline-secondary"
    :header-close-label="t('common.close')"
    button-size="sm"
    :busy="busy"
    :no-close-on-backdrop="busy"
    :no-close-on-esc="busy"
    :focus="`#${id}-username`"
    lazy
    unmount-lazy
    @ok.prevent="confirm"
  >
    <form novalidate @submit.prevent="confirm">
      <div class="mb-3">
        <label class="form-label small mb-1" :for="`${id}-username`">{{ t('admin.dialogs.username') }}</label>
        <input
          :id="`${id}-username`"
          ref="usernameInput"
          v-model="username"
          type="text"
          class="form-control"
          :class="{ 'is-invalid': usernameError !== null }"
          :aria-invalid="usernameError !== null"
          :aria-describedby="usernameError === null ? `${id}-username-help` : `${id}-username-error ${id}-username-help`"
          autocomplete="off"
          spellcheck="false"
          @input="usernameError = null"
        />
        <div :id="`${id}-username-error`" class="invalid-feedback" role="alert">{{ usernameError }}</div>
        <div :id="`${id}-username-help`" class="form-text">{{ t('admin.dialogs.usernameHelp', { min: USERNAME_MIN, max: USERNAME_MAX }) }}</div>
      </div>
      <StartPasswordField
        :id="`${id}-password`"
        ref="passwordField"
        v-model="password"
        :label="t('admin.dialogs.startPassword')"
        :error="passwordError"
        @edited="passwordError = null"
      />
      <UserRoleChecks v-if="grantableRoles.length" :id="`${id}-roles`" v-model="roles" :roles="grantableRoles" class="mt-3" />
      <!-- With two fields, Enter only submits a form that has a submit button -->
      <button type="submit" class="visually-hidden" tabindex="-1" aria-hidden="true"></button>
    </form>
    <BAlert :model-value="generalError !== null" variant="danger" class="py-2 small mt-3 mb-0" role="alert">{{ generalError }}</BAlert>
  </BModal>
</template>
