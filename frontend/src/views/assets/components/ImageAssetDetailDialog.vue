<script setup lang="ts">
// 这个组件负责：展示图片详情，并在当前页图片之间前后切换。

import { computed, onMounted, onUnmounted, ref, watch } from 'vue'

import { getApiErrorMessage } from '@/api/error'
import AppDetailFields from '@/components/data-display/AppDetailFields.vue'
import AppStatusBadge from '@/components/data-display/AppStatusBadge.vue'
import AppModal from '@/components/overlays/AppModal.vue'
import { getImageAssetDetail } from '@/modules/assets/api'
import type { ImageAsset } from '@/modules/assets/types'

const props = defineProps<{
  modelValue: boolean
  imageAssetId: number | null
  imageAssets: ImageAsset[]
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  'update:imageAssetId': [value: number]
}>()

const detailAsset = ref<ImageAsset | null>(null)
const detailError = ref('')
const isLoading = ref(false)
const failedPreviewId = ref<number | null>(null)

let latestRequestId = 0

const currentIndex = computed(() => {
  return props.imageAssets.findIndex((item) => item.id === props.imageAssetId)
})

const currentSummary = computed(() => {
  return currentIndex.value >= 0 ? (props.imageAssets[currentIndex.value] ?? null) : null
})

const visibleAsset = computed(() => {
  if (detailAsset.value?.id === props.imageAssetId) return detailAsset.value
  return currentSummary.value
})

const canGoPrevious = computed(() => currentIndex.value > 0)
const canGoNext = computed(() => {
  return currentIndex.value >= 0 && currentIndex.value < props.imageAssets.length - 1
})

const currentPosition = computed(() => {
  if (currentIndex.value < 0) return ''
  return `${currentIndex.value + 1} / ${props.imageAssets.length}`
})

// ============ 获取当前图片详情 ============
async function loadDetail() {
  const imageAssetId = props.imageAssetId
  if (!props.modelValue || imageAssetId === null) return

  const requestId = ++latestRequestId
  detailAsset.value = currentSummary.value
  detailError.value = ''
  isLoading.value = true
  failedPreviewId.value = null

  try {
    const result = await getImageAssetDetail(imageAssetId)
    if (requestId !== latestRequestId) return

    detailAsset.value = result.data
  } catch (error) {
    if (requestId !== latestRequestId) return
    detailError.value = getApiErrorMessage(error)
  } finally {
    if (requestId === latestRequestId) isLoading.value = false
  }
}

watch([() => props.modelValue, () => props.imageAssetId], ([isOpen, imageAssetId]) => {
  if (isOpen && imageAssetId !== null) {
    void loadDetail()
    return
  }

  latestRequestId += 1
  detailAsset.value = null
  detailError.value = ''
  isLoading.value = false
  failedPreviewId.value = null
})

// ============ 当前页上一张和下一张 ============
function navigateImage(offset: -1 | 1) {
  const targetIndex = currentIndex.value + offset
  const target = props.imageAssets[targetIndex]
  if (!target) return

  emit('update:imageAssetId', target.id)
}

function handleWindowKeydown(event: KeyboardEvent) {
  if (!props.modelValue || event.defaultPrevented || event.ctrlKey || event.altKey || event.metaKey)
    return

  if (event.key === 'ArrowLeft' && canGoPrevious.value) {
    event.preventDefault()
    navigateImage(-1)
  } else if (event.key === 'ArrowRight' && canGoNext.value) {
    event.preventDefault()
    navigateImage(1)
  }
}

function markPreviewFailed(imageAssetId: number) {
  failedPreviewId.value = imageAssetId
}

// ============ 详情展示文字 ============
function formatFileSize(bytes: number) {
  if (!Number.isFinite(bytes) || bytes < 0) return '—'
  if (bytes < 1024) return `${bytes} B`

  const kilobytes = bytes / 1024
  if (kilobytes < 1024) return `${kilobytes.toFixed(kilobytes >= 100 ? 0 : 1)} KB`

  const megabytes = kilobytes / 1024
  return `${megabytes.toFixed(megabytes >= 10 ? 1 : 2)} MB`
}

function formatDateTime(value: string) {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'

  return new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  }).format(date)
}

function getUploaderName(imageAsset: ImageAsset) {
  return (
    imageAsset.uploaded_by_nickname || imageAsset.uploaded_by_username || '上传人已删除或未记录'
  )
}

onMounted(() => {
  window.addEventListener('keydown', handleWindowKeydown)
})

onUnmounted(() => {
  latestRequestId += 1
  window.removeEventListener('keydown', handleWindowKeydown)
})
</script>

<template>
  <AppModal
    :model-value="modelValue"
    title="图片详情"
    size="wide"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <div v-if="visibleAsset" class="detail-layout">
      <!-- ============ 左侧大图和切换按钮 ============ -->
      <section class="preview-panel" aria-label="图片预览">
        <img
          v-if="failedPreviewId !== visibleAsset.id"
          :key="visibleAsset.id"
          :src="visibleAsset.url"
          :alt="visibleAsset.original_filename"
          @error="markPreviewFailed(visibleAsset.id)"
        />
        <div v-else class="preview-fallback" role="img" aria-label="图片加载失败">
          <i class="bi bi-image" aria-hidden="true"></i>
          <strong>图片暂时无法加载</strong>
        </div>

        <button
          class="preview-navigation is-previous"
          type="button"
          aria-label="查看上一张图片"
          :disabled="!canGoPrevious"
          @click="navigateImage(-1)"
        >
          <i class="bi bi-chevron-left" aria-hidden="true"></i>
        </button>
        <button
          class="preview-navigation is-next"
          type="button"
          aria-label="查看下一张图片"
          :disabled="!canGoNext"
          @click="navigateImage(1)"
        >
          <i class="bi bi-chevron-right" aria-hidden="true"></i>
        </button>

        <span class="preview-position" aria-live="polite">{{ currentPosition }}</span>
      </section>

      <!-- ============ 右侧图片信息 ============ -->
      <aside class="detail-information">
        <header>
          <div>
            <small>原始文件名</small>
            <h3 :title="visibleAsset.original_filename">{{ visibleAsset.original_filename }}</h3>
          </div>
          <AppStatusBadge variant="info" compact>{{
            visibleAsset.image_format_label
          }}</AppStatusBadge>
        </header>

        <p v-if="isLoading" class="detail-notice" role="status">
          <i class="bi bi-arrow-repeat is-spinning" aria-hidden="true"></i>
          正在获取最新信息
        </p>
        <div v-else-if="detailError" class="detail-notice is-error" role="alert">
          <span><i class="bi bi-exclamation-circle" aria-hidden="true"></i>{{ detailError }}</span>
          <button type="button" @click="loadDetail">重新加载</button>
        </div>

        <AppDetailFields :columns="2">
          <div>
            <dt>文件格式</dt>
            <dd>{{ visibleAsset.image_format_label }}</dd>
          </div>
          <div>
            <dt>文件大小</dt>
            <dd>{{ formatFileSize(visibleAsset.file_size) }}</dd>
          </div>
          <div>
            <dt>图片宽度</dt>
            <dd>{{ visibleAsset.width }} px</dd>
          </div>
          <div>
            <dt>图片高度</dt>
            <dd>{{ visibleAsset.height }} px</dd>
          </div>
          <div class="is-full">
            <dt>上传人</dt>
            <dd>{{ getUploaderName(visibleAsset) }}</dd>
          </div>
          <div class="is-full">
            <dt>上传时间</dt>
            <dd>
              <time :datetime="visibleAsset.created_at">{{
                formatDateTime(visibleAsset.created_at)
              }}</time>
            </dd>
          </div>
        </AppDetailFields>

        <p class="navigation-help">
          <i class="bi bi-keyboard" aria-hidden="true"></i>
          可以使用键盘左右方向键切换当前页图片
        </p>
      </aside>
    </div>

    <div v-else class="missing-detail" role="status">
      <i class="bi bi-image" aria-hidden="true"></i>
      <strong>没有可查看的图片</strong>
    </div>
  </AppModal>
</template>

<style scoped>
.detail-layout {
  display: grid;
  min-height: 480px;
  overflow: hidden;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-card);
  grid-template-columns: minmax(0, 1.45fr) minmax(300px, 0.75fr);
}

.preview-panel {
  position: relative;
  display: grid;
  min-width: 0;
  min-height: 480px;
  overflow: hidden;
  border-right: 1px solid var(--color-divider);
  background: var(--color-surface-muted);
  place-items: center;
}

.preview-panel img {
  display: block;
  width: 100%;
  height: 100%;
  max-height: 580px;
  object-fit: contain;
}

.preview-fallback,
.missing-detail {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: var(--space-3);
  color: var(--color-text-muted);
  flex-direction: column;
  text-align: center;
}

.preview-fallback i,
.missing-detail i {
  color: var(--color-status-disabled);
  font-size: var(--font-size-metric);
}

.preview-navigation {
  position: absolute;
  top: 50%;
  display: grid;
  width: var(--control-height-large);
  height: var(--control-height-large);
  padding: 0;
  border: 1px solid rgb(255 255 255 / 58%);
  border-radius: var(--radius-round);
  color: var(--color-heading);
  background: rgb(255 255 255 / 88%);
  box-shadow: var(--shadow-card);
  cursor: pointer;
  place-items: center;
  transform: translateY(-50%);
  transition: var(--transition-hover);
}

.preview-navigation.is-previous {
  left: var(--space-3);
}

.preview-navigation.is-next {
  right: var(--space-3);
}

.preview-navigation:hover:not(:disabled) {
  color: var(--color-primary);
  box-shadow: var(--shadow-card-hover);
}

.preview-navigation:disabled {
  cursor: not-allowed;
  opacity: 0.35;
}

.preview-position {
  position: absolute;
  right: var(--space-3);
  bottom: var(--space-3);
  padding: var(--space-1) var(--space-3);
  border-radius: var(--radius-round);
  color: #fff;
  background: rgb(15 23 42 / 68%);
  font-size: var(--font-size-caption);
  font-weight: 600;
}

.detail-information {
  display: flex;
  min-width: 0;
  gap: var(--space-5);
  padding: var(--space-6);
  background: var(--color-surface);
  flex-direction: column;
}

.detail-information > header {
  display: flex;
  min-width: 0;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-3);
}

.detail-information > header > div {
  min-width: 0;
}

.detail-information small {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

.detail-information h3 {
  margin: var(--space-1) 0 0;
  overflow: hidden;
  color: var(--color-heading);
  font-size: var(--font-size-section-title);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.detail-notice {
  display: flex;
  min-height: 40px;
  align-items: center;
  gap: var(--space-2);
  margin: 0;
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius-control);
  color: var(--color-text-secondary);
  background: var(--color-surface-muted);
  font-size: var(--font-size-secondary);
}

.detail-notice.is-error {
  align-items: flex-start;
  justify-content: space-between;
  color: var(--color-status-danger);
  background: var(--color-danger-soft);
}

.detail-notice span {
  display: flex;
  gap: var(--space-2);
}

.detail-notice button {
  flex: 0 0 auto;
  padding: 0;
  border: 0;
  color: inherit;
  background: transparent;
  cursor: pointer;
  font-weight: 600;
}

.navigation-help {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  margin: auto 0 0;
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

.missing-detail {
  min-height: 360px;
}

.is-spinning {
  animation: detail-loading-spin 0.8s linear infinite;
}

@keyframes detail-loading-spin {
  to {
    transform: rotate(360deg);
  }
}

@media (max-width: 820px) {
  .detail-layout {
    min-height: 0;
    grid-template-columns: 1fr;
  }

  .preview-panel {
    min-height: 320px;
    border-right: 0;
    border-bottom: 1px solid var(--color-divider);
  }

  .preview-panel img {
    height: 320px;
  }

  .detail-information {
    padding: var(--space-5);
  }
}

@media (max-width: 620px) {
  .preview-panel,
  .preview-panel img {
    min-height: 250px;
    height: 250px;
  }

  .preview-navigation {
    width: var(--control-height-default);
    height: var(--control-height-default);
  }

  .detail-information {
    gap: var(--space-4);
    padding: var(--space-4);
  }
}

@media (prefers-reduced-motion: reduce) {
  .is-spinning {
    animation-duration: 1.6s;
  }
}
</style>
