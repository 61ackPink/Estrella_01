import { readonly, ref } from 'vue'

import type { AppMessageItem, MessageOptions, MessageType } from '@/types/message'

// ============ 公共消息数据 ============
const messages = ref<AppMessageItem[]>([])
let nextMessageId = 1

const defaultTitles: Record<MessageType, string> = {
  info: '',
  success: '',
  warning: '',
  error: '',
}

// ============ 新增和关闭消息 ============
function show(type: MessageType, text: string, options: MessageOptions = {}) {
  const message: AppMessageItem = {
    id: nextMessageId++,
    type,
    title: options.title ?? defaultTitles[type],
    text,
    // duration 为 0 时，表示不自动关闭。
    duration: options.duration ?? 2000,
    leaving: false,
  }

  messages.value.unshift(message)

  if (messages.value.length > 4) {
    messages.value.pop()
  }

  if (message.duration > 0) {
    window.setTimeout(() => dismiss(message.id), message.duration)
  }

  return message.id
}

function dismiss(id: number) {
  const message = messages.value.find((item) => item.id === id)

  if (!message || message.leaving) return

  message.leaving = true
  window.setTimeout(() => {
    messages.value = messages.value.filter((item) => item.id !== id)
  }, 240)
}

function clear() {
  messages.value.forEach((message) => dismiss(message.id))
}

// ============ 页面调用方法 ============
export function useMessage() {
  return {
    messages: readonly(messages),
    info: (text: string, options?: MessageOptions) => show('info', text, options),
    success: (text: string, options?: MessageOptions) => show('success', text, options),
    warning: (text: string, options?: MessageOptions) => show('warning', text, options),
    error: (text: string, options?: MessageOptions) => show('error', text, options),
    dismiss,
    clear,
  }
}
