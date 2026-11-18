<script setup lang="ts">
// 这个页面负责：查询图片资源、组合筛选条件并用网格展示图片元数据

import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue'

import { getApiErrorMessage } from '@/api/error'
import AppDataState from '@/components/data-display/AppDataState.vue'
import AppPagination from '@/components/data-display/AppPagination.vue'
import AppStatusBadge from '@/components/data-display/AppStatusBadge.vue'
import AppRefreshButton from '@/components/actions/AppRefreshButton.vue'
import AppDateTimeRange from '@/components/forms/AppDateTimeRange.vue'
import AppSearchInput from '@/components/forms/AppSearchInput.vue'
import AppSelect from '@/components/forms/AppSelect.vue'
import { useMessage } from '@/composables/useMessage'
import { getImageAssetList, getImageAssetUploaderList } from '@/modules/assets/api'
import { usePermissionStore } from '@/stores/permission'
import ImageAssetUploadDialog from '@/views/assets/components/ImageAssetUploadDialog.vue'
import type {
  ImageAsset,
  ImageAssetFormat,
  ImageAssetListParams,
  ImageAssetUploaderOption,
} from '@/modules/assets/types'

type UploaderFilter = '' | 'missing' | `${number}`

const imageAssets = ref<ImageAsset[]>([])
const isLoading = ref(false)
const isUpdating = ref(false)
const hasLoaded = ref(false)
const errorMessage = ref('')
const contentVersion = ref(0)
const failedImageIds = ref(new Set<number>())
const isUploadOpen = ref(false)
const message = useMessage()
const permissionStore = usePermissionStore()

const canUpload = computed(() => permissionStore.hasPermission('assets.upload'))

const filters = reactive({
  keyword: '',
  imageFormat: '' as ImageAssetFormat | '',
  uploader: '' as UploaderFilter,
  createdAfter: '',
  createdBefore: '',
  page: 1,
  pageSize: 12,
})

const pagination = reactive({
  count: 0,
  totalPages: 1,
})

const formatOptions = [
  { label: '全部格式', value: '' },
  { label: 'JPEG', value: 'jpeg' },
  { label: 'PNG', value: 'png' },
  { label: 'WebP', value: 'webp' },
]

const pageSizeOptions = [8, 12, 20].map((value) => ({
  label: `每页 ${value} 张`,
  value: String(value),
}))

const hasActiveFilters = computed(() => {
  return Boolean(
    filters.keyword.trim() ||
    filters.imageFormat ||
    filters.uploader ||
    filters.createdAfter ||
    filters.createdBefore,
  )
})

let latestListRequestId = 0
let searchTimer: ReturnType<typeof setTimeout> | null = null

// ============ 获取图片资源列表 ============
function toApiTime(value: string) {
  if (!value) return undefined

  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? undefined : date.toISOString()
}

function getListParams(): ImageAssetListParams {
  const uploaderId = Number(filters.uploader)

  return {
    keyword: filters.keyword.trim() || undefined,
    image_format: filters.imageFormat || undefined,
    uploaded_by_id: Number.isInteger(uploaderId) && uploaderId > 0 ? uploaderId : undefined,
    has_uploader: filters.uploader === 'missing' ? false : undefined,
    created_after: toApiTime(filters.createdAfter),
    created_before: toApiTime(filters.createdBefore),
    page: filters.page,
    page_size: filters.pageSize,
  }
}

async function loadImageAssets() {
  const requestId = ++latestListRequestId
  const firstLoad = !hasLoaded.value

  if (firstLoad) isLoading.value = true
  else isUpdating.value = true

  errorMessage.value = ''

  try {
    const result = await getImageAssetList(getListParams())
    if (requestId !== latestListRequestId) return

    imageAssets.value = result.data.results
    filters.page = result.data.page
    pagination.count = result.data.count
    pagination.totalPages = Math.max(result.data.total_pages, 1)
    failedImageIds.value = new Set()

    if (!firstLoad) contentVersion.value += 1
  } catch (error) {
    if (requestId !== latestListRequestId) return

    const currentError = getApiErrorMessage(error)

    if (firstLoad || !imageAssets.value.length) {
      imageAssets.value = []
      errorMessage.value = currentError
    } else {
      // 后台刷新失败时保留现有图片，避免页面突然变成空白。
      message.error(currentError)
    }
  } finally {
    if (requestId === latestListRequestId) {
      isLoading.value = false
      isUpdating.value = false
      hasLoaded.value = true
    }
  }
}

function resetAndLoad() {
  filters.page = 1
  void loadImageAssets()
}

function submitSearch() {
  if (searchTimer) clearTimeout(searchTimer)
  resetAndLoad()
}

function changePageSize(value: string) {
  filters.pageSize = Number(value)
  resetAndLoad()
}

function changePage(page: number) {
  if (
    page < 1 ||
    page > pagination.totalPages ||
    page === filters.page ||
    isLoading.value ||
    isUpdating.value
  ) {
    return
  }

  filters.page = page
  void loadImageAssets()
}

async function refreshData() {
  if (isLoading.value || isUpdating.value) return
  await loadImageAssets()
}

watch(
  () => filters.keyword,
  () => {
    if (searchTimer) clearTimeout(searchTimer)
    searchTimer = setTimeout(resetAndLoad, 180)
  },
)

// ============ 远程获取上传人筛选选项 ============
const uploaderSearch = ref('')
const uploaderOptionMap = ref(new Map<number, ImageAssetUploaderOption>())
const uploaderPage = ref(0)
const uploaderTotalPages = ref(1)
const uploaderLoading = ref(false)
const uploaderHasLoaded = ref(false)

let latestUploaderRequestId = 0
let uploaderSearchTimer: ReturnType<typeof setTimeout> | null = null

const uploaderOptions = computed(() => {
  const remoteOptions = Array.from(uploaderOptionMap.value.values()).map((item) => ({
    label:
      item.display_name === item.username
        ? item.username
        : `${item.display_name}（${item.username}）`,
    value: String(item.id),
  }))

  return [
    { label: '全部上传人', value: '' },
    { label: '上传人已删除或未记录', value: 'missing' },
    ...remoteOptions,
  ]
})

const hasMoreUploaders = computed(() => {
  return uploaderPage.value < uploaderTotalPages.value
})

function replaceUploaderOptions(items: ImageAssetUploaderOption[]) {
  const selectedId = Number(filters.uploader)
  const selectedOption = Number.isInteger(selectedId)
    ? uploaderOptionMap.value.get(selectedId)
    : undefined
  const nextOptions = new Map<number, ImageAssetUploaderOption>()

  // 搜索结果可能不包含当前已选用户，保留它才能让触发框继续显示正确名称。
  if (selectedOption) nextOptions.set(selectedOption.id, selectedOption)
  items.forEach((item) => nextOptions.set(item.id, item))
  uploaderOptionMap.value = nextOptions
}

function appendUploaderOptions(items: ImageAssetUploaderOption[]) {
  const nextOptions = new Map(uploaderOptionMap.value)
  items.forEach((item) => nextOptions.set(item.id, item))
  uploaderOptionMap.value = nextOptions
}

async function loadUploaderOptions(options: { reset?: boolean } = {}) {
  const reset = options.reset === true

  if (!reset && (uploaderLoading.value || !hasMoreUploaders.value)) return

  const requestId = ++latestUploaderRequestId
  const nextPage = reset ? 1 : uploaderPage.value + 1
  uploaderLoading.value = true

  if (reset) {
    replaceUploaderOptions([])
    uploaderPage.value = 0
    uploaderTotalPages.value = 1
  }

  try {
    const result = await getImageAssetUploaderList({
      keyword: uploaderSearch.value.trim() || undefined,
      page: nextPage,
      page_size: 20,
    })

    if (requestId !== latestUploaderRequestId) return

    if (reset) replaceUploaderOptions(result.data.results)
    else appendUploaderOptions(result.data.results)

    uploaderPage.value = result.data.page
    uploaderTotalPages.value = Math.max(result.data.total_pages, 1)
    uploaderHasLoaded.value = true
  } catch (error) {
    if (requestId !== latestUploaderRequestId) return
    message.error(getApiErrorMessage(error))
  } finally {
    if (requestId === latestUploaderRequestId) uploaderLoading.value = false
  }
}

function openUploaderSelect() {
  if (!uploaderHasLoaded.value) void loadUploaderOptions({ reset: true })
}

function searchUploaders(value: string) {
  uploaderSearch.value = value
  uploaderHasLoaded.value = false

  if (uploaderSearchTimer) clearTimeout(uploaderSearchTimer)
  uploaderSearchTimer = setTimeout(() => {
    void loadUploaderOptions({ reset: true })
  }, 250)
}

function loadMoreUploaders() {
  void loadUploaderOptions()
}

function changeUploader(value: string) {
  filters.uploader = value as UploaderFilter
  uploaderSearch.value = ''
  uploaderHasLoaded.value = false

  if (uploaderSearchTimer) clearTimeout(uploaderSearchTimer)
  void loadUploaderOptions({ reset: true })
  resetAndLoad()
}

// ============ 图片卡片显示文字 ============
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
    hour12: false,
  }).format(date)
}

function getUploaderName(imageAsset: ImageAsset) {
  return (
    imageAsset.uploaded_by_nickname || imageAsset.uploaded_by_username || '上传人已删除或未记录'
  )
}

function markImageFailed(imageAssetId: number) {
  failedImageIds.value.add(imageAssetId)
}

// ============ 上传完成后重新获取第一页 ============
function handleImageUploaded() {
  filters.page = 1
  void loadImageAssets()
}

onMounted(() => {
  void loadImageAssets()
})

onUnmounted(() => {
  if (searchTimer) clearTimeout(searchTimer)
  if (uploaderSearchTimer) clearTimeout(uploaderSearchTimer)

  // 让尚未返回的旧请求失效，避免离开页面后继续更新本地状态。
  latestListRequestId += 1
  latestUploaderRequestId += 1
})
</script>

<template>
  <section class="asset-page">
    <!-- ============ 文件名搜索 ============ -->
    <header class="page-header">
      <button
        v-if="canUpload"
        class="app-button primary-button"
        type="button"
        @click="isUploadOpen = true"
      >
        <i class="bi bi-cloud-arrow-up" aria-hidden="true"></i>
        上传图片
      </button>
      <AppSearchInput
        v-model="filters.keyword"
        class="asset-search"
        placeholder="搜索原始文件名"
        aria-label="搜索图片原始文件名"
        @search="submitSearch"
      />
    </header>

    <!-- ============ 图片资源筛选 ============ -->
    <div class="filter-toolbar">
      <div class="filter-group">
        <AppSelect
          v-model="filters.imageFormat"
          class="format-filter"
          :options="formatOptions"
          aria-label="筛选图片格式"
          @change="resetAndLoad"
        />

        <AppSelect
          class="uploader-filter"
          :model-value="filters.uploader"
          :options="uploaderOptions"
          remote
          v-model:search-value="uploaderSearch"
          search-placeholder="搜索上传人用户名或昵称"
          :loading="uploaderLoading"
          :has-more="hasMoreUploaders"
          empty-text="没有匹配的上传人"
          aria-label="筛选图片上传人"
          @open="openUploaderSelect"
          @search="searchUploaders"
          @load-more="loadMoreUploaders"
          @update:model-value="changeUploader"
        />

        <AppDateTimeRange
          v-model:start="filters.createdAfter"
          v-model:end="filters.createdBefore"
          class="time-filter"
          start-label="上传开始时间"
          end-label="上传结束时间"
          compact
          @change="resetAndLoad"
        />
      </div>

      <div class="filter-actions">
        <AppSelect
          :model-value="String(filters.pageSize)"
          class="page-size-filter"
          :options="pageSizeOptions"
          aria-label="选择每页图片数量"
          @update:model-value="changePageSize"
        />
        <AppRefreshButton
          label="刷新图片资源"
          :disabled="isLoading"
          :loading="isUpdating"
          @refresh="refreshData"
        />
      </div>
    </div>

    <!-- ============ 图片网格和分页 ============ -->
    <section class="asset-data-panel" aria-label="图片资源列表">
      <div class="asset-data-body">
        <Transition name="app-fade-slide" mode="out-in">
          <AppDataState
            v-if="isLoading"
            key="loading"
            title="正在加载图片资源"
            description="正在获取最新图片和元数据。"
            icon="bi bi-arrow-repeat"
            variant="loading"
            embedded
          />

          <AppDataState
            v-else-if="errorMessage && !imageAssets.length"
            key="error"
            title="图片资源加载失败"
            :description="errorMessage"
            icon="bi bi-exclamation-circle"
            variant="error"
            action-text="重新加载"
            embedded
            @action="loadImageAssets"
          />

          <AppDataState
            v-else-if="!imageAssets.length"
            :key="`empty-${contentVersion}`"
            :title="hasActiveFilters ? '没有符合条件的图片' : '还没有图片资源'"
            :description="
              hasActiveFilters
                ? '可以调整文件名、格式、上传人或上传时间筛选。'
                : '上传图片后会在这里展示。'
            "
            icon="bi bi-images"
            embedded
          />

          <div v-else :key="`grid-${contentVersion}`" class="asset-grid">
            <article v-for="imageAsset in imageAssets" :key="imageAsset.id" class="asset-card">
              <div class="asset-preview">
                <img
                  v-if="!failedImageIds.has(imageAsset.id)"
                  :src="imageAsset.url"
                  :alt="imageAsset.original_filename"
                  loading="lazy"
                  @error="markImageFailed(imageAsset.id)"
                />
                <div
                  v-else
                  class="image-fallback"
                  role="img"
                  :aria-label="`${imageAsset.original_filename} 加载失败`"
                >
                  <i class="bi bi-image" aria-hidden="true"></i>
                  <span>图片暂时无法加载</span>
                </div>
              </div>

              <div class="asset-card-body">
                <header>
                  <h2 :title="imageAsset.original_filename">{{ imageAsset.original_filename }}</h2>
                  <AppStatusBadge variant="info" compact>{{
                    imageAsset.image_format_label
                  }}</AppStatusBadge>
                </header>

                <dl class="asset-facts">
                  <div>
                    <dt>文件大小</dt>
                    <dd>{{ formatFileSize(imageAsset.file_size) }}</dd>
                  </div>
                  <div>
                    <dt>图片尺寸</dt>
                    <dd>{{ imageAsset.width }} × {{ imageAsset.height }}</dd>
                  </div>
                  <div>
                    <dt>上传人</dt>
                    <dd :title="getUploaderName(imageAsset)">{{ getUploaderName(imageAsset) }}</dd>
                  </div>
                  <div>
                    <dt>上传时间</dt>
                    <dd>
                      <time :datetime="imageAsset.created_at">{{
                        formatDateTime(imageAsset.created_at)
                      }}</time>
                    </dd>
                  </div>
                </dl>
              </div>
            </article>
          </div>
        </Transition>
      </div>

      <AppPagination
        :current-page="filters.page"
        :total-pages="pagination.totalPages"
        :total-items="pagination.count"
        :page-size="filters.pageSize"
        item-label="张图片"
        :disabled="isLoading || isUpdating"
        aria-label="图片资源分页"
        variant="integrated"
        @change="changePage"
      />
    </section>

    <ImageAssetUploadDialog v-model="isUploadOpen" @uploaded="handleImageUploaded" />
  </section>
</template>

<style scoped>
.asset-page {
  display: flex;
  width: 100%;
  min-height: 100%;
  gap: var(--space-4);
  font-family: var(--font-family-base);
  flex-direction: column;
}

.page-header,
.filter-toolbar,
.filter-group,
.filter-actions,
.asset-card-body > header {
  display: flex;
  align-items: center;
}

.page-header {
  justify-content: flex-end;
  gap: var(--space-2);
}

.filter-toolbar {
  justify-content: space-between;
  gap: var(--space-3);
}

.filter-group,
.filter-actions {
  flex-wrap: wrap;
  gap: var(--space-2);
}

.filter-group {
  min-width: 0;
  flex: 1 1 auto;
}

.filter-actions {
  flex: 0 0 auto;
}

.format-filter,
.page-size-filter {
  width: 150px;
}

.uploader-filter {
  width: 250px;
}

.time-filter {
  flex: 0 1 auto;
}

.asset-data-panel {
  display: flex;
  min-height: 420px;
  overflow: hidden;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-card);
  background: var(--color-surface);
  box-shadow: var(--shadow-card);
  flex: 1 1 auto;
  flex-direction: column;
}

.asset-data-body {
  display: flex;
  min-height: 340px;
  padding: var(--space-4);
  flex: 1 1 auto;
}

.asset-grid {
  display: grid;
  width: 100%;
  align-content: start;
  gap: var(--space-4);
  grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
}

.asset-card {
  min-width: 0;
  overflow: hidden;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-card);
  background: var(--color-surface);
  transition: var(--transition-hover);
}

.asset-card:hover {
  border-color: var(--color-hover-border);
  box-shadow: var(--shadow-card-hover);
}

.asset-preview {
  display: grid;
  aspect-ratio: 4 / 3;
  overflow: hidden;
  border-bottom: 1px solid var(--color-divider);
  background: var(--color-surface-muted);
  place-items: center;
}

.asset-preview img {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: contain;
}

.image-fallback {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: var(--space-2);
  color: var(--color-text-muted);
  font-size: var(--font-size-secondary);
  flex-direction: column;
}

.image-fallback i {
  color: var(--color-status-disabled);
  font-size: var(--font-size-metric);
}

.asset-card-body {
  display: grid;
  gap: var(--space-4);
  padding: var(--space-4);
}

.asset-card-body > header {
  min-width: 0;
  justify-content: space-between;
  gap: var(--space-3);
}

.asset-card h2 {
  min-width: 0;
  margin: 0;
  overflow: hidden;
  color: var(--color-heading);
  font-size: var(--font-size-body);
  font-weight: 600;
  line-height: 1.45;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.asset-facts {
  display: grid;
  margin: 0;
  gap: var(--space-3) var(--space-4);
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

.asset-facts > div {
  min-width: 0;
}

.asset-facts dt {
  margin-bottom: var(--space-1);
  color: var(--list-label-color);
  font-size: var(--list-label-size);
}

.asset-facts dd {
  margin: 0;
  overflow: hidden;
  color: var(--color-text);
  font-size: var(--list-value-size);
  line-height: 1.5;
  text-overflow: ellipsis;
  white-space: nowrap;
}

@media (max-width: 1180px) {
  .filter-toolbar {
    align-items: stretch;
    flex-direction: column;
  }

  .filter-actions {
    justify-content: flex-end;
  }
}

@media (max-width: 820px) {
  .page-header {
    align-items: stretch;
    flex-direction: column;
  }

  .page-header,
  .asset-search {
    width: 100%;
  }

  .filter-group {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .format-filter,
  .uploader-filter,
  .time-filter {
    width: 100%;
  }

  .uploader-filter,
  .time-filter {
    grid-column: 1 / -1;
  }

  .filter-actions {
    justify-content: space-between;
  }

  .asset-data-body {
    padding: var(--space-3);
  }

  .asset-grid {
    gap: var(--space-3);
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .asset-card-body {
    padding: var(--space-3);
  }

  .asset-facts {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 640px) {
  .filter-group {
    grid-template-columns: 1fr;
  }

  .uploader-filter,
  .time-filter {
    grid-column: auto;
  }

  .filter-actions {
    align-items: stretch;
  }

  .page-size-filter {
    min-width: 0;
    flex: 1 1 auto;
  }

  .asset-grid {
    grid-template-columns: 1fr;
  }

  .asset-facts {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (prefers-reduced-motion: reduce) {
  .asset-card {
    transition-duration: 0.01ms !important;
  }
}
</style>
