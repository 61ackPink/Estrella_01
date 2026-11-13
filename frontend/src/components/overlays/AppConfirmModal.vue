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

function getConfirmButtonClass() {
  if (props.variant === 'danger') return 'danger-button is-emphasis'
  if (props.variant === 'success') return 'primary-button is-success'
  if (props.variant === 'warning') return 'primary-button is-warning'
  return 'primary-button'
}
</script>

<template>
  <AppModal :model-value="modelValue" :title="title" size="small" :close-on-overlay="closeOnOverlay && !loading"
    :close-disabled="loading"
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
      <button class="app-button secondary-button" type="button" :disabled="loading" @click="closeConfirm">
        {{ cancelText }}
      </button>
      <button class="app-button" :class="getConfirmButtonClass()" type="button"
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

}
</style>
