<script setup lang="ts">
import { RouterView, useRoute } from 'vue-router'

import AppLayout from '@/layouts/AppLayout.vue'

const route = useRoute()
</script>

<template>
  <!-- The login page has no navigation, like Bootstrap's sign-in example -->
  <RouterView v-if="route.meta.public" />
  <AppLayout v-else>
    <RouterView />
  </AppLayout>
</template>
