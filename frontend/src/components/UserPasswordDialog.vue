<script setup lang="ts">
/** A new start password for a user who forgot theirs (T14); ends all their sessions and a lock. */
import { BAlert, BModal } from 'bootstrap-vue-next'
import { computed, nextTick, ref, useId, useTemplateRef, watch } from 'vue'

import { PASSWORD_MAX, PASSWORD_MIN, passwordProblem } from '@/accountRules'
import { errorMessage } from '@/api/errorMessage'
import type { ManagedUser } from '@/api/types'
import { setStartPassword } from '@/api/userAdmin'
import StartPasswordField from '@/components/StartPasswordField.vue'
import { useUserChange } from '@/composables/useUserChange'
import { useI18n } from '@/i18n'
import { refusedField } from '@/userList'

const { user } = defineProps<{ user: ManagedUser }>()
const open = defineModel<boolean>({ required: true })
const emit = defineEmits<{ done: [message: string] }>()

const { t } = useI18n()
const id = useId()
const field = useTemplateRef<InstanceType<typeof StartPasswordField>>('field')
const password = ref('')
const fieldError = ref<string | null>(null)
const { busy, error, send } = useUserChange(
  open,
  (message) => emit('done', message),
  () => {
    password.value = ''
    fieldError.value = null
  },
)

const FIELDS = ['password'] as const
const generalError = computed(() => (error.value === null || refusedField(error.value, FIELDS) ? null : errorMessage(error.value)))
watch(error, async (refused) => {
  if (!refusedField(refused, FIELDS)) return
  fieldError.value = t('admin.dialogs.passwordRefused')
  await nextTick()
  field.value?.focus()
})

async function confirm(): Promise<void> {
  const problem = passwordProblem(password.value)
  if (problem) {
    fieldError.value = t(`admin.dialogs.startPasswordLength.${problem}`, { min: PASSWORD_MIN, max: PASSWORD_MAX })
    field.value?.focus()
    return
  }
  const name = user.username
  await send(() => setStartPassword(user.user_id, password.value), () => t('admin.users.done.password', { name }))
}
</script>

<template>
  <BModal
    v-model="open"
    :title="t('admin.dialogs.password.title', { name: user.username })"
    title-tag="h2"
    title-class="h5"
    :ok-title="t('admin.dialogs.password.confirm')"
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
      <p class="small">
        {{ t('admin.dialogs.password.text', { name: user.username }) }}
        <template v-if="user.locked_until">{{ t('admin.dialogs.password.unlocks') }}</template>
      </p>
      <StartPasswordField
        :id="`${id}-password`"
        ref="field"
        v-model="password"
        :label="t('admin.dialogs.newStartPassword')"
        :error="fieldError"
        @edited="fieldError = null"
      />
    </form>
    <BAlert :model-value="generalError !== null" variant="danger" class="py-2 small mb-0" role="alert">{{ generalError }}</BAlert>
  </BModal>
</template>
