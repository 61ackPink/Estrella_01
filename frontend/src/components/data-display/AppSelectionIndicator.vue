<script setup lang="ts">
// 全项目共用的候选项选择标记，统一未选和已选状态

withDefaults(
  defineProps<{
    selected: boolean
    inline?: boolean
    showUnselectedIcon?: boolean
  }>(),
  {
    showUnselectedIcon: false,
  },
)
</script>

<template>
  <span
    class="app-selection-indicator"
    :class="{ 'is-selected': selected, 'is-inline': inline }"
    aria-hidden="true"
  >
    <i
      v-if="selected || showUnselectedIcon"
      :class="selected ? 'bi bi-check-lg' : 'bi bi-plus-lg'"
    ></i>
  </span>
</template>

<style scoped>
.app-selection-indicator {
  position: absolute;
  z-index: 2;
  top: var(--space-1);
  right: var(--space-1);
  display: grid;
  width: 24px;
  height: 24px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-small);
  color: var(--color-primary);
  background: color-mix(in srgb, var(--color-surface) 94%, transparent);
  box-shadow: 0 2px 6px color-mix(in srgb, var(--color-heading) 12%, transparent);
  font-size: 11px;
  place-items: center;
}

.app-selection-indicator.is-inline {
  position: static;
}

.app-selection-indicator.is-selected {
  border-color: var(--color-primary);
  color: var(--color-on-accent);
  background: var(--color-primary);
  box-shadow: 0 2px 6px color-mix(in srgb, var(--color-primary) 28%, transparent);
}
</style>
