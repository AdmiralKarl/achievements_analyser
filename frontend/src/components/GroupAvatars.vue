<script setup lang="ts">
/** The members of a group as a row of overlapping pictures; a group has at most ten, so all of them are shown. */
import PlayerAvatar from '@/components/PlayerAvatar.vue'

const { members, size = 28 } = defineProps<{
  members: readonly { account_id: number; name: string; avatar_url: string | null }[]
  size?: number
}>()
</script>

<template>
  <span class="group-avatars">
    <span v-for="member in members" :key="member.account_id" class="member">
      <PlayerAvatar :name="member.name" :url="member.avatar_url" :size="size" />
    </span>
  </span>
</template>

<style scoped>
.group-avatars {
  display: inline-flex;
  flex-wrap: wrap;
  row-gap: 0.25rem;
  padding-left: 6px;
}

.member {
  line-height: 0;
  margin-left: -6px;
  border: 2px solid var(--bs-secondary-bg);
  border-radius: var(--bs-border-radius-sm);
}
</style>
