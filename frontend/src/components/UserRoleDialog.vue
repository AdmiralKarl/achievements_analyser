<script setup lang="ts">
/** Giving a user roles or taking them away (T14); only roles the logged-in user may give are offered. */
import { BAlert, BModal } from 'bootstrap-vue-next'
import { computed, ref, useId, watch } from 'vue'

import { errorMessage } from '@/api/errorMessage'
import type { ManagedUser, Role } from '@/api/types'
import { changeUser } from '@/api/userAdmin'
import UserRoleChecks from '@/components/UserRoleChecks.vue'
import { useUserChange } from '@/composables/useUserChange'
import { useI18n } from '@/i18n'

const { user, grantableRoles } = defineProps<{ user: ManagedUser; grantableRoles: readonly Role[] }>()
const open = defineModel<boolean>({ required: true })
const emit = defineEmits<{ done: [message: string] }>()

const { t } = useI18n()
const id = useId()
const roles = ref<Role[]>([])
const { busy, error, send } = useUserChange(open, (message) => emit('done', message))
const generalError = computed(() => (error.value === null ? null : errorMessage(error.value)))

watch(open, (isOpen) => {
  if (isOpen) roles.value = user.roles.filter((role) => grantableRoles.includes(role))
})

async function confirm(): Promise<void> {
  const name = user.username
  // In the order of the boxes, not of the clicks
  const chosen = grantableRoles.filter((role) => roles.value.includes(role))
  const names = chosen.map((role) => t(`admin.users.roles.${role}`)).join(', ')
  await send(
    () => changeUser(user.user_id, { roles: chosen }),
    () => (chosen.length ? t('admin.users.done.roles', { name, roles: names }) : t('admin.users.done.noRole', { name })),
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
    :focus="`#${id}-roles input`"
    lazy
    unmount-lazy
    @ok.prevent="confirm"
  >
    <form novalidate @submit.prevent="confirm">
      <UserRoleChecks :id="`${id}-roles`" v-model="roles" :roles="grantableRoles" />
    </form>
    <BAlert :model-value="generalError !== null" variant="danger" class="py-2 small mt-3 mb-0" role="alert">{{ generalError }}</BAlert>
  </BModal>
</template>
