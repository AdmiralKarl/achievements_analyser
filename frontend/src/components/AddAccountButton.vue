<script setup lang="ts">
/** "Add account" with its dialog; `done` gets the message for the page once the first sync is queued. */
import { BButton } from 'bootstrap-vue-next'
import { ref } from 'vue'

import AddAccountDialog from '@/components/AddAccountDialog.vue'
import { useI18n } from '@/i18n'

const emit = defineEmits<{ done: [message: string] }>()

const { t } = useI18n()
const open = ref(false)
</script>

<template>
  <BButton variant="primary" @click="open = true">
    <i class="bi bi-person-plus me-1" aria-hidden="true"></i>{{ t('queue.addDialog.title') }}
  </BButton>
  <AddAccountDialog v-model="open" @done="(message) => emit('done', message)" />
</template>
