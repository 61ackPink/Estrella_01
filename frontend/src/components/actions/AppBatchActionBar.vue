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
      <span class="batch-selection-full">已选择 <strong>{{ selectedCount }}</strong> {{ itemLabel }}</span>
      <span class="batch-selection-compact">已选 <strong>{{ selectedCount }}</strong></span>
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

.batch-selection-compact {
  display: none;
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

/* 页面提供两组操作，批量操作栏按屏幕宽度切换文字按钮和图标按钮。 */
:slotted(.desktop-batch-actions),
:slotted(.mobile-batch-actions) {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

:slotted(.mobile-batch-actions) {
  display: none;
}

@media (max-width: 640px) {
  :slotted(.desktop-batch-actions) {
    display: none;
  }

  :slotted(.mobile-batch-actions) {
    display: flex;
    gap: var(--space-1);
  }

  .app-batch-action-bar {
    right: auto;
    left: 50%;
    bottom: calc(var(--space-3) + env(safe-area-inset-bottom));
    width: max-content;
    max-width: calc(100vw - var(--space-6));
    align-items: center;
    gap: var(--space-2);
    flex-direction: row;
    transform: translateX(-50%);
  }

  .batch-selection-summary {
    min-height: var(--control-height-small);
    padding-inline: var(--space-1);
  }

  .batch-selection-icon,
  .batch-selection-full {
    display: none;
  }

  .batch-selection-compact {
    display: inline;
  }
}
</style>
