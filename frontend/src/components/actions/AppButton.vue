<script setup lang="ts">
// 全项目共用的文字操作按钮，统一按钮语义、加载状态和禁用行为

import { computed } from 'vue'

type ButtonVariant = 'primary' | 'secondary' | 'danger' | 'success' | 'warning'
type ButtonType = 'button' | 'submit' | 'reset'

const props = withDefaults(defineProps<{
  variant?: ButtonVariant
  type?: ButtonType
  loading?: boolean
  loadingText?: string
  disabled?: boolean
  emphasis?: boolean
}>(), {
  variant: 'primary',
  type: 'button',
  loading: false,
  loadingText: '正在处理',
  disabled: false,
  emphasis: false,
})

// 继续复用全站现有按钮样式，组件只把容易写散的状态和组合方式收拢起来。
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
    :class="variantClasses"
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
