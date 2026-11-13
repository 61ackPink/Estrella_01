<script setup lang="ts">
// 全项目共用的详情字段布局，统一标签、值、分隔线和响应式列数

withDefaults(defineProps<{
  columns?: 2 | 3 | 4
}>(), {
  columns: 2,
})
</script>

<template>
  <dl class="app-detail-fields" :class="`is-${columns}-columns`">
    <slot></slot>
  </dl>
</template>

<style scoped>
.app-detail-fields {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0 var(--space-5);
  margin: 0;
}

.app-detail-fields.is-3-columns {
  grid-template-columns: repeat(3, minmax(0, 1fr));
}

.app-detail-fields.is-4-columns {
  grid-template-columns: repeat(4, minmax(0, 1fr));
}

.app-detail-fields :deep(> div) {
  min-width: 0;
  padding: var(--space-3) 0;
  border-bottom: 1px solid var(--color-divider);
}

.app-detail-fields :deep(> .is-span-2) {
  grid-column: span 2;
}

.app-detail-fields :deep(> .is-full) {
  grid-column: 1 / -1;
}

.app-detail-fields :deep(dt) {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

.app-detail-fields :deep(dd) {
  margin: var(--space-1) 0 0;
  color: var(--color-text);
  font-size: var(--font-size-body);
  font-weight: 500;
  overflow-wrap: anywhere;
}

@media (max-width: 760px) {
  .app-detail-fields,
  .app-detail-fields.is-3-columns,
  .app-detail-fields.is-4-columns {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 0 var(--space-3);
  }

  .app-detail-fields :deep(> .is-span-2),
  .app-detail-fields :deep(> .is-full) {
    grid-column: 1 / -1;
  }
}
</style>
