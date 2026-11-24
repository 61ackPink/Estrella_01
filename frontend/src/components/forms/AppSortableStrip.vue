<script setup lang="ts">
// 全项目共用的横向拖动排序条，统一鼠标、触摸、键盘和无障碍反馈

import {
  nextTick,
  onBeforeUpdate,
  onMounted,
  onUnmounted,
  ref,
  useId,
  watch,
} from 'vue'

import AppIconButton from '@/components/actions/AppIconButton.vue'

type SortableKey = string | number

const props = withDefaults(defineProps<{
  itemKeys: SortableKey[]
  label: string
  disabled?: boolean
  itemWidth?: string
  itemLabel?: (itemKey: SortableKey, index: number) => string
}>(), {
  disabled: false,
  itemWidth: '156px',
})

const emit = defineEmits<{
  reorder: [fromIndex: number, toIndex: number]
}>()

const viewport = ref<HTMLElement | null>(null)
const itemElements = ref<HTMLElement[]>([])
const draggingIndex = ref<number | null>(null)
const targetIndex = ref<number | null>(null)
const dragOffsetX = ref(0)
const liveMessage = ref('')
const canScrollBackward = ref(false)
const canScrollForward = ref(false)
const instructionId = `${useId()}-instructions`
let activePointerId: number | null = null
let dragStartX = 0
let resizeObserver: ResizeObserver | null = null

onBeforeUpdate(() => {
  itemElements.value = []
})

function getItemLabel(itemKey: SortableKey, index: number) {
  return props.itemLabel?.(itemKey, index) || `第 ${index + 1} 项`
}

function announceMove(fromIndex: number, toIndex: number) {
  const itemKey = props.itemKeys[fromIndex]
  if (itemKey === undefined) return
  liveMessage.value = `${getItemLabel(itemKey, fromIndex)}已移动到第 ${toIndex + 1} 位`
}

function emitReorder(fromIndex: number, toIndex: number) {
  if (
    props.disabled
    || fromIndex === toIndex
    || fromIndex < 0
    || toIndex < 0
    || fromIndex >= props.itemKeys.length
    || toIndex >= props.itemKeys.length
  ) return

  announceMove(fromIndex, toIndex)
  emit('reorder', fromIndex, toIndex)
}

function updateTargetFromPoint(event: PointerEvent) {
  const elements = document.elementsFromPoint(event.clientX, event.clientY)
  const target = elements
    .map((element) => element.closest<HTMLElement>('[data-sortable-index]'))
    .find((element): element is HTMLElement => Boolean(element))
  const nextIndex = Number(target?.dataset.sortableIndex)

  if (Number.isInteger(nextIndex) && nextIndex >= 0 && nextIndex < props.itemKeys.length) {
    targetIndex.value = nextIndex
  }
}

function autoScroll(event: PointerEvent) {
  const currentViewport = viewport.value
  if (!currentViewport) return

  const bounds = currentViewport.getBoundingClientRect()
  const edgeSize = Math.min(56, bounds.width * 0.16)
  const distanceFromLeft = event.clientX - bounds.left
  const distanceFromRight = bounds.right - event.clientX

  if (distanceFromLeft < edgeSize) {
    currentViewport.scrollLeft -= Math.ceil((edgeSize - distanceFromLeft) / 4)
  } else if (distanceFromRight < edgeSize) {
    currentViewport.scrollLeft += Math.ceil((edgeSize - distanceFromRight) / 4)
  }
}

function updateScrollControls() {
  const currentViewport = viewport.value
  if (!currentViewport) return

  const maxScrollLeft = currentViewport.scrollWidth - currentViewport.clientWidth
  canScrollBackward.value = currentViewport.scrollLeft > 2
  canScrollForward.value = maxScrollLeft > 2 && currentViewport.scrollLeft < maxScrollLeft - 2
}

function scrollViewport(direction: -1 | 1) {
  const currentViewport = viewport.value
  if (!currentViewport) return

  currentViewport.scrollBy({
    left: direction * Math.max(currentViewport.clientWidth * .72, 160),
    behavior: 'smooth',
  })
}

function startPointerSort(event: PointerEvent, index: number) {
  if (props.disabled || props.itemKeys.length < 2) return
  if (event.pointerType === 'mouse' && event.button !== 0) return
  if (
    event.target instanceof Element
    && event.target.closest('button, a, input, select, textarea, [data-sortable-ignore]')
  ) return

  event.preventDefault()
  activePointerId = event.pointerId
  dragStartX = event.clientX
  dragOffsetX.value = 0
  draggingIndex.value = index
  targetIndex.value = index
  if (event.currentTarget instanceof HTMLElement) {
    event.currentTarget.setPointerCapture?.(event.pointerId)
  }
}

function movePointerSort(event: PointerEvent) {
  if (activePointerId !== event.pointerId || draggingIndex.value === null) return
  event.preventDefault()
  dragOffsetX.value = event.clientX - dragStartX
  updateTargetFromPoint(event)
  autoScroll(event)
}

function finishPointerSort(event: PointerEvent, shouldCommit = true) {
  if (activePointerId !== event.pointerId || draggingIndex.value === null) return

  const fromIndex = draggingIndex.value
  const toIndex = targetIndex.value ?? fromIndex
  activePointerId = null
  draggingIndex.value = null
  targetIndex.value = null
  dragOffsetX.value = 0

  if (shouldCommit) emitReorder(fromIndex, toIndex)
}

function handleKeyboardSort(event: KeyboardEvent, index: number) {
  if (props.disabled || props.itemKeys.length < 2) return

  let nextIndex = index
  if (event.key === 'ArrowLeft') nextIndex = Math.max(0, index - 1)
  else if (event.key === 'ArrowRight') nextIndex = Math.min(props.itemKeys.length - 1, index + 1)
  else if (event.key === 'Home') nextIndex = 0
  else if (event.key === 'End') nextIndex = props.itemKeys.length - 1
  else return

  event.preventDefault()
  if (nextIndex === index) return
  emitReorder(index, nextIndex)

  void nextTick(() => {
    itemElements.value[nextIndex]?.focus()
  })
}

watch(
  () => props.itemKeys.length,
  () => void nextTick(updateScrollControls),
)

onMounted(() => {
  void nextTick(updateScrollControls)
  if ('ResizeObserver' in window && viewport.value) {
    resizeObserver = new ResizeObserver(updateScrollControls)
    resizeObserver.observe(viewport.value)
  }
})

onUnmounted(() => {
  resizeObserver?.disconnect()
})
</script>

<template>
  <div class="app-sortable-strip">
    <p :id="instructionId" class="sortable-instructions">
      直接拖动项目调整顺序；键盘可使用左右方向键、Home 和 End。
    </p>
    <div
      ref="viewport"
      class="sortable-viewport"
      :aria-label="label"
      role="list"
      :style="{ '--app-sortable-item-width': itemWidth }"
      @scroll="updateScrollControls"
    >
      <article
        v-for="(itemKey, index) in itemKeys"
        :key="itemKey"
        class="sortable-item"
        :class="{
          'is-sortable': !disabled && itemKeys.length > 1,
          'is-dragging': draggingIndex === index,
          'is-target-before': targetIndex === index && draggingIndex !== null && draggingIndex > index,
          'is-target-after': targetIndex === index && draggingIndex !== null && draggingIndex < index,
        }"
        :ref="(element) => { if (element) itemElements[index] = element as HTMLElement }"
        :data-sortable-index="index"
        role="listitem"
        :tabindex="!disabled && itemKeys.length > 1 ? 0 : -1"
        :aria-label="`调整${getItemLabel(itemKey, index)}顺序，当前位置 ${index + 1}/${itemKeys.length}`"
        :aria-describedby="instructionId"
        :style="draggingIndex === index ? { transform: `translateX(${dragOffsetX}px)` } : undefined"
        @pointerdown="startPointerSort($event, index)"
        @pointermove="movePointerSort"
        @pointerup="finishPointerSort($event)"
        @pointercancel="finishPointerSort($event, false)"
        @keydown="handleKeyboardSort($event, index)"
      >
        <div class="sortable-content">
          <slot name="item" :item-key="itemKey" :index="index"></slot>
        </div>
      </article>
    </div>
    <AppIconButton v-if="canScrollBackward" class="strip-scroll-button is-backward" label="向前查看更多已选项"
      size="small" variant="floating" @click="scrollViewport(-1)">
      <i class="bi bi-chevron-left" aria-hidden="true"></i>
    </AppIconButton>
    <AppIconButton v-if="canScrollForward" class="strip-scroll-button is-forward" label="向后查看更多已选项"
      size="small" variant="floating" @click="scrollViewport(1)">
      <i class="bi bi-chevron-right" aria-hidden="true"></i>
    </AppIconButton>
    <p class="sortable-live" aria-live="polite">{{ liveMessage }}</p>
  </div>
</template>

<style scoped>
.app-sortable-strip {
  position: relative;
  min-width: 0;
}

.sortable-viewport {
  display: flex;
  min-width: 0;
  gap: var(--space-2);
  padding: 2px 2px var(--space-1);
  overflow-x: auto;
  overscroll-behavior-x: contain;
  scroll-behavior: smooth;
  scrollbar-width: none;
}

.sortable-viewport::-webkit-scrollbar {
  display: none;
}

.sortable-item {
  position: relative;
  width: var(--app-sortable-item-width);
  min-width: var(--app-sortable-item-width);
  flex: 0 0 var(--app-sortable-item-width);
}

.sortable-item.is-sortable {
  cursor: grab;
  touch-action: pan-y;
  user-select: none;
}

.sortable-item.is-sortable:active {
  cursor: grabbing;
}

.sortable-item:focus-visible {
  outline: none;
}

.sortable-item:focus-visible .sortable-content {
  box-shadow: var(--shadow-focus);
}

.sortable-item::before,
.sortable-item::after {
  position: absolute;
  z-index: 3;
  top: 0;
  bottom: 0;
  width: 3px;
  border-radius: var(--radius-round);
  background: var(--color-primary);
  content: '';
}

.sortable-item::before {
  left: calc(var(--space-2) * -0.5 - 2px);
  opacity: 0;
}

.sortable-item::after {
  right: calc(var(--space-2) * -0.5 - 2px);
  opacity: 0;
}

.sortable-item.is-target-before::before,
.sortable-item.is-target-after::after {
  opacity: 1;
}

.sortable-item.is-dragging {
  z-index: 4;
  opacity: .66;
  pointer-events: none;
}

.sortable-content {
  min-width: 0;
  border-radius: var(--radius-card);
}

.sortable-item.is-dragging .sortable-content {
  box-shadow: var(--shadow-card);
}

.strip-scroll-button {
  position: absolute;
  z-index: 6;
  top: 50%;
  transform: translateY(-50%);
}

.strip-scroll-button.is-backward {
  left: var(--space-1);
}

.strip-scroll-button.is-forward {
  right: var(--space-1);
}

.sortable-instructions,
.sortable-live {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  border: 0;
  white-space: nowrap;
}

@media (prefers-reduced-motion: reduce) {
  .sortable-viewport {
    scroll-behavior: auto;
  }
}

</style>
