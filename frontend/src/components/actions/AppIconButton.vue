<script setup lang="ts">
// 全项目共用的小图标按钮，统一关闭、删除、刷新等紧凑操作的悬浮和焦点反馈

import { ref } from 'vue'

type IconButtonVariant = 'neutral' | 'danger' | 'surface' | 'floating'
type IconButtonSize = 'compact' | 'small' | 'default'
type ButtonType = 'button' | 'submit' | 'reset'

withDefaults(defineProps<{
  label: string
  title?: string
  variant?: IconButtonVariant
  size?: IconButtonSize
  type?: ButtonType
  disabled?: boolean
  loading?: boolean
  active?: boolean
}>(), {
  title: '',
  variant: 'neutral',
  size: 'default',
  type: 'button',
  disabled: false,
  loading: false,
  active: false,
})

const buttonElement = ref<HTMLButtonElement | null>(null)

function focus() {
  buttonElement.value?.focus()
}

defineExpose({ focus })
</script>

<template>
  <button
    ref="buttonElement"
    class="app-icon-button"
    :class="[`is-${variant}`, `is-${size}`, { 'is-active': active }]"
    :type="type"
    :aria-label="label"
    :title="title || label"
    :disabled="disabled || loading"
    :aria-busy="loading || undefined"
  >
    <i v-if="loading" class="bi bi-arrow-repeat loading-icon" aria-hidden="true"></i>
    <slot v-else></slot>
  </button>
</template>

<style scoped>
.app-icon-button {
  display: grid;
  width: var(--control-height-default);
  height: var(--control-height-default);
  flex: 0 0 auto;
  padding: 0;
  border: 0;
  border-radius: var(--radius-control);
  color: var(--color-text-muted);
  background: transparent;
  cursor: pointer;
  place-items: center;
  transition: color 180ms ease, background-color 180ms ease, box-shadow 180ms ease;
}

.app-icon-button.is-small {
  width: var(--control-height-small);
  height: var(--control-height-small);
}

.app-icon-button.is-compact {
  width: calc(var(--control-height-small) - var(--space-2));
  height: calc(var(--control-height-small) - var(--space-2));
}

.app-icon-button.is-neutral:hover:not(:disabled) {
  color: var(--color-primary);
  background: var(--color-icon-button-hover-background);
}

.app-icon-button.is-neutral.is-active {
  color: var(--color-primary);
  background: var(--color-icon-button-hover-background);
}

.app-icon-button.is-danger:hover:not(:disabled) {
  color: var(--color-danger);
  background: var(--color-icon-button-danger-hover-background);
}

.app-icon-button.is-surface {
  background: color-mix(in srgb, var(--color-surface) 52%, transparent);
}

.app-icon-button.is-surface:hover:not(:disabled) {
  color: var(--color-heading);
  background: color-mix(in srgb, var(--color-surface) 88%, transparent);
}

.app-icon-button.is-floating {
  border: 1px solid var(--color-border);
  color: var(--color-heading);
  background: var(--color-surface);
  box-shadow: var(--shadow-card);
}

.app-icon-button.is-floating:hover:not(:disabled) {
  border-color: var(--color-hover-border);
  color: var(--color-primary);
  background: var(--color-surface);
}

.app-icon-button:focus-visible {
  outline: none;
  color: var(--color-primary);
  background: var(--color-icon-button-hover-background);
  box-shadow: var(--shadow-focus);
}

.app-icon-button.is-danger:focus-visible {
  color: var(--color-danger);
  background: var(--color-icon-button-danger-hover-background);
}

.app-icon-button.is-surface:focus-visible {
  color: var(--color-heading);
  background: color-mix(in srgb, var(--color-surface) 88%, transparent);
}

.app-icon-button.is-floating:focus-visible {
  border-color: var(--color-hover-border);
  color: var(--color-primary);
  background: var(--color-surface);
}

.app-icon-button:disabled {
  cursor: not-allowed;
  opacity: 0.45;
}

.loading-icon {
  animation: app-icon-button-rotate 800ms linear infinite;
}

@keyframes app-icon-button-rotate {
  to {
    transform: rotate(360deg);
  }
}

@media (max-width: 620px) {
  .app-icon-button.is-default {
    width: var(--control-height-large);
    height: var(--control-height-large);
  }
}

@media (max-width: 340px) {
  .app-icon-button.is-default {
    width: var(--control-height-default);
    height: var(--control-height-default);
  }
}

@media (prefers-reduced-motion: reduce) {
  .loading-icon {
    animation-duration: 0.01ms;
  }
}
</style>
