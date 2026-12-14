<script setup lang="ts">
// 全站共用的分段 Tab，滑块按激活按钮的真实尺寸定位，桌面与手机保持一致。

import { nextTick, onMounted, onUnmounted, ref, watch, type CSSProperties } from 'vue'

export interface AppTabOption {
  label: string
  value: string
}

const props = withDefaults(defineProps<{
  modelValue: string
  options: AppTabOption[]
  ariaLabel?: string
  variant?: 'segmented' | 'underline'
}>(), {
  ariaLabel: '页面切换',
  variant: 'segmented',
})

const emit = defineEmits<{
  'update:modelValue': [value: string]
}>()

const tabsRoot = ref<HTMLElement | null>(null)
const indicatorReady = ref(false)
const indicatorStyle = ref<CSSProperties>({
  '--tab-indicator-x': '0px',
  '--tab-indicator-width': '0px',
})
let resizeObserver: ResizeObserver | null = null
let indicatorFrame = 0

/** 只横向移动标签栏，让选中的标签露出来，避免把弹窗正文一起滚走。 */
function revealActiveTab(root: HTMLElement, button: HTMLElement) {
  if (root.scrollWidth <= root.clientWidth) return
  const start = button.offsetLeft
  const end = start + button.offsetWidth
  if (start < root.scrollLeft) root.scrollLeft = start
  else if (end > root.scrollLeft + root.clientWidth) root.scrollLeft = end - root.clientWidth
}

/** 两种标签都要跟随选中项，只有分段标签需要计算滑块的位置。 */
function updateIndicator() {
  const root = tabsRoot.value
  const activeButton = root?.querySelector<HTMLElement>('button[aria-selected="true"]')
  if (!root || !activeButton) return

  revealActiveTab(root, activeButton)
  if (props.variant !== 'segmented') return

  indicatorStyle.value = {
    '--tab-indicator-x': `${activeButton.offsetLeft}px`,
    '--tab-indicator-width': `${activeButton.offsetWidth}px`,
  }

  // 首次只完成定位，避免滑块从容器左上角误滑入；后续切换才播放位移动画。
  if (!indicatorReady.value) {
    cancelAnimationFrame(indicatorFrame)
    indicatorFrame = requestAnimationFrame(() => {
      indicatorReady.value = true
    })
  }
}

function scheduleIndicatorUpdate() {
  void nextTick(updateIndicator)
}

watch(
  () => [
    props.modelValue,
    props.variant,
    props.options.map((item) => `${item.value}:${item.label}`).join('|'),
  ],
  scheduleIndicatorUpdate,
  { flush: 'post' },
)

onMounted(() => {
  scheduleIndicatorUpdate()
  if (tabsRoot.value && typeof ResizeObserver !== 'undefined') {
    resizeObserver = new ResizeObserver(scheduleIndicatorUpdate)
    resizeObserver.observe(tabsRoot.value)
  }
  window.addEventListener('resize', scheduleIndicatorUpdate)
})

onUnmounted(() => {
  cancelAnimationFrame(indicatorFrame)
  resizeObserver?.disconnect()
  window.removeEventListener('resize', scheduleIndicatorUpdate)
})
</script>

<template>
  <div ref="tabsRoot" class="app-tabs" :class="[`is-${variant}`, { 'has-ready-indicator': indicatorReady }]"
    role="tablist" :aria-label="ariaLabel" :style="[{ '--tab-count': options.length }, indicatorStyle]">
    <span class="app-tabs-indicator" aria-hidden="true"></span>
    <button v-for="option in options" :key="option.value" type="button" role="tab"
      :aria-selected="modelValue === option.value" :class="{ 'is-active': modelValue === option.value }"
      @click="emit('update:modelValue', option.value)">
      {{ option.label }}
    </button>
  </div>
</template>

<style scoped>
.app-tabs {
  position: relative;
  display: grid;
  grid-template-columns: repeat(var(--tab-count), minmax(88px, 1fr));
  gap: var(--space-1);
  padding: var(--space-1);
  overflow: hidden;
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-card);
  background: var(--color-surface);
  box-shadow: var(--shadow-card)
}

.app-tabs-indicator {
  position: absolute;
  z-index: 0;
  top: var(--space-1);
  left: 0;
  width: var(--tab-indicator-width);
  height: var(--control-height-small);
  border-radius: var(--radius-control);
  background: var(--color-tab-active-background);
  box-shadow: var(--shadow-navigation-active);
  opacity: 0;
  transform: translate3d(var(--tab-indicator-x), 0, 0);
  transition: none;
  will-change: width, transform;
}

.app-tabs.has-ready-indicator .app-tabs-indicator {
  opacity: 1;
  transition:
    width 180ms ease-in-out,
    transform 180ms ease-in-out;
}

.app-tabs button {
  position: relative;
  z-index: 1;
  min-height: var(--control-height-small);
  padding: 0 var(--control-padding-inline);
  border: 0;
  border-radius: var(--radius-control);
  color: var(--color-tab-text);
  background: transparent;
  cursor: pointer;
  font-family: inherit;
  font-size: var(--font-size-tab);
  font-weight: var(--font-weight-tab);
  transition: color 180ms ease-in-out, background-color 180ms ease-in-out
}

.app-tabs button:hover:not(.is-active) {
  color: var(--color-tab-hover);
  background: var(--color-tab-hover-background)
}

.app-tabs button.is-active {
  color: var(--color-primary)
}

.app-tabs button:focus-visible {
  outline: 0;
  box-shadow: var(--shadow-focus)
}

.app-tabs.is-underline {
  display: flex;
  gap: var(--space-6);
  padding: 0;
  overflow: visible;
  border: 0;
  border-bottom: 1px solid var(--color-divider);
  border-radius: 0;
  background: transparent;
  box-shadow: none;
}

.is-underline .app-tabs-indicator {
  display: none;
}

.is-underline button {
  min-width: 0;
  min-height: var(--control-height-large);
  flex: 0 0 auto;
  padding: 0;
  border-radius: 0;
}

.is-underline button::after {
  position: absolute;
  right: 0;
  bottom: -1px;
  left: 0;
  height: 2px;
  background: var(--color-primary);
  content: '';
  opacity: 0;
  transform: scaleX(.4);
  transition: opacity 180ms ease-in-out, transform 180ms ease-in-out;
}

.is-underline button.is-active::after {
  opacity: 1;
  transform: scaleX(1);
}

@media (max-width: 820px) {
  .app-tabs {
    display: flex;
    min-width: 0;
    max-width: 100%;
    overflow-x: auto;
    scrollbar-width: none
  }

  .app-tabs::-webkit-scrollbar {
    display: none
  }

  .app-tabs button {
    min-width: 88px;
    flex: 1 0 auto;
    white-space: nowrap;
    padding-inline: var(--space-3)
  }

  .app-tabs.is-underline {
    gap: var(--space-5);
    overflow-x: auto;
  }

  .is-underline button {
    min-width: 0;
    flex: 0 0 auto;
  }

  .is-underline button.is-active {
    background: transparent;
  }
}

@media (prefers-reduced-motion: reduce) {
  .app-tabs.has-ready-indicator .app-tabs-indicator,
  .app-tabs button,
  .is-underline button::after {
    transition-duration: 0.01ms !important;
  }
}
</style>
