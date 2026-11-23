<script setup lang="ts">
// 公共筛选字段：桌面不改变内联布局，手机筛选弹窗中补充清晰的字段名称

defineProps<{
  label: string
  description?: string
}>()
</script>

<template>
  <div class="app-filter-field" role="group" :aria-label="label">
    <span class="filter-field-label">{{ label }}</span>
    <slot></slot>
    <small v-if="description">{{ description }}</small>
  </div>
</template>

<style scoped>
.app-filter-field {
  display: contents;
}

.filter-field-label,
.app-filter-field small {
  display: none;
}

@media (max-width: 820px) {
  .app-filter-field {
    display: grid;
    width: 100%;
    min-width: 0;
    gap: var(--space-2);
  }

  .filter-field-label {
    display: block;
    color: var(--color-heading);
    font-size: var(--font-size-secondary);
    font-weight: 600;
  }

  .app-filter-field small {
    display: block;
    color: var(--color-text-muted);
    font-size: var(--font-size-caption);
    line-height: 1.5;
  }

  .app-filter-field> :deep(.app-select),
  .app-filter-field> :deep(.app-search-input),
  .app-filter-field> :deep(.app-date-time-range),
  .app-filter-field> :deep(.app-tabs) {
    width: 100%;
  }
}
</style>
