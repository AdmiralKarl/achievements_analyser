<script setup lang="ts">
/** Deleting a user for good, with the groups they made (T14). Deactivating is offered as the usual way. */
import { BAlert, BButton, BModal } from 'bootstrap-vue-next'
import { computed } from 'vue'

import { errorMessage } from '@/api/errorMessage'
import type { ManagedUser } from '@/api/types'
import { deleteUser } from '@/api/userAdmin'
import { useUserChange } from '@/composables/useUserChange'
import { useI18n } from '@/i18n'

const { user } = defineProps<{ user: ManagedUser }>()
const open = defineModel<boolean>({ required: true })
const emit = defineEmits<{ done: [message: string]; deactivateInstead: [] }>()

const { t } = useI18n()
const { busy, error, send } = useUserChange(open, (message) => emit('done', message))
const generalError = computed(() => (error.value === null ? null : errorMessage(error.value)))

async function confirm(): Promise<void> {
  const name = user.username
  await send(() => deleteUser(user.user_id), () => t('admin.users.done.deleted', { name }))
}
</script>

<template>
  <BModal
    v-model="open"
    :title="t('admin.dialogs.delete.title', { name: user.username })"
    title-tag="h2"
    title-class="h5"
    :ok-title="t('admin.dialogs.delete.confirm')"
    ok-variant="danger"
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
    <div v-if="user.groups.length" class="alert alert-warning small mb-3">
      <strong>{{ t('admin.dialogs.delete.groups', { count: user.groups.length }, user.groups.length) }}</strong>
      <ul class="mb-0 mt-1">
        <li v-for="group in user.groups" :key="group.group_id">{{ group.name }}</li>
      </ul>
    </div>
    <p class="small mb-0">
      {{ t('admin.dialogs.delete.text') }}
      <template v-if="user.active">{{ t('admin.dialogs.delete.deactivateHint') }}</template>
    </p>
    <BButton v-if="user.active" variant="link" size="sm" class="px-0 mt-1" :disabled="busy" @click="emit('deactivateInstead')">
      {{ t('admin.dialogs.delete.deactivateInstead') }}
    </BButton>
    <BAlert :model-value="generalError !== null" variant="danger" class="py-2 small mt-3 mb-0" role="alert">{{ generalError }}</BAlert>
  </BModal>
</template>
