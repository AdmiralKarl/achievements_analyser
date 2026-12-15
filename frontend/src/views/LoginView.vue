<script setup lang="ts">
/** Built after Bootstrap's sign-in example (https://getbootstrap.com/docs/5.3/examples/sign-in/). */
import { BAlert, BNav } from 'bootstrap-vue-next'
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { ApiError } from '@/api/client'
import { errorMessage } from '@/api/errorMessage'
import logo from '@/assets/favicon.svg'
import ColorModeSwitcher from '@/components/ColorModeSwitcher.vue'
import LanguageSwitcher from '@/components/LanguageSwitcher.vue'
import SourceCodeLink from '@/components/SourceCodeLink.vue'
import { useI18n } from '@/i18n'
import { safeNextPath } from '@/router/nextPath'
import { useAuthStore } from '@/stores/auth'

const { t } = useI18n()
const auth = useAuthStore()
const route = useRoute()
const router = useRouter()

const username = ref('')
const password = ref('')
const busy = ref(false)
const error = ref<string | null>(null)

async function submit(): Promise<void> {
  busy.value = true
  error.value = null
  try {
    await auth.login(username.value, password.value)
    await router.replace(safeNextPath(route.query.next))
  } catch (caught) {
    // The server never says why (wrong password, unknown user, locked): one message for all of them
    error.value = caught instanceof ApiError && caught.status === 400 ? t('auth.failed') : errorMessage(caught)
    password.value = ''
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="login-page d-flex align-items-center py-4 bg-body-tertiary">
    <main class="form-signin w-100 m-auto">
      <form @submit.prevent="submit">
        <img class="mb-4" :src="logo" alt="" width="57" height="57" />
        <h1 class="h3 mb-3 fw-normal">{{ t('auth.title') }}</h1>

        <div class="form-floating">
          <input
            id="login-username"
            v-model="username"
            type="text"
            class="form-control"
            :placeholder="t('auth.username')"
            autocomplete="username"
            autocapitalize="none"
            spellcheck="false"
            required
          />
          <label for="login-username">{{ t('auth.username') }}</label>
        </div>
        <div class="form-floating">
          <input
            id="login-password"
            v-model="password"
            type="password"
            class="form-control"
            :placeholder="t('auth.password')"
            autocomplete="current-password"
            required
          />
          <label for="login-password">{{ t('auth.password') }}</label>
        </div>

        <BAlert :model-value="error !== null" variant="danger" class="py-2">
          {{ error }}
        </BAlert>
        <button class="btn btn-primary w-100 py-2" type="submit" :disabled="busy">{{ t('auth.submit') }}</button>
        <!-- Where Bootstrap's example has its copyright line -->
        <p class="mt-5 mb-3 small"><SourceCodeLink /></p>
      </form>
    </main>

    <!-- Like the color mode toggler in Bootstrap's examples: fixed in the bottom right corner -->
    <BNav class="position-fixed bottom-0 end-0 mb-3 me-3">
      <LanguageSwitcher placement="top-end" />
      <ColorModeSwitcher placement="top-end" />
    </BNav>
  </div>
</template>

<style scoped>
/* From the example's sign-in.css; the email field there is our username field */
.login-page {
  min-height: 100vh;
}

.form-signin {
  max-width: 330px;
  padding: 1rem;
}

.form-signin .form-floating:focus-within {
  z-index: 2;
}

.form-signin input[type='text'] {
  margin-bottom: -1px;
  border-bottom-right-radius: 0;
  border-bottom-left-radius: 0;
}

.form-signin input[type='password'] {
  margin-bottom: 10px;
  border-top-left-radius: 0;
  border-top-right-radius: 0;
}
</style>
