<script setup lang="ts">
// 这个组件负责：选择并预检一张图片，提交上传请求，并保护尚未提交的选择。

import { computed, onUnmounted, ref, watch } from 'vue'

import { getApiErrorMessage, getApiFieldErrors } from '@/api/error'
import AppConfirmModal from '@/components/overlays/AppConfirmModal.vue'
import AppModal from '@/components/overlays/AppModal.vue'
import { useFormModalGuard } from '@/composables/useFormModalGuard'
import { useMessage } from '@/composables/useMessage'
import { uploadImageAsset } from '@/modules/assets/api'
import type { ImageAsset } from '@/modules/assets/types'

const props = defineProps<{
  modelValue: boolean
  canUpload: boolean
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  uploaded: [imageAsset: ImageAsset]
}>()

const allowedMimeTypes = new Set(['image/jpeg', 'image/png', 'image/webp'])
const maxFileSize = 10 * 1024 * 1024
const maxImageSide = 8000

const fileInput = ref<HTMLInputElement | null>(null)
const selectedFile = ref<File | null>(null)
const previewUrl = ref('')
const imageWidth = ref(0)
const imageHeight = ref(0)
const fileError = ref('')
const isChecking = ref(false)
const isUploading = ref(false)
const message = useMessage()

let selectionVersion = 0

const isOpen = computed({
  get: () => props.modelValue,
  set: (value: boolean) => emit('update:modelValue', value),
})

const {
  isDiscardOpen,
  captureInitialState,
  requestClose,
  handleModelUpdate,
  discardChanges,
  closeAfterSave,
} = useFormModalGuard({
  isOpen,
  isSubmitting: isUploading,
  getSnapshot: () =>
    selectedFile.value
      ? `${selectedFile.value.name}:${selectedFile.value.size}:${selectedFile.value.lastModified}`
      : '',
})

// ============ 清理文件和本地预览 ============
function revokePreview() {
  if (!previewUrl.value) return

  URL.revokeObjectURL(previewUrl.value)
  previewUrl.value = ''
}

function resetSelection() {
  selectionVersion += 1
  revokePreview()
  selectedFile.value = null
  imageWidth.value = 0
  imageHeight.value = 0
  fileError.value = ''
  isChecking.value = false

  if (fileInput.value) fileInput.value.value = ''
}

watch(
  () => props.modelValue,
  (isVisible) => {
    resetSelection()
    if (isVisible) captureInitialState()
  },
)

// ============ 选择并预检图片 ============
function openFilePicker() {
  if (isChecking.value || isUploading.value) return

  if (!props.canUpload) {
    message.warning('当前账号没有上传图片权限')
    return
  }

  if (fileInput.value) fileInput.value.value = ''
  fileInput.value?.click()
}

function readImageSize(url: string) {
  return new Promise<{ width: number; height: number }>((resolve, reject) => {
    const image = new Image()

    image.onload = () =>
      resolve({
        width: image.naturalWidth,
        height: image.naturalHeight,
      })
    image.onerror = () => reject(new Error('invalid_image'))
    image.src = url
  })
}

async function handleFileChange(event: Event) {
  const input = event.target as HTMLInputElement

  if (!props.canUpload) {
    input.value = ''
    message.warning('当前账号没有上传图片权限')
    return
  }

  const file = input.files?.[0]
  const currentVersion = ++selectionVersion

  revokePreview()
  selectedFile.value = null
  imageWidth.value = 0
  imageHeight.value = 0
  fileError.value = ''

  if (!file) return

  if (!allowedMimeTypes.has(file.type)) {
    fileError.value = '图片只支持 JPG、JPEG、PNG 和 WebP 格式。'
    input.value = ''
    return
  }

  if (file.size > maxFileSize) {
    fileError.value = '图片不能超过 10 MB。'
    input.value = ''
    return
  }

  const nextPreviewUrl = URL.createObjectURL(file)
  isChecking.value = true

  try {
    const size = await readImageSize(nextPreviewUrl)

    if (currentVersion !== selectionVersion) {
      URL.revokeObjectURL(nextPreviewUrl)
      return
    }

    if (size.width > maxImageSide || size.height > maxImageSide) {
      URL.revokeObjectURL(nextPreviewUrl)
      fileError.value = '图片尺寸不能超过 8000 × 8000。'
      input.value = ''
      return
    }

    selectedFile.value = file
    previewUrl.value = nextPreviewUrl
    imageWidth.value = size.width
    imageHeight.value = size.height
  } catch {
    URL.revokeObjectURL(nextPreviewUrl)
    fileError.value = '无法读取这张图片，请重新选择有效图片。'
    input.value = ''
  } finally {
    if (currentVersion === selectionVersion) isChecking.value = false
  }
}

function formatFileSize(bytes: number) {
  const megabytes = bytes / 1024 / 1024
  return `${megabytes.toFixed(megabytes >= 10 ? 1 : 2)} MB`
}

// ============ 上传当前图片 ============
async function submitUpload() {
  if (isChecking.value || isUploading.value) return

  if (!props.canUpload) {
    message.warning('当前账号没有上传图片权限')
    return
  }

  if (!selectedFile.value) {
    fileError.value = '请先选择一张图片。'
    openFilePicker()
    return
  }

  isUploading.value = true
  fileError.value = ''

  try {
    const result = await uploadImageAsset(selectedFile.value)

    message.success(result.message || '图片上传成功。')
    emit('uploaded', result.data)
    closeAfterSave()
  } catch (error) {
    const fieldErrors = getApiFieldErrors(error)

    if (fieldErrors.file) {
      // 服务端会检查图片真实内容，伪造扩展名或损坏图片会在这里得到准确提示。
      fileError.value = fieldErrors.file
    } else {
      message.error(getApiErrorMessage(error))
    }
  } finally {
    isUploading.value = false
  }
}

onUnmounted(() => {
  selectionVersion += 1
  revokePreview()
})
</script>

<template>
  <AppModal
    :model-value="modelValue"
    title="上传图片"
    size="medium"
    initial-focus="[data-upload-picker]"
    :close-disabled="isChecking || isUploading"
    @update:model-value="handleModelUpdate"
  >
    <form id="image-asset-upload-form" class="upload-form" @submit.prevent="submitUpload">
      <input
        ref="fileInput"
        class="file-input"
        type="file"
        tabindex="-1"
        accept="image/jpeg,image/png,image/webp"
        :disabled="!canUpload || isChecking || isUploading"
        @change="handleFileChange"
      />

      <button
        type="button"
        class="upload-picker"
        :class="{ 'has-image': previewUrl, 'is-error': fileError }"
        data-upload-picker
        :disabled="!canUpload || isChecking || isUploading"
        :aria-invalid="Boolean(fileError)"
        :aria-describedby="fileError ? 'image-upload-error image-upload-help' : 'image-upload-help'"
        @click="openFilePicker"
      >
        <img v-if="previewUrl" :src="previewUrl" :alt="selectedFile?.name || '待上传图片预览'" />

        <span v-else class="picker-placeholder">
          <i
            :class="isChecking ? 'bi bi-arrow-repeat is-spinning' : 'bi bi-cloud-arrow-up'"
            aria-hidden="true"
          ></i>
          <strong>{{ isChecking ? '正在检查图片' : '选择一张图片' }}</strong>
          <small>点击浏览本地文件</small>
        </span>
      </button>

      <div v-if="selectedFile" class="selected-file">
        <span class="file-icon" aria-hidden="true"><i class="bi bi-image"></i></span>
        <span class="file-summary">
          <strong :title="selectedFile.name">{{ selectedFile.name }}</strong>
          <small
            >{{ formatFileSize(selectedFile.size) }} · {{ imageWidth }} × {{ imageHeight }}</small
          >
        </span>
        <button
          type="button"
          class="replace-file"
          :disabled="!canUpload || isUploading"
          @click="openFilePicker"
        >
          重新选择
        </button>
      </div>

      <div class="upload-feedback" aria-live="polite">
        <p v-if="fileError" id="image-upload-error" class="upload-error" role="alert">
          <i class="bi bi-exclamation-circle" aria-hidden="true"></i>
          {{ fileError }}
        </p>
      </div>

      <p id="image-upload-help" class="upload-help">
        支持 JPG、JPEG、PNG、WebP；单张最大 10 MB，宽高不能超过 8000
        像素。服务端会再次校验图片真实内容。
      </p>
    </form>

    <template #footer>
      <button
        class="app-button secondary-button"
        type="button"
        :disabled="isChecking || isUploading"
        @click="requestClose"
      >
        取消
      </button>
      <button
        class="app-button primary-button"
        type="submit"
        form="image-asset-upload-form"
        :disabled="!canUpload || !selectedFile || isChecking || isUploading"
      >
        <i v-if="isUploading" class="bi bi-arrow-repeat is-spinning" aria-hidden="true"></i>
        {{ isUploading ? '正在上传' : '上传图片' }}
      </button>
    </template>
  </AppModal>

  <AppConfirmModal
    v-model="isDiscardOpen"
    title="放弃上传"
    heading="确定关闭上传窗口？"
    description="已经选择的图片不会保留。"
    confirm-text="放弃选择"
    variant="warning"
    @confirm="discardChanges"
  />
</template>

<style scoped>
.upload-form {
  display: grid;
  gap: var(--space-4);
}

.file-input {
  display: none;
}

.upload-picker {
  display: grid;
  width: 100%;
  min-height: 280px;
  padding: var(--space-3);
  overflow: hidden;
  border: 1px dashed var(--color-hover-border);
  border-radius: var(--radius-card);
  color: var(--color-primary);
  background: var(--color-primary-soft);
  cursor: pointer;
  place-items: center;
  transition: var(--transition-hover);
}

.upload-picker:hover:not(:disabled) {
  border-color: var(--color-primary);
  background: var(--color-hover-background);
  box-shadow: var(--shadow-card-hover);
}

.upload-picker:disabled {
  cursor: not-allowed;
  opacity: 0.72;
}

.upload-picker.is-error {
  border-color: var(--color-status-danger);
}

.upload-picker.has-image {
  border-style: solid;
  background: var(--color-surface-muted);
}

.upload-picker img {
  display: block;
  width: 100%;
  height: 254px;
  object-fit: contain;
}

.picker-placeholder {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  flex-direction: column;
}

.picker-placeholder i {
  margin-bottom: var(--space-2);
  font-size: var(--font-size-metric);
}

.picker-placeholder strong {
  color: var(--color-heading);
  font-size: var(--font-size-card-title);
}

.picker-placeholder small,
.file-summary small,
.upload-help {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

.selected-file {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: var(--space-3);
  padding: var(--space-3);
  border-radius: var(--radius-control);
  background: var(--color-surface-muted);
}

.file-icon {
  display: grid;
  width: 38px;
  height: 38px;
  flex: 0 0 auto;
  border-radius: var(--radius-control);
  color: var(--color-primary);
  background: var(--color-primary-soft);
  place-items: center;
}

.file-summary {
  display: grid;
  min-width: 0;
  gap: var(--space-1);
  flex: 1 1 auto;
}

.file-summary strong {
  overflow: hidden;
  color: var(--color-heading);
  font-size: var(--font-size-secondary);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.replace-file {
  flex: 0 0 auto;
  padding: var(--space-2);
  border: 0;
  border-radius: var(--radius-control);
  color: var(--color-primary);
  background: transparent;
  cursor: pointer;
  font-size: var(--font-size-secondary);
  font-weight: 600;
}

.replace-file:hover:not(:disabled) {
  background: var(--color-hover-background);
}

.replace-file:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}

.upload-error,
.upload-help {
  margin: 0;
  line-height: 1.6;
}

.upload-feedback {
  min-height: 23px;
}

.upload-error {
  display: flex;
  align-items: flex-start;
  gap: var(--space-2);
  color: var(--color-status-danger);
  font-size: var(--font-size-secondary);
}

.upload-error i {
  margin-top: 2px;
  flex: 0 0 auto;
}

.is-spinning {
  animation: upload-spin 0.8s linear infinite;
}

@keyframes upload-spin {
  to {
    transform: rotate(360deg);
  }
}

@media (max-width: 620px) {
  .upload-picker {
    min-height: 220px;
  }

  .upload-picker img {
    height: 194px;
  }

  .selected-file {
    align-items: flex-start;
    flex-wrap: wrap;
  }

  .replace-file {
    width: 100%;
    margin-left: 50px;
    text-align: left;
  }
}

@media (prefers-reduced-motion: reduce) {
  .is-spinning {
    animation-duration: 1.6s;
  }
}
</style>
