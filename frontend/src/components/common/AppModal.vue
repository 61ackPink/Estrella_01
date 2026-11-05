<script setup lang="ts">
// 全项目共用的弹出层，负责遮罩、关闭操作和弹出层大小

import {
  onMounted,
  onUnmounted,
  watch,
} from 'vue'

type ModalSize = 'small' | 'medium' | 'large' | 'wide'
type ModalPlacement = 'center' | 'right'

interface Props {
  modelValue: boolean
  title?: string
  size?: ModalSize
  placement?: ModalPlacement
  closeOnOverlay?: boolean
  bodyScroll?: boolean
}

const props = withDefaults(defineProps<Props>(), {
  title: '',
  size: 'medium',
  placement: 'center',
  closeOnOverlay: true,
  bodyScroll: true,
})

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  close: []
}>()

let previousBodyOverflow = ''

// ============ 关闭弹出层 ============
function closeModal() {
  emit('update:modelValue', false)
  emit('close')
}

function handleOverlayClick() {
  if (props.closeOnOverlay) {
    closeModal()
  }
}

function handleEscape(event: KeyboardEvent) {
  if (event.key === 'Escape' && props.modelValue) {
    closeModal()
  }
}

// ============ 打开时禁止页面滚动 ============
watch(
  () => props.modelValue,
  (isOpen) => {
    if (isOpen) {
      previousBodyOverflow = document.body.style.overflow
      document.body.style.overflow = 'hidden'
      return
    }

    document.body.style.overflow = previousBodyOverflow
  },
  {
    immediate: true,
  },
)

onMounted(() => {
  window.addEventListener('keydown', handleEscape)
})

onUnmounted(() => {
  window.removeEventListener('keydown', handleEscape)
  document.body.style.overflow = previousBodyOverflow
})
</script>

<template>
  <Teleport to="body">
    <Transition name="modal-fade">
      <div v-if="modelValue" class="modal-overlay" :class="`is-${placement}`" @mousedown.self="handleOverlayClick">
        <section class="modal-panel" :class="`modal-${size}`" role="dialog" aria-modal="true"
          :aria-label="title || '弹出层'">
          <!-- ============ 弹出层顶部 ============ -->
          <header class="modal-header">
            <slot name="header">
              <h2 v-if="title">{{ title }}</h2>
            </slot>

            <button class="modal-close" type="button" aria-label="关闭弹出层" @click="closeModal">
              <i class="bi bi-x-lg" aria-hidden="true"></i>
            </button>
          </header>

          <!-- ============ 弹出层内容 ============ -->
          <div class="modal-body" :class="{ 'is-scrollable': bodyScroll }">
            <slot></slot>
          </div>

          <!-- ============ 弹出层底部 ============ -->
          <footer v-if="$slots.footer" class="modal-footer">
            <slot name="footer"></slot>
          </footer>
        </section>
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
  padding: 24px;
  overflow-y: auto;
  background: rgb(15 23 42 / 42%);
  backdrop-filter: blur(3px);
  place-items: center;
}

.modal-overlay.is-right {
  padding: 0;
  place-items: stretch end;
}

/* ============ 弹出层主体 ============ */
.modal-panel {
  width: 100%;
  max-height: calc(100dvh - 48px);
  overflow: hidden;
  border: 1px solid rgb(226 232 240 / 90%);
  border-radius: 18px;
  background: var(--color-surface);
  box-shadow: 0 24px 70px rgb(15 23 42 / 20%);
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
  border-radius: 18px 0 0 18px;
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
  max-height: calc(100dvh - 137px);
}

/* ============ 弹出层顶部 ============ */
.modal-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  min-height: 66px;
  gap: 20px;
  padding: 16px 20px 16px 24px;
  border-bottom: 1px solid var(--color-border);
}

.modal-header h2 {
  margin: 0;
  color: var(--color-heading);
  font-size: 18px;
  line-height: 1.4;
}

.modal-close {
  display: grid;
  flex: 0 0 auto;
  width: 36px;
  height: 36px;
  padding: 0;
  border: 0;
  border-radius: 10px;
  color: #7b8495;
  background: transparent;
  cursor: pointer;
  place-items: center;
}

.modal-close:hover {
  color: var(--color-heading);
  background: #f1f3f8;
}

.modal-close:focus-visible {
  outline: none;
  box-shadow: 0 0 0 4px rgb(99 102 241 / 14%);
}

/* ============ 弹出层内容和底部 ============ */
.modal-body {
  max-height: calc(100dvh - 190px);
  padding: 24px;
  overflow: hidden;
}

.modal-body.is-scrollable {
  overflow-y: auto;
}

.modal-footer {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  min-height: 70px;
  gap: 12px;
  padding: 14px 24px;
  border-top: 1px solid var(--color-border);
  background: #fafbfe;
}

/* ============ 打开和关闭动画 ============ */
.modal-fade-enter-active,
.modal-fade-leave-active {
  transition: opacity 180ms ease-in-out;
}

.modal-fade-enter-active .modal-panel,
.modal-fade-leave-active .modal-panel {
  transition:
    opacity 180ms ease-in-out,
    transform 180ms ease-in-out;
}

.modal-fade-enter-from,
.modal-fade-leave-to {
  opacity: 0;
}

.modal-fade-enter-from .modal-panel,
.modal-fade-leave-to .modal-panel {
  opacity: 0;
  transform: translateY(12px) scale(0.98);
}

.modal-fade-enter-from.is-right .modal-panel,
.modal-fade-leave-to.is-right .modal-panel {
  transform: translateX(100%);
}

/* ============ 手机样式 ============ */
@media (max-width: 640px) {
  .modal-overlay {
    align-items: end;
    padding: 12px;
  }

  .modal-panel {
    max-height: calc(100dvh - 24px);
    border-radius: 16px;
  }


  .modal-overlay.is-right {
    align-items: stretch;
    padding: 0;
  }

  .is-right .modal-panel {
    width: min(92vw, 480px);
    max-height: 100dvh;
    border-radius: 16px 0 0 16px;
  }

  .modal-header {
    padding-inline: 18px 14px;
  }

  .modal-body {
    max-height: calc(100dvh - 166px);
    padding: 20px 18px;
  }

  .modal-footer {
    padding-inline: 18px;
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
