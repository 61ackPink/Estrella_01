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
  padding: var(--space-1) 0 var(--space-2);
  color: var(--color-text);
  font-family: var(--font-family-base);
  text-align: center;
  flex-direction: column;
}

.confirm-modal-icon {
  display: grid;
  width: 56px;
  height: 56px;
  margin-bottom: var(--space-4);
  border-radius: var(--radius-card);
  font-size: 23px;
  place-items: center;
}

.confirm-modal-content.is-info .confirm-modal-icon {
  color: var(--color-info);
  background: var(--color-info-soft)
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
  max-width: 100%;
  margin: 0;
  color: var(--color-heading);
  font-size: var(--font-size-card-title);
  font-weight: 600;
  line-height: 1.45;
  overflow-wrap: anywhere;
}

.confirm-modal-subject {
  max-width: 100%;
  margin: var(--space-2) 0 0;
  color: var(--color-heading);
  font-size: var(--font-size-body);
  font-weight: 600;
  line-height: 1.5;
  overflow-wrap: anywhere;
}

.confirm-modal-description {
  max-width: 340px;
  margin: var(--space-2) 0 0;
  color: var(--color-text-secondary);
  font-size: var(--font-size-secondary);
  line-height: 1.6;
  overflow-wrap: anywhere;
}

/* ============ 确认弹窗按钮 ============ */
.confirm-button {
  display: inline-flex;
  min-width: 92px;
  min-height: var(--control-height-default);
  align-items: center;
  justify-content: center;
  gap: var(--space-2);
  padding: 0 var(--space-4);
  border: 1px solid transparent;
  border-radius: var(--radius-control);
  cursor: pointer;
  font-family: var(--font-family-base);
  font-size: var(--font-size-body);
  font-weight: 600;
  transition: border-color 180ms ease, background-color 180ms ease, box-shadow 180ms ease, color 180ms ease;
}

.confirm-button.is-secondary {
  border-color: var(--color-border);
  color: var(--color-text);
  background: var(--color-divider)
}

.confirm-button.is-primary {
  color: #fff;
  background: var(--color-primary);
  box-shadow: none
}

.confirm-button.is-primary.is-success {
  background: var(--color-status-success)
}

.confirm-button.is-primary.is-warning {
  background: var(--color-status-warning)
}

.confirm-button.is-primary.is-danger {
  background: var(--color-status-danger)
}

.confirm-button.is-secondary:hover:not(:disabled) {
  border-color: var(--color-border);
  color: var(--color-heading);
  background: var(--color-border);
  box-shadow: var(--shadow-card)
}

.confirm-button.is-primary:hover:not(:disabled) {
  border-color: transparent;
  background: var(--color-primary-hover);
  box-shadow: var(--shadow-card-hover)
}

.confirm-button.is-primary.is-success:hover:not(:disabled) {
  background: var(--color-success-hover);
  box-shadow: var(--shadow-card-hover)
}

.confirm-button.is-primary.is-warning:hover:not(:disabled) {
  background: var(--color-warning-hover);
  box-shadow: var(--shadow-card-hover)
}

.confirm-button.is-primary.is-danger:hover:not(:disabled) {
  background: var(--color-danger-hover);
  box-shadow: var(--shadow-card-hover)
}

.confirm-button:disabled {
  cursor: not-allowed;
  opacity: .55
}

.confirm-button:focus-visible {
  outline: none;
  box-shadow: var(--shadow-focus)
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
  .confirm-modal-content {
    padding-block: 0 var(--space-1);
  }

  .confirm-modal-icon {
    width: 48px;
    height: 48px;
    margin-bottom: var(--space-3);
    border-radius: var(--radius-card);
    font-size: 20px
  }

  .confirm-modal-content h3 {
    font-size: var(--font-size-card-title)
  }

  .confirm-button {
    min-width: 0;
    min-height: var(--control-height-large);
    flex: 1 1 0
  }
}
</style>
