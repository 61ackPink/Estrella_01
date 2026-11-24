<script setup lang="ts">
// 这个页面负责：查询商品主档，并组合关键词、SKU、状态、分类和标签筛选

import {
  computed,
  onMounted,
  onUnmounted,
  reactive,
  ref,
  watch,
} from 'vue'
import type { Ref } from 'vue'

import { getApiErrorMessage } from '@/api/error'
import AppButton from '@/components/actions/AppButton.vue'
import AppRefreshButton from '@/components/actions/AppRefreshButton.vue'
import AppDataState from '@/components/data-display/AppDataState.vue'
import AppPagination from '@/components/data-display/AppPagination.vue'
import AppStatGroup from '@/components/data-display/AppStatGroup.vue'
import AppStatusBadge from '@/components/data-display/AppStatusBadge.vue'
import AppSearchInput from '@/components/forms/AppSearchInput.vue'
import AppFilterField from '@/components/forms/AppFilterField.vue'
import AppSelect from '@/components/forms/AppSelect.vue'
import AppResponsiveFilterBar from '@/components/layout/AppResponsiveFilterBar.vue'
import AppTabs from '@/components/navigation/AppTabs.vue'
import { useMessage } from '@/composables/useMessage'
import { getImageThumbnailUrl } from '@/modules/assets/image'
import {
  getProductCategoryList,
  getProductList,
  getProductTagList,
} from '@/modules/products/api'
import type {
  ProductDetail,
  ProductListItem,
  ProductListParams,
  ProductStatus,
  ProductTaxonomyListData,
  ProductTaxonomyListParams,
  ProductTaxonomyOptionItem,
} from '@/modules/products/types'
import { usePermissionStore } from '@/stores/permission'
import type { ApiResponse } from '@/types/api'
import ProductDetailDialog from '@/views/products/components/ProductDetailDialog.vue'
import ProductFormDialog from '@/views/products/components/ProductFormDialog.vue'

type TaxonomyLoader = (
  params: ProductTaxonomyListParams,
) => Promise<ApiResponse<ProductTaxonomyListData<ProductTaxonomyOptionItem>>>

const products = ref<ProductListItem[]>([])
const isLoading = ref(false)
const isUpdating = ref(false)
const hasLoaded = ref(false)
const errorMessage = ref('')
const contentVersion = ref(0)
const failedImageIds = ref(new Set<number>())
const message = useMessage()
const permissionStore = usePermissionStore()
const canCreate = computed(() => permissionStore.hasPermission('products.create'))
const isDetailOpen = ref(false)
const selectedProductId = ref<number | null>(null)
const isFormOpen = ref(false)
const formMode = ref<'create' | 'edit'>('create')
const formProduct = ref<ProductDetail | null>(null)

const filters = reactive({
  keyword: '',
  status: '' as ProductStatus | '',
  categoryId: '',
  tagId: '',
  page: 1,
  pageSize: 20,
})

const pagination = reactive({
  count: 0,
  totalPages: 1,
})

const stats = reactive({
  total: 0,
  draft: 0,
  active: 0,
  disabled: 0,
})

const statusTabs: Array<{ label: string; value: ProductStatus | '' }> = [
  { label: '全部商品', value: '' },
  { label: '草稿', value: 'draft' },
  { label: '正常', value: 'active' },
  { label: '停用', value: 'disabled' },
]

const pageSizeOptions = [12, 20, 40].map((value) => ({
  label: `每页 ${value} 件`,
  value: String(value),
}))

const hasActiveFilters = computed(() => Boolean(
  filters.keyword.trim()
  || filters.status
  || filters.categoryId
  || filters.tagId,
))

const activeSecondaryFilterCount = computed(() => [
  filters.categoryId,
  filters.tagId,
].filter(Boolean).length)

const hasSecondaryFilters = computed(() => activeSecondaryFilterCount.value > 0)

const statItems = computed(() => [
  { label: '商品总数', value: stats.total, icon: 'bi bi-box-seam' },
  { label: '草稿', value: stats.draft, icon: 'bi bi-pencil-square', variant: 'warning' as const },
  { label: '正常商品', value: stats.active, icon: 'bi bi-check-circle', variant: 'success' as const },
  { label: '已停用', value: stats.disabled, icon: 'bi bi-pause-circle', variant: 'neutral' as const },
])

let latestListRequestId = 0
let latestStatsRequestId = 0
let searchTimer: ReturnType<typeof setTimeout> | null = null

// ============ 商品列表查询 ============
function getPositiveInteger(value: string) {
  const parsedValue = Number(value)
  return Number.isInteger(parsedValue) && parsedValue > 0
    ? parsedValue
    : undefined
}

function getListParams(): ProductListParams {
  return {
    keyword: filters.keyword.trim() || undefined,
    status: filters.status || undefined,
    category_id: getPositiveInteger(filters.categoryId),
    tag_id: getPositiveInteger(filters.tagId),
    page: filters.page,
    page_size: filters.pageSize,
  }
}

async function loadProducts() {
  const requestId = ++latestListRequestId
  const firstLoad = !hasLoaded.value

  if (firstLoad) isLoading.value = true
  else isUpdating.value = true

  errorMessage.value = ''

  try {
    const result = await getProductList(getListParams())
    if (requestId !== latestListRequestId) return

    products.value = result.data.results
    filters.page = result.data.page
    pagination.count = result.data.count
    pagination.totalPages = Math.max(result.data.total_pages, 1)
    failedImageIds.value = new Set()

    if (!firstLoad) contentVersion.value += 1
  } catch (error) {
    if (requestId !== latestListRequestId) return

    const currentError = getApiErrorMessage(error)

    if (firstLoad || !products.value.length) {
      products.value = []
      errorMessage.value = currentError
    } else {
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

async function loadStats() {
  const requestId = ++latestStatsRequestId
  try {
    const [all, draft, active, disabled] = await Promise.all([
      getProductList({ page: 1, page_size: 1 }),
      getProductList({ status: 'draft', page: 1, page_size: 1 }),
      getProductList({ status: 'active', page: 1, page_size: 1 }),
      getProductList({ status: 'disabled', page: 1, page_size: 1 }),
    ])
    if (requestId !== latestStatsRequestId) return

    stats.total = all.data.count
    stats.draft = draft.data.count
    stats.active = active.data.count
    stats.disabled = disabled.data.count
  } catch {
    // 统计失败不阻塞商品列表。
  }
}

function resetAndLoad() {
  filters.page = 1
  void loadProducts()
}

function submitSearch() {
  if (searchTimer) clearTimeout(searchTimer)
  resetAndLoad()
}

function scheduleSearch() {
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(resetAndLoad, 220)
}

function changeStatus(value: string) {
  filters.status = value as ProductStatus | ''
  resetAndLoad()
}

function changePageSize(value: string) {
  filters.pageSize = Number(value)
  resetAndLoad()
}

function changePage(page: number) {
  if (
    page < 1
    || page > pagination.totalPages
    || page === filters.page
    || isLoading.value
    || isUpdating.value
  ) {
    return
  }

  filters.page = page
  void loadProducts()
}

async function refreshData() {
  if (isLoading.value || isUpdating.value) return
  await Promise.all([loadProducts(), loadStats()])
}

function clearSecondaryFilters() {
  filters.categoryId = ''
  filters.tagId = ''
  filters.page = 1

  if (searchTimer) clearTimeout(searchTimer)
  void loadProducts()
}

watch(() => filters.keyword, scheduleSearch)

// ============ 分类和标签远程筛选选项 ============
function createTaxonomyFilter(
  loader: TaxonomyLoader,
  selectedValue: Ref<string>,
  allLabel: string,
) {
  const searchValue = ref('')
  const optionMap = ref(new Map<number, ProductTaxonomyOptionItem>())
  const page = ref(0)
  const totalPages = ref(1)
  const loading = ref(false)
  const hasLoadedOptions = ref(false)
  let latestRequestId = 0
  let searchOptionTimer: ReturnType<typeof setTimeout> | null = null

  const options = computed(() => [
    { label: allLabel, value: '' },
    ...Array.from(optionMap.value.values()).map((item) => ({
      label: item.is_active ? item.name : `${item.name}（已停用）`,
      value: String(item.id),
      unavailable: !item.is_active,
    })),
  ])

  const hasMore = computed(() => page.value < totalPages.value)

  async function loadOptions(reset = false) {
    if (loading.value || (!reset && !hasMore.value)) return

    const requestId = ++latestRequestId
    const nextPage = reset ? 1 : page.value + 1
    loading.value = true

    try {
      const result = await loader({
        keyword: searchValue.value.trim() || undefined,
        page: nextPage,
        page_size: 50,
      })
      if (requestId !== latestRequestId) return

      const nextOptions = reset
        ? new Map<number, ProductTaxonomyOptionItem>()
        : new Map(optionMap.value)
      const selectedId = getPositiveInteger(selectedValue.value)
      const selectedOption = selectedId
        ? optionMap.value.get(selectedId)
        : undefined

      if (selectedOption) nextOptions.set(selectedOption.id, selectedOption)
      result.data.results.forEach((item) => nextOptions.set(item.id, item))

      optionMap.value = nextOptions
      page.value = result.data.page
      totalPages.value = Math.max(result.data.total_pages, 1)
      hasLoadedOptions.value = true
    } catch (error) {
      message.error(getApiErrorMessage(error))
    } finally {
      if (requestId === latestRequestId) loading.value = false
    }
  }

  function open() {
    if (!hasLoadedOptions.value) void loadOptions(true)
  }

  function search(value: string) {
    searchValue.value = value
    if (searchOptionTimer) clearTimeout(searchOptionTimer)
    searchOptionTimer = setTimeout(() => void loadOptions(true), 180)
  }

  function dispose() {
    latestRequestId += 1
    if (searchOptionTimer) clearTimeout(searchOptionTimer)
  }

  return {
    searchValue,
    options,
    loading,
    hasMore,
    open,
    search,
    loadMore: () => void loadOptions(false),
    dispose,
  }
}

const categoryValue = computed({
  get: () => filters.categoryId,
  set: (value: string) => { filters.categoryId = value },
})
const tagValue = computed({
  get: () => filters.tagId,
  set: (value: string) => { filters.tagId = value },
})

const categoryFilter = createTaxonomyFilter(
  getProductCategoryList,
  categoryValue,
  '全部分类',
)
const tagFilter = createTaxonomyFilter(
  getProductTagList,
  tagValue,
  '全部标签',
)

// ============ 展示辅助 ============
function getStatusVariant(status: ProductStatus) {
  if (status === 'active') return 'success'
  if (status === 'draft') return 'warning'
  return 'neutral'
}

function formatDateTime(value: string) {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value

  return new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(date)
}

function markImageFailed(productId: number) {
  failedImageIds.value = new Set(failedImageIds.value).add(productId)
}

function openProductDetail(product: ProductListItem) {
  selectedProductId.value = product.id
  isDetailOpen.value = true
}

function handleProductNotFound() {
  message.error('商品不存在或已被删除')
  selectedProductId.value = null
  void Promise.all([loadProducts(), loadStats()])
}

function openCreateForm() {
  formMode.value = 'create'
  formProduct.value = null
  isFormOpen.value = true
}

function openEditForm(product: ProductDetail) {
  isDetailOpen.value = false
  formMode.value = 'edit'
  formProduct.value = product
  isFormOpen.value = true
}

function handleProductSaved(product: ProductDetail) {
  formProduct.value = null
  selectedProductId.value = product.id
  isDetailOpen.value = true
  void Promise.all([loadProducts(), loadStats()])
}

function handleProductImagesSaved() {
  void loadProducts()
}

function handleProductStatusUpdated() {
  void Promise.all([loadProducts(), loadStats()])
}

function handleProductDeleted() {
  selectedProductId.value = null
  if (products.value.length === 1 && filters.page > 1) filters.page -= 1
  void Promise.all([loadProducts(), loadStats()])
}

function handleFormProductNotFound() {
  formProduct.value = null
  message.error('商品不存在或已被删除')
  void Promise.all([loadProducts(), loadStats()])
}

onMounted(() => {
  void Promise.all([loadProducts(), loadStats()])
})

onUnmounted(() => {
  if (searchTimer) clearTimeout(searchTimer)
  latestListRequestId += 1
  latestStatsRequestId += 1
  categoryFilter.dispose()
  tagFilter.dispose()
})
</script>

<template>
  <section class="product-page">
    <header class="page-header">
      <AppStatGroup :items="statItems" aria-label="商品统计" />
      <div class="header-actions">
        <AppSearchInput
          v-model="filters.keyword"
          placeholder="搜索 SKU 或商品名称"
          aria-label="搜索商品 SKU 或名称"
          @search="submitSearch"
        />
        <AppButton v-if="canCreate" class="create-button" @click="openCreateForm">
          <template #icon><i class="bi bi-plus-lg" aria-hidden="true"></i></template>
          新建商品
        </AppButton>
      </div>
    </header>

    <AppResponsiveFilterBar
      :active-filter-count="activeSecondaryFilterCount"
      mobile-filter-label="商品筛选"
      :can-reset="hasSecondaryFilters"
      @reset="clearSecondaryFilters"
    >
      <template #primary>
        <AppTabs
          :model-value="filters.status"
          :options="statusTabs"
          aria-label="筛选商品状态"
          @update:model-value="changeStatus"
        />
      </template>

      <template #filters>
        <AppFilterField label="商品分类">
          <AppSelect
            v-model="filters.categoryId"
            class="taxonomy-filter"
            :options="categoryFilter.options.value"
            remote
            v-model:search-value="categoryFilter.searchValue.value"
            search-placeholder="搜索商品分类"
            :loading="categoryFilter.loading.value"
            :has-more="categoryFilter.hasMore.value"
            empty-text="没有匹配的分类"
            aria-label="筛选商品分类"
            @open="categoryFilter.open"
            @search="categoryFilter.search"
            @load-more="categoryFilter.loadMore"
            @change="resetAndLoad"
          />
        </AppFilterField>
        <AppFilterField label="商品标签">
          <AppSelect
            v-model="filters.tagId"
            class="taxonomy-filter"
            :options="tagFilter.options.value"
            remote
            v-model:search-value="tagFilter.searchValue.value"
            search-placeholder="搜索商品标签"
            :loading="tagFilter.loading.value"
            :has-more="tagFilter.hasMore.value"
            empty-text="没有匹配的标签"
            aria-label="筛选商品标签"
            @open="tagFilter.open"
            @search="tagFilter.search"
            @load-more="tagFilter.loadMore"
            @change="resetAndLoad"
          />
        </AppFilterField>

        <AppButton
          v-if="hasSecondaryFilters"
          data-desktop-filter-only
          variant="secondary"
          :disabled="isLoading || isUpdating"
          @click="clearSecondaryFilters"
        >
          <template #icon><i class="bi bi-x-circle" aria-hidden="true"></i></template>
          清除筛选
        </AppButton>
        <AppSelect
          data-desktop-filter-only
          :model-value="String(filters.pageSize)"
          class="page-size-filter"
          :options="pageSizeOptions"
          aria-label="选择每页商品数量"
          @update:model-value="changePageSize"
        />
      </template>

      <template #tools>
        <AppRefreshButton
          label="刷新商品列表"
          :disabled="isLoading"
          :loading="isUpdating"
          @refresh="refreshData"
        />
      </template>
    </AppResponsiveFilterBar>

    <section class="product-content" aria-label="商品列表" :aria-busy="isLoading || isUpdating">
        <Transition name="app-fade-slide" mode="out-in">
          <AppDataState
            v-if="isLoading"
            key="loading"
            title="正在加载商品"
            description="正在获取最新商品主档和关系摘要。"
            icon="bi bi-arrow-repeat"
            variant="loading"
          />
          <AppDataState
            v-else-if="errorMessage && !products.length"
            key="error"
            title="商品列表加载失败"
            :description="errorMessage"
            icon="bi bi-exclamation-circle"
            variant="error"
            action-text="重新加载"
            @action="loadProducts"
          />
          <AppDataState
            v-else-if="!products.length"
            :key="`empty-${contentVersion}`"
            :title="hasActiveFilters ? '没有符合条件的商品' : '还没有商品'"
            :description="hasActiveFilters
              ? '可以调整关键词、状态、分类或标签筛选。'
              : '创建商品后会在这里显示。'"
            icon="bi bi-box-seam"
          />
          <div v-else :key="`list-${contentVersion}`" class="product-list">
            <button
              v-for="product in products"
              :key="product.id"
              type="button"
              class="product-card"
              :aria-label="`查看商品详情：${product.name_zh || product.sku || product.id}`"
              @click="openProductDetail(product)"
            >
              <div class="product-image">
                <img
                  v-if="product.primary_image && !failedImageIds.has(product.id)"
                  :src="getImageThumbnailUrl(product.primary_image)"
                  :alt="product.primary_image.original_filename || product.name_zh || product.sku || '商品主图'"
                  loading="lazy"
                  decoding="async"
                  fetchpriority="low"
                  @error="markImageFailed(product.id)"
                />
                <span v-else aria-hidden="true"><i class="bi bi-image"></i></span>
              </div>

              <div class="product-identity">
                <div class="product-title-line">
                  <h2>{{ product.name_zh || '未填写中文名称' }}</h2>
                  <AppStatusBadge :variant="getStatusVariant(product.status)" compact>
                    {{ product.status_label }}
                  </AppStatusBadge>
                </div>
                <p v-if="product.name_en">{{ product.name_en }}</p>
                <code>{{ product.sku || '暂无 SKU' }}</code>
              </div>

              <dl class="product-facts">
                <div>
                  <dt>主分类</dt>
                  <dd>{{ product.primary_category?.name || '暂无分类' }}</dd>
                </div>
                <div>
                  <dt>更新时间</dt>
                  <dd>{{ formatDateTime(product.updated_at) }}</dd>
                </div>
              </dl>

              <div class="product-tags" aria-label="商品标签">
                <span v-for="tag in product.tags.slice(0, 3)" :key="tag.id">{{ tag.name }}</span>
                <span v-if="product.tags.length > 3">+{{ product.tags.length - 3 }}</span>
                <small v-if="!product.tags.length">暂无标签</small>
              </div>
            </button>
          </div>
        </Transition>
    </section>

    <AppPagination
      :current-page="filters.page"
      :total-pages="pagination.totalPages"
      :total-items="pagination.count"
      :page-size="filters.pageSize"
      item-label="件商品"
      :disabled="isLoading || isUpdating"
      aria-label="商品列表分页"
      @change="changePage"
    />

    <ProductDetailDialog
      v-model="isDetailOpen"
      :product-id="selectedProductId"
      @not-found="handleProductNotFound"
      @request-edit="openEditForm"
      @images-saved="handleProductImagesSaved"
      @status-updated="handleProductStatusUpdated"
      @deleted="handleProductDeleted"
    />

    <ProductFormDialog
      v-model="isFormOpen"
      :mode="formMode"
      :product="formProduct"
      @saved="handleProductSaved"
      @not-found="handleFormProductNotFound"
    />
  </section>
</template>

<style scoped>
.product-page {
  display: flex;
  width: 100%;
  min-height: 100%;
  gap: var(--space-4);
  font-family: var(--font-family-base);
  flex-direction: column;
}

.page-header,
.header-actions,
.product-title-line,
.product-tags {
  display: flex;
  align-items: center;
}

.page-header {
  justify-content: space-between;
  gap: var(--space-3);
}

.header-actions,
.product-tags {
  gap: var(--space-2);
}

.header-actions {
  min-width: 0;
  justify-content: flex-end;
}

.header-actions > :deep(.app-search-input) {
  width: min(320px, 100%);
}

.header-actions > .create-button {
  flex: 0 0 auto;
  white-space: nowrap;
}

.taxonomy-filter {
  width: 200px;
}

.page-size-filter {
  width: 150px;
}

.product-content {
  display: block;
  width: 100%;
  min-width: 0;
  min-height: 260px;
  flex: 1 1 auto;
}

.product-list {
  display: grid;
  width: 100%;
  align-content: start;
  gap: var(--space-2);
}

.product-card {
  display: grid;
  min-width: 0;
  align-items: center;
  gap: var(--space-4);
  padding: var(--space-3);
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-card);
  color: var(--color-text);
  background: var(--color-surface);
  cursor: pointer;
  font: inherit;
  grid-template-columns: 72px minmax(190px, 1.2fr) minmax(210px, .9fr) minmax(150px, .8fr);
  text-align: left;
  transition: var(--transition-hover);
}

.product-card:hover,
.product-card:focus-visible {
  border-color: var(--color-hover-border);
  background: var(--color-hover-background);
  box-shadow: inset 3px 0 0 var(--color-primary);
  outline: none;
}

.product-image {
  display: grid;
  width: 72px;
  height: 72px;
  overflow: hidden;
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-control);
  color: var(--color-text-muted);
  background: var(--color-surface-muted);
  place-items: center;
}

.product-image img {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: contain;
}

.product-image i {
  font-size: var(--font-size-section-title);
}

.product-identity,
.product-facts {
  min-width: 0;
}

.product-title-line {
  min-width: 0;
  align-items: flex-start;
  gap: var(--space-2);
}

.product-title-line h2 {
  min-width: 0;
  margin: 0;
  overflow: hidden;
  color: var(--color-heading);
  font-size: var(--font-size-body);
  font-weight: 600;
  line-height: 1.5;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.product-identity p,
.product-identity code {
  display: block;
  margin-top: var(--space-1);
  overflow: hidden;
  color: var(--color-text-muted);
  font-family: var(--font-family-base);
  font-size: var(--font-size-caption);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.product-facts {
  display: grid;
  margin: 0;
  gap: var(--space-2);
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

.product-facts div {
  min-width: 0;
}

.product-facts dt {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

.product-facts dd {
  margin: var(--space-1) 0 0;
  overflow: hidden;
  color: var(--color-text);
  font-size: var(--font-size-secondary);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.product-tags {
  min-width: 0;
  flex-wrap: wrap;
}

.product-tags span {
  max-width: 100%;
  padding: 3px var(--space-2);
  overflow: hidden;
  border-radius: var(--radius-round);
  color: var(--color-info);
  background: var(--color-info-soft);
  font-size: var(--font-size-caption);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.product-tags small {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

@media (max-width: 1380px) {
  .page-header {
    align-items: stretch;
    flex-direction: column;
  }

  .header-actions {
    justify-content: flex-start;
  }
}

@media (max-width: 1180px) {
  .header-actions {
    width: 100%;
  }

  .product-card {
    grid-template-columns: 72px minmax(190px, 1fr) minmax(200px, .9fr);
  }

  .product-tags {
    grid-column: 2 / -1;
  }
}

@media (max-width: 820px) {
  .header-actions {
    align-items: stretch;
  }

  .header-actions > :deep(.app-search-input),
  .taxonomy-filter {
    width: 100%;
  }

  .header-actions {
    flex-direction: row;
  }

  .header-actions > :deep(.app-search-input) {
    flex: 1 1 auto;
  }

  .header-actions > :deep(.app-button) {
    width: auto;
    flex: 0 0 auto;
  }

  .product-card {
    grid-template-columns: 64px minmax(0, 1fr);
  }

  .product-image {
    width: 64px;
    height: 64px;
  }

  .product-facts,
  .product-tags {
    grid-column: 1 / -1;
  }
}

@media (max-width: 640px) {
  .product-card {
    gap: var(--space-3);
    padding: var(--space-3);
  }

  .product-facts {
    grid-template-columns: 1fr;
  }
}

@media (prefers-reduced-motion: reduce) {
  .product-card {
    transition-duration: .01ms !important;
  }
}
</style>
