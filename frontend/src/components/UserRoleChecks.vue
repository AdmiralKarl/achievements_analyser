<script setup lang="ts">
/** The roles of a web user: one box per role the logged-in user may give, none ticked is no role */
import type { Role } from '@/api/types'
import { useI18n } from '@/i18n'

const { id, roles } = defineProps<{
  id: string
  /** grantable_roles of GET /api/admin/users */
  roles: readonly Role[]
}>()
const chosen = defineModel<Role[]>({ required: true })

const { t } = useI18n()
</script>

<template>
  <fieldset :id="id" :aria-describedby="`${id}-help`">
    <legend class="form-label small mb-1">{{ t('admin.dialogs.roles') }}</legend>
    <div v-for="choice in roles" :key="choice" class="form-check">
      <input :id="`${id}-${choice}`" v-model="chosen" class="form-check-input" type="checkbox" :value="choice" />
      <label class="form-check-label" :for="`${id}-${choice}`">{{ t(`admin.users.roles.${choice}`) }}</label>
    </div>
    <div :id="`${id}-help`" class="form-text">{{ t('admin.dialogs.rolesHelp') }}</div>
  </fieldset>
</template>
