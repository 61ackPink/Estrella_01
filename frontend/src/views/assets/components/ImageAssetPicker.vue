<script setup lang="ts">
// 这个组件负责：从公共图片资源中搜索、筛选并滚动加载可选择图片

import { computed, onMounted, onUnmounted, ref, watch } from 'vue'

import { getApiErrorMessage } from '@/api/error'
import AppButton from '@/components/actions/AppButton.vue'
import AppDataState from '@/components/data-display/AppDataState.vue'
import AppSearchInput from '@/components/forms/AppSearchInput.vue'
import AppSelect from '@/components/forms/AppSelect.vue'
import { getImageAssetList } from '@/modules/assets/api'
import { getImageThumbnailUrl } from '@/modules/assets/image'
import type { ImageAsset, ImageAssetFormat } from '@/modules/assets/types'

const props = withDefaults(defineProps<{
  selectedIds?: number[]
  disabled?: boolean
}>(), {
  selectedIds: () => [],
  disabled: false,
})

const emit = defineEmits<{
  toggle: [image: ImageAsset]
}>()

const images = ref<ImageAsset[]>([])
const keyword = ref('')
const imageFormat = ref<ImageAssetFormat | ''>('')
const loadedPage = ref(0)
const totalPages = ref(1)
const totalCount = ref(0)
const isLoading = ref(true)
const isLoadingMore = ref(false)
const loadError = ref('')
const loadMoreError = ref('')
const loadMoreTrigger = ref<HTMLElement | null>(null)
const renderedImageCount = ref(0)
const loadedImageIds = ref(new Set<number>())
const failedImageIds = ref(new Set<number>())
const batchSize = 24
const renderBatchSize = 8
const initialLoadDelay = 180
const renderBatchDelay = 70
let latestRequestId = 0
let searchTimer: ReturnType<typeof setTimeout> | null = null
let initialLoadTimer: ReturnType<typeof setTimeout> | null = null
let renderTimer: ReturnType<typeof setTimeout> | null = null
let loadMoreObserver: IntersectionObserver | null = null

const formatOptions = [
  { label: '全部格式', value: '' },
  { label: 'JPEG', value: 'jpeg' },
  { label: 'PNG', value: 'png' },
  { label: 'WebP', value: 'webp' },
]

const selectedIdSet = computed(() => new Set(props.selectedIds))
const visibleImages = computed(() => images.value.slice(0, renderedImageCount.value))
const isRenderingImages = computed(() => renderedImageCount.value < images.value.length)
const hasMore = computed(() => (
  loadedPage.value < totalPages.value && images.value.length < totalCount.value
))

function clearRenderTimer() {
  if (!renderTimer) return
  clearTimeout(renderTimer)
  renderTimer = null
}

function markImageLoaded(imageId: number) {
  loadedImageIds.value = new Set(loadedImageIds.value).add(imageId)
}

function markImageFailed(imageId: number) {
  failedImageIds.value = new Set(failedImageIds.value).add(imageId)
}

function scheduleNextRenderBatch() {
  clearRenderTimer()
  if (!isRenderingImages.value) return

  renderTimer = setTimeout(() => {
    renderedImageCount.value = Math.min(
      renderedImageCount.value + renderBatchSize,
      images.value.length,
    )
    scheduleNextRenderBatch()
  }, renderBatchDelay)
}

function startStagedRender(previousImageCount = 0) {
  clearRenderTimer()
  renderedImageCount.value = Math.min(
    Math.max(renderedImageCount.value, previousImageCount) + renderBatchSize,
    images.value.length,
  )
  scheduleNextRenderBatch()
}

async function loadImages(options: { append?: boolean } = {}) {
  const append = options.append === true
  if (append && (
    isLoading.value
    || isLoadingMore.value
    || isRenderingImages.value
    || !hasMore.value
  )) return

  const requestId = ++latestRequestId
  const targetPage = append ? loadedPage.value + 1 : 1
  const previousImageCount = append ? images.value.length : 0

  if (append) {
    isLoadingMore.value = true
    loadMoreError.value = ''
  } else {
    isLoadingMore.value = false
    isLoading.value = true
    loadError.value = ''
    loadMoreError.value = ''
    images.value = []
    renderedImageCount.value = 0
    loadedImageIds.value = new Set()
    failedImageIds.value = new Set()
    clearRenderTimer()
    loadedPage.value = 0
  }

  try {
    const result = await getImageAssetList({
      keyword: keyword.value.trim() || undefined,
      image_format: imageFormat.value || undefined,
      page: targetPage,
      page_size: batchSize,
    })
    if (requestId !== latestRequestId) return

    if (append) {
      const existingIds = new Set(images.value.map((image) => image.id))
      images.value = [
        ...images.value,
        ...result.data.results.filter((image) => !existingIds.has(image.id)),
      ]
    } else {
      images.value = result.data.results
    }

    loadedPage.value = result.data.page
    totalPages.value = Math.max(result.data.total_pages, 1)
    totalCount.value = result.data.count
    startStagedRender(previousImageCount)
  } catch (error) {
    if (requestId !== latestRequestId) return
    if (append) loadMoreError.value = getApiErrorMessage(error)
    else loadError.value = getApiErrorMessage(error)
  } finally {
    if (requestId === latestRequestId) {
      isLoading.value = false
      isLoadingMore.value = false
    }
  }
}

function resetAndLoad() {
  if (initialLoadTimer) {
    clearTimeout(initialLoadTimer)
    initialLoadTimer = null
  }
  void loadImages()
}

function scheduleSearch() {
  if (initialLoadTimer) {
    clearTimeout(initialLoadTimer)
    initialLoadTimer = null
  }
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(resetAndLoad, 220)
}

function submitSearch() {
  if (searchTimer) clearTimeout(searchTimer)
  resetAndLoad()
}

function loadMore() {
  void loadImages({ append: true })
}

watch(keyword, scheduleSearch)
watch(loadMoreTrigger, (currentTrigger, previousTrigger) => {
  if (previousTrigger) loadMoreObserver?.unobserve(previousTrigger)
  if (currentTrigger) loadMoreObserver?.observe(currentTrigger)
})

onMounted(() => {
  loadMoreObserver = new IntersectionObserver(
    (entries) => {
      if (entries.some((entry) => entry.isIntersecting)) loadMore()
    },
    { rootMargin: '240px 0px' },
  )
  if (loadMoreTrigger.value) loadMoreObserver.observe(loadMoreTrigger.value)
  initialLoadTimer = setTimeout(() => {
    initialLoadTimer = null
    void loadImages()
  }, initialLoadDelay)
})

onUnmounted(() => {
  if (searchTimer) clearTimeout(searchTimer)
  if (initialLoadTimer) clearTimeout(initialLoadTimer)
  clearRenderTimer()
  loadMoreObserver?.disconnect()
  latestRequestId += 1
})
</script>

<template>
  <section class="image-asset-picker" aria-labelledby="available-image-assets">
    <div class="picker-heading">
      <div>
        <h3 id="available-image-assets">公共图片资源</h3>
        <p>这里只选择已有资源，不会删除图片文件。</p>
      </div>
      <span>共 {{ totalCount }} 张</span>
    </div>

    <div class="picker-tools">
      <AppSearchInput v-model="keyword" class="image-picker-search" placeholder="搜索原始文件名"
        aria-label="搜索公共图片资源" @search="submitSearch" />
      <AppSelect v-model="imageFormat" class="image-format-filter" :options="formatOptions" aria-label="筛选图片格式"
        @change="resetAndLoad" />
    </div>

    <div v-if="isLoading" class="asset-grid is-loading" role="status" aria-label="正在加载图片资源">
      <span v-for="index in 16" :key="index" class="asset-skeleton-card" aria-hidden="true"></span>
    </div>
    <AppDataState v-else-if="loadError" title="图片资源加载失败" :description="loadError"
      icon="bi bi-exclamation-circle" variant="error" action-text="重新加载" compact embedded @action="resetAndLoad" />
    <AppDataState v-else-if="!images.length" title="没有可显示的图片资源"
      :description="keyword || imageFormat ? '可以调整文件名或格式筛选。' : '请先到图片资源页面上传图片。'"
      icon="bi bi-images" compact embedded />
    <div v-else class="picker-results">
      <div class="asset-grid">
        <button v-for="image in visibleImages" :key="image.id" type="button" class="asset-card"
          :class="{ 'is-selected': selectedIdSet.has(image.id) }" :aria-pressed="selectedIdSet.has(image.id)"
          :aria-label="`${selectedIdSet.has(image.id) ? '取消选择' : '选择'}图片：${image.original_filename}`"
          :disabled="disabled" @click="emit('toggle', image)">
          <span v-if="!loadedImageIds.has(image.id) && !failedImageIds.has(image.id)" class="image-skeleton"
            aria-hidden="true"></span>
          <img v-if="!failedImageIds.has(image.id)" :src="getImageThumbnailUrl(image)" :alt="image.original_filename"
            :class="{ 'is-loaded': loadedImageIds.has(image.id) }" loading="lazy" decoding="async"
            fetchpriority="low" @load="markImageLoaded(image.id)" @error="markImageFailed(image.id)" />
          <span v-else class="image-fallback" role="img" :aria-label="`${image.original_filename} 加载失败`">
            <i class="bi bi-image" aria-hidden="true"></i>
          </span>
          <span class="selection-indicator" aria-hidden="true">
            <i :class="selectedIdSet.has(image.id) ? 'bi bi-check-lg' : 'bi bi-plus-lg'"></i>
          </span>
        </button>
      </div>

      <div ref="loadMoreTrigger" class="load-more-state" aria-live="polite">
        <span v-if="isRenderingImages"><i class="bi bi-arrow-repeat is-spinning" aria-hidden="true"></i>正在展示图片</span>
        <span v-else-if="isLoadingMore"><i class="bi bi-arrow-repeat is-spinning" aria-hidden="true"></i>正在加载更多图片</span>
        <AppButton v-else-if="loadMoreError" variant="secondary" @click="loadMore">加载失败，重新加载</AppButton>
        <span v-else-if="hasMore"><i class="bi bi-arrow-down" aria-hidden="true"></i>继续向下滚动加载更多</span>
        <span v-else><i class="bi bi-check-circle" aria-hidden="true"></i>已加载全部 {{ totalCount }} 张图片</span>
      </div>
    </div>
  </section>
</template>

<style scoped>
.image-asset-picker,
.picker-results {
  display: grid;
  gap: var(--space-3);
}

.image-asset-picker {
  padding-top: var(--space-5);
  border-top: 1px solid var(--color-divider);
}

.picker-heading,
.picker-tools,
.load-more-state,
.load-more-state > span {
  display: flex;
  align-items: center;
}

.picker-heading {
  min-width: 0;
  justify-content: space-between;
  gap: var(--space-3);
}

.picker-heading h3,
.picker-heading p {
  margin: 0;
}

.picker-heading h3 {
  color: var(--color-heading);
  font-size: var(--font-size-body);
}

.picker-heading p,
.picker-heading > span {
  color: var(--color-text-muted);
  font-size: var(--font-size-secondary);
}

.picker-tools {
  gap: var(--space-2);
}

.image-picker-search {
  min-width: 0;
  flex: 1 1 auto;
}

.image-format-filter {
  width: 160px;
  flex: 0 0 auto;
}

.asset-grid {
  display: grid;
  gap: var(--space-2);
  grid-template-columns: repeat(auto-fill, minmax(112px, 1fr));
}

.asset-card {
  position: relative;
  display: grid;
  min-width: 0;
  aspect-ratio: 1;
  overflow: hidden;
  padding: 0;
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-card);
  color: var(--color-text);
  background: var(--color-surface);
  cursor: pointer;
  font: inherit;
  text-align: left;
  contain: layout paint style;
  content-visibility: auto;
  contain-intrinsic-size: 112px 112px;
}

.asset-skeleton-card {
  display: block;
  min-width: 0;
  aspect-ratio: 1;
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-card);
  background: linear-gradient(100deg,
      var(--color-surface-muted) 30%,
      var(--color-surface) 50%,
      var(--color-surface-muted) 70%);
  background-size: 220% 100%;
  animation: image-picker-skeleton 1.4s ease infinite;
}

.asset-card:hover:not(:disabled),
.asset-card:focus-visible,
.asset-card.is-selected {
  outline: none;
  border-color: var(--color-primary);
  box-shadow: var(--shadow-card);
}

.asset-card.is-selected {
  box-shadow: inset 0 0 0 2px var(--color-primary);
}

.asset-card img {
  position: relative;
  z-index: 1;
  display: block;
  width: 100%;
  height: 100%;
  aspect-ratio: 1;
  object-fit: contain;
  background: var(--color-surface-muted);
  opacity: 0;
  transition: opacity 120ms ease;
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
  animation: image-picker-skeleton 1.4s ease infinite;
}

.image-fallback {
  display: grid;
  width: 100%;
  height: 100%;
  color: var(--color-text-muted);
  background: var(--color-surface-muted);
  place-items: center;
}

.selection-indicator {
  position: absolute;
  z-index: 2;
  top: var(--space-2);
  right: var(--space-2);
  display: grid;
  width: 28px;
  height: 28px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-round);
  color: var(--color-primary);
  background: var(--color-surface);
  box-shadow: var(--shadow-card);
  place-items: center;
}

.asset-card.is-selected .selection-indicator {
  border-color: var(--color-primary);
  color: #fff;
  background: var(--color-primary);
}

.load-more-state {
  min-height: 48px;
  justify-content: center;
  color: var(--color-text-muted);
  font-size: var(--font-size-secondary);
}

.load-more-state > span {
  justify-content: center;
  gap: var(--space-2);
}

.is-spinning {
  animation: image-picker-spin 800ms linear infinite;
}

@keyframes image-picker-spin {
  to {
    transform: rotate(360deg);
  }
}

@keyframes image-picker-skeleton {
  to {
    background-position: -220% 0;
  }
}

@media (max-width: 640px) {
  .picker-heading,
  .picker-tools {
    align-items: stretch;
    flex-direction: column;
  }

  .image-format-filter {
    width: 100%;
  }

  .asset-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (prefers-reduced-motion: reduce) {
  .asset-card img {
    transition-duration: .01ms !important;
  }

  .asset-skeleton-card,
  .image-skeleton {
    animation: none;
  }

  .is-spinning {
    animation-duration: 0.01ms;
  }
}
</style>
