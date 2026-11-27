<script setup lang="ts">
// 这个组件负责：选择并预检图片、展示待上传队列，并保护尚未提交的选择。

import { computed, onUnmounted, ref, watch } from 'vue'

import { getApiErrorMessage, getApiErrorStatus, getApiFieldErrors } from '@/api/error'
import AppButton from '@/components/actions/AppButton.vue'
import AppIconButton from '@/components/actions/AppIconButton.vue'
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
const maxConcurrentUploads = 2

interface UploadQueueItem {
  id: string
  file: File
  previewUrl: string
  width: number
  height: number
  status: 'checking' | 'ready' | 'uploading' | 'success' | 'error'
  error: string
  canRetry: boolean
}

const fileInput = ref<HTMLInputElement | null>(null)
const queueItems = ref<UploadQueueItem[]>([])
const fileError = ref('')
const isUploading = ref(false)
const hasStartedUpload = ref(false)
const message = useMessage()

let selectionVersion = 0

const isOpen = computed({
  get: () => props.modelValue,
  set: (value: boolean) => emit('update:modelValue', value),
})

const isChecking = computed(() => queueItems.value.some((item) => item.status === 'checking'))
const uploadableItems = computed(() =>
  queueItems.value.filter((item) => item.status === 'ready' || item.canRetry),
)
const completedUploadCount = computed(
  () =>
    queueItems.value.filter((item) => item.status === 'success' || item.status === 'error').length,
)
const successfulUploadCount = computed(
  () => queueItems.value.filter((item) => item.status === 'success').length,
)
const failedUploadCount = computed(
  () => queueItems.value.filter((item) => item.status === 'error').length,
)
const uploadProgressPercent = computed(() => {
  if (!queueItems.value.length) return 0
  return Math.round((completedUploadCount.value / queueItems.value.length) * 100)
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
    queueItems.value
      .map((item) => `${item.file.name}:${item.file.size}:${item.file.lastModified}`)
      .join('|'),
})

// ============ 清理文件和本地预览 ============
function revokePreview(item: UploadQueueItem) {
  if (item.previewUrl) URL.revokeObjectURL(item.previewUrl)
}

function resetSelection() {
  selectionVersion += 1
  queueItems.value.forEach(revokePreview)
  queueItems.value = []
  fileError.value = ''
  hasStartedUpload.value = false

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

async function validateQueueItem(item: UploadQueueItem, currentVersion: number) {
  if (!allowedMimeTypes.has(item.file.type)) {
    item.status = 'error'
    item.error = '只支持 JPG、JPEG、PNG 和 WebP 格式'
    item.canRetry = false
    return
  }

  if (item.file.size > maxFileSize) {
    item.status = 'error'
    item.error = '图片不能超过 10 MB'
    item.canRetry = false
    return
  }

  item.previewUrl = URL.createObjectURL(item.file)

  try {
    const size = await readImageSize(item.previewUrl)

    if (currentVersion !== selectionVersion || !queueItems.value.includes(item)) return

    item.width = size.width
    item.height = size.height

    if (size.width > maxImageSide || size.height > maxImageSide) {
      item.status = 'error'
      item.error = '图片尺寸不能超过 8000 × 8000'
      item.canRetry = false
      return
    }

    item.status = 'ready'
  } catch {
    if (currentVersion !== selectionVersion || !queueItems.value.includes(item)) return

    revokePreview(item)
    item.previewUrl = ''
    item.status = 'error'
    item.error = '无法读取这张图片'
    item.canRetry = false
  }
}

async function handleFileChange(event: Event) {
  const input = event.target as HTMLInputElement

  if (!props.canUpload) {
    input.value = ''
    message.warning('当前账号没有上传图片权限')
    return
  }

  const files = Array.from(input.files ?? [])
  resetSelection()
  if (!files.length) return

  const currentVersion = selectionVersion
  queueItems.value = files.map((file, index) => ({
    id: `${file.name}-${file.size}-${file.lastModified}-${index}`,
    file,
    previewUrl: '',
    width: 0,
    height: 0,
    status: 'checking',
    error: '',
    canRetry: false,
  }))

  await Promise.all(queueItems.value.map((item) => validateQueueItem(item, currentVersion)))
}

function removeQueueItem(item: UploadQueueItem) {
  if (isUploading.value) return

  revokePreview(item)
  queueItems.value = queueItems.value.filter((queueItem) => queueItem.id !== item.id)
  fileError.value = ''
}

function formatFileSize(bytes: number) {
  const megabytes = bytes / 1024 / 1024
  return `${megabytes.toFixed(megabytes >= 10 ? 1 : 2)} MB`
}

// ============ 按队列逐张上传 ============
async function submitUpload() {
  if (isChecking.value || isUploading.value) return

  if (!props.canUpload) {
    message.warning('当前账号没有上传图片权限')
    return
  }

  if (!queueItems.value.length) {
    fileError.value = '请先选择一张图片。'
    openFilePicker()
    return
  }

  const pendingItems = [...uploadableItems.value]
  if (!pendingItems.length) return

  // 同一次多图提交共用一个批次编号，后端才能把逐张写入的审计日志折叠展示。
  // 单张提交不带批次编号，继续保持普通日志语义。
  const batchId = pendingItems.length > 1 ? crypto.randomUUID() : undefined
  isUploading.value = true
  hasStartedUpload.value = true
  fileError.value = ''
  let successCount = 0
  let lastUploadedImage: ImageAsset | null = null

  let nextItemIndex = 0
  let shouldStop = false

  async function uploadNextItem() {
    while (!shouldStop) {
      const item = pendingItems[nextItemIndex]
      nextItemIndex += 1
      if (!item) return

      item.status = 'uploading'
      item.error = ''
      item.canRetry = false

      try {
        const result = await uploadImageAsset(item.file, batchId)
        item.status = 'success'
        successCount += 1
        lastUploadedImage = result.data
      } catch (error) {
        const fieldErrors = getApiFieldErrors(error)
        const responseStatus = getApiErrorStatus(error)

        item.status = 'error'
        if (fieldErrors.file) {
          // 服务端会检查图片真实内容，伪造扩展名或损坏图片会在这里得到准确提示。
          item.error = fieldErrors.file
          item.canRetry = false
        } else {
          item.error = getApiErrorMessage(error)
          item.canRetry = responseStatus !== 401 && responseStatus !== 403
        }

        // 登录失效或没有权限时，不再领取后续任务；已经发出的请求仍等待正常结束。
        if (responseStatus === 401 || responseStatus === 403) shouldStop = true
      }
    }
  }

  // 后端仍是单图接口，固定两个上传任务并行，兼顾等待时间和存储服务压力。
  const workerCount = Math.min(maxConcurrentUploads, pendingItems.length)
  await Promise.all(Array.from({ length: workerCount }, uploadNextItem))

  isUploading.value = false

  if (lastUploadedImage) emit('uploaded', lastUploadedImage)

  const remainingCount = queueItems.value.filter((item) => item.status !== 'success').length
  if (!remainingCount) {
    message.success(`${successCount} 张图片上传成功。`)
    closeAfterSave()
    return
  }

  message.warning(`上传完成：${successCount} 张成功，${remainingCount} 张未上传。`)
}

onUnmounted(() => {
  selectionVersion += 1
  queueItems.value.forEach(revokePreview)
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
        multiple
        tabindex="-1"
        accept="image/jpeg,image/png,image/webp"
        :disabled="!canUpload || isChecking || isUploading"
        @change="handleFileChange"
      />

      <button
        type="button"
        class="upload-picker"
        :class="{ 'is-error': fileError }"
        data-upload-picker
        :disabled="!canUpload || isChecking || isUploading"
        :aria-invalid="Boolean(fileError)"
        :aria-describedby="fileError ? 'image-upload-error image-upload-help' : 'image-upload-help'"
        @click="openFilePicker"
      >
        <span class="picker-placeholder">
          <i
            :class="isChecking ? 'bi bi-arrow-repeat is-spinning' : 'bi bi-cloud-arrow-up'"
            aria-hidden="true"
          ></i>
          <strong>{{ isChecking ? '正在检查图片' : '选择图片' }}</strong>
          <small>点击浏览本地文件，支持一次选择多张</small>
        </span>
      </button>

      <section v-if="queueItems.length" class="upload-queue" aria-label="待上传图片">
        <header class="queue-header">
          <span class="queue-heading">
            <strong>已选择 {{ queueItems.length }} 张图片</strong>
            <small v-if="hasStartedUpload">
              已完成 {{ completedUploadCount }} / {{ queueItems.length }} · 成功
              {{ successfulUploadCount }} · 失败 {{ failedUploadCount }}
            </small>
          </span>
        </header>

        <div
          v-if="hasStartedUpload"
          class="upload-progress"
          role="progressbar"
          aria-label="批量上传进度"
          aria-valuemin="0"
          aria-valuemax="100"
          :aria-valuenow="uploadProgressPercent"
        >
          <span :style="{ width: `${uploadProgressPercent}%` }"></span>
        </div>

        <ul class="queue-list">
          <li v-for="item in queueItems" :key="item.id" class="queue-item">
            <span class="queue-preview" aria-hidden="true">
              <img v-if="item.previewUrl" :src="item.previewUrl" alt="" />
              <i v-else class="bi bi-image"></i>
            </span>
            <span class="file-summary">
              <strong :title="item.file.name">{{ item.file.name }}</strong>
              <small v-if="item.status === 'checking'">正在检查图片…</small>
              <small v-else-if="item.status === 'uploading'" class="is-uploading">
                正在上传…
              </small>
              <small v-else-if="item.status === 'success'" class="is-success">
                上传成功
              </small>
              <small v-else-if="item.status === 'ready'" class="is-ready">
                {{ formatFileSize(item.file.size) }} · {{ item.width }} × {{ item.height }}
              </small>
              <small v-else class="is-error">{{ item.error }}</small>
            </span>
            <AppIconButton
              label="移除这张图片"
              size="small"
              :disabled="isUploading"
              @click="removeQueueItem(item)"
            >
              <i class="bi bi-x-lg" aria-hidden="true"></i>
            </AppIconButton>
          </li>
        </ul>
      </section>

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
      <AppButton
        variant="secondary"
        :disabled="isChecking || isUploading"
        @click="requestClose"
      >
        取消
      </AppButton>
      <AppButton
        type="submit"
        form="image-asset-upload-form"
        :loading="isUploading"
        loading-text="正在逐张上传"
        :disabled="!canUpload || !uploadableItems.length || isChecking"
      >
        {{ uploadableItems.length > 1 ? `上传 ${uploadableItems.length} 张图片` : '上传图片' }}
      </AppButton>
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
  min-height: 150px;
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

.upload-queue {
  display: grid;
  min-width: 0;
  gap: var(--space-2);
}

.queue-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
}

.queue-header strong {
  color: var(--color-heading);
  font-size: var(--font-size-secondary);
}

.queue-heading {
  display: grid;
  gap: var(--space-1);
}

.queue-heading small {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
  font-weight: 500;
}

.upload-progress {
  height: 6px;
  overflow: hidden;
  border-radius: var(--radius-round);
  background: var(--color-surface-muted);
}

.upload-progress span {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: var(--color-primary);
  transition: width 180ms ease;
}

.queue-list {
  display: grid;
  max-height: 280px;
  margin: 0;
  padding: 0;
  overflow-y: auto;
  gap: var(--space-2);
  list-style: none;
}

.queue-item {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: var(--space-3);
  padding: var(--space-2);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  background: var(--color-surface-muted);
}

.queue-preview {
  display: grid;
  width: 48px;
  height: 48px;
  overflow: hidden;
  flex: 0 0 auto;
  border-radius: var(--radius-control);
  color: var(--color-text-muted);
  background: var(--color-surface);
  place-items: center;
}

.queue-preview img {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: cover;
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

.file-summary .is-ready {
  color: var(--color-status-success);
}

.file-summary .is-uploading {
  color: var(--color-primary);
}

.file-summary .is-success {
  color: var(--color-status-success);
  font-weight: 600;
}

.file-summary .is-error {
  color: var(--color-status-danger);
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
    min-height: 132px;
  }

  .queue-list {
    max-height: 240px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .is-spinning {
    animation-duration: 1.6s;
  }

  .upload-progress span {
    transition-duration: 0.01ms !important;
  }
}
</style>
