<script setup lang="ts">
/** The fields of an update that added achievements. */
import { useId, useTemplateRef } from 'vue'

import { useI18n } from '@/i18n'
import { NAME_MAX, SOURCE_MAX, type UpdateDraft } from '@/updateSelection'

const { draft } = defineProps<{ draft: UpdateDraft }>()
const emit = defineEmits<{ change: [field: keyof UpdateDraft, value: string] }>()

const { t } = useI18n()
const id = useId()
const dateInput = useTemplateRef<HTMLInputElement>('date')
const nameInput = useTemplateRef<HTMLInputElement>('name')

function onInput(field: keyof UpdateDraft, event: Event): void {
  emit('change', field, (event.target as HTMLInputElement).value)
}

defineExpose({
  focusDate: () => dateInput.value?.focus({ preventScroll: true }),
  focusName: () => nameInput.value?.focus({ preventScroll: true }),
})
</script>

<template>
  <div class="date">
    <label class="form-label small mb-1" :for="`${id}-date`">{{ t('availableSince.title') }}</label>
    <input
      :id="`${id}-date`"
      ref="date"
      type="date"
      max="9999-12-31"
      required
      class="form-control form-control-sm"
      :value="draft.date"
      @input="onInput('date', $event)"
    />
  </div>
  <div class="name">
    <label class="form-label small mb-1" :for="`${id}-name`">{{ t('availableSince.fields.name') }}</label>
    <input
      :id="`${id}-name`"
      ref="name"
      type="text"
      class="form-control form-control-sm"
      autocomplete="off"
      :maxlength="NAME_MAX"
      :placeholder="t('availableSince.fields.namePlaceholder')"
      :value="draft.name"
      @input="onInput('name', $event)"
    />
  </div>
  <div class="source">
    <label class="form-label small mb-1" :for="`${id}-source`">{{ t('availableSince.fields.source') }}</label>
    <input
      :id="`${id}-source`"
      type="text"
      class="form-control form-control-sm"
      autocomplete="off"
      :maxlength="SOURCE_MAX"
      :placeholder="t('availableSince.fields.sourcePlaceholder')"
      :value="draft.source"
      @input="onInput('source', $event)"
    />
  </div>
</template>

<style scoped>
.date {
  flex: 0 1 9.5rem;
}

.name {
  flex: 0 1 9rem;
}

.source {
  flex: 1 1 12rem;
  max-width: 22rem;
}

@media (max-width: 575.98px) {
  .date,
  .name,
  .source {
    flex: 1 1 8rem;
  }
}
</style>
