<script setup lang="ts">
// 全站共用的状态标签，颜色统一从当前主题文件中读取

withDefaults(defineProps<{
  variant?: 'success' | 'warning' | 'neutral' | 'danger' | 'info' | 'directory'
  compact?: boolean
}>(), {
  variant: 'neutral',
  compact: false,
})
</script>

<template>
  <span class="app-status-badge" :class="[`is-${variant}`, { 'is-compact': compact }]">
    <slot />
  </span>
</template>

<style scoped>
/* ============ 徽章文字和尺寸 ============ */
.app-status-badge {
  display: inline-flex;
  min-height: 24px;
  align-items: center;
  justify-content: center;
  padding: 1px var(--space-2) 0;
  border-radius: var(--radius-round);
  font-family: var(--font-family-base);
  font-size: 12px;
  font-weight: 600;
  line-height: 20px;
  letter-spacing: 0;
  text-rendering: optimizeLegibility;
  -webkit-font-smoothing: auto;
  white-space: nowrap;
}

.app-status-badge.is-success {
  color: var(--color-status-success);
  background: var(--color-status-success-background)
}

.app-status-badge.is-warning {
  color: var(--color-status-warning);
  background: var(--color-status-warning-background)
}

.app-status-badge.is-neutral {
  color: var(--color-status-disabled);
  background: var(--color-status-disabled-background)
}

.app-status-badge.is-danger {
  color: var(--color-status-danger);
  background: var(--color-status-danger-background)
}

.app-status-badge.is-info {
  color: var(--color-status-info);
  background: var(--color-status-info-background)
}

.app-status-badge.is-directory {
  color: var(--color-status-directory);
  background: var(--color-status-directory-background)
}

.app-status-badge.is-compact {
  min-height: 24px;
  padding: 1px var(--space-2) 0;
  font-size: var(--font-size-caption);
  line-height: 20px
}
</style>
