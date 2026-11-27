<script setup lang="ts">
/** Language and color mode. Stored in this browser as before, not with the user (PLAN_frontend/PLAN.md, T4). */
import { BCard, BFormSelect } from 'bootstrap-vue-next'
import { computed, useId } from 'vue'
import { useI18n } from 'vue-i18n'

import { COLOR_MODE_ICONS, COLOR_MODES, colorMode, setColorMode } from '@/colorMode'
import { languageOf, LANGUAGES, nameOf, setLanguage } from '@/i18n'

const { t, locale } = useI18n()
const languageId = useId()
const modeName = useId()

const languageOptions = computed(() => LANGUAGES.map((language) => ({ value: language, text: nameOf(language) })))

const language = computed({
  get: () => languageOf(locale.value),
  set: (value: string) => setLanguage(value),
})
</script>

<template>
  <BCard class="settings-card mb-3">
    <label :for="languageId" class="form-label small">{{ t('language.label') }}</label>
    <BFormSelect :id="languageId" v-model="language" :options="languageOptions" size="sm" class="w-auto mb-3" />

    <div class="form-label small" :id="`${modeName}-label`">{{ t('colorMode.label') }}</div>
    <div class="btn-group btn-group-sm" role="radiogroup" :aria-labelledby="`${modeName}-label`">
      <template v-for="mode in COLOR_MODES" :key="mode">
        <input
          :id="`${modeName}-${mode}`"
          type="radio"
          class="btn-check"
          :name="modeName"
          :checked="mode === colorMode"
          @change="setColorMode(mode)"
        />
        <label class="btn btn-outline-secondary" :for="`${modeName}-${mode}`">
          <i :class="['bi', COLOR_MODE_ICONS[mode], 'me-1']" aria-hidden="true"></i>{{ t(`colorMode.${mode}`) }}
        </label>
      </template>
    </div>
    <div class="form-text mt-3">{{ t('settings.display.stored') }}</div>
  </BCard>
</template>

<style scoped>
.settings-card {
  max-width: 560px;
}
</style>
