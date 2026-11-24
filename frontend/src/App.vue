<script setup lang="ts">
import { BContainer, BNavbar, BNavbarBrand } from 'bootstrap-vue-next'
import { RouterView } from 'vue-router'
</script>

<template>
  <BNavbar class="bg-body-tertiary mb-4">
    <BContainer>
      <BNavbarBrand :to="{ name: 'home' }">Achievements Analyser</BNavbarBrand>
    </BContainer>
  </BNavbar>
  <BContainer>
    <RouterView />
  </BContainer>
</template>
