<script setup lang="ts">
/** The role of a web user: none or one the logged-in user may give (T14) */
import type { Role } from '@/api/types'
import { useI18n } from '@/i18n'

const { id, roles } = defineProps<{
  id: string
  /** grantable_roles of GET /api/admin/users */
  roles: readonly Role[]
}>()
const role = defineModel<Role | null>({ required: true })

const { t } = useI18n()
</script>

<template>
  <label class="form-label small mb-1" :for="id">{{ t('admin.dialogs.role') }}</label>
  <select :id="id" v-model="role" class="form-select" :aria-describedby="`${id}-help`">
    <option :value="null">{{ t('admin.dialogs.noRole') }}</option>
    <option v-for="choice in roles" :key="choice" :value="choice">{{ t(`admin.users.roles.${choice}`) }}</option>
  </select>
  <div :id="`${id}-help`" class="form-text">{{ t('admin.dialogs.roleHelp') }}</div>
</template>
