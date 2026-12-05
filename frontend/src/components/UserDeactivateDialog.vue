<script setup lang="ts">
/** Deactivating a user (T14): logged out everywhere and no more logins; accounts and groups stay. */
import { BAlert, BModal } from 'bootstrap-vue-next'
import { computed } from 'vue'

import { errorMessage } from '@/api/errorMessage'
import type { ManagedUser } from '@/api/types'
import { changeUser } from '@/api/userAdmin'
import { useUserChange } from '@/composables/useUserChange'
import { useI18n } from '@/i18n'

const { user } = defineProps<{ user: ManagedUser }>()
const open = defineModel<boolean>({ required: true })
const emit = defineEmits<{ done: [message: string] }>()

const { t } = useI18n()
const { busy, error, send } = useUserChange(open, (message) => emit('done', message))
const generalError = computed(() => (error.value === null ? null : errorMessage(error.value)))

async function confirm(): Promise<void> {
  const name = user.username
  await send(() => changeUser(user.user_id, { active: false }), () => t('admin.users.done.deactivated', { name }))
}
</script>

<template>
  <BModal
    v-model="open"
    :title="t('admin.dialogs.deactivate.title', { name: user.username })"
    title-tag="h2"
    title-class="h5"
    :ok-title="t('admin.dialogs.deactivate.confirm')"
    :cancel-title="t('common.cancel')"
    cancel-variant="outline-secondary"
    :header-close-label="t('common.close')"
    button-size="sm"
    :busy="busy"
    :no-close-on-backdrop="busy"
    :no-close-on-esc="busy"
    lazy
    unmount-lazy
    @ok.prevent="confirm"
  >
    <p class="small mb-0">{{ t('admin.dialogs.deactivate.text', { name: user.username }) }}</p>
    <BAlert :model-value="generalError !== null" variant="danger" class="py-2 small mt-3 mb-0" role="alert">{{ generalError }}</BAlert>
  </BModal>
</template>
