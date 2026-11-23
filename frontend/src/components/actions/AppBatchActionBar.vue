<script setup lang="ts">
// 这个组件负责：统一批量选择模式下的悬浮摘要板和操作排列，具体业务操作由页面通过插槽提供

withDefaults(defineProps<{
  selectedCount: number
  itemLabel?: string
  ariaLabel?: string
}>(), {
  itemLabel: '项',
  ariaLabel: '批量操作',
})
</script>

<template>
  <section class="app-batch-action-bar" role="group" :aria-label="ariaLabel">
    <div class="batch-selection-summary" aria-live="polite" aria-atomic="true">
      <span class="batch-selection-icon" aria-hidden="true">
        <i class="bi bi-check2-square"></i>
      </span>
      <span>已选择 <strong>{{ selectedCount }}</strong> {{ itemLabel }}</span>
    </div>

    <div class="batch-actions">
      <slot></slot>
    </div>
  </section>
</template>

<style scoped>
.app-batch-action-bar {
  position: fixed;
  z-index: 20;
  left: calc((100vw + var(--admin-sidebar-width, 0px)) / 2);
  bottom: calc(var(--space-6) + env(safe-area-inset-bottom));
  display: flex;
  box-sizing: border-box;
  width: max-content;
  max-width: calc(100vw - var(--admin-sidebar-width, 0px) - var(--space-8));
  align-items: center;
  gap: var(--space-3);
  padding: var(--space-2);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-card);
  color: var(--color-text);
  background: color-mix(in srgb, var(--color-surface) 96%, transparent);
  box-shadow: var(--shadow-dropdown);
  transform: translateX(-50%);
  backdrop-filter: blur(12px);
}

.batch-selection-summary,
.batch-actions {
  display: flex;
  align-items: center;
}

.batch-selection-summary {
  min-width: 0;
  gap: var(--space-2);
  padding-inline: var(--space-1) var(--space-2);
  font-size: var(--font-size-body);
  white-space: nowrap;
}

.batch-selection-summary strong {
  color: var(--color-heading);
  font-size: var(--font-size-card-title);
}

.batch-selection-icon {
  display: grid;
  width: var(--control-height-small);
  height: var(--control-height-small);
  flex: 0 0 auto;
  border-radius: var(--radius-control);
  color: var(--color-primary);
  background: var(--color-primary-soft);
  place-items: center;
}

.batch-actions {
  min-width: 0;
  gap: var(--space-2);
}

@media (max-width: 640px) {
  .app-batch-action-bar {
    right: var(--space-3);
    left: var(--space-3);
    bottom: calc(var(--space-3) + env(safe-area-inset-bottom));
    width: auto;
    max-width: none;
    align-items: stretch;
    gap: var(--space-2);
    flex-direction: column;
    transform: none;
  }

  .batch-selection-summary {
    min-height: var(--control-height-small);
    justify-content: center;
    padding-inline: 0;
  }

  .batch-actions {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }

  .batch-actions :slotted(*) {
    width: 100%;
    min-width: 0;
    padding-inline: var(--space-2);
  }
}

</style>
