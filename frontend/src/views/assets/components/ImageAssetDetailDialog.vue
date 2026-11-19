<script setup lang="ts">
// 这个组件负责：展示图片详情，并在当前页图片之间前后切换。

import { computed, onUnmounted, ref, watch } from 'vue'

import { getApiErrorMessage, getApiErrorStatus } from '@/api/error'
import AppButton from '@/components/actions/AppButton.vue'
import AppIconButton from '@/components/actions/AppIconButton.vue'
import AppDetailFields from '@/components/data-display/AppDetailFields.vue'
import AppStatusBadge from '@/components/data-display/AppStatusBadge.vue'
import AppImageViewer from '@/components/overlays/AppImageViewer.vue'
import { getImageAssetDetail } from '@/modules/assets/api'
import type { ImageAsset } from '@/modules/assets/types'

const props = defineProps<{
  modelValue: boolean
  imageAssetId: number | null
  imageAssets: ImageAsset[]
  canDelete?: boolean
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  'update:imageAssetId': [value: number]
  'not-found': [imageAssetId: number]
  'request-delete': [imageAsset: ImageAsset]
}>()

const detailAsset = ref<ImageAsset | null>(null)
const detailError = ref('')
const isLoading = ref(false)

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

const viewerImages = computed(() => {
  return props.imageAssets.map((item) => ({
    key: item.id,
    src: item.url,
    alt: item.original_filename,
    meta: `${item.image_format_label} · ${item.width} × ${item.height} · ${formatFileSize(item.file_size)}`,
  }))
})

// ============ 获取当前图片详情 ============
async function loadDetail() {
  const imageAssetId = props.imageAssetId
  if (!props.modelValue || imageAssetId === null) return

  const requestId = ++latestRequestId
  detailAsset.value = currentSummary.value
  detailError.value = ''
  isLoading.value = true

  try {
    const result = await getImageAssetDetail(imageAssetId)
    if (requestId !== latestRequestId) return

    detailAsset.value = result.data
  } catch (error) {
    if (requestId !== latestRequestId) return

    if (getApiErrorStatus(error) === 404) {
      emit('not-found', imageAssetId)
      return
    }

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
})

// ============ 当前页上一张和下一张 ============
function changeViewerImage(targetIndex: number) {
  const target = props.imageAssets[targetIndex]
  if (!target) return

  emit('update:imageAssetId', target.id)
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

onUnmounted(() => {
  latestRequestId += 1
})
</script>

<template>
  <AppImageViewer
    :model-value="modelValue"
    :images="viewerImages"
    :active-index="Math.max(currentIndex, 0)"
    title="图片详情"
    @change="changeViewerImage"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <template #actions>
      <AppIconButton
        v-if="canDelete && visibleAsset"
        variant="danger"
        :label="`删除图片：${visibleAsset.original_filename}`"
        @click="emit('request-delete', visibleAsset)"
      >
        <i class="bi bi-trash" aria-hidden="true"></i>
      </AppIconButton>
    </template>

    <template #details>
      <aside v-if="visibleAsset" class="detail-card">
        <!-- ============ 文件标题 ============ -->
        <header>
          <div class="file-heading">
            <small>原始文件名</small>
            <h3 :title="visibleAsset.original_filename">{{ visibleAsset.original_filename }}</h3>
          </div>
          <AppStatusBadge variant="info" compact>
            {{ visibleAsset.image_format_label }}
          </AppStatusBadge>
        </header>

        <!-- ============ 最新详情请求状态 ============ -->
        <p v-if="isLoading" class="detail-notice" role="status">
          <i class="bi bi-arrow-repeat is-spinning" aria-hidden="true"></i>
          正在获取最新信息
        </p>
        <div v-else-if="detailError" class="detail-notice is-error" role="alert">
          <span>
            <i class="bi bi-exclamation-circle" aria-hidden="true"></i>
            {{ detailError }}
          </span>
          <button type="button" @click="loadDetail">重新加载</button>
        </div>

        <!-- ============ 图片元数据 ============ -->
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
              <time :datetime="visibleAsset.created_at">
                {{ formatDateTime(visibleAsset.created_at) }}
              </time>
            </dd>
          </div>
        </AppDetailFields>

        <p class="detail-help">
          <i class="bi bi-mouse" aria-hidden="true"></i>
          图片区域可以使用滚轮缩放，底部工具栏可以切换、旋转或恢复比例
        </p>

        <footer v-if="canDelete" class="detail-actions">
          <AppButton
            class="delete-button"
            variant="danger"
            @click="emit('request-delete', visibleAsset)"
          >
            <template #icon>
              <i class="bi bi-trash" aria-hidden="true"></i>
            </template>
            删除图片
          </AppButton>
        </footer>
      </aside>

      <div v-else class="missing-detail" role="status">
        <i class="bi bi-image" aria-hidden="true"></i>
        <strong>没有可查看的图片</strong>
      </div>
    </template>
  </AppImageViewer>
</template>

<style scoped>
.detail-card {
  display: flex;
  min-width: 0;
  gap: var(--space-5);
  padding: var(--space-6);
  overflow: hidden;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-panel);
  color: var(--color-text);
  background: var(--color-surface);
  box-shadow: var(--shadow-modal);
  flex-direction: column;
}

.detail-card > header {
  display: flex;
  min-width: 0;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-3);
  padding-bottom: var(--space-4);
  border-bottom: 1px solid var(--color-divider);
}

.file-heading {
  min-width: 0;
}

.file-heading small {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

.file-heading h3 {
  margin: var(--space-1) 0 0;
  overflow: hidden;
  color: var(--color-heading);
  font-size: var(--font-size-section-title);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.detail-notice {
  display: flex;
  min-height: var(--control-height-default);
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

.detail-help {
  display: flex;
  align-items: flex-start;
  gap: var(--space-2);
  margin: auto 0 0;
  padding-top: var(--space-4);
  border-top: 1px solid var(--color-divider);
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
  line-height: 1.6;
}

.detail-help i {
  margin-top: 2px;
  flex: 0 0 auto;
}

.detail-actions,
.detail-actions .delete-button {
  width: 100%;
}

.missing-detail {
  display: flex;
  min-height: 280px;
  align-items: center;
  justify-content: center;
  gap: var(--space-3);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-panel);
  color: var(--color-text-muted);
  background: var(--color-surface);
  flex-direction: column;
}

.missing-detail i {
  font-size: var(--font-size-metric);
}

.is-spinning {
  animation: detail-loading-spin 0.8s linear infinite;
}

@keyframes detail-loading-spin {
  to {
    transform: rotate(360deg);
  }
}

@media (max-width: 900px) {
  .detail-card {
    gap: var(--space-4);
    padding: var(--space-5);
  }

  .detail-help {
    display: none;
  }
}

@media (max-width: 620px) {
  .detail-card {
    padding: var(--space-4);
  }
}

@media (prefers-reduced-motion: reduce) {
  .is-spinning {
    animation-duration: 1.6s;
  }
}
</style>
