<script setup lang="ts">
defineProps<{ viewMode: 'grid' | 'list' }>()
</script>

<template>
  <span class="app-item-action-slot" :class="`is-${viewMode}`">
    <slot />
  </span>
</template>

<style scoped>
.app-item-action-slot {
  position: absolute;
  z-index: 2;
  inset-inline-end: var(--space-3);
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  inline-size: var(--control-height-default);
  block-size: var(--control-height-default);
  place-items: center;
}

.app-item-action-slot.is-grid {
  inset-block-start: var(--space-3);
}

.app-item-action-slot.is-list {
  inset-block-start: 50%;
  transform: translateY(-50%);
}
</style>
