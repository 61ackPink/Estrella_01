<script setup lang="ts">
// 公共开关只负责显示和发出切换意图，是否立即更新由使用它的页面决定。
const props = defineProps<{
  modelValue: boolean
  label: string
  disabled?: boolean
  loading?: boolean
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
}>()

/** 鼠标、触摸和键盘都走原生按钮的点击事件，避免按一次键切换两次。 */
function toggle() {
  if (props.disabled || props.loading) return
  emit('update:modelValue', !props.modelValue)
}
</script>

<template>
  <button type="button" role="switch" class="app-switch" :aria-label="label"
    :aria-checked="modelValue" :aria-busy="loading || undefined"
    :disabled="disabled || loading" @click="toggle">
    <span aria-hidden="true"></span>
  </button>
</template>

<style scoped>
.app-switch {
  position: relative;
  width: 46px;
  height: 27px;
  flex: 0 0 auto;
  padding: 0;
  border: 0;
  border-radius: var(--radius-round);
  background: var(--color-border);
  cursor: pointer;
  transition: var(--transition-hover);
}

.app-switch > span {
  position: absolute;
  top: 4px;
  left: 4px;
  display: grid;
  width: 19px;
  height: 19px;
  place-items: center;
  border-radius: var(--radius-round);
  background: var(--color-surface);
  box-shadow: var(--shadow-card);
  transition: transform 180ms ease;
}

.app-switch[aria-checked='true'] {
  background: var(--color-primary);
}

.app-switch[aria-checked='true'] > span {
  transform: translateX(19px);
}

.app-switch:focus-visible {
  outline: none;
  box-shadow: var(--shadow-focus);
}

.app-switch:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.app-switch[aria-busy='true'] {
  cursor: progress;
  opacity: 1;
}

.app-switch[aria-busy='true'] > span::after {
  content: '';
  width: 9px;
  height: 9px;
  border: 2px solid var(--color-primary);
  border-right-color: transparent;
  border-radius: var(--radius-round);
  animation: switch-spin 700ms linear infinite;
}

@keyframes switch-spin {
  to { transform: rotate(360deg); }
}

@media (prefers-reduced-motion: reduce) {
  .app-switch,
  .app-switch > span {
    transition: none;
  }

  .app-switch[aria-busy='true'] > span::after {
    animation: none;
  }
}
</style>
