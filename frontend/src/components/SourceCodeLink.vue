<script setup lang="ts">
/** Link to the source code, in the footer and on the login page. */
import { useI18n } from '@/i18n'

// The AGPL asks a server that runs the app to offer its source to the users; a modified version links its own repository here
const SOURCE_CODE_URL = 'https://github.com/AdmiralKarl/achievements_analyser'

const { t } = useI18n()
</script>

<template>
  <a :href="SOURCE_CODE_URL" class="link-secondary">{{ t('app.sourceCode') }}</a>
</template>
