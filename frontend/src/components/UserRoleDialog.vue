<script setup lang="ts">
/** Giving a user a role or taking it away (T14); only roles the logged-in user may give are offered. */
import { BAlert, BModal } from 'bootstrap-vue-next'
import { computed, ref, useId, watch } from 'vue'

import { errorMessage } from '@/api/errorMessage'
import type { ManagedUser, Role } from '@/api/types'
import { changeUser } from '@/api/userAdmin'
import UserRoleSelect from '@/components/UserRoleSelect.vue'
import { useUserChange } from '@/composables/useUserChange'
import { useI18n } from '@/i18n'

const { user, grantableRoles } = defineProps<{ user: ManagedUser; grantableRoles: readonly Role[] }>()
const open = defineModel<boolean>({ required: true })
const emit = defineEmits<{ done: [message: string] }>()

const { t } = useI18n()
const id = useId()
const role = ref<Role | null>(null)
const { busy, error, send } = useUserChange(open, (message) => emit('done', message))
const generalError = computed(() => (error.value === null ? null : errorMessage(error.value)))

watch(open, (isOpen) => {
  if (isOpen) role.value = user.roles[0] ?? null
})

async function confirm(): Promise<void> {
  const name = user.username
  const chosen = role.value
  await send(
    () => changeUser(user.user_id, { role: chosen }),
    () => (chosen ? t('admin.users.done.role', { name, role: t(`admin.users.roles.${chosen}`) }) : t('admin.users.done.noRole', { name })),
  )
}
</script>

<template>
  <BModal
    v-model="open"
    :title="t('admin.dialogs.roleDialog.title', { name: user.username })"
    title-tag="h2"
    title-class="h5"
    :ok-title="t('admin.dialogs.roleDialog.confirm')"
    :cancel-title="t('common.cancel')"
    cancel-variant="outline-secondary"
    :header-close-label="t('common.close')"
    button-size="sm"
    :busy="busy"
    :no-close-on-backdrop="busy"
    :no-close-on-esc="busy"
    :focus="`#${id}-role`"
    lazy
    unmount-lazy
    @ok.prevent="confirm"
  >
    <form novalidate @submit.prevent="confirm">
      <UserRoleSelect :id="`${id}-role`" v-model="role" :roles="grantableRoles" />
    </form>
    <BAlert :model-value="generalError !== null" variant="danger" class="py-2 small mt-3 mb-0" role="alert">{{ generalError }}</BAlert>
  </BModal>
</template>
