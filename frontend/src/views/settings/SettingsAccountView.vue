<script setup lang="ts">
/**
 * Change username and password, with Flask-Security's endpoints (web/security.py). The rules are checked here
 * first, so the user gets a text in their language; what only the server knows (name taken, wrong current
 * password) comes back as field_errors, whose texts are English only: the field decides which text is shown.
 *
 * Rules as on the server: usernames 4–32 letters or digits (SECURITY_USERNAME_*), passwords at least
 * 15 characters (SECURITY_PASSWORD_LENGTH_MIN). Changing the username needs the password entered within the last
 * 10 minutes: otherwise it is asked for when saving (stores/reauth.ts), and the change is sent once more.
 */
import { BAlert, BButton, BCard, BFormGroup, BFormInput } from 'bootstrap-vue-next'
import { computed, ref } from 'vue'

import { ApiError } from '@/api/client'
import { errorMessage } from '@/api/errorMessage'
import { useI18n } from '@/i18n'
import { useAuthStore } from '@/stores/auth'
import { useReauthStore } from '@/stores/reauth'

const USERNAME_MIN = 4
const USERNAME_MAX = 32
const USERNAME_CHARS = /^[\p{L}\p{N}]+$/u
const PASSWORD_MIN = 15

const { t } = useI18n()
const auth = useAuthStore()
const reauth = useReauthStore()

/** Characters as the server counts them, not UTF-16 code units */
const length = (text: string) => Array.from(text).length

/** Text of a Flask-Security field error by field, or the general message of the error */
function fieldMessages(error: unknown, texts: Record<string, string>): { fields: Record<string, string>; general: string | null } {
  if (error instanceof ApiError && error.status === 400) {
    const fields = Object.fromEntries(Object.entries(texts).filter(([field]) => Object.hasOwn(error.fieldErrors, field)))
    if (Object.keys(fields).length > 0) return { fields, general: null }
  }
  return { fields: {}, general: errorMessage(error) }
}

// ---------- Username ----------
const username = ref(auth.user?.username ?? '')
const usernameBusy = ref(false)
const usernameTouched = ref(false)
const usernameServerError = ref<string | null>(null)
const usernameGeneralError = ref<string | null>(null)
const usernameSaved = ref(false)

const usernameRuleError = computed(() => {
  const name = username.value.trim()
  if (length(name) < USERNAME_MIN || length(name) > USERNAME_MAX) {
    return t('settings.account.username.length', { min: USERNAME_MIN, max: USERNAME_MAX })
  }
  if (!USERNAME_CHARS.test(name)) return t('settings.account.username.chars')
  return null
})
const usernameUnchanged = computed(() => username.value.trim() === auth.user?.username)
const usernameError = computed(() => usernameServerError.value ?? (usernameTouched.value ? usernameRuleError.value : null))

async function saveUsername(): Promise<void> {
  usernameTouched.value = true
  usernameSaved.value = false
  usernameServerError.value = null
  usernameGeneralError.value = null
  if (usernameRuleError.value !== null || usernameUnchanged.value) return
  usernameBusy.value = true
  try {
    const name = username.value.trim()
    await reauth.withFreshLogin(() => auth.changeUsername(name))
    username.value = auth.user?.username ?? username.value
    usernameTouched.value = false
    usernameSaved.value = true
  } catch (caught) {
    // The rules above passed, so a refused name is taken (also in another spelling of upper and lower case)
    const { fields, general } = fieldMessages(caught, { username: t('settings.account.username.taken') })
    usernameServerError.value = fields.username ?? null
    usernameGeneralError.value = general
  } finally {
    usernameBusy.value = false
  }
}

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
  if (length(newPassword.value) < PASSWORD_MIN) {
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
  if (Object.keys(passwordRuleErrors.value).length > 0) return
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
  } finally {
    passwordBusy.value = false
  }
}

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
        <BFormInput
          id="settings-username"
          v-model="username"
          size="sm"
          autocomplete="username"
          autocapitalize="none"
          spellcheck="false"
          :state="state(usernameError)"
          @input="onUsernameInput"
        />
      </BFormGroup>
      <BAlert :model-value="usernameGeneralError !== null" variant="danger" class="py-2 small">{{ usernameGeneralError }}</BAlert>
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
        <BFormInput
          id="settings-password"
          v-model="currentPassword"
          type="password"
          size="sm"
          autocomplete="current-password"
          :state="state(passwordErrors.password)"
          @input="onPasswordInput('password')"
        />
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
        <BFormInput
          id="settings-new-password"
          v-model="newPassword"
          type="password"
          size="sm"
          autocomplete="new-password"
          :state="state(passwordErrors.new_password)"
          @input="onPasswordInput('new_password')"
        />
      </BFormGroup>
      <BFormGroup
        :label="t('settings.account.password.confirm')"
        label-for="settings-new-password-confirm"
        label-class="small"
        :invalid-feedback="passwordErrors.new_password_confirm"
        :state="state(passwordErrors.new_password_confirm)"
        class="mb-3"
      >
        <BFormInput
          id="settings-new-password-confirm"
          v-model="newPasswordConfirm"
          type="password"
          size="sm"
          autocomplete="new-password"
          :state="state(passwordErrors.new_password_confirm)"
          @input="onPasswordInput('new_password_confirm')"
        />
      </BFormGroup>
      <BAlert :model-value="passwordGeneralError !== null" variant="danger" class="py-2 small">{{ passwordGeneralError }}</BAlert>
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
