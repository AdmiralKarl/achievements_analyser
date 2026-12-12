<script setup lang="ts">
/**
 * Change username and password, with Flask-Security's endpoints (web/security.py). The rules are checked here
 * first, so the user gets a text in their language; what only the server knows (name taken, wrong current
 * password) comes back as field_errors, whose texts are English only: the field decides which text is shown.
 * Changing the username needs the password entered within the last 10 minutes: otherwise it is asked for when saving
 * (stores/reauth.ts), and the change is sent once more.
 */
import { BAlert, BButton, BCard, BFormGroup, BFormInput } from 'bootstrap-vue-next'
import { computed, nextTick, ref } from 'vue'

import { PASSWORD_MIN, passwordTooShort, USERNAME_MAX, USERNAME_MIN, usernameProblem } from '@/accountRules'
import { ApiError } from '@/api/client'
import { errorMessage } from '@/api/errorMessage'
import { useI18n } from '@/i18n'
import { useAuthStore } from '@/stores/auth'
import { useReauthStore } from '@/stores/reauth'

const { t } = useI18n()
const auth = useAuthStore()
const reauth = useReauthStore()

/** Text of a Flask-Security field error by field, or the general message of the error */
function fieldMessages(error: unknown, texts: Record<string, string>): { fields: Record<string, string>; general: string | null } {
  if (error instanceof ApiError && error.status === 400) {
    const fields = Object.fromEntries(Object.entries(texts).filter(([field]) => Object.hasOwn(error.fieldErrors, field)))
    if (Object.keys(fields).length > 0) return { fields, general: null }
  }
  return { fields: {}, general: errorMessage(error) }
}

/** After a failed submit the first field with an error gets the focus, so a screen reader reads its message */
async function focusFirstError(fields: [id: string, error: string | null | undefined][]): Promise<void> {
  await nextTick()
  const first = fields.find(([, error]) => error)
  if (first) document.getElementById(first[0])?.focus()
}

// ---------- Username ----------
const username = ref(auth.user?.username ?? '')
const usernameBusy = ref(false)
const usernameTouched = ref(false)
const usernameServerError = ref<string | null>(null)
const usernameGeneralError = ref<string | null>(null)
const usernameSaved = ref(false)

const usernameRuleError = computed(() => {
  const problem = usernameProblem(username.value.trim())
  return problem && t(`settings.account.username.${problem}`, { min: USERNAME_MIN, max: USERNAME_MAX })
})
const usernameUnchanged = computed(() => username.value.trim() === auth.user?.username)
const usernameError = computed(() => usernameServerError.value ?? (usernameTouched.value ? usernameRuleError.value : null))

async function saveUsername(): Promise<void> {
  usernameTouched.value = true
  usernameSaved.value = false
  usernameServerError.value = null
  usernameGeneralError.value = null
  if (usernameUnchanged.value) return
  if (usernameRuleError.value !== null) {
    await focusUsernameError()
    return
  }
  usernameBusy.value = true
  try {
    const name = username.value.trim()
    await reauth.withFreshLogin(() => auth.changeUsername(name))
    username.value = auth.user?.username ?? username.value
    usernameTouched.value = false
    usernameSaved.value = true
  } catch (caught) {
    // The rules above passed, so a refused name is taken (also in another spelling of upper and lower case).
    // 409: another user took it after the server checked it.
    if (caught instanceof ApiError && caught.code === 'name_taken') {
      usernameServerError.value = t('settings.account.username.taken')
      await focusUsernameError()
      return
    }
    const { fields, general } = fieldMessages(caught, { username: t('settings.account.username.taken') })
    usernameServerError.value = fields.username ?? null
    usernameGeneralError.value = general
    await focusUsernameError()
  } finally {
    usernameBusy.value = false
  }
}

const focusUsernameError = () => focusFirstError([['settings-username', usernameError.value]])

function onUsernameInput(): void {
  usernameServerError.value = null
  usernameSaved.value = false
}

// ---------- Password ----------
const currentPassword = ref('')
const newPassword = ref('')
const newPasswordConfirm = ref('')
const passwordBusy = ref(false)
const passwordTouched = ref(false)
const passwordServerErrors = ref<Record<string, string>>({})
const passwordGeneralError = ref<string | null>(null)
const passwordSaved = ref(false)

const passwordRuleErrors = computed<Record<string, string>>(() => {
  const errors: Record<string, string> = {}
  if (currentPassword.value === '') errors.password = t('settings.account.password.currentMissing')
  if (passwordTooShort(newPassword.value)) {
    errors.new_password = t('settings.account.password.length', { min: PASSWORD_MIN })
  } else if (newPassword.value === currentPassword.value) {
    errors.new_password = t('settings.account.password.same')
  }
  if (newPasswordConfirm.value !== newPassword.value) errors.new_password_confirm = t('settings.account.password.mismatch')
  return errors
})
const passwordErrors = computed<Record<string, string>>(() => ({
  ...(passwordTouched.value ? passwordRuleErrors.value : {}),
  ...passwordServerErrors.value,
}))

async function savePassword(): Promise<void> {
  passwordTouched.value = true
  passwordSaved.value = false
  passwordServerErrors.value = {}
  passwordGeneralError.value = null
  if (Object.keys(passwordRuleErrors.value).length > 0) {
    await focusPasswordError()
    return
  }
  passwordBusy.value = true
  try {
    await auth.changePassword(currentPassword.value, newPassword.value, newPasswordConfirm.value)
    currentPassword.value = newPassword.value = newPasswordConfirm.value = ''
    passwordTouched.value = false
    passwordSaved.value = true
  } catch (caught) {
    const { fields, general } = fieldMessages(caught, {
      password: t('settings.account.password.wrong'),
      new_password: t('settings.account.password.refused'),
      new_password_confirm: t('settings.account.password.mismatch'),
    })
    passwordServerErrors.value = fields
    passwordGeneralError.value = general
    currentPassword.value = ''
    await focusPasswordError()
  } finally {
    passwordBusy.value = false
  }
}

const focusPasswordError = () =>
  focusFirstError([
    ['settings-password', passwordErrors.value.password],
    ['settings-new-password', passwordErrors.value.new_password],
    ['settings-new-password-confirm', passwordErrors.value.new_password_confirm],
  ])

function onPasswordInput(field: string): void {
  passwordServerErrors.value = Object.fromEntries(Object.entries(passwordServerErrors.value).filter(([name]) => name !== field))
  passwordSaved.value = false
}

/** BFormGroup / BFormInput state: false shows the error, null shows nothing */
const state = (error: string | null | undefined) => (error ? false : null)
</script>

<template>
  <BCard class="settings-card mb-3" header-tag="h2" header-class="h6 mb-0">
    <template #header>
      <i class="bi bi-person-badge me-1" aria-hidden="true"></i>{{ t('settings.account.username.title') }}
    </template>
    <form novalidate @submit.prevent="saveUsername">
      <BFormGroup
        :label="t('settings.account.username.new')"
        label-for="settings-username"
        label-class="small"
        :description="t('settings.account.username.help', { min: USERNAME_MIN, max: USERNAME_MAX })"
        :invalid-feedback="usernameError ?? undefined"
        :state="state(usernameError)"
        class="mb-3"
      >
        <template #default="{ ariaDescribedby }">
          <BFormInput
            id="settings-username"
            v-model="username"
            :aria-describedby="ariaDescribedby ?? undefined"
            size="sm"
            autocomplete="username"
            autocapitalize="none"
            spellcheck="false"
            :state="state(usernameError)"
            @input="onUsernameInput"
          />
        </template>
      </BFormGroup>
      <BAlert :model-value="usernameGeneralError !== null" variant="danger" class="py-2 small" role="alert">{{ usernameGeneralError }}</BAlert>
      <div class="d-flex align-items-center gap-3">
        <BButton type="submit" size="sm" variant="primary" class="text-nowrap" :disabled="usernameBusy || usernameUnchanged">
          {{ t('settings.account.save') }}
        </BButton>
        <span v-if="usernameSaved" class="small text-success" role="status">
          <i class="bi bi-check2 me-1" aria-hidden="true"></i>{{ t('settings.account.username.saved') }}
        </span>
      </div>
    </form>
  </BCard>

  <BCard class="settings-card mb-3" header-tag="h2" header-class="h6 mb-0">
    <template #header><i class="bi bi-key me-1" aria-hidden="true"></i>{{ t('settings.account.password.title') }}</template>
    <form novalidate @submit.prevent="savePassword">
      <!-- For password managers: which account the new password belongs to -->
      <input type="text" class="d-none" autocomplete="username" :value="auth.user?.username" readonly tabindex="-1" aria-hidden="true" />
      <BFormGroup
        :label="t('settings.account.password.current')"
        label-for="settings-password"
        label-class="small"
        :invalid-feedback="passwordErrors.password"
        :state="state(passwordErrors.password)"
        class="mb-2"
      >
        <template #default="{ ariaDescribedby }">
          <BFormInput
            id="settings-password"
            v-model="currentPassword"
            :aria-describedby="ariaDescribedby ?? undefined"
            type="password"
            size="sm"
            autocomplete="current-password"
            :state="state(passwordErrors.password)"
            @input="onPasswordInput('password')"
          />
        </template>
      </BFormGroup>
      <BFormGroup
        :label="t('settings.account.password.new')"
        label-for="settings-new-password"
        label-class="small"
        :description="t('settings.account.password.help', { min: PASSWORD_MIN })"
        :invalid-feedback="passwordErrors.new_password"
        :state="state(passwordErrors.new_password)"
        class="mb-2"
      >
        <template #default="{ ariaDescribedby }">
          <BFormInput
            id="settings-new-password"
            v-model="newPassword"
            :aria-describedby="ariaDescribedby ?? undefined"
            type="password"
            size="sm"
            autocomplete="new-password"
            :state="state(passwordErrors.new_password)"
            @input="onPasswordInput('new_password')"
          />
        </template>
      </BFormGroup>
      <BFormGroup
        :label="t('settings.account.password.confirm')"
        label-for="settings-new-password-confirm"
        label-class="small"
        :invalid-feedback="passwordErrors.new_password_confirm"
        :state="state(passwordErrors.new_password_confirm)"
        class="mb-3"
      >
        <template #default="{ ariaDescribedby }">
          <BFormInput
            id="settings-new-password-confirm"
            v-model="newPasswordConfirm"
            :aria-describedby="ariaDescribedby ?? undefined"
            type="password"
            size="sm"
            autocomplete="new-password"
            :state="state(passwordErrors.new_password_confirm)"
            @input="onPasswordInput('new_password_confirm')"
          />
        </template>
      </BFormGroup>
      <BAlert :model-value="passwordGeneralError !== null" variant="danger" class="py-2 small" role="alert">{{ passwordGeneralError }}</BAlert>
      <div class="d-flex align-items-center gap-3">
        <BButton type="submit" size="sm" variant="primary" class="text-nowrap" :disabled="passwordBusy">{{ t('settings.account.password.submit') }}</BButton>
        <span v-if="passwordSaved" class="small text-success" role="status">
          <i class="bi bi-check2 me-1" aria-hidden="true"></i>{{ t('settings.account.password.saved') }}
        </span>
      </div>
    </form>
  </BCard>
</template>

<style scoped>
.settings-card {
  max-width: 560px;
}
</style>
