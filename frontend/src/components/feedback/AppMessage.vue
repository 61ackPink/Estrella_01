<script setup lang="ts">
import { computed } from 'vue'

import { useMessage } from '@/composables/useMessage'
import type { MessageType } from '@/types/message'

const message = useMessage()

// ============ 不同消息使用的图标 ============
const messageIcons: Record<MessageType, string> = {
  info: 'bi-info-circle',
  success: 'bi-check-circle',
  warning: 'bi-exclamation-triangle',
  error: 'bi-x-circle',
}

const hasMessages = computed(() => message.messages.value.length > 0)
</script>

<template>
  <!-- ============ 页面顶部消息列表 ============ -->
  <div v-if="hasMessages" class="message-region" aria-live="polite" aria-atomic="false">
    <article
      v-for="item in message.messages.value"
      :key="item.id"
      class="message-item"
      :class="[
        `is-${item.type}`,
        {
          'has-title': item.title,
          'is-leaving': item.leaving,
        },
      ]"
      :role="item.type === 'error' ? 'alert' : 'status'"
      :style="{ '--message-duration': `${item.duration}ms` }"
    >
      <span class="message-icon" aria-hidden="true">
        <i class="bi" :class="messageIcons[item.type]"></i>
      </span>

      <div class="message-content">
        <h2 v-if="item.title" class="message-title">
          {{ item.title }}
        </h2>
        <p class="message-text">{{ item.text }}</p>
      </div>

      <button
        class="message-close"
        type="button"
        aria-label="关闭消息"
        @click="message.dismiss(item.id)"
      >
        <i class="bi bi-x-lg" aria-hidden="true"></i>
      </button>
    </article>
  </div>
</template>

<style scoped>
/* ============ 消息列表样式 ============ */
.message-region {
  position: fixed;
  z-index: var(--z-index-message);
  top: var(--space-4);
  left: 50%;
  display: flex;
  width: min(360px, calc(100vw - 32px));
  flex-direction: column;
  gap: var(--space-3);
  pointer-events: none;
  transform: translateX(-50%);
}

.message-item {
  position: relative;
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  align-items: center;
  gap: var(--space-3);
  padding: var(--space-3) var(--space-4);
  overflow: hidden;
  color: var(--color-message-text);
  background: var(--message-background);
  border-radius: var(--radius-card);
  box-shadow: var(--shadow-dropdown);
  pointer-events: auto;
  animation: message-in 320ms ease-in-out both;
}

.message-item.has-title {
  align-items: start;
}

.message-item.is-leaving {
  animation: message-out 240ms ease-in-out both;
}

/* ============ 不同消息的颜色 ============ */
.is-info {
  --message-color: var(--color-message-info);
  --message-background: var(--color-message-info-background);
  --message-icon-background: var(--color-message-info-icon);
  --message-shadow: rgb(79 126 232 / 22%);
}

.is-success {
  --message-color: var(--color-message-success);
  --message-background: var(--color-message-success-background);
  --message-icon-background: var(--color-message-success-icon);
  --message-shadow: rgb(11 143 105 / 22%);
}

.is-warning {
  --message-color: var(--color-message-warning);
  --message-background: var(--color-message-warning-background);
  --message-icon-background: var(--color-message-warning-icon);
  --message-shadow: rgb(182 107 8 / 22%);
}

.is-error {
  --message-color: var(--color-message-error);
  --message-background: var(--color-message-error-background);
  --message-icon-background: var(--color-message-error-icon);
  --message-shadow: rgb(196 71 91 / 22%);
}

/* ============ 消息内容样式 ============ */
.message-icon {
  display: grid;
  width: 32px;
  height: 32px;
  color: var(--message-color);
  background: var(--message-icon-background);
  border-radius: 50%;
  place-items: center;
}

.message-icon i {
  font-size: 17px;
  line-height: 1;
}

.message-content {
  min-width: 0;
}

.message-title {
  margin: 0 0 var(--space-1);
  color: var(--message-color);
  font-size: var(--font-size-body);
  font-weight: 600;
  line-height: 1.3;
}

.message-text {
  margin: 0;
  color: var(--color-message-text);
  font-size: var(--font-size-body);
  font-weight: 500;
  line-height: 1.55;
  overflow-wrap: anywhere;
}

.message-item.has-title .message-text {
  font-size: var(--font-size-secondary);
  font-weight: 400;
}

.message-close {
  display: grid;
  width: var(--control-height-default);
  height: var(--control-height-default);
  border: 0;
  border-radius: var(--radius-control);
  color: var(--color-text-muted);
  background: rgb(255 255 255 / 52%);
  cursor: pointer;
  place-items: center;
  transition:
    color 180ms ease-in-out,
    background-color 180ms ease-in-out;
}

.message-close:hover {
  color: var(--color-heading);
  background: rgb(255 255 255 / 86%);
}

.message-close:focus-visible {
  outline: 0;
  box-shadow: var(--shadow-focus);
}

.message-close i {
  font-size: 16px;
  line-height: 1;
}

.message-item::after {
  position: absolute;
  right: 0;
  bottom: 0;
  left: 0;
  height: 3px;
  background: var(--message-color);
  content: '';
  opacity: 0.45;
  transform-origin: left;
  animation: message-life var(--message-duration) linear both;
}

/* ============ 消息动画 ============ */
@keyframes message-in {
  from {
    opacity: 0;
    transform: translate3d(0, -18px, 0) scale(0.97);
  }

  to {
    opacity: 1;
    transform: translate3d(0, 0, 0) scale(1);
  }
}

@keyframes message-out {
  to {
    opacity: 0;
    transform: translate3d(0, -12px, 0) scale(0.97);
  }
}

@keyframes message-life {
  to {
    transform: scaleX(0);
  }
}

/* ============ 手机样式 ============ */
@media (max-width: 560px) {
  .message-region {
    top: var(--space-4);
    width: min(320px, calc(100vw - 48px));
    gap: var(--space-2);
  }

  .message-item {
    gap: var(--space-2);
    padding: 10px var(--space-3);
    border-radius: var(--radius-card);
  }

  .message-icon {
    width: 28px;
    height: 28px;
  }

  .message-icon i {
    font-size: 15px;
  }

  .message-close {
    width: 36px;
    height: 36px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .message-item,
  .message-item::after {
    animation-duration: 0.01ms !important;
  }
}
</style>
