<script setup lang="ts">
// 全站共用的二次确认弹窗，统一确认提示的字体、颜色、间距和按钮样式

import AppModal from './AppModal.vue'

type ConfirmVariant = 'info' | 'success' | 'warning' | 'danger'

interface Props {
  modelValue: boolean
  title: string
  heading: string
  description?: string
  subject?: string
  variant?: ConfirmVariant
  icon?: string
  confirmText?: string
  cancelText?: string
  loadingText?: string
  loading?: boolean
  confirmDisabled?: boolean
  closeOnOverlay?: boolean
}

const props = withDefaults(defineProps<Props>(), {
  description: '',
  subject: '',
  variant: 'warning',
  icon: '',
  confirmText: '确认',
  cancelText: '取消',
  loadingText: '正在处理',
  loading: false,
  confirmDisabled: false,
  closeOnOverlay: true,
})

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  confirm: []
  cancel: []
}>()

const defaultIcons: Record<ConfirmVariant, string> = {
  info: 'bi bi-info-circle',
  success: 'bi bi-check-circle',
  warning: 'bi bi-exclamation-circle',
  danger: 'bi bi-trash',
}

// ============ 关闭和确认操作 ============
function closeConfirm() {
  if (props.loading) return
  emit('update:modelValue', false)
  emit('cancel')
}

function handleModelUpdate(value: boolean) {
  if (value) {
    emit('update:modelValue', true)
    return
  }

  closeConfirm()
}

function submitConfirm() {
  if (props.loading || props.confirmDisabled) return
  emit('confirm')
}
</script>

<template>
  <AppModal :model-value="modelValue" :title="title" size="small" :close-on-overlay="closeOnOverlay"
    @update:model-value="handleModelUpdate">
    <!-- ============ 确认提示内容 ============ -->
    <div class="confirm-modal-content" :class="`is-${variant}`">
      <span class="confirm-modal-icon">
        <i :class="icon || defaultIcons[variant]" aria-hidden="true"></i>
      </span>
      <h3>{{ heading }}</h3>
      <p v-if="subject" class="confirm-modal-subject">{{ subject }}</p>
      <p v-if="description" class="confirm-modal-description">{{ description }}</p>
      <slot></slot>
    </div>

    <!-- ============ 确认弹窗按钮 ============ -->
    <template #footer>
      <button class="confirm-button is-secondary" type="button" :disabled="loading" @click="closeConfirm">
        {{ cancelText }}
      </button>
      <button class="confirm-button is-primary" :class="`is-${variant}`" type="button"
        :disabled="loading || confirmDisabled" @click="submitConfirm">
        <i v-if="loading" class="bi bi-arrow-repeat loading-icon" aria-hidden="true"></i>
        {{ loading ? loadingText : confirmText }}
      </button>
    </template>
  </AppModal>
</template>

<style scoped>
/* ============ 确认提示排版 ============ */
.confirm-modal-content {
  display: flex;
  align-items: center;
  padding: 4px 2px 6px;
  color: var(--color-text);
  font-family: var(--font-family-base);
  text-align: center;
  flex-direction: column;
}

.confirm-modal-icon {
  display: grid;
  width: 56px;
  height: 56px;
  margin-bottom: 16px;
  border-radius: 17px;
  font-size: 23px;
  place-items: center;
}

.confirm-modal-content.is-info .confirm-modal-icon {
  color: #5b61b5;
  background: #f0f0ff
}

.confirm-modal-content.is-success .confirm-modal-icon {
  color: var(--color-status-success);
  background: var(--color-status-success-background)
}

.confirm-modal-content.is-warning .confirm-modal-icon {
  color: var(--color-status-warning);
  background: var(--color-status-warning-background)
}

.confirm-modal-content.is-danger .confirm-modal-icon {
  color: var(--color-status-danger);
  background: var(--color-status-danger-background)
}

.confirm-modal-content h3 {
  margin: 0;
  color: var(--color-heading);
  font-size: 18px;
  font-weight: 700;
  line-height: 1.45;
}

.confirm-modal-subject {
  max-width: 100%;
  margin: 9px 0 0;
  overflow: hidden;
  color: var(--color-heading);
  font-size: 14px;
  font-weight: 700;
  line-height: 1.5;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.confirm-modal-description {
  max-width: 340px;
  margin: 7px 0 0;
  color: #738096;
  font-size: 13px;
  line-height: 1.75;
}

/* ============ 确认弹窗按钮 ============ */
.confirm-button {
  display: inline-flex;
  min-width: 92px;
  min-height: 42px;
  align-items: center;
  justify-content: center;
  gap: 7px;
  padding: 0 16px;
  border: 1px solid transparent;
  border-radius: 11px;
  cursor: pointer;
  font-family: var(--font-family-base);
  font-size: 14px;
  font-weight: 600;
  transition: border-color 180ms ease, background-color 180ms ease, box-shadow 180ms ease, color 180ms ease;
}

.confirm-button.is-secondary {
  color: #59677b;
  background: #edf0f5
}

.confirm-button.is-primary {
  color: #fff;
  background: var(--color-primary);
  box-shadow: 0 8px 20px rgb(99 102 241 / 18%)
}

.confirm-button.is-primary.is-success {
  background: var(--color-status-success);
  box-shadow: 0 8px 20px rgb(22 134 103 / 17%)
}

.confirm-button.is-primary.is-warning {
  background: var(--color-status-warning);
  box-shadow: 0 8px 20px rgb(182 107 8 / 17%)
}

.confirm-button.is-primary.is-danger {
  background: var(--color-status-danger);
  box-shadow: 0 8px 20px rgb(196 79 102 / 17%)
}

.confirm-button.is-secondary:hover:not(:disabled) {
  border-color: #d8deea;
  color: #46546a;
  background: #f5f6f9;
  box-shadow: 0 8px 20px rgb(71 85 105 / 10%)
}

.confirm-button.is-primary:hover:not(:disabled) {
  border-color: rgb(255 255 255 / 42%);
  box-shadow: 0 10px 24px rgb(99 102 241 / 28%), 0 0 0 3px rgb(99 102 241 / 8%)
}

.confirm-button.is-primary.is-success:hover:not(:disabled) {
  box-shadow: 0 10px 24px rgb(22 134 103 / 25%), 0 0 0 3px rgb(22 134 103 / 8%)
}

.confirm-button.is-primary.is-warning:hover:not(:disabled) {
  box-shadow: 0 10px 24px rgb(217 119 6 / 25%), 0 0 0 3px rgb(217 119 6 / 8%)
}

.confirm-button.is-primary.is-danger:hover:not(:disabled) {
  box-shadow: 0 10px 24px rgb(196 79 102 / 25%), 0 0 0 3px rgb(196 79 102 / 8%)
}

.confirm-button:disabled {
  cursor: not-allowed;
  opacity: .55
}

.confirm-button:focus-visible {
  outline: none;
  box-shadow: 0 0 0 4px rgb(99 102 241 / 14%)
}

.loading-icon {
  animation: confirm-loading-rotate .8s linear infinite
}

@keyframes confirm-loading-rotate {
  to {
    transform: rotate(360deg)
  }
}

@media(max-width:640px) {
  .confirm-modal-icon {
    width: 52px;
    height: 52px;
    margin-bottom: 14px;
    border-radius: 16px;
    font-size: 21px
  }

  .confirm-modal-content h3 {
    font-size: 17px
  }

  .confirm-button {
    min-width: 86px
  }
}
</style>
