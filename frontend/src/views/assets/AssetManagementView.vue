<script setup lang="ts">
// 这个页面负责：查询图片资源、组合筛选条件并用紧凑网格展示图片

import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue'

import { getApiErrorCode, getApiErrorMessage, getApiErrorStatus } from '@/api/error'
import AppBatchActionBar from '@/components/actions/AppBatchActionBar.vue'
import AppButton from '@/components/actions/AppButton.vue'
import AppIconButton from '@/components/actions/AppIconButton.vue'
import AppRefreshButton from '@/components/actions/AppRefreshButton.vue'
import AppDataState from '@/components/data-display/AppDataState.vue'
import AppStatGroup from '@/components/data-display/AppStatGroup.vue'
import AppFilterField from '@/components/forms/AppFilterField.vue'
import AppSearchInput from '@/components/forms/AppSearchInput.vue'
import AppSelect from '@/components/forms/AppSelect.vue'
import AppResponsiveFilterBar from '@/components/layout/AppResponsiveFilterBar.vue'
import AppConfirmModal from '@/components/overlays/AppConfirmModal.vue'
import { useMessage } from '@/composables/useMessage'
import {
  deleteImageAsset,
  getImageAssetList,
  getImageAssetUploaderList,
} from '@/modules/assets/api'
import { usePermissionStore } from '@/stores/permission'
import ImageAssetDetailDialog from '@/views/assets/components/ImageAssetDetailDialog.vue'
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
const isLoadingMore = ref(false)
const hasLoaded = ref(false)
const errorMessage = ref('')
const reloadError = ref('')
const loadMoreError = ref('')
const contentVersion = ref(0)
const loadedPage = ref(0)
const loadMoreTrigger = ref<HTMLElement | null>(null)
const loadedImageIds = ref(new Set<number>())
const failedImageIds = ref(new Set<number>())
const isSelectionMode = ref(false)
const selectedImageIds = ref(new Set<number>())
const isUploadOpen = ref(false)
const isDetailOpen = ref(false)
const selectedImageAssetId = ref<number | null>(null)
const deleteTarget = ref<ImageAsset | null>(null)
const isDeleteOpen = ref(false)
const isDeleteSubmitting = ref(false)
const isBatchDeleteOpen = ref(false)
const isBatchDeleteSubmitting = ref(false)
const message = useMessage()
const permissionStore = usePermissionStore()

const canUpload = computed(() => permissionStore.hasPermission('assets.upload'))
const canDelete = computed(() => permissionStore.hasPermission('assets.delete'))
const areAllLoadedImagesSelected = computed(() => {
  return (
    imageAssets.value.length > 0 &&
    imageAssets.value.every((item) => selectedImageIds.value.has(item.id))
  )
})

const filters = reactive({
  keyword: '',
  imageFormat: '' as ImageAssetFormat | '',
  uploader: '' as UploaderFilter,
})

const pagination = reactive({
  count: 0,
  totalPages: 1,
})

const stats = reactive({
  total: 0,
  jpeg: 0,
  png: 0,
  webp: 0,
})

const formatOptions = [
  { label: '全部格式', value: '' },
  { label: 'JPEG', value: 'jpeg' },
  { label: 'PNG', value: 'png' },
  { label: 'WebP', value: 'webp' },
]

const imageBatchSize = 24
const maxConcurrentDeletes = 2

const hasMoreImages = computed(() => {
  return loadedPage.value < pagination.totalPages && imageAssets.value.length < pagination.count
})

const hasActiveFilters = computed(() => {
  return Boolean(
    filters.keyword.trim() ||
    filters.imageFormat ||
    filters.uploader,
  )
})

const activeSecondaryFilterCount = computed(() => [
  filters.imageFormat,
  filters.uploader,
].filter(Boolean).length)

const statItems = computed(() => [
  { label: '图片总数', value: stats.total, icon: 'bi bi-images' },
  { label: 'JPEG', value: stats.jpeg, icon: 'bi bi-file-earmark-image', variant: 'warning' as const },
  { label: 'PNG', value: stats.png, icon: 'bi bi-filetype-png', variant: 'success' as const },
  { label: 'WebP', value: stats.webp, icon: 'bi bi-file-earmark-code', variant: 'neutral' as const },
])

function clearSecondaryFilters() {
  filters.imageFormat = ''
  filters.uploader = ''
  resetAndLoad()
}

let latestListRequestId = 0
let latestStatsRequestId = 0
let searchTimer: ReturnType<typeof setTimeout> | null = null

// ============ 获取图片资源列表并增量追加 ============
function getListParams(page: number): ImageAssetListParams {
  const uploaderId = Number(filters.uploader)

  return {
    keyword: filters.keyword.trim() || undefined,
    image_format: filters.imageFormat || undefined,
    uploaded_by_id: Number.isInteger(uploaderId) && uploaderId > 0 ? uploaderId : undefined,
    has_uploader: filters.uploader === 'missing' ? false : undefined,
    page,
    page_size: imageBatchSize,
  }
}

async function loadImageAssets(options: { append?: boolean } = {}) {
  const append = options.append === true
  if (append && (isLoading.value || isUpdating.value || isLoadingMore.value || reloadError.value || !hasMoreImages.value)) return

  const requestId = ++latestListRequestId
  const firstLoad = !hasLoaded.value
  const targetPage = append ? loadedPage.value + 1 : 1

  if (append) isLoadingMore.value = true
  else {
    isLoadingMore.value = false
    if (firstLoad) isLoading.value = true
    else isUpdating.value = true
  }

  if (append) loadMoreError.value = ''
  else {
    errorMessage.value = ''
    reloadError.value = ''
  }

  try {
    const result = await getImageAssetList(getListParams(targetPage))
    if (requestId !== latestListRequestId) return

    if (append) {
      const existingIds = new Set(imageAssets.value.map((item) => item.id))
      imageAssets.value = [
        ...imageAssets.value,
        ...result.data.results.filter((item) => !existingIds.has(item.id)),
      ]
    } else {
      imageAssets.value = result.data.results
      loadedImageIds.value = new Set()
      failedImageIds.value = new Set()
      selectedImageIds.value = new Set()
      loadMoreError.value = ''

      if (!firstLoad) contentVersion.value += 1
    }

    loadedPage.value = result.data.page
    pagination.count = result.data.count
    pagination.totalPages = Math.max(result.data.total_pages, 1)
  } catch (error) {
    if (requestId !== latestListRequestId) return

    const currentError = getApiErrorMessage(error)

    if (append) {
      loadMoreError.value = currentError
    } else if (firstLoad || !imageAssets.value.length) {
      imageAssets.value = []
      loadedPage.value = 0
      errorMessage.value = currentError
    } else {
      // 后台刷新失败时保留现有图片，避免页面突然变成空白。
      reloadError.value = currentError
      message.error(currentError)
    }
  } finally {
    if (requestId === latestListRequestId) {
      isLoading.value = false
      isUpdating.value = false
      isLoadingMore.value = false
      hasLoaded.value = true
    }
  }
}

async function loadStats() {
  const requestId = ++latestStatsRequestId
  try {
    const [all, jpeg, png, webp] = await Promise.all([
      getImageAssetList({ page: 1, page_size: 1 }),
      getImageAssetList({ image_format: 'jpeg', page: 1, page_size: 1 }),
      getImageAssetList({ image_format: 'png', page: 1, page_size: 1 }),
      getImageAssetList({ image_format: 'webp', page: 1, page_size: 1 }),
    ])
    if (requestId !== latestStatsRequestId) return

    stats.total = all.data.count
    stats.jpeg = jpeg.data.count
    stats.png = png.data.count
    stats.webp = webp.data.count
  } catch {
    // 统计失败不阻塞图片列表。
  }
}

function resetAndLoad() {
  void loadImageAssets()
}

function submitSearch() {
  if (searchTimer) clearTimeout(searchTimer)
  resetAndLoad()
}

function loadMoreImages() {
  void loadImageAssets({ append: true })
}

async function refreshData() {
  if (isLoading.value || isUpdating.value || isLoadingMore.value) return
  await Promise.all([loadImageAssets(), loadStats()])
}

let loadMoreObserver: IntersectionObserver | null = null

watch(loadMoreTrigger, (currentTrigger, previousTrigger) => {
  if (previousTrigger) loadMoreObserver?.unobserve(previousTrigger)
  if (currentTrigger) loadMoreObserver?.observe(currentTrigger)
})

watch(
  () => filters.keyword,
  () => {
    if (searchTimer) clearTimeout(searchTimer)
    searchTimer = setTimeout(resetAndLoad, 180)
  },
)

watch(canDelete, (isAllowed) => {
  if (isAllowed) return
  isSelectionMode.value = false
  selectedImageIds.value = new Set()
})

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

function markImageLoaded(imageAssetId: number) {
  loadedImageIds.value.add(imageAssetId)
}

function markImageFailed(imageAssetId: number) {
  failedImageIds.value.add(imageAssetId)
}

// ============ 批量管理选择模式 ============
function toggleSelectionMode() {
  isSelectionMode.value = !isSelectionMode.value
  selectedImageIds.value = new Set()
}

function clearSelection() {
  selectedImageIds.value = new Set()
}

function toggleLoadedSelection() {
  if (areAllLoadedImagesSelected.value) {
    clearSelection()
    return
  }

  selectedImageIds.value = new Set(imageAssets.value.map((item) => item.id))
}

function handleImageCardClick(imageAssetId: number) {
  if (!isSelectionMode.value) {
    openImageDetail(imageAssetId)
    return
  }

  const nextSelection = new Set(selectedImageIds.value)
  if (nextSelection.has(imageAssetId)) nextSelection.delete(imageAssetId)
  else nextSelection.add(imageAssetId)
  selectedImageIds.value = nextSelection
}

// ============ 打开当前图片详情 ============
function openImageDetail(imageAssetId: number) {
  selectedImageAssetId.value = imageAssetId
  isDetailOpen.value = true
}

async function handleImageDetailNotFound(imageAssetId: number) {
  if (selectedImageAssetId.value !== imageAssetId) return

  isDetailOpen.value = false
  selectedImageAssetId.value = null

  message.warning('图片资源已不存在，列表已重新刷新')
  await Promise.all([loadImageAssets(), loadStats()])
}

// ============ 删除当前图片 ============
function requestDeleteImage(imageAsset: ImageAsset) {
  if (!canDelete.value) {
    message.warning('当前账号没有删除图片权限')
    return
  }

  deleteTarget.value = imageAsset
  isDeleteOpen.value = true
}

function closeDeleteConfirm() {
  isDeleteOpen.value = false
  deleteTarget.value = null
}

async function submitDeleteImage() {
  const target = deleteTarget.value
  if (!target || isDeleteSubmitting.value) return

  if (!canDelete.value) {
    closeDeleteConfirm()
    message.warning('当前账号没有删除图片权限')
    return
  }

  isDeleteSubmitting.value = true

  try {
    const result = await deleteImageAsset(target.id)

    closeDeleteConfirm()
    isDetailOpen.value = false
    selectedImageAssetId.value = null

    message.success(result.message)
    await Promise.all([loadImageAssets(), loadStats()])
  } catch (error) {
    const responseStatus = getApiErrorStatus(error)
    const responseCode = getApiErrorCode(error)

    if (responseCode === 'asset_in_use') {
      closeDeleteConfirm()
      message.warning(getApiErrorMessage(error))
    } else if (responseStatus === 404) {
      closeDeleteConfirm()
      isDetailOpen.value = false
      selectedImageAssetId.value = null

      message.warning('图片资源已不存在，列表已重新刷新')
      await Promise.all([loadImageAssets(), loadStats()])
    } else if (responseStatus === 403) {
      closeDeleteConfirm()
      message.error('当前账号没有删除图片权限')
    } else {
      message.error(getApiErrorMessage(error))
    }
  } finally {
    isDeleteSubmitting.value = false
  }
}

// ============ 批量删除当前已加载的选中图片 ============
function requestBatchDelete() {
  if (!canDelete.value) {
    message.warning('当前账号没有删除图片权限')
    return
  }

  if (!selectedImageIds.value.size) return
  isBatchDeleteOpen.value = true
}

async function submitBatchDelete() {
  if (isBatchDeleteSubmitting.value) return

  if (!canDelete.value) {
    isBatchDeleteOpen.value = false
    message.warning('当前账号没有删除图片权限')
    return
  }

  const targets = imageAssets.value.filter((item) => selectedImageIds.value.has(item.id))
  if (!targets.length) {
    isBatchDeleteOpen.value = false
    clearSelection()
    return
  }

  // 后端仍逐张删除，但同一次批量操作共用一个编号，操作日志页面才能折叠为一条。
  // 只选择一张时不发送批次编号，避免普通删除被包装成批次摘要。
  const batchId = targets.length > 1 ? crypto.randomUUID() : undefined
  isBatchDeleteSubmitting.value = true
  const removedIds = new Set<number>()
  let assetInUseCount = 0
  let firstErrorMessage = ''
  let nextTargetIndex = 0
  let shouldStop = false

  async function deleteNextTarget() {
    while (!shouldStop) {
      const target = targets[nextTargetIndex]
      nextTargetIndex += 1
      if (!target) return

      try {
        await deleteImageAsset(target.id, batchId)
        removedIds.add(target.id)
      } catch (error) {
        const responseStatus = getApiErrorStatus(error)
        const responseCode = getApiErrorCode(error)

        // 资源已经不存在也视为处理完成，刷新后直接从当前列表移除。
        if (responseStatus === 404) {
          removedIds.add(target.id)
          continue
        }

        if (responseCode === 'asset_in_use') assetInUseCount += 1
        if (!firstErrorMessage) firstErrorMessage = getApiErrorMessage(error)

        // 登录失效或权限不足时，不再领取后续任务；已发出的删除请求仍正常结束。
        if (responseStatus === 401 || responseStatus === 403) shouldStop = true
      }
    }
  }

  // 后端仍是单图删除接口，固定两个删除任务并行，避免给服务端造成瞬时压力。
  const workerCount = Math.min(maxConcurrentDeletes, targets.length)
  await Promise.all(Array.from({ length: workerCount }, deleteNextTarget))

  isBatchDeleteOpen.value = false
  const failedIds = targets
    .filter((item) => !removedIds.has(item.id))
    .map((item) => item.id)

  if (removedIds.size) {
    await Promise.all([loadImageAssets(), loadStats()])

    if (failedIds.length) {
      const visibleIds = new Set(imageAssets.value.map((item) => item.id))
      selectedImageIds.value = new Set(failedIds.filter((id) => visibleIds.has(id)))
    } else {
      isSelectionMode.value = false
    }
  }

  if (!failedIds.length) {
    message.success(`${removedIds.size} 张图片已删除。`)
  } else if (removedIds.size) {
    const inUseText = assetInUseCount ? `，其中 ${assetInUseCount} 张正在被使用` : ''
    message.warning(`批量删除完成：${removedIds.size} 张成功，${failedIds.length} 张失败${inUseText}。`)
  } else if (assetInUseCount) {
    message.warning(`所选图片未删除，其中 ${assetInUseCount} 张正在被使用。`)
  } else {
    message.error(firstErrorMessage || '批量删除失败，请稍后重试')
  }

  isBatchDeleteSubmitting.value = false
}

// ============ 上传完成后重新获取首批图片 ============
function handleImageUploaded() {
  void Promise.all([loadImageAssets(), loadStats()])
}

onMounted(() => {
  loadMoreObserver = new IntersectionObserver(
    (entries) => {
      if (entries.some((entry) => entry.isIntersecting)) loadMoreImages()
    },
    { rootMargin: '320px 0px' },
  )
  if (loadMoreTrigger.value) loadMoreObserver.observe(loadMoreTrigger.value)

  void Promise.all([loadImageAssets(), loadStats()])
})

onUnmounted(() => {
  if (searchTimer) clearTimeout(searchTimer)
  if (uploaderSearchTimer) clearTimeout(uploaderSearchTimer)
  loadMoreObserver?.disconnect()

  // 让尚未返回的旧请求失效，避免离开页面后继续更新本地状态。
  latestListRequestId += 1
  latestStatsRequestId += 1
  latestUploaderRequestId += 1
})
</script>

<template>
  <section class="asset-page">
    <!-- ============ 统计、搜索和主要操作 ============ -->
    <header class="page-header">
      <AppStatGroup :items="statItems" aria-label="图片资源统计" />

      <div class="page-actions">
        <AppSearchInput v-model="filters.keyword" class="asset-search" placeholder="搜索原始文件名" aria-label="搜索图片原始文件名"
          @search="submitSearch" />
        <AppButton v-if="canDelete" class="batch-mode-button" :class="{ 'is-selection-mode': isSelectionMode }"
          variant="secondary"
          :disabled="isLoading || isUpdating || isBatchDeleteSubmitting" :aria-pressed="isSelectionMode"
          @click="toggleSelectionMode">
          <template #icon>
            <i :class="isSelectionMode ? 'bi bi-x-lg' : 'bi bi-check2-square'" aria-hidden="true"></i>
          </template>
          {{ isSelectionMode ? '退出批量管理' : '批量管理' }}
        </AppButton>
        <AppButton v-if="canUpload" @click="isUploadOpen = true">
          <template #icon>
            <i class="bi bi-cloud-arrow-up" aria-hidden="true"></i>
          </template>
          上传图片
        </AppButton>
      </div>
    </header>

    <AppResponsiveFilterBar
      :active-filter-count="activeSecondaryFilterCount"
      mobile-filter-label="图片筛选"
      :can-reset="activeSecondaryFilterCount > 0"
      @reset="clearSecondaryFilters"
    >
      <template #filters>
        <AppFilterField label="图片格式">
          <AppSelect v-model="filters.imageFormat" class="format-filter" :options="formatOptions" aria-label="筛选图片格式"
            @change="resetAndLoad" />
        </AppFilterField>

        <AppFilterField label="上传人">
          <AppSelect class="uploader-filter" :model-value="filters.uploader" :options="uploaderOptions" remote
            v-model:search-value="uploaderSearch" search-placeholder="搜索上传人用户名或昵称" :loading="uploaderLoading"
            :has-more="hasMoreUploaders" empty-text="没有匹配的上传人" aria-label="筛选图片上传人" @open="openUploaderSelect"
            @search="searchUploaders" @load-more="loadMoreUploaders" @update:model-value="changeUploader" />
        </AppFilterField>
      </template>

      <template #tools>
        <AppRefreshButton label="刷新图片资源" :disabled="isLoading || isLoadingMore" :loading="isUpdating"
          @refresh="refreshData" />
      </template>
    </AppResponsiveFilterBar>

    <!-- ============ 紧凑图片网格 ============ -->
    <section class="asset-data-panel" aria-label="图片资源列表">
      <div class="asset-data-body">
        <Transition name="app-fade-slide" mode="out-in">
          <AppDataState v-if="isLoading" key="loading" title="正在加载图片资源" description="正在获取最新图片和元数据。"
            icon="bi bi-arrow-repeat" variant="loading" />

          <AppDataState v-else-if="errorMessage && !imageAssets.length" key="error" title="图片资源加载失败"
            :description="errorMessage" icon="bi bi-exclamation-circle" variant="error" action-text="重新加载"
            @action="resetAndLoad" />

          <AppDataState v-else-if="!imageAssets.length" :key="`empty-${contentVersion}`"
            :title="hasActiveFilters ? '没有符合条件的图片' : '还没有图片资源'" :description="hasActiveFilters
              ? '可以调整文件名、格式或上传人筛选。'
              : '上传图片后会在这里展示。'
              " icon="bi bi-images" />

          <div v-else :key="`grid-${contentVersion}`" class="asset-gallery">
            <div class="asset-grid">
              <button v-for="imageAsset in imageAssets" :key="imageAsset.id" class="asset-card" :class="{
                'is-selecting': isSelectionMode,
                'is-selected': selectedImageIds.has(imageAsset.id),
              }" type="button" :disabled="isBatchDeleteSubmitting" :title="imageAsset.original_filename" :aria-label="isSelectionMode
                ? `${selectedImageIds.has(imageAsset.id) ? '取消选择' : '选择'}图片：${imageAsset.original_filename}`
                : `查看图片详情：${imageAsset.original_filename}`
                " :aria-pressed="isSelectionMode ? selectedImageIds.has(imageAsset.id) : undefined"
                :aria-haspopup="isSelectionMode ? undefined : 'dialog'" @click="handleImageCardClick(imageAsset.id)">
                <Transition name="app-fade-slide">
                  <span v-if="isSelectionMode" class="selection-indicator" aria-hidden="true">
                    <i v-if="selectedImageIds.has(imageAsset.id)" class="bi bi-check-lg"></i>
                  </span>
                </Transition>
                <span v-if="
                  !loadedImageIds.has(imageAsset.id) && !failedImageIds.has(imageAsset.id)
                " class="image-skeleton" aria-hidden="true"></span>
                <img v-if="!failedImageIds.has(imageAsset.id)" :src="imageAsset.url" :alt="imageAsset.original_filename"
                  :class="{ 'is-loaded': loadedImageIds.has(imageAsset.id) }" loading="lazy"
                  @load="markImageLoaded(imageAsset.id)" @error="markImageFailed(imageAsset.id)" />
                <div v-else class="image-fallback" role="img" :aria-label="`${imageAsset.original_filename} 加载失败`">
                  <i class="bi bi-image" aria-hidden="true"></i>
                  <span>图片暂时无法加载</span>
                </div>
              </button>
            </div>

            <div ref="loadMoreTrigger" class="asset-load-more" aria-live="polite">
              <span v-if="isLoadingMore" class="load-more-status">
                <i class="bi bi-arrow-repeat load-more-spinner" aria-hidden="true"></i>
                正在加载更多图片
              </span>
              <AppButton v-else-if="reloadError" variant="secondary" @click="resetAndLoad">
                <template #icon><i class="bi bi-arrow-repeat" aria-hidden="true"></i></template>
                列表更新失败，重新加载
              </AppButton>
              <AppButton v-else-if="loadMoreError" variant="secondary" @click="loadMoreImages">
                <template #icon><i class="bi bi-arrow-repeat" aria-hidden="true"></i></template>
                加载失败，重新加载
              </AppButton>
              <span v-else-if="hasMoreImages" class="load-more-status">
                <i class="bi bi-arrow-down" aria-hidden="true"></i>
                继续向下滚动加载更多，已加载 {{ imageAssets.length }} / {{ pagination.count }} 张
              </span>
              <span v-else class="load-more-status is-complete">
                <i class="bi bi-check-circle" aria-hidden="true"></i>
                已加载全部 {{ pagination.count }} 张图片
              </span>
            </div>
          </div>
        </Transition>
      </div>
    </section>

    <Transition name="app-fade">
      <AppBatchActionBar v-if="isSelectionMode" :selected-count="selectedImageIds.size" item-label="张图片"
        aria-label="图片批量操作">
        <div class="desktop-batch-actions">
          <AppButton variant="secondary" :disabled="!imageAssets.length || isBatchDeleteSubmitting"
            @click="toggleLoadedSelection">
            {{ areAllLoadedImagesSelected ? '取消全选' : '全选已加载' }}
          </AppButton>
          <AppButton variant="secondary" :disabled="!selectedImageIds.size || isBatchDeleteSubmitting"
            @click="clearSelection">
            清空选择
          </AppButton>
          <AppButton variant="danger" :disabled="!selectedImageIds.size || isBatchDeleteSubmitting"
            @click="requestBatchDelete">
            <template #icon><i class="bi bi-trash3" aria-hidden="true"></i></template>
            删除所选
          </AppButton>
        </div>

        <div class="mobile-batch-actions">
          <AppIconButton :label="areAllLoadedImagesSelected ? '取消全选已加载图片' : '全选已加载图片'"
            :active="areAllLoadedImagesSelected" :disabled="!imageAssets.length || isBatchDeleteSubmitting"
            @click="toggleLoadedSelection">
            <i :class="areAllLoadedImagesSelected ? 'bi bi-x-square' : 'bi bi-check2-all'" aria-hidden="true"></i>
          </AppIconButton>
          <AppIconButton label="清空图片选择" :disabled="!selectedImageIds.size || isBatchDeleteSubmitting"
            @click="clearSelection">
            <i class="bi bi-eraser" aria-hidden="true"></i>
          </AppIconButton>
          <AppIconButton label="删除所选图片" variant="danger"
            :disabled="!selectedImageIds.size || isBatchDeleteSubmitting" @click="requestBatchDelete">
            <i class="bi bi-trash3" aria-hidden="true"></i>
          </AppIconButton>
        </div>
      </AppBatchActionBar>
    </Transition>

    <ImageAssetDetailDialog v-model="isDetailOpen" v-model:image-asset-id="selectedImageAssetId"
      :image-assets="imageAssets" :can-delete="canDelete" @not-found="handleImageDetailNotFound"
      @request-delete="requestDeleteImage" />

    <AppConfirmModal v-if="deleteTarget" v-model="isDeleteOpen" title="删除图片" heading="确认删除这张图片？"
      :subject="deleteTarget.original_filename" description="删除后图片资源将无法恢复。正在被业务数据使用的图片不能删除。" variant="danger"
      confirm-text="确认删除" loading-text="正在删除" :loading="isDeleteSubmitting" @cancel="deleteTarget = null"
      @confirm="submitDeleteImage" />
    <AppConfirmModal v-model="isBatchDeleteOpen" title="批量删除图片" heading="确认删除所选图片？"
      :subject="`${selectedImageIds.size} 张图片`" description="系统会逐张删除；正在被业务数据使用的图片将保留，并在完成后显示处理结果。" variant="danger"
      confirm-text="确认批量删除" loading-text="正在逐张删除" :loading="isBatchDeleteSubmitting" @confirm="submitBatchDelete" />
    <ImageAssetUploadDialog v-model="isUploadOpen" :can-upload="canUpload" @uploaded="handleImageUploaded" />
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
.page-actions {
  display: flex;
  align-items: center;
}

.page-header {
  justify-content: space-between;
  gap: var(--space-3);
}

.page-actions {
  min-width: 0;
  gap: var(--space-2);
  flex: 0 0 auto;
}

.page-actions> :deep(.app-button) {
  flex: 0 0 auto;
  white-space: nowrap;
}

.batch-mode-button {
  width: 112px;
  transition: width 180ms ease, color 180ms ease, border-color 180ms ease, background-color 180ms ease,
    box-shadow 180ms ease, transform 180ms ease;
}

.batch-mode-button.is-selection-mode {
  width: 140px;
}

.format-filter {
  width: 150px;
}

.uploader-filter {
  width: 250px;
}

.asset-data-panel {
  display: flex;
  min-width: 0;
  min-height: 0;
  overflow: hidden;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-card);
  background: var(--color-surface);
  flex: 1 1 auto;
  flex-direction: column;
}

.asset-data-body {
  min-width: 0;
  padding: var(--space-3);
  flex: 1 1 auto;
}

.asset-gallery {
  display: grid;
  gap: var(--space-3);
}

.asset-grid {
  display: grid;
  width: 100%;
  align-content: start;
  gap: var(--space-2);
  grid-template-columns: repeat(auto-fill, minmax(144px, 1fr));
}

.asset-card {
  position: relative;
  display: grid;
  width: 100%;
  aspect-ratio: 1;
  min-width: 0;
  padding: 0;
  overflow: hidden;
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-card);
  background: color-mix(in srgb, var(--color-surface-muted) 66%, var(--color-surface));
  box-shadow: none;
  cursor: pointer;
  font: inherit;
  place-items: center;
  transition: border-color 180ms ease, background-color 180ms ease, box-shadow 180ms ease;
}

.asset-card:hover {
  border-color: var(--color-hover-border);
  background: var(--color-hover-background);
  box-shadow: 0 8px 20px color-mix(in srgb, var(--color-heading) 7%, transparent);
}

.asset-card:focus-visible {
  outline: none;
  border-color: var(--color-primary);
  box-shadow: var(--shadow-focus);
}

.asset-card.is-selected {
  border-color: var(--color-primary);
  box-shadow: inset 0 0 0 2px var(--color-primary);
}

.selection-indicator {
  position: absolute;
  z-index: 2;
  top: var(--space-2);
  right: var(--space-2);
  display: grid;
  width: 24px;
  height: 24px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-round);
  color: var(--color-text-muted);
  background: color-mix(in srgb, var(--color-surface) 96%, transparent);
  box-shadow: 0 3px 9px color-mix(in srgb, var(--color-heading) 7%, transparent);
  font-size: 12px;
  place-items: center;
}

.asset-card.is-selected .selection-indicator {
  border-color: var(--color-primary);
  color: #fff;
  background: var(--color-primary);
}

.asset-card img {
  position: relative;
  z-index: 1;
  display: block;
  width: 100%;
  height: 100%;
  object-fit: contain;
  opacity: 0;
  transition: opacity 180ms ease;
}

.asset-card img.is-loaded {
  opacity: 1;
}

.image-skeleton {
  position: absolute;
  inset: 0;
  background: linear-gradient(100deg,
      var(--color-surface-muted) 30%,
      var(--color-surface) 50%,
      var(--color-surface-muted) 70%);
  background-size: 220% 100%;
  animation: image-skeleton 1.4s ease infinite;
}

@keyframes image-skeleton {
  to {
    background-position: -220% 0;
  }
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

.asset-load-more,
.load-more-status,
.desktop-batch-actions,
.mobile-batch-actions {
  display: flex;
  align-items: center;
}

.asset-load-more {
  min-height: 52px;
  justify-content: center;
  padding: var(--space-2);
  color: var(--color-text-muted);
  font-size: var(--font-size-secondary);
}

.load-more-status {
  justify-content: center;
  gap: var(--space-2);
  text-align: center;
}

.load-more-status.is-complete {
  color: var(--color-text-secondary);
}

.load-more-spinner {
  animation: load-more-spin 800ms linear infinite;
}

@keyframes load-more-spin {
  to {
    transform: rotate(360deg);
  }
}

.desktop-batch-actions,
.mobile-batch-actions {
  gap: var(--space-2);
}

.mobile-batch-actions {
  display: none;
}

@media (max-width: 1480px) {
  .page-header {
    align-items: stretch;
    flex-direction: column;
  }

  .page-actions {
    justify-content: flex-end;
  }
}

@media (max-width: 820px) {
  .page-actions {
    display: grid;
    align-items: stretch;
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .page-actions,
  .asset-search {
    width: 100%;
  }

  .asset-search {
    grid-column: 1 / -1;
  }

  .page-actions > :deep(.app-button) {
    width: 100%;
  }

  .batch-mode-button,
  .batch-mode-button.is-selection-mode {
    width: 100%;
  }

  .format-filter,
  .uploader-filter {
    width: 100%;
  }

  .asset-grid {
    grid-template-columns: repeat(auto-fill, minmax(140px, 1fr));
  }
}

@media (max-width: 640px) {
  .asset-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .asset-data-body {
    padding: var(--space-2);
  }

  .asset-grid {
    gap: var(--space-2);
  }

  .desktop-batch-actions {
    display: none;
  }

  .mobile-batch-actions {
    display: flex;
    gap: var(--space-1);
  }
}

@media (prefers-reduced-motion: reduce) {
  .asset-card {
    transition-duration: 0.01ms !important;
  }

  .asset-card img {
    transition-duration: 0.01ms !important;
  }

  .image-skeleton {
    animation: none;
  }

  .load-more-spinner {
    animation-duration: 0.01ms;
  }
}
</style>
