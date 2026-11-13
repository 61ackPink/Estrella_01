<script setup lang="ts">
// 全项目共用的刷新按钮，统一处理禁用状态、加载旋转和无障碍文字

withDefaults(defineProps<{
  loading?: boolean
  disabled?: boolean
  label?: string
}>(), {
  loading: false,
  disabled: false,
  label: '刷新数据',
})

defineEmits<{
  refresh: []
}>()
</script>

<template>
  <button
    class="app-refresh-button"
    type="button"
    :aria-label="label"
    :title="label"
    :disabled="disabled || loading"
    @click="$emit('refresh')"
  >
    <i class="bi bi-arrow-clockwise" :class="{ 'is-loading': loading }" aria-hidden="true"></i>
  </button>
</template>

<style scoped>
.app-refresh-button {
  display: grid;
  width: var(--control-height-default);
  height: var(--control-height-default);
  flex: 0 0 auto;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  color: var(--color-text-muted);
  background: var(--color-surface);
  cursor: pointer;
  place-items: center;
  transition: var(--transition-hover);
}

.app-refresh-button:hover:not(:disabled) {
  border-color: var(--color-hover-border);
  color: var(--color-primary);
  background: var(--color-hover-background);
  box-shadow: var(--shadow-card-hover);
}

.app-refresh-button:focus-visible {
  border-color: var(--color-hover-border);
}

.app-refresh-button:disabled {
  cursor: not-allowed;
  opacity: .45;
}

.app-refresh-button .is-loading {
  animation: app-refresh-rotate 800ms linear infinite;
}

@keyframes app-refresh-rotate {
  to { transform: rotate(360deg); }
}

@media (max-width: 620px) {
  .app-refresh-button {
    width: var(--control-height-large);
    height: var(--control-height-large);
  }
}

@media (prefers-reduced-motion: reduce) {
  .app-refresh-button .is-loading {
    animation-duration: 0.01ms;
  }
}
</style>
