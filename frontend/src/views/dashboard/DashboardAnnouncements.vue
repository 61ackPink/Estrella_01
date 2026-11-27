<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'

import AppIconButton from '@/components/actions/AppIconButton.vue'

// 公告暂由前端维护，接入接口时可替换此处的数据源。
const announcements = [
  '欢迎使用 Estrella 工作台。',
  '商品资料可在商品主档集中维护。',
  '常用图片可从图片资源中查找。',
]

const activeIndex = ref(0)
const isPaused = ref(false)
const isHovered = ref(false)
const isFocused = ref(false)
let timer: number | undefined

function showNext() {
  activeIndex.value = (activeIndex.value + 1) % announcements.length
}

function handleFocusOut(event: FocusEvent) {
  const container = event.currentTarget as HTMLElement
  isFocused.value = event.relatedTarget instanceof Node && container.contains(event.relatedTarget)
}

onMounted(() => {
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)')
  timer = window.setInterval(() => {
    if (document.hidden || reducedMotion.matches || isPaused.value || isHovered.value || isFocused.value) return

    showNext()
  }, 5000)
})

onUnmounted(() => window.clearInterval(timer))
</script>

<template>
  <section class="dashboard-announcements" aria-label="工作台公告" @pointerenter="isHovered = true"
    @pointerleave="isHovered = false" @focusin="isFocused = true" @focusout="handleFocusOut">
    <span class="announcement-label"><i class="bi bi-megaphone" aria-hidden="true"></i> 公告</span>
    <div class="announcement-message" :aria-live="isPaused || isFocused ? 'polite' : 'off'">
      <Transition name="announcement-slide">
        <p :key="activeIndex">{{ announcements[activeIndex] }}</p>
      </Transition>
    </div>
    <div class="announcement-actions">
      <AppIconButton size="small" :label="isPaused ? '继续轮播公告' : '暂停轮播公告'" @click="isPaused = !isPaused">
        <i class="bi" :class="isPaused ? 'bi-play-fill' : 'bi-pause-fill'" aria-hidden="true"></i>
      </AppIconButton>
      <AppIconButton size="small" label="下一条公告" @click="showNext">
        <i class="bi bi-chevron-right" aria-hidden="true"></i>
      </AppIconButton>
    </div>
  </section>
</template>

<style scoped>
.dashboard-announcements {
  display: flex;
  min-width: 0;
  min-height: var(--control-height-default);
  box-sizing: border-box;
  align-items: center;
  gap: var(--space-3);
  padding-inline: var(--space-3) var(--space-1);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  background: var(--color-surface);
}

.announcement-label {
  display: inline-flex;
  flex: none;
  align-items: center;
  gap: var(--space-2);
  color: var(--color-primary);
  font-weight: 600;
}

.announcement-message {
  display: grid;
  min-width: 0;
  flex: 1;
  overflow: hidden;
}

.announcement-message p {
  grid-area: 1 / 1;
  align-self: center;
  margin: 0;
  overflow-wrap: anywhere;
  color: var(--color-text);
  line-height: 1.5;
}

.announcement-actions {
  display: flex;
  flex: none;
  align-items: center;
}

.announcement-slide-enter-active,
.announcement-slide-leave-active {
  transition: opacity 180ms ease-in-out, transform 180ms ease-in-out;
}

.announcement-slide-enter-from {
  opacity: 0;
  transform: translateY(100%);
}

.announcement-slide-leave-to {
  opacity: 0;
  transform: translateY(-100%);
}

@media (max-width: 620px) {
  .announcement-message {
    min-height: 3em;
  }
}

@media (prefers-reduced-motion: reduce) {

  .announcement-slide-enter-active,
  .announcement-slide-leave-active {
    transition: none;
  }
}
</style>
