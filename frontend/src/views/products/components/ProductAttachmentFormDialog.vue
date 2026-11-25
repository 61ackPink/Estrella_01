<script setup lang="ts">
// 这个组件负责：新增商品附件，或修改附件的展示名称、类型和备注。

import { computed, reactive, ref, watch } from 'vue'

import { getApiErrorMessage, getApiErrorStatus, getApiFieldErrors } from '@/api/error'
import AppButton from '@/components/actions/AppButton.vue'
import AppFormField from '@/components/forms/AppFormField.vue'
import AppSelect from '@/components/forms/AppSelect.vue'
import AppTabs from '@/components/navigation/AppTabs.vue'
import AppConfirmModal from '@/components/overlays/AppConfirmModal.vue'
import AppModal from '@/components/overlays/AppModal.vue'
import { useFormModalGuard } from '@/composables/useFormModalGuard'
import { createProductAttachment, updateProductAttachment } from '@/modules/products/api'
import type {
  ProductAttachment,
  ProductAttachmentCreatePayload,
  ProductAttachmentSourceType,
  ProductAttachmentType,
  ProductAttachmentUpdatePayload,
  ProductListItem,
} from '@/modules/products/types'

type AttachmentFormMode = 'create' | 'edit'

const props = defineProps<{
  modelValue: boolean
  mode: AttachmentFormMode
  product: ProductListItem
  attachment?: ProductAttachment | null
  handoff?: boolean
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  saved: [attachment: ProductAttachment]
  'not-found': [productId: number]
  'after-leave': []
}>()

const MAX_FILE_SIZE = 100 * 1024 * 1024
const acceptedExtensions = ['pdf', 'zip', 'psd', 'ai', 'docx', 'xlsx']
const attachmentTypeOptions = [
  { label: '商品套图', value: 'product_images' },
  { label: '设计源文件', value: 'design_source' },
  { label: '产品说明书', value: 'manual' },
  { label: '检测报告', value: 'test_report' },
  { label: '其他资料', value: 'other' },
]
const sourceOptions = [
  { label: '上传文件', value: 'file' },
  { label: '外部链接', value: 'external_url' },
]

const isOpen = computed({
  get: () => props.modelValue,
  set: (value: boolean) => emit('update:modelValue', value),
})
const isSubmitting = ref(false)
const isDiscardVisible = ref(false)
const discardAction = ref<'cancel' | 'confirm' | null>(null)
const formElement = ref<HTMLFormElement | null>(null)
const selectedFile = ref<File | null>(null)
const fileInput = ref<HTMLInputElement | null>(null)
const formErrors = reactive<Record<string, string>>({})
const form = reactive({
  sourceType: 'file' as ProductAttachmentSourceType,
  attachmentType: 'other' as ProductAttachmentType,
  name: '',
  notes: '',
  externalUrl: '',
})

const title = computed(() => props.mode === 'create' ? '新增商品附件' : '编辑商品附件')
const productLabel = computed(() => props.product.name_zh || props.product.sku || `商品 #${props.product.id}`)

function getFormSnapshot() {
  const file = selectedFile.value
  const hasSourceContent = Boolean(file || form.externalUrl.trim())

  return {
    ...form,
    // 新建时只浏览来源 Tab 不属于实际填写；选择文件或输入链接后才记录来源变化。
    sourceType: props.mode === 'create' && !hasSourceContent ? 'file' : form.sourceType,
    fileName: file?.name ?? '',
    fileSize: file?.size ?? 0,
  }
}

const {
  isDirty: isFormDirty,
  isDiscardOpen,
  captureInitialState,
  requestClose,
  handleModelUpdate,
  discardChanges,
  closeAfterSave,
  focusFirstInvalidField,
} = useFormModalGuard({
  isOpen,
  isSubmitting,
  getSnapshot: getFormSnapshot,
})

function handleFormSuspended() {
  if (isDiscardOpen.value) isDiscardVisible.value = true
}

function handleDiscardModelUpdate(value: boolean) {
  if (value) {
    isDiscardVisible.value = true
    return
  }
  discardAction.value = 'cancel'
  isDiscardVisible.value = false
}

function confirmDiscard() {
  discardAction.value = 'confirm'
  isDiscardVisible.value = false
}

function handleDiscardAfterLeave() {
  if (discardAction.value === 'confirm') discardChanges()
  else isDiscardOpen.value = false
  discardAction.value = null
}

function clearErrors() {
  Object.keys(formErrors).forEach((key) => delete formErrors[key])
}

function initializeForm() {
  const attachment = props.mode === 'edit' ? props.attachment : null
  Object.assign(form, {
    sourceType: attachment?.source_type ?? 'file',
    attachmentType: attachment?.attachment_type ?? 'other',
    name: attachment?.name ?? '',
    notes: attachment?.notes ?? '',
    externalUrl: '',
  })
  selectedFile.value = null
  if (fileInput.value) fileInput.value.value = ''
  clearErrors()
  captureInitialState()
}

watch(
  [() => props.modelValue, () => props.mode, () => props.attachment],
  ([isVisible]) => {
    if (isVisible) initializeForm()
  },
  { immediate: true },
)

function clearFieldError(field: string) {
  delete formErrors[field]
}

function setSourceType(value: string) {
  if (props.mode !== 'create') return
  form.sourceType = value as ProductAttachmentSourceType
  selectedFile.value = null
  form.externalUrl = ''
  if (fileInput.value) fileInput.value.value = ''
  delete formErrors.file
  delete formErrors.external_url
}

function handleFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0] ?? null
  selectedFile.value = file
  clearFieldError('file')

  if (file && !form.name.trim()) {
    form.name = file.name.replace(/\.[^.]+$/, '')
    clearFieldError('name')
  }
}

function validateForm() {
  // 前端只做即时反馈，文件真实类型、Office ZIP 成员和容量仍由后端最终校验。
  clearErrors()
  const name = form.name.trim()

  if (!name) formErrors.name = '请填写附件名称'
  if (name.length > 255) formErrors.name = '附件名称不能超过 255 个字符'

  if (props.mode === 'create' && form.sourceType === 'file') {
    const file = selectedFile.value
    if (!file) {
      formErrors.file = '请选择要上传的文件'
    } else {
      const extension = file.name.split('.').pop()?.toLowerCase() ?? ''
      if (!acceptedExtensions.includes(extension)) {
        formErrors.file = '仅支持 PDF、ZIP、PSD、AI、DOCX 或 XLSX 文件'
      } else if (file.size <= 0) {
        formErrors.file = '不能上传空文件'
      } else if (file.size > MAX_FILE_SIZE) {
        formErrors.file = '单个附件不能超过 100 MB'
      }
    }
  }

  if (props.mode === 'create' && form.sourceType === 'external_url') {
    try {
      const url = new URL(form.externalUrl.trim())
      if (!['http:', 'https:'].includes(url.protocol)) throw new Error('invalid protocol')
    } catch {
      formErrors.external_url = '请填写有效的 HTTP 或 HTTPS 链接'
    }
  }

  return Object.keys(formErrors).length === 0
}

function getCreatePayload(): ProductAttachmentCreatePayload {
  const base = {
    attachment_type: form.attachmentType,
    name: form.name.trim(),
    notes: form.notes.trim(),
  }

  if (form.sourceType === 'external_url') {
    return {
      ...base,
      source_type: 'external_url',
      external_url: form.externalUrl.trim(),
    }
  }

  return {
    ...base,
    source_type: 'file',
    file: selectedFile.value as File,
  }
}

function getUpdatePayload() {
  const attachment = props.attachment
  const payload: ProductAttachmentUpdatePayload = {}
  if (!attachment) return payload

  const name = form.name.trim()
  const notes = form.notes.trim()
  if (name !== attachment.name) payload.name = name
  if (notes !== attachment.notes) payload.notes = notes
  if (form.attachmentType !== attachment.attachment_type) {
    payload.attachment_type = form.attachmentType
  }
  return payload
}

async function submitForm() {
  if (props.mode === 'edit' && !isFormDirty.value) {
    formErrors.form = '附件信息没有发生变化'
    return
  }

  if (isSubmitting.value || !validateForm()) {
    focusFirstInvalidField(formElement.value)
    return
  }

  isSubmitting.value = true
  try {
    const response = props.mode === 'create'
      ? await createProductAttachment(props.product.id, getCreatePayload())
      : await updateProductAttachment(
          props.product.id,
          props.attachment?.id ?? 0,
          getUpdatePayload(),
        )
    emit('saved', response.data)
    closeAfterSave()
  } catch (error) {
    if (getApiErrorStatus(error) === 404) {
      closeAfterSave()
      emit('not-found', props.product.id)
      return
    }

    Object.assign(formErrors, getApiFieldErrors(error))
    if (!Object.keys(formErrors).length) formErrors.form = getApiErrorMessage(error)
    focusFirstInvalidField(formElement.value)
  } finally {
    isSubmitting.value = false
  }
}
</script>

<template>
  <AppModal :model-value="modelValue" :title="title" size="medium" :close-disabled="isSubmitting"
    :handoff="handoff" :suspended="isDiscardOpen" keep-mounted @update:model-value="handleModelUpdate"
    @after-suspend="handleFormSuspended" @after-leave="emit('after-leave')">
    <form ref="formElement" class="attachment-form" @submit.prevent="submitForm">
      <div class="attachment-context">
        <i class="bi bi-paperclip" aria-hidden="true"></i>
        <span>{{ productLabel }}</span>
      </div>

      <AppTabs v-if="mode === 'create'" class="attachment-source-tabs" :model-value="form.sourceType" :options="sourceOptions"
        aria-label="附件来源" @update:model-value="setSourceType" />

      <p v-if="formErrors.form" class="form-error" role="alert">{{ formErrors.form }}</p>

      <div class="form-grid">
        <AppFormField v-slot="{ invalid, describedBy }" control-id="attachment-name" label="附件名称"
          required :error="formErrors.name">
          <input id="attachment-name" v-model="form.name" class="app-field-control" maxlength="255"
            placeholder="例如：中文版产品说明书" :class="{ 'is-error': invalid }" :aria-invalid="invalid"
            :aria-describedby="describedBy" data-modal-initial-focus @input="clearFieldError('name')" />
        </AppFormField>

        <AppFormField v-slot="{ invalid, describedBy }" control-id="attachment-type" label="附件类型" required
          :error="formErrors.attachment_type">
          <AppSelect v-model="form.attachmentType" class="attachment-type-select" control-id="attachment-type"
            :options="attachmentTypeOptions" aria-label="选择附件类型" :aria-invalid="invalid"
            :aria-describedby="describedBy" @change="clearFieldError('attachment_type')" />
        </AppFormField>

        <AppFormField v-if="mode === 'create' && form.sourceType === 'file'"
          v-slot="{ invalid, describedBy }" control-id="attachment-file" label="附件文件" required
          :error="formErrors.file" helper="支持 PDF、ZIP、PSD、AI、DOCX、XLSX，单文件最大 100 MB。">
          <label class="file-picker" :class="{ 'is-error': invalid }" for="attachment-file">
            <input id="attachment-file" ref="fileInput" type="file"
              accept=".pdf,.zip,.psd,.ai,.docx,.xlsx" :aria-invalid="invalid"
              :aria-describedby="describedBy" @change="handleFileChange" />
            <i class="bi bi-cloud-arrow-up" aria-hidden="true"></i>
            <span>{{ selectedFile?.name || '选择附件文件' }}</span>
          </label>
        </AppFormField>

        <AppFormField v-if="mode === 'create' && form.sourceType === 'external_url'"
          v-slot="{ invalid, describedBy }" control-id="attachment-url" label="外部链接" required
          :error="formErrors.external_url" helper="仅保存 HTTP 或 HTTPS 地址，访问时仍需独立附件访问权限。">
          <input id="attachment-url" v-model="form.externalUrl" class="app-field-control" maxlength="1000"
            inputmode="url" placeholder="https://example.com/file" :class="{ 'is-error': invalid }"
            :aria-invalid="invalid" :aria-describedby="describedBy"
            @input="clearFieldError('external_url')" />
        </AppFormField>

        <AppFormField v-slot="{ invalid, describedBy }" control-id="attachment-notes" label="附件备注"
          optional :error="formErrors.notes">
          <textarea id="attachment-notes" v-model="form.notes" class="app-field-control" rows="4"
            placeholder="填写版本、语言或使用说明" :class="{ 'is-error': invalid }" :aria-invalid="invalid"
            :aria-describedby="describedBy" @input="clearFieldError('notes')"></textarea>
        </AppFormField>
      </div>
    </form>

    <template #footer>
      <AppButton variant="secondary" :disabled="isSubmitting" @click="requestClose">取消</AppButton>
      <AppButton :loading="isSubmitting" :loading-text="mode === 'create' ? '正在上传' : '正在保存'"
        :disabled="mode === 'edit' && !isFormDirty"
        @click="submitForm">
        {{ mode === 'create' ? '保存附件' : '保存修改' }}
      </AppButton>
    </template>
  </AppModal>

  <AppConfirmModal :model-value="isDiscardVisible" title="放弃附件修改" heading="确定关闭附件表单？"
    description="尚未保存的附件信息将会丢失。" confirm-text="放弃修改" variant="warning"
    handoff keep-mounted @update:model-value="handleDiscardModelUpdate" @after-leave="handleDiscardAfterLeave"
    @confirm="confirmDiscard" />
</template>

<style scoped>
.attachment-form,
.form-grid {
  display: grid;
}

.attachment-form {
  gap: var(--space-5);
}

.attachment-context {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: var(--space-2);
  padding: var(--space-3) var(--space-4);
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-control);
  color: var(--color-text-secondary);
  background: var(--color-surface-muted);
}

.attachment-context i {
  color: var(--color-primary);
}

.attachment-context span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* 来源切换只由滑动指示块表达选中；悬浮项不再铺与选中项相同的底色。 */
:deep(.attachment-source-tabs button:hover:not(.is-active)) {
  background: transparent;
}

/* AppSelect 内部已经提供完整控件边框，根节点只负责定位，不能再形成第二层输入框。 */
.attachment-type-select {
  width: 100%;
  min-width: 0;
  min-height: 0;
  padding: 0;
  border: 0;
  border-radius: 0;
  background: transparent;
  box-shadow: none;
}

.form-grid {
  gap: var(--space-4);
}

.app-field-control {
  box-sizing: border-box;
  width: 100%;
  min-height: var(--control-height-default);
  padding: 0 var(--control-padding-inline);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  color: var(--color-text);
  background: var(--color-surface);
  font: inherit;
  transition: var(--transition-hover);
}

textarea.app-field-control {
  min-height: 96px;
  padding-block: var(--space-3);
  resize: vertical;
}

.app-field-control:focus {
  border-color: var(--color-primary);
}

.file-picker {
  display: flex;
  min-height: 76px;
  align-items: center;
  justify-content: center;
  gap: var(--space-3);
  padding: var(--space-4);
  border: 1px dashed var(--color-border);
  border-radius: var(--radius-control);
  color: var(--color-text-secondary);
  background: var(--color-surface-muted);
  cursor: pointer;
  transition: var(--transition-hover);
}

.file-picker:hover {
  border-color: var(--color-primary);
  color: var(--color-primary);
  background: var(--color-primary-soft);
}

.file-picker.is-error {
  border-color: var(--color-status-danger);
}

.file-picker input {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
}

.file-picker i {
  font-size: 20px;
}

.file-picker span {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.form-error {
  margin: 0;
  padding: var(--space-3) var(--space-4);
  border-radius: var(--radius-control);
  color: var(--color-danger);
  background: var(--color-danger-soft);
}
</style>
