<script setup lang="ts">
/** A start password for someone else (T14): visible while typing, so it can be passed on; a button hides it. */
import { ref, useTemplateRef } from 'vue'

import { PASSWORD_MAX, PASSWORD_MIN } from '@/accountRules'
import { useI18n } from '@/i18n'

const { id, label, error } = defineProps<{
  id: string
  label: string
  error: string | null
}>()
const password = defineModel<string>({ required: true })
const emit = defineEmits<{ edited: [] }>()

const { t } = useI18n()
const visible = ref(true)
const input = useTemplateRef<HTMLInputElement>('input')

defineExpose({ focus: () => input.value?.focus() })
</script>

<template>
  <div class="mb-3">
    <label class="form-label small mb-1" :for="id">{{ label }}</label>
    <div class="input-group has-validation">
      <input
        :id="id"
        ref="input"
        v-model="password"
        :type="visible ? 'text' : 'password'"
        class="form-control"
        :class="{ 'is-invalid': error !== null }"
        :aria-invalid="error !== null"
        :aria-describedby="error === null ? `${id}-help` : `${id}-error ${id}-help`"
        autocomplete="off"
        spellcheck="false"
        @input="emit('edited')"
      />
      <button
        type="button"
        class="btn btn-outline-secondary"
        :aria-label="t('admin.dialogs.showPassword')"
        :title="t('admin.dialogs.showPassword')"
        :aria-pressed="visible"
        @click="visible = !visible"
      >
        <i :class="['bi', visible ? 'bi-eye-slash' : 'bi-eye']" aria-hidden="true"></i>
      </button>
      <div :id="`${id}-error`" class="invalid-feedback" role="alert">{{ error }}</div>
    </div>
    <div :id="`${id}-help`" class="form-text">{{ t('admin.dialogs.passwordHelp', { min: PASSWORD_MIN, max: PASSWORD_MAX }) }}</div>
  </div>
</template>
