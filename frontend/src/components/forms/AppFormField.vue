<script setup lang="ts">
// 全项目共用的表单字段外壳，统一标签、错误位置和输入控件的无障碍关联。

import { computed } from 'vue'

const props = withDefaults(defineProps<{
  controlId: string
  label: string
  error?: string
  helper?: string
  required?: boolean
  optional?: boolean
}>(), {
  error: '',
  helper: '',
  required: false,
  optional: false,
})

const invalid = computed(() => Boolean(props.error))
const errorId = computed(() => `${props.controlId}-error`)
const helperId = computed(() => `${props.controlId}-helper`)
const describedBy = computed(() => {
  const ids = [
    invalid.value ? errorId.value : '',
    props.helper ? helperId.value : '',
  ].filter(Boolean)

  return ids.length ? ids.join(' ') : undefined
})

defineSlots<{
  default(props: { invalid: boolean, describedBy?: string }): unknown
}>()
</script>

<template>
  <div class="app-form-field">
    <div class="app-form-field-heading">
      <label class="app-form-field-label" :for="controlId">
        {{ label }}
        <em v-if="required" aria-hidden="true">*</em>
        <span v-if="optional" class="app-form-field-optional">选填</span>
      </label>

      <small
        v-if="error"
        :id="errorId"
        class="app-field-error-inline"
        role="alert"
        :title="error"
      >
        <i class="bi bi-exclamation-circle" aria-hidden="true"></i>
        {{ error }}
      </small>
    </div>

    <slot :invalid="invalid" :described-by="describedBy"></slot>

    <small v-if="helper" :id="helperId" class="app-field-helper">
      {{ helper }}
    </small>
  </div>
</template>

<style scoped>
.app-form-field {
  position: relative;
}

.app-form-field-heading {
  display: flex;
  min-height: 18px;
  align-items: center;
  justify-content: space-between;
  margin-bottom: var(--space-2);
}

.app-form-field-label {
  color: var(--color-heading);
  font-size: var(--font-size-secondary);
  font-weight: 600;
}

.app-form-field-label em {
  margin-left: 2px;
  color: var(--color-status-danger);
  font-style: normal;
}

.app-form-field-optional {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
  font-weight: 400;
}

.app-field-error-inline {
  position: absolute;
  top: 0;
  right: 2px;
  display: flex;
  max-width: 65%;
  align-items: center;
  gap: 5px;
  margin: 0;
  overflow: hidden;
  color: var(--color-status-danger);
  font-size: 13px;
  font-weight: 600;
  line-height: 18px;
  letter-spacing: 0.01em;
  text-overflow: ellipsis;
  white-space: nowrap;
  animation: app-field-error-in 160ms ease both;
}

.app-field-error-inline i {
  flex: 0 0 auto;
  font-size: 13px;
}

@keyframes app-field-error-in {
  from {
    opacity: 0;
    transform: translateY(-3px);
  }

  to {
    opacity: 1;
    transform: none;
  }
}
</style>
