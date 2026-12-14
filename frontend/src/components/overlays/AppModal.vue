<script lang="ts">
// 多层弹窗共用同一个打开顺序，确保 Esc 只关闭最上层弹窗。
const openModalStack: symbol[] = []
let bodyLockCount = 0
let originalBodyOverflow = ''
</script>

<script setup lang="ts">
// 全项目共用的弹出层，负责遮罩、关闭操作和弹出层大小

import {
  nextTick,
  onMounted,
  onUnmounted,
  ref,
  watch,
} from 'vue'

import AppIconButton from '@/components/actions/AppIconButton.vue'

type ModalSize = 'small' | 'medium' | 'large' | 'wide'
type ModalPlacement = 'center' | 'right'

interface Props {
  modelValue: boolean
  title?: string
  size?: ModalSize
  placement?: ModalPlacement
  closeOnOverlay?: boolean
  bodyScroll?: boolean
  stableBody?: boolean | 'compact' | 'tall'
  closeDisabled?: boolean
  initialFocus?: string
  keepMounted?: boolean
  suspended?: boolean
  handoff?: boolean
}

const props = withDefaults(defineProps<Props>(), {
  title: '',
  size: 'medium',
  placement: 'center',
  closeOnOverlay: true,
  bodyScroll: true,
  stableBody: false,
  closeDisabled: false,
  initialFocus: '',
  keepMounted: false,
  suspended: false,
  handoff: false,
})

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  close: []
  'after-leave': []
}>()

const modalId = Symbol('app-modal')
const closeButton = ref<InstanceType<typeof AppIconButton> | null>(null)
const modalPanel = ref<HTMLElement | null>(null)
const isNested = ref(false)
let isRegistered = false
let previousFocusedElement: HTMLElement | null = null

// ============ 管理多层弹窗和页面滚动 ============
function registerModal() {
  if (isRegistered) return

  isRegistered = true
  previousFocusedElement = document.activeElement instanceof HTMLElement
    ? document.activeElement
    : null
  isNested.value = openModalStack.length > 0
  openModalStack.push(modalId)

  if (bodyLockCount === 0) {
    originalBodyOverflow = document.body.style.overflow
  }

  bodyLockCount += 1
  document.body.style.overflow = 'hidden'

  nextTick(() => {
    const initialElement = props.initialFocus
      ? modalPanel.value?.querySelector<HTMLElement>(props.initialFocus)
      : null
    ;(initialElement || closeButton.value)?.focus()
  })
}

function unregisterModal(restoreFocus = true) {
  if (!isRegistered) return

  isRegistered = false
  const stackIndex = openModalStack.lastIndexOf(modalId)

  if (stackIndex >= 0) {
    openModalStack.splice(stackIndex, 1)
  }

  bodyLockCount = Math.max(bodyLockCount - 1, 0)

  if (bodyLockCount === 0) {
    document.body.style.overflow = originalBodyOverflow
  }

  if (restoreFocus) {
    nextTick(() => {
      if (previousFocusedElement?.isConnected) {
        previousFocusedElement.focus()
      }
    })
  }
}

// ============ 关闭弹出层 ============
function closeModal() {
  if (props.closeDisabled) return
  emit('update:modelValue', false)
  emit('close')
}

function handleOverlayClick() {
  if (props.closeOnOverlay) {
    closeModal()
  }
}

function getFocusableElements() {
  const selector = [
    'a[href]',
    'button:not(:disabled)',
    'input:not(:disabled)',
    'select:not(:disabled)',
    'textarea:not(:disabled)',
    '[tabindex]:not([tabindex="-1"])',
  ].join(',')

  return Array.from(
    modalPanel.value?.querySelectorAll<HTMLElement>(selector) ?? [],
  ).filter((element) => element.getClientRects().length > 0)
}

function handleKeydown(event: KeyboardEvent) {
  const isTopModal = openModalStack.at(-1) === modalId

  if (event.defaultPrevented || !props.modelValue || props.suspended || !isTopModal) return

  if (event.key === 'Escape') {
    event.preventDefault()
    closeModal()
    return
  }

  if (event.key !== 'Tab') return

  const focusableElements = getFocusableElements()

  if (!focusableElements.length) {
    event.preventDefault()
    modalPanel.value?.focus()
    return
  }

  const firstElement = focusableElements[0]
  const lastElement = focusableElements.at(-1)
  const activeElement = document.activeElement
  const focusIsInside = activeElement instanceof Node && modalPanel.value?.contains(activeElement)

  if (event.shiftKey && (!focusIsInside || activeElement === firstElement)) {
    event.preventDefault()
    lastElement?.focus()
  } else if (!event.shiftKey && (!focusIsInside || activeElement === lastElement)) {
    event.preventDefault()
    firstElement?.focus()
  }
}

// ============ 打开时禁止页面滚动 ============
watch(
  () => props.modelValue,
  (isOpen) => {
    if (isOpen) {
      registerModal()
      return
    }

    unregisterModal()
  },
  {
    immediate: true,
  },
)

onMounted(() => {
  window.addEventListener('keydown', handleKeydown)
})

onUnmounted(() => {
  window.removeEventListener('keydown', handleKeydown)
  unregisterModal(false)
})
</script>

<template>
  <Teleport to="body">
    <Transition name="modal-fade" @after-leave="emit('after-leave')">
      <div v-if="modelValue || keepMounted" v-show="modelValue" class="modal-overlay"
        :class="[`is-${placement}`, { 'is-nested': isNested, 'is-handoff': handoff }]"
        @mousedown.self="handleOverlayClick">
        <Transition name="modal-panel-handoff">
          <section v-show="!suspended" ref="modalPanel" class="modal-panel" :class="`modal-${size}`"
            role="dialog" aria-modal="true" tabindex="-1" :aria-hidden="suspended || undefined"
            :inert="suspended || undefined" :aria-label="title || '弹出层'">
          <!-- ============ 弹出层顶部 ============ -->
          <header class="modal-header">
            <slot name="header">
              <h2 v-if="title">{{ title }}</h2>
            </slot>

            <AppIconButton ref="closeButton" label="关闭弹出层" :disabled="closeDisabled" @click="closeModal">
              <i class="bi bi-x-lg" aria-hidden="true"></i>
            </AppIconButton>
          </header>

          <!-- ============ 弹出层内容 ============ -->
          <div class="modal-body" :class="{
            'is-scrollable': bodyScroll,
            'is-stable': stableBody,
            'is-stable-compact': stableBody === 'compact',
            'is-stable-tall': stableBody === 'tall',
          }">
            <slot></slot>
          </div>

          <!-- ============ 弹出层底部 ============ -->
          <footer v-if="$slots.footer" class="modal-footer">
            <slot name="footer"></slot>
          </footer>
          </section>
        </Transition>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
/* ============ 遮罩层 ============ */
.modal-overlay {
  position: fixed;
  z-index: 1000;
  inset: 0;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  padding: var(--space-6);
  overflow-y: auto;
  background: var(--color-overlay);
  backdrop-filter: blur(3px);
  place-items: center;
}

.modal-overlay.is-right {
  padding: 0;
  place-items: stretch end;
}

/* 嵌套确认弹窗不重复模糊背景，避免两层滤镜造成掉帧。 */
.modal-overlay.is-nested {
  background: var(--color-overlay-nested);
  backdrop-filter: none;
}

/* 弹窗交接复用父级遮罩，子级只负责自己的面板，避免背景叠加变暗。 */
.modal-overlay.is-handoff {
  background: transparent;
  backdrop-filter: none;
}

/* ============ 弹出层主体 ============ */
.modal-panel {
  --modal-section-height: 68px;

  display: flex;
  width: 100%;
  max-height: calc(100dvh - 48px);
  overflow: hidden;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-panel);
  background: var(--color-surface);
  box-shadow: var(--shadow-modal);
  font-family: var(--font-family-base);
  font-size: var(--font-size-body);
  flex-direction: column;
}

.modal-small {
  max-width: 420px;
}

.modal-medium {
  max-width: 600px;
}

.modal-large {
  max-width: 840px;
}

.modal-wide {
  max-width: 1080px;
}

.is-right .modal-panel {
  height: 100dvh;
  max-height: none;
  border-block: 0;
  border-right: 0;
  border-radius: var(--radius-panel) 0 0 var(--radius-panel);
}

.is-right .modal-small {
  max-width: 400px;
}

.is-right .modal-medium {
  max-width: 480px;
}

.is-right .modal-large {
  max-width: 640px;
}

.is-right .modal-wide {
  max-width: 820px;
}

.is-right .modal-body {
  --modal-body-max-height: calc(100dvh - 137px);
}

/* ============ 弹出层顶部 ============ */
.modal-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  min-height: var(--modal-section-height);
  flex: 0 0 auto;
  gap: var(--space-5);
  padding: var(--space-4) var(--space-5) var(--space-4) var(--space-6);
  border-bottom: 1px solid var(--color-divider);
}

.modal-header h2 {
  min-width: 0;
  margin: 0;
  overflow-wrap: anywhere;
  color: var(--color-heading);
  font-size: var(--font-size-section-title);
  font-weight: 600;
  line-height: 1.4;
}

/* ============ 弹出层内容和底部 ============ */
.modal-body {
  --modal-body-max-height: calc(100dvh - 190px);
  --modal-body-padding: var(--space-6);

  min-height: 0;
  flex: 1 1 auto;
  max-height: var(--modal-body-max-height);
  padding: var(--modal-body-padding);
  overflow: hidden;
}

/* Tab 切换时保留同一块正文空间，长内容在弹窗内滚动，小屏继续用原来的高度上限。 */
.modal-body.is-stable {
  --modal-stable-content-size: 50dvh;

  display: flex;
  block-size: clamp(0px, calc(var(--modal-stable-content-size) + 2 * var(--modal-body-padding)), var(--modal-body-max-height));
  flex-direction: column;
}

.modal-body.is-stable-compact {
  /* 短屏也给常用字段留够空间，特别矮的视口仍受正文上限约束。 */
  --modal-stable-content-size: max(42dvh, 22rem);
}

.modal-body.is-stable-tall {
  --modal-stable-content-size: 68dvh;
}

.modal-body.is-scrollable {
  overflow-y: auto;
}

.modal-footer {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  min-height: var(--modal-section-height);
  flex: 0 0 auto;
  flex-wrap: wrap;
  gap: var(--space-3);
  padding: var(--space-3) var(--space-6);
  border-top: 1px solid var(--color-divider);
  background: var(--color-surface-muted);
}

.modal-footer :slotted(.app-button) {
  min-width: 92px;
}

/* ============ 打开和关闭动画 ============ */
.modal-fade-enter-active,
.modal-fade-leave-active {
  transition: opacity var(--overlay-motion-duration) var(--overlay-motion-easing);
}

.modal-fade-enter-active .modal-panel,
.modal-fade-leave-active .modal-panel {
  transition:
    opacity var(--overlay-motion-duration) var(--overlay-motion-easing),
    transform var(--overlay-motion-duration) var(--overlay-motion-easing);
}

.modal-fade-enter-from,
.modal-fade-leave-to {
  opacity: 0;
}

.modal-fade-enter-from .modal-panel,
.modal-fade-leave-to .modal-panel {
  opacity: 0;
  transform: translateY(var(--overlay-motion-offset)) scale(var(--overlay-motion-scale));
}

.modal-fade-enter-from.is-right .modal-panel,
.modal-fade-leave-to.is-right .modal-panel {
  transform: translateX(100%);
}

/* 嵌套弹窗只做轻量淡入，不再重复缩放和位移。 */
.modal-fade-enter-active.is-nested,
.modal-fade-leave-active.is-nested,
.modal-fade-enter-active.is-nested .modal-panel,
.modal-fade-leave-active.is-nested .modal-panel {
  transition-duration: 120ms;
}

.modal-fade-enter-from.is-nested .modal-panel,
.modal-fade-leave-to.is-nested .modal-panel {
  transform: none;
}

/*
 * 父子弹窗交接总时长仍为 180ms：旧面板先淡出，新面板从第 45ms 开始接入。
 * 交接不缩放父面板，避免不同尺寸的弹窗在中心位置产生明显的几何跳变。
 */
.modal-panel-handoff-enter-active {
  transition: opacity 135ms var(--overlay-motion-easing) 45ms;
}

.modal-panel-handoff-leave-active {
  transition: opacity 90ms var(--overlay-motion-easing);
}

.modal-panel-handoff-enter-from,
.modal-panel-handoff-leave-to {
  opacity: 0;
}

/* 子级复用父级遮罩，仅面板参与同一段 180ms 交接。 */
.modal-fade-enter-active.is-handoff,
.modal-fade-leave-active.is-handoff {
  transition: none;
}

.modal-fade-enter-active.is-handoff .modal-panel {
  transition:
    opacity 135ms var(--overlay-motion-easing) 45ms,
    transform 135ms var(--overlay-motion-easing) 45ms;
}

.modal-fade-leave-active.is-handoff .modal-panel {
  transition:
    opacity 90ms var(--overlay-motion-easing),
    transform 90ms var(--overlay-motion-easing);
}

.modal-fade-enter-from.is-handoff .modal-panel,
.modal-fade-leave-to.is-handoff .modal-panel {
  transform: translateY(var(--overlay-motion-offset)) scale(var(--overlay-motion-scale));
}

/* ============ 手机样式 ============ */
@media (max-width: 640px) {
  .modal-overlay {
    align-items: end;
    padding: var(--space-5);
  }

  .modal-panel {
    --modal-section-height: 64px;

    width: min(100%, calc(100vw - var(--space-5) - var(--space-5)));
    max-height: calc(100dvh - var(--space-5) - var(--space-5));
    border-radius: var(--radius-panel);
  }


  .modal-overlay.is-right {
    align-items: stretch;
    padding: 0;
  }

  .is-right .modal-panel {
    width: min(92vw, 480px);
    max-height: 100dvh;
    border-radius: var(--radius-panel) 0 0 var(--radius-panel);
  }

  .modal-header {
    gap: var(--space-2);
    min-height: var(--modal-section-height);
    padding: var(--space-3) var(--space-4);
  }

  .modal-body {
    --modal-body-max-height: calc(100dvh - 166px);
    --modal-body-padding: var(--space-4);
  }

  .modal-footer {
    min-height: var(--modal-section-height);
    padding: var(--space-3) var(--space-4);
  }

  .modal-footer :slotted(.app-button) {
    min-width: 0;
    min-height: var(--control-height-large);
    flex: 1 1 0;
  }
}

@media (max-width: 380px) {
  .modal-overlay {
    padding-inline: var(--space-3);
  }

  .modal-panel {
    width: 100%;
  }

  .modal-footer {
    gap: var(--space-2);
  }
}

@media (prefers-reduced-motion: reduce) {
  .modal-fade-enter-active,
  .modal-fade-leave-active,
  .modal-fade-enter-active .modal-panel,
  .modal-fade-leave-active .modal-panel {
    transition-duration: 0.01ms !important;
  }
}
</style>
