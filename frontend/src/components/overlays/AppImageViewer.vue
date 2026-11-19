<script setup lang="ts">
// 这个组件负责：全屏放大查看图片，并提供缩放、旋转和前后切换。

import { computed, nextTick, onUnmounted, ref, watch } from 'vue'

export interface ViewerImage {
  key: string | number
  src: string
  alt: string
  meta?: string
}

const props = withDefaults(
  defineProps<{
    modelValue: boolean
    images: ViewerImage[]
    activeIndex: number
    title?: string
  }>(),
  {
    title: '图片预览',
  },
)

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  change: [index: number]
}>()

const scale = ref(1)
const rotation = ref(0)
const detailsOpen = ref(false)
const isUiHidden = ref(false)
const failedImageKey = ref<string | number | null>(null)
const viewerRoot = ref<HTMLElement | null>(null)

let hideUiTimer: ReturnType<typeof setTimeout> | undefined
let isViewerRegistered = false
let originalBodyOverflow = ''
let previousFocusedElement: HTMLElement | null = null
let touchStartX: number | null = null
let touchStartY: number | null = null
let touchStartTime = 0

const minimumSwipeDistance = 56
const maximumSwipeDuration = 700

const currentImage = computed(() => props.images[props.activeIndex] ?? null)
const canGoPrevious = computed(() => props.activeIndex > 0)
const canGoNext = computed(() => props.activeIndex < props.images.length - 1)
const scaleText = computed(() => `${Math.round(scale.value * 100)}%`)
const imageTransform = computed(() => ({
  transform: `scale(${scale.value}) rotate(${rotation.value}deg)`,
}))

function resetTransform() {
  scale.value = 1
  rotation.value = 0
}

watch([() => props.modelValue, () => props.activeIndex], ([isOpen]) => {
  if (!isOpen) return
  resetTransform()
  failedImageKey.value = null
})

watch(
  () => props.modelValue,
  (isOpen) => {
    clearUiHideTimer()
    isUiHidden.value = false
    detailsOpen.value = false
    if (isOpen) resetUiHideTimer()
  },
  { immediate: true },
)

watch(detailsOpen, (isOpen) => {
  isUiHidden.value = false
  clearUiHideTimer()
  if (!isOpen && props.modelValue) resetUiHideTimer()
})

function closeViewer() {
  clearUiHideTimer()
  resetTouchGesture()
  emit('update:modelValue', false)
}

function registerViewer() {
  if (isViewerRegistered) return
  isViewerRegistered = true
  originalBodyOverflow = document.body.style.overflow
  previousFocusedElement =
    document.activeElement instanceof HTMLElement ? document.activeElement : null
  document.body.style.overflow = 'hidden'

  nextTick(() => {
    viewerRoot.value?.querySelector<HTMLElement>('[data-viewer-close]')?.focus()
  })
}

function unregisterViewer(restoreFocus = true) {
  if (!isViewerRegistered) return
  isViewerRegistered = false
  document.body.style.overflow = originalBodyOverflow

  if (restoreFocus) {
    nextTick(() => {
      if (previousFocusedElement?.isConnected) previousFocusedElement.focus()
    })
  }
}

function clearUiHideTimer() {
  if (hideUiTimer === undefined) return
  clearTimeout(hideUiTimer)
  hideUiTimer = undefined
}

// 鼠标停止移动后收起界面，让图片成为视觉中心；详情打开时始终保留操作入口。
function resetUiHideTimer() {
  clearUiHideTimer()
  isUiHidden.value = false
  if (!props.modelValue || detailsOpen.value) return

  hideUiTimer = setTimeout(() => {
    if (props.modelValue && !detailsOpen.value) isUiHidden.value = true
  }, 3000)
}

function changeImage(index: number) {
  if (index < 0 || index >= props.images.length || index === props.activeIndex) return
  emit('change', index)
}

function zoomBy(amount: number) {
  scale.value = Math.min(3, Math.max(0.5, Number((scale.value + amount).toFixed(2))))
}

function rotateImage() {
  // 角度持续累加，避免从 270° 归零时被浏览器插值成反向旋转。
  rotation.value += 90
}

function handleWheel(event: WheelEvent) {
  zoomBy(event.deltaY < 0 ? 0.15 : -0.15)
}

function resetTouchGesture() {
  touchStartX = null
  touchStartY = null
  touchStartTime = 0
}

function handleTouchStart(event: TouchEvent) {
  if (event.touches.length !== 1) {
    resetTouchGesture()
    return
  }

  const touch = event.touches[0]
  if (!touch) return

  touchStartX = touch.clientX
  touchStartY = touch.clientY
  touchStartTime = Date.now()
}

function handleTouchEnd(event: TouchEvent) {
  const touch = event.changedTouches[0]
  if (touchStartX === null || touchStartY === null || !touch) {
    resetTouchGesture()
    return
  }

  const distanceX = touch.clientX - touchStartX
  const distanceY = touch.clientY - touchStartY
  const duration = Date.now() - touchStartTime
  resetTouchGesture()

  // 只有快速且方向明确的横向滑动才切图，避免点击和上下滑动被误判。
  if (
    duration > maximumSwipeDuration ||
    Math.abs(distanceX) < minimumSwipeDistance ||
    Math.abs(distanceX) <= Math.abs(distanceY) * 1.25
  ) {
    return
  }

  if (distanceX < 0 && canGoNext.value) {
    changeImage(props.activeIndex + 1)
  } else if (distanceX > 0 && canGoPrevious.value) {
    changeImage(props.activeIndex - 1)
  }
}

function handleKeydown(event: KeyboardEvent) {
  if (event.defaultPrevented || event.ctrlKey || event.altKey || event.metaKey) return
  resetUiHideTimer()

  if (event.key === 'Escape') {
    event.preventDefault()
    closeViewer()
  } else if (event.key === 'Tab') {
    const focusableElements = Array.from(
      viewerRoot.value?.querySelectorAll<HTMLElement>('button:not(:disabled), [tabindex]:not([tabindex="-1"])') ?? [],
    ).filter((element) => element.getClientRects().length > 0)
    const firstElement = focusableElements[0]
    const lastElement = focusableElements.at(-1)

    if (!focusableElements.length) {
      event.preventDefault()
      viewerRoot.value?.focus()
    } else if (event.shiftKey && document.activeElement === firstElement) {
      event.preventDefault()
      lastElement?.focus()
    } else if (!event.shiftKey && document.activeElement === lastElement) {
      event.preventDefault()
      firstElement?.focus()
    }
  } else if (event.key === 'ArrowLeft' && canGoPrevious.value) {
    event.preventDefault()
    changeImage(props.activeIndex - 1)
  } else if (event.key === 'ArrowRight' && canGoNext.value) {
    event.preventDefault()
    changeImage(props.activeIndex + 1)
  } else if (event.key === '+' || event.key === '=') {
    event.preventDefault()
    zoomBy(0.25)
  } else if (event.key === '-') {
    event.preventDefault()
    zoomBy(-0.25)
  } else if (event.key === '0') {
    event.preventDefault()
    resetTransform()
  }
}

function markImageFailed() {
  failedImageKey.value = currentImage.value?.key ?? null
}

onUnmounted(() => {
  clearUiHideTimer()
  resetTouchGesture()
  unregisterViewer(false)
})

watch(
  () => props.modelValue,
  (isOpen) => {
    if (isOpen) {
      registerViewer()
      return
    }

    unregisterViewer()
  },
  { immediate: true },
)
</script>

<template>
  <Teleport to="body">
    <Transition name="image-viewer-fade">
      <div v-if="modelValue" class="image-viewer-overlay">
        <section
          ref="viewerRoot"
          class="app-image-viewer"
          :class="{ 'is-ui-hidden': isUiHidden }"
          role="dialog"
          aria-modal="true"
          :aria-label="title"
          tabindex="-1"
          @keydown="handleKeydown"
          @mousedown.self="closeViewer"
          @mousemove="resetUiHideTimer"
          @touchmove.passive="resetUiHideTimer"
          @mouseleave="clearUiHideTimer"
        >
      <!-- ============ 顶部文件摘要 ============ -->
      <header class="viewer-toolbar viewer-ui" @mousedown.stop>
        <div class="viewer-file-info">
          <strong :title="currentImage?.alt">{{ currentImage?.alt || title }}</strong>
          <span>
            {{ currentImage?.meta || '图片预览' }}
            · {{ images.length ? `${activeIndex + 1} / ${images.length}` : '0 / 0' }}
          </span>
        </div>
        <div class="viewer-actions">
          <slot
            name="actions"
            :image="currentImage"
            :index="activeIndex"
            :count="images.length"
          ></slot>
          <button
            class="viewer-close"
            data-viewer-close
            type="button"
            aria-label="关闭图片预览"
            @click="closeViewer"
          >
            <i class="bi bi-x-lg" aria-hidden="true"></i>
          </button>
        </div>
      </header>

      <div class="viewer-workspace" @mousedown.self="closeViewer">
        <!-- ============ 图片画布 ============ -->
        <section
          class="viewer-stage"
          aria-label="大图预览"
          @wheel.prevent="handleWheel"
          @mousedown.self="closeViewer"
          @touchstart.passive="handleTouchStart"
          @touchend.passive="handleTouchEnd"
          @touchcancel="resetTouchGesture"
        >
          <img
            v-if="currentImage && failedImageKey !== currentImage.key"
            :key="currentImage.key"
            :src="currentImage.src"
            :alt="currentImage.alt"
            :style="imageTransform"
            draggable="false"
            @error="markImageFailed"
          />
          <div v-else class="viewer-fallback" role="img" aria-label="图片加载失败">
            <i class="bi bi-image" aria-hidden="true"></i>
            <strong>{{ currentImage ? '图片暂时无法加载' : '没有可查看的图片' }}</strong>
          </div>
        </section>

        <!-- ============ 右侧业务详情 ============ -->
        <Transition name="viewer-details">
          <aside
            v-if="$slots.details && detailsOpen"
            class="viewer-details viewer-ui"
            @mousedown.stop
          >
            <!-- 切换图片时只替换详情内容，侧栏本身保持稳定，避免整个面板反复进出。 -->
            <Transition name="app-fade-slide" mode="out-in">
              <div :key="currentImage?.key" class="viewer-details-content">
                <slot
                  name="details"
                  :image="currentImage"
                  :index="activeIndex"
                  :count="images.length"
                ></slot>
              </div>
            </Transition>
          </aside>
        </Transition>
      </div>

      <!-- ============ 底部查看工具 ============ -->
          <footer class="viewer-controls viewer-ui" aria-label="图片查看工具" @mousedown.stop>
        <button
          type="button"
          aria-label="查看上一张图片"
          :disabled="!canGoPrevious"
          @click="changeImage(activeIndex - 1)"
        >
          <i class="bi bi-chevron-left" aria-hidden="true"></i>
        </button>
        <button
          type="button"
          aria-label="查看下一张图片"
          :disabled="!canGoNext"
          @click="changeImage(activeIndex + 1)"
        >
          <i class="bi bi-chevron-right" aria-hidden="true"></i>
        </button>
        <span class="viewer-divider" aria-hidden="true"></span>
        <button
          type="button"
          aria-label="缩小图片"
          :disabled="scale <= 0.5"
          @click="zoomBy(-0.25)"
        >
          <i class="bi bi-zoom-out" aria-hidden="true"></i>
        </button>
        <span class="viewer-scale">{{ scaleText }}</span>
        <button type="button" aria-label="放大图片" :disabled="scale >= 3" @click="zoomBy(0.25)">
          <i class="bi bi-zoom-in" aria-hidden="true"></i>
        </button>
        <button type="button" aria-label="顺时针旋转图片" @click="rotateImage">
          <i class="bi bi-arrow-clockwise" aria-hidden="true"></i>
        </button>
        <button type="button" aria-label="恢复图片比例" @click="resetTransform">
          <i class="bi bi-aspect-ratio" aria-hidden="true"></i>
        </button>
        <template v-if="$slots.details">
          <span class="viewer-divider" aria-hidden="true"></span>
          <button
            class="viewer-details-toggle"
            type="button"
            :aria-label="detailsOpen ? '收起图片详情' : '展开图片详情'"
            :aria-pressed="detailsOpen"
            :class="{ 'is-active': detailsOpen }"
            @click="detailsOpen = !detailsOpen"
          >
            <i class="bi bi-info-circle" aria-hidden="true"></i>
          </button>
        </template>
          </footer>
        </section>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.image-viewer-overlay {
  position: fixed;
  z-index: 1000;
  inset: 0;
  overflow: hidden;
  background: rgb(15 23 42 / 42%);
  backdrop-filter: blur(3px);
}

.image-viewer-fade-enter-active,
.image-viewer-fade-leave-active {
  transition: opacity 180ms ease-in-out;
}

.image-viewer-fade-enter-from,
.image-viewer-fade-leave-to {
  opacity: 0;
}

.app-image-viewer {
  position: relative;
  width: 100%;
  height: 100%;
  min-height: 0;
  color: var(--color-text);
  cursor: default;
  outline: 0;
}

.app-image-viewer.is-ui-hidden {
  cursor: none;
}

.viewer-ui {
  opacity: 1;
  transition: opacity 220ms ease, transform 260ms ease;
}

.app-image-viewer.is-ui-hidden .viewer-ui {
  opacity: 0;
  pointer-events: none;
}

.viewer-toolbar {
  position: absolute;
  z-index: 4;
  top: var(--space-6);
  right: var(--space-6);
  left: var(--space-6);
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: var(--space-3);
  pointer-events: none;
}

.app-image-viewer.is-ui-hidden .viewer-toolbar {
  transform: translateY(-20px);
}

.viewer-file-info,
.viewer-actions,
.viewer-controls {
  border: 1px solid var(--color-border);
  background: color-mix(in srgb, var(--color-surface) 92%, transparent);
  box-shadow: var(--shadow-dropdown);
  backdrop-filter: blur(12px);
}

.viewer-file-info {
  display: grid;
  min-width: 0;
  max-width: min(52vw, 560px);
  margin-right: auto;
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius-card);
  gap: 2px;
  pointer-events: auto;
}

.viewer-file-info strong,
.viewer-file-info span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.viewer-file-info strong {
  color: var(--color-heading);
  font-size: var(--font-size-secondary);
}

.viewer-file-info span {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

.viewer-actions {
  display: flex;
  gap: var(--space-1);
  padding: var(--space-1);
  border-radius: var(--radius-card);
  pointer-events: auto;
}

/* 图标按钮与现有刷新按钮保持相同的尺寸、圆角和交互反馈。 */
.viewer-close,
.viewer-actions :slotted(.viewer-action-button) {
  display: grid;
  width: var(--control-height-default);
  height: var(--control-height-default);
  padding: 0;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  color: var(--color-text-muted);
  background: var(--color-surface);
  cursor: pointer;
  place-items: center;
  transition: var(--transition-hover);
}

.viewer-close:hover,
.viewer-actions :slotted(.viewer-action-button:hover:not(:disabled)) {
  border-color: var(--color-hover-border);
  color: var(--color-primary);
  background: var(--color-hover-background);
  box-shadow: var(--shadow-card-hover);
}

.viewer-close:focus-visible,
.viewer-actions :slotted(.viewer-action-button:focus-visible) {
  border-color: var(--color-hover-border);
}

.viewer-actions :slotted(.viewer-action-button.is-danger:hover:not(:disabled)) {
  border-color: var(--color-danger);
  color: var(--color-danger);
  background: var(--color-danger-soft);
  box-shadow: 0 10px 24px color-mix(in srgb, var(--color-danger) 18%, transparent);
}

.viewer-actions :slotted(.viewer-action-button.is-danger:focus-visible) {
  border-color: var(--color-danger);
  color: var(--color-danger);
  background: var(--color-danger-soft);
}

.viewer-actions :slotted(.viewer-action-button:disabled) {
  cursor: not-allowed;
  opacity: 0.45;
}

.viewer-controls {
  position: absolute;
  z-index: 4;
  bottom: var(--space-6);
  left: 50%;
  display: flex;
  align-items: center;
  gap: var(--space-1);
  padding: var(--space-1);
  border-radius: var(--radius-card);
  transform: translateX(-50%);
}

.app-image-viewer.is-ui-hidden .viewer-controls {
  transform: translate(-50%, 20px);
}

.viewer-controls button {
  display: grid;
  width: var(--control-height-default);
  height: var(--control-height-default);
  padding: 0;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  color: var(--color-text-muted);
  background: var(--color-surface);
  cursor: pointer;
  place-items: center;
  transition: var(--transition-hover);
}

.viewer-controls button:hover:not(:disabled) {
  border-color: var(--color-hover-border);
  color: var(--color-primary);
  background: var(--color-hover-background);
  box-shadow: var(--shadow-card-hover);
}

.viewer-controls button:focus-visible {
  border-color: var(--color-hover-border);
}

.viewer-controls .viewer-details-toggle.is-active {
  border-color: var(--color-hover-border);
  color: var(--color-primary);
  background: var(--color-primary-soft);
}

.viewer-controls button:disabled {
  cursor: not-allowed;
  opacity: 0.45;
}

.viewer-divider {
  width: 1px;
  height: 22px;
  margin: 0 var(--space-1);
  background: var(--color-divider);
}

.viewer-scale {
  min-width: 48px;
  font-size: var(--font-size-caption);
  font-weight: 600;
  text-align: center;
}

.viewer-workspace {
  position: relative;
  display: block;
  width: 100%;
  height: 100%;
  min-height: 0;
}

.viewer-stage {
  display: flex;
  width: 100%;
  height: 100%;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  padding: 76px 60px 88px;
  touch-action: pan-y;
}

.viewer-stage img {
  display: block;
  width: auto;
  height: auto;
  max-width: 100%;
  max-height: 100%;
  border-radius: var(--radius-small);
  object-fit: contain;
  box-shadow: var(--shadow-modal);
  user-select: none;
  transition: transform 160ms ease;
  transform-origin: center;
  animation: viewer-image-enter 260ms cubic-bezier(0.22, 1, 0.36, 1) both;
}

.viewer-fallback {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  color: var(--color-text-muted);
  flex-direction: column;
}

.viewer-fallback i {
  font-size: var(--font-size-metric);
}

.viewer-details {
  position: absolute;
  z-index: 5;
  top: 50%;
  right: var(--space-6);
  width: 320px;
  max-width: calc(100vw - var(--space-6) - var(--space-6));
  border-radius: var(--radius-panel);
  transform: translateY(-50%);
}

.viewer-details-content {
  min-height: 0;
}

.viewer-details-enter-active,
.viewer-details-leave-active {
  transition: opacity 220ms ease, transform 280ms cubic-bezier(0.22, 1, 0.36, 1);
}

.viewer-details-enter-from,
.viewer-details-leave-to {
  opacity: 0;
  transform: translate(calc(100% + var(--space-6)), -50%);
}

@keyframes viewer-image-enter {
  from {
    opacity: 0;
  }

  to {
    opacity: 1;
  }
}

@media (max-width: 900px) {
  .viewer-stage {
    padding: 72px var(--space-5) 76px;
  }

  .viewer-details {
    top: 50%;
    right: var(--space-4);
    bottom: auto;
    left: var(--space-4);
    width: auto;
    max-width: none;
    border-radius: var(--radius-panel);
    transform: translateY(-50%);
  }

  .viewer-details-enter-from,
  .viewer-details-leave-to {
    transform: translateY(calc(-50% + 14px));
  }
}

@media (max-width: 620px) {
  .viewer-toolbar {
    top: var(--space-2);
    right: var(--space-2);
    left: var(--space-2);
    gap: var(--space-2);
  }

  .viewer-file-info {
    max-width: calc(100% - var(--control-height-large) - var(--space-2));
    padding: var(--space-2);
  }

  .viewer-file-info span {
    display: none;
  }

  .viewer-close,
  .viewer-actions :slotted(.viewer-action-button),
  .viewer-controls button {
    width: var(--control-height-large);
    height: var(--control-height-large);
  }

  .viewer-scale {
    display: none;
  }

  .viewer-stage {
    padding: 58px var(--space-2) 64px;
  }

  .viewer-controls {
    bottom: var(--space-2);
    max-width: calc(100% - var(--space-2) - var(--space-2));
    gap: 0;
  }

  .viewer-divider {
    margin-inline: 2px;
  }
}

@media (max-width: 340px) {
  .viewer-controls button {
    width: var(--control-height-default);
    height: var(--control-height-default);
  }
}

@media (prefers-reduced-motion: reduce) {
  .viewer-ui,
  .viewer-details,
  .viewer-stage img,
  .viewer-close,
  .viewer-controls button {
    animation: none !important;
    transition-duration: 0.01ms !important;
  }
}
</style>
