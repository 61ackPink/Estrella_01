<script setup lang="ts">
// 用于展示可复制的文本，复制成败统一走公共消息。

import { useMessage } from '@/composables/useMessage'

const props = withDefaults(defineProps<{
  text: string
  label?: string
}>(), {
  label: '复制文本',
})

const message = useMessage()

/** 按原样写入剪贴板，浏览器拒绝时提示手动复制。 */
async function copyText() {
  const text = props.text
  if (!text) return

  try {
    await navigator.clipboard.writeText(text)
    message.success(`已复制：${text}`)
  } catch {
    message.error('复制失败，请选中文本手动复制。')
  }
}
</script>

<template>
  <button v-if="text" type="button" class="app-copy-text" :aria-label="label" @click.stop="copyText">
    <span class="app-copy-text-value">{{ text }}</span>
    <i class="bi bi-copy app-copy-text-icon" aria-hidden="true"></i>
  </button>
</template>

<style scoped>
.app-copy-text {
  display: inline-flex;
  max-width: 100%;
  min-width: 0;
  align-items: center;
  gap: var(--space-1);
  padding: 0;
  border: 0;
  color: inherit;
  background: transparent;
  cursor: pointer;
  text-align: start;
  user-select: text;
  vertical-align: middle;
}

.app-copy-text-value {
  min-width: 0;
  overflow-wrap: anywhere;
}

.app-copy-text-icon {
  flex: 0 0 auto;
  color: var(--color-text-muted);
}

.app-copy-text:hover .app-copy-text-icon,
.app-copy-text:focus-visible .app-copy-text-icon {
  color: var(--color-primary);
}
</style>
