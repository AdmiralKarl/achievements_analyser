<script setup lang="ts">
/**
 * Asks for the password again before a sensitive change (stores/reauth.ts). Once in AppLayout, above every other
 * dialog, so the inputs of a dialog below stay as they are while the password is asked for.
 */
import { BAlert, BModal } from 'bootstrap-vue-next'
import { computed, ref, useId, useTemplateRef, watch } from 'vue'

import { ApiError } from '@/api/client'
import { errorMessage } from '@/api/errorMessage'
import { useI18n } from '@/i18n'
import { useAuthStore } from '@/stores/auth'
import { FRESH_MINUTES, useReauthStore } from '@/stores/reauth'

const { t } = useI18n()
const auth = useAuthStore()
const reauth = useReauthStore()

const id = useId()
const input = useTemplateRef<HTMLInputElement>('input')
const password = ref('')
const fieldError = ref<string | null>(null)
const generalError = ref<string | null>(null)
const busy = ref(false)

// Closing it (Escape, ×, Cancel) is cancelling; confirming closes it from the store
const open = computed({
  get: () => reauth.asking,
  set: (value) => {
    if (!value) reauth.cancel()
  },
})

watch(
  () => reauth.asking,
  (asking) => {
    if (!asking) return
    password.value = ''
    fieldError.value = generalError.value = null
  },
)

async function confirm(): Promise<void> {
  if (busy.value) return
  fieldError.value = generalError.value = null
  if (password.value === '') {
    fieldError.value = t('reauth.missing')
    input.value?.focus()
    return
  }
  busy.value = true
  try {
    await reauth.confirm(password.value)
  } catch (caught) {
    // 400: Flask-Security's form refused the password; anything else (429 locked, no connection) as its own message
    if (caught instanceof ApiError && caught.status === 400) fieldError.value = t('reauth.wrong')
    else generalError.value = errorMessage(caught)
    password.value = ''
    input.value?.focus()
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <BModal
    v-model="open"
    :title="t('reauth.title')"
    title-tag="h2"
    title-class="h5"
    :ok-title="t('reauth.confirm')"
    :cancel-title="t('common.cancel')"
    cancel-variant="outline-secondary"
    :header-close-label="t('common.close')"
    button-size="sm"
    :busy="busy"
    :no-close-on-backdrop="busy"
    :no-close-on-esc="busy"
    :focus="`#${id}-password`"
    lazy
    unmount-lazy
    @ok.prevent="confirm"
  >
    <form novalidate @submit.prevent="confirm">
      <p class="small">{{ t('reauth.text', { minutes: FRESH_MINUTES }) }}</p>
      <!-- For password managers: which account the password belongs to -->
      <input type="text" class="d-none" autocomplete="username" :value="auth.user?.username" readonly tabindex="-1" aria-hidden="true" />
      <label class="form-label small mb-1" :for="`${id}-password`">{{ t('reauth.label', { name: auth.user?.username ?? '' }) }}</label>
      <input
        :id="`${id}-password`"
        ref="input"
        v-model="password"
        type="password"
        class="form-control"
        :class="{ 'is-invalid': fieldError !== null }"
        :aria-invalid="fieldError !== null"
        :aria-describedby="fieldError !== null ? `${id}-error` : undefined"
        autocomplete="current-password"
        @input="fieldError = null"
      />
      <div :id="`${id}-error`" class="invalid-feedback" role="alert">{{ fieldError }}</div>
    </form>
    <BAlert :model-value="generalError !== null" variant="danger" class="py-2 small mt-3 mb-0" role="alert">{{ generalError }}</BAlert>
  </BModal>
</template>
