<script setup lang="ts">
// 全项目共用的文字操作按钮，统一按钮语义、加载状态和禁用行为

import { computed } from 'vue'

type ButtonVariant = 'primary' | 'secondary' | 'danger' | 'success' | 'warning'
type ButtonSize = 'default' | 'large'
type ButtonType = 'button' | 'submit' | 'reset'

const props = withDefaults(defineProps<{
  variant?: ButtonVariant
  size?: ButtonSize
  type?: ButtonType
  loading?: boolean
  loadingText?: string
  disabled?: boolean
  emphasis?: boolean
}>(), {
  variant: 'primary',
  size: 'default',
  type: 'button',
  loading: false,
  loadingText: '正在处理',
  disabled: false,
  emphasis: false,
})

// 业务页面只选择语义变体，具体类名和视觉状态统一留在组件内部。
const variantClasses = computed(() => {
  if (props.variant === 'secondary') return ['secondary-button']
  if (props.variant === 'danger') {
    return ['danger-button', { 'is-emphasis': props.emphasis }]
  }
  if (props.variant === 'success') return ['primary-button', 'is-success']
  if (props.variant === 'warning') return ['primary-button', 'is-warning']
  return ['primary-button']
})
</script>

<template>
  <button
    class="app-button"
    :class="[variantClasses, `is-${size}`]"
    :type="type"
    :disabled="disabled || loading"
    :aria-busy="loading || undefined"
  >
    <i v-if="loading" class="bi bi-arrow-repeat app-button-loading" aria-hidden="true"></i>
    <template v-if="loading">{{ loadingText }}</template>
    <template v-else>
      <slot name="icon"></slot>
      <slot></slot>
    </template>
  </button>
</template>

<style scoped>
.app-button {
  display: inline-flex;
  min-height: var(--control-height-default);
  align-items: center;
  justify-content: center;
  gap: var(--space-2);
  padding-inline: var(--control-padding-inline);
  border: 1px solid transparent;
  border-radius: var(--radius-control);
  cursor: pointer;
  font-family: var(--font-family-base);
  font-size: var(--font-size-body);
  font-weight: 600;
  transition: var(--transition-hover);
}

.app-button:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}

.app-button.is-large {
  min-height: var(--control-height-large);
  padding-inline: var(--control-padding-inline-large);
}

.primary-button,
.secondary-button,
.danger-button {
  transition: color 180ms ease, border-color 180ms ease, background-color 180ms ease, box-shadow 180ms ease, transform 180ms ease;
}

.primary-button {
  border-color: var(--color-primary);
  color: var(--color-on-accent);
  background: var(--color-primary);
  box-shadow: 0 8px 20px color-mix(in srgb, var(--color-primary) 20%, transparent);
}

.secondary-button {
  border-color: transparent;
  color: var(--color-primary);
  background: var(--color-primary-soft);
}

.danger-button {
  border-color: transparent;
  color: var(--color-danger);
  background: var(--color-danger-soft);
}

.primary-button.is-success {
  border-color: var(--color-success);
  background: var(--color-success);
}

.primary-button.is-warning {
  border-color: var(--color-warning);
  background: var(--color-warning);
}

.danger-button.is-emphasis {
  border-color: var(--color-danger);
  color: var(--color-on-accent);
  background: var(--color-danger);
}

.primary-button:hover:not(:disabled):not(.danger-button) {
  border-color: var(--color-primary-hover);
  background: var(--color-primary-hover);
  box-shadow: var(--shadow-card-hover);
}

.primary-button.is-success:hover:not(:disabled) {
  border-color: var(--color-success-hover);
  background: var(--color-success-hover);
}

.primary-button.is-warning:hover:not(:disabled) {
  border-color: var(--color-warning-hover);
  background: var(--color-warning-hover);
}

.secondary-button:hover:not(:disabled) {
  border-color: var(--color-hover-border);
  color: var(--color-primary);
  background: var(--color-hover-background);
  box-shadow: var(--shadow-card-hover);
}

.danger-button:hover:not(:disabled) {
  border-color: var(--color-danger-hover);
  color: var(--color-on-accent);
  background: var(--color-danger-hover);
  box-shadow: 0 10px 24px color-mix(in srgb, var(--color-danger) 22%, transparent);
}

.primary-button:active:not(:disabled),
.secondary-button:active:not(:disabled),
.danger-button:active:not(:disabled) {
  box-shadow: none;
}

.primary-button:focus-visible,
.secondary-button:focus-visible,
.danger-button:focus-visible {
  outline: none;
  box-shadow: var(--shadow-focus);
}

.app-button-loading {
  animation: app-button-loading-rotate 800ms linear infinite;
}

@keyframes app-button-loading-rotate {
  to {
    transform: rotate(360deg);
  }
}

@media (prefers-reduced-motion: reduce) {
  .app-button-loading {
    animation-duration: 0.01ms;
  }
}
</style>
