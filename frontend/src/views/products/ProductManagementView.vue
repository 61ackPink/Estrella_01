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

import {
  getApiErrorCode,
  getApiErrorMessage,
  getApiErrorStatus,
  getApiErrorStringList,
} from '@/api/error'
import AppBatchActionBar from '@/components/actions/AppBatchActionBar.vue'
import AppBatchModeButton from '@/components/actions/AppBatchModeButton.vue'
import AppButton from '@/components/actions/AppButton.vue'
import AppIconButton from '@/components/actions/AppIconButton.vue'
import AppRefreshButton from '@/components/actions/AppRefreshButton.vue'
import AppDataRegion from '@/components/data-display/AppDataRegion.vue'
import AppPagination from '@/components/data-display/AppPagination.vue'
import AppStatGroup from '@/components/data-display/AppStatGroup.vue'
import AppSearchInput from '@/components/forms/AppSearchInput.vue'
import AppFilterField from '@/components/forms/AppFilterField.vue'
import AppSelect from '@/components/forms/AppSelect.vue'
import AppResponsiveFilterBar from '@/components/layout/AppResponsiveFilterBar.vue'
import AppTabs from '@/components/navigation/AppTabs.vue'
import AppViewSwitch from '@/components/navigation/AppViewSwitch.vue'
import AppConfirmModal from '@/components/overlays/AppConfirmModal.vue'
import { useStoredViewMode } from '@/composables/useStoredViewMode'
import { useMessage } from '@/composables/useMessage'
import {
  deleteProduct,
  deleteProductsBatch,
  getProductCategoryList,
  getProductDetail,
  getProductList,
  getProductTagList,
  updateProductStatus,
  updateProductStatusBatch,
  updateProductCategoriesBatch,
  updateProductTagsBatch,
} from '@/modules/products/api'
import type {
  ProductBatchItemResult,
  ProductBatchOperationResult,
  ProductDetail,
  ProductExcelExportFilters,
  ProductExcelExportScope,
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
import ProductBatchRelationDialog from '@/views/products/components/ProductBatchRelationDialog.vue'
import ProductBatchResultDialog from '@/views/products/components/ProductBatchResultDialog.vue'
import ProductAttachmentDialog from '@/views/products/components/ProductAttachmentDialog.vue'
import ProductExcelExportDialog from '@/views/products/components/ProductExcelExportDialog.vue'
import ProductExcelImportDialog from '@/views/products/components/ProductExcelImportDialog.vue'
import ProductFormDialog from '@/views/products/components/ProductFormDialog.vue'
import ProductImageManagementDialog from '@/views/products/components/ProductImageManagementDialog.vue'
import ProductListItemCard from '@/views/products/components/ProductListItemCard.vue'

type TaxonomyLoader = (
  params: ProductTaxonomyListParams,
) => Promise<ApiResponse<ProductTaxonomyListData<ProductTaxonomyOptionItem>>>
type ProductStatusTarget = Exclude<ProductStatus, 'draft'>

const activeRequirementLabels: Record<string, string> = {
  name_zh: '中文名称',
  sku: 'SKU',
  categories: '商品分类',
  images: '商品图片',
}

const products = ref<ProductListItem[]>([])
const isLoading = ref(false)
const isUpdating = ref(false)
const hasLoaded = ref(false)
const errorMessage = ref('')
const contentVersion = ref(0)
const message = useMessage()
const permissionStore = usePermissionStore()
const canCreate = computed(() => permissionStore.hasPermission('products.create'))
const canEdit = computed(() => permissionStore.hasPermission('products.update'))
const canChangeStatus = computed(() => permissionStore.hasPermission('products.change_status'))
const canDelete = computed(() => permissionStore.hasPermission('products.delete'))
const canViewAttachments = computed(() => permissionStore.hasPermission('products.view_attachments'))
const canManageAttachments = computed(() => permissionStore.hasPermission('products.manage_attachments'))
const canImportExcel = computed(() => permissionStore.hasPermission('products.import_excel'))
const canExportExcel = computed(() => permissionStore.hasPermission('products.export_excel'))
const canViewSensitive = computed(() => permissionStore.hasPermission('products.view_sensitive'))
const canOpenAttachments = computed(() => canViewAttachments.value || canManageAttachments.value)
const canBatchManage = computed(() => (
  canEdit.value || canChangeStatus.value || canDelete.value || canExportExcel.value
))
const isDetailOpen = ref(false)
const selectedProductId = ref<number | null>(null)
const isFormOpen = ref(false)
const formMode = ref<'create' | 'edit'>('create')
const formProduct = ref<ProductDetail | null>(null)
const isImageManagerOpen = ref(false)
const imageManagerProduct = ref<ProductDetail | null>(null)
const attachmentManagerProduct = ref<ProductListItem | null>(null)
const isAttachmentManagerOpen = ref(false)
const isExcelImportOpen = ref(false)
const isExcelExportOpen = ref(false)
const excelExportPreferredScope = ref<ProductExcelExportScope>('filtered')
const actionLoadingProductId = ref<number | null>(null)
const statusTarget = ref<ProductListItem | null>(null)
const isStatusOpen = ref(false)
const isStatusSubmitting = ref(false)
const statusErrorMessage = ref('')
const statusMissingFields = ref<string[]>([])
const deleteTarget = ref<ProductListItem | null>(null)
const isDeleteOpen = ref(false)
const isDeleteSubmitting = ref(false)
const deleteErrorMessage = ref('')
const isSelectionMode = ref(false)
const selectedProductIds = ref(new Set<number>())
const batchTargetStatus = ref<ProductStatusTarget | null>(null)
const isBatchStatusOpen = ref(false)
const isBatchStatusSubmitting = ref(false)
const batchStatusErrorMessage = ref('')
const isBatchRelationOpen = ref(false)
const isBatchRelationSubmitting = ref(false)
const batchRelationErrorMessage = ref('')
const isBatchDeleteOpen = ref(false)
const isBatchDeleteSubmitting = ref(false)
const batchDeleteErrorMessage = ref('')
const batchResult = ref<ProductBatchOperationResult | null>(null)
const batchResultLabels = ref<Record<number, string>>({})
const batchResultTitle = ref('商品批量操作结果')
const isBatchResultOpen = ref(false)
const isBatchSubmitting = computed(() => (
  isBatchStatusSubmitting.value
  || isBatchRelationSubmitting.value
  || isBatchDeleteSubmitting.value
))
const viewMode = useStoredViewMode('estrella.product-management.view-mode', 'list')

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

const stats = reactive<{ total: number | null; draft: number | null; active: number | null; disabled: number | null }>({
  total: null,
  draft: null,
  active: null,
  disabled: null,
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

const excelActionOptions = computed(() => [
  ...(canImportExcel.value ? [{ label: '导入商品', value: 'import' }] : []),
  ...(canExportExcel.value ? [{ label: '导出商品', value: 'export' }] : []),
])

const mobileBatchActionOptions = computed(() => [
  ...(canEdit.value ? [{ label: '分类与标签', value: 'relations' }] : []),
  ...(canExportExcel.value ? [{ label: '导出所选商品', value: 'export' }] : []),
  ...(canChangeStatus.value
    ? [
        { label: '启用所选商品', value: 'enable' },
        { label: '停用所选商品', value: 'disable' },
      ]
    : []),
  ...(canDelete.value ? [{ label: '删除所选商品', value: 'delete' }] : []),
])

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

const areAllPageProductsSelected = computed(() => (
  products.value.length > 0
  && products.value.every((product) => selectedProductIds.value.has(product.id))
))

const batchStatusAction = computed(() => {
  const isDisable = batchTargetStatus.value === 'disabled'

  return {
    title: isDisable ? '批量停用商品' : '批量启用商品',
    heading: isDisable ? '确认停用所选商品？' : '确认启用所选商品？',
    description: isDisable
      ? '系统会逐项停用所选商品；草稿或已经停用的商品会保留，并在结果中说明原因。'
      : '系统会逐项检查中文名称、SKU、商品分类和商品图片；资料不完整或已经启用的商品会保留，并在结果中说明原因。',
    confirmText: isDisable ? '确认批量停用' : '确认批量启用',
    variant: isDisable ? 'warning' as const : 'success' as const,
    icon: isDisable ? 'bi bi-pause-circle' : 'bi bi-check-circle',
  }
})

const targetStatus = computed<ProductStatusTarget | null>(() => {
  if (!statusTarget.value) return null
  return statusTarget.value.status === 'active' ? 'disabled' : 'active'
})

const statusAction = computed(() => {
  const isDisable = targetStatus.value === 'disabled'

  return {
    title: isDisable ? '停用商品' : '启用商品',
    heading: isDisable ? '确认停用这个商品？' : '确认启用这个商品？',
    description: isDisable
      ? '停用后商品资料和关系会保留，后续可以再次启用。'
      : '启用时会检查中文名称、SKU、商品分类和商品图片是否完整。',
    confirmText: isDisable ? '确认停用' : '确认启用',
    variant: isDisable ? 'warning' as const : 'success' as const,
    icon: isDisable ? 'bi bi-pause-circle' : 'bi bi-check-circle',
  }
})

const deleteSubject = computed(() => {
  if (!deleteTarget.value) return ''

  const product = deleteTarget.value
  const name = product.name_zh || product.name_en || `商品 #${product.id}`
  return `${name} · ${product.sku ? `SKU ${product.sku}` : '暂无 SKU'}`
})

let latestListRequestId = 0
let latestStatsRequestId = 0
let latestActionRequestId = 0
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
    selectedProductIds.value = new Set()
    filters.page = result.data.page
    pagination.count = result.data.count
    pagination.totalPages = Math.max(result.data.total_pages, 1)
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

const selectedProductIdList = computed(() => [...selectedProductIds.value])

const excelExportFilters = computed<ProductExcelExportFilters>(() => ({
  keyword: filters.keyword.trim() || undefined,
  status: filters.status || undefined,
  category_id: getPositiveInteger(filters.categoryId),
  tag_id: getPositiveInteger(filters.tagId),
}))

const excelExportFilterSummary = computed(() => {
  const summary: string[] = []
  const keyword = filters.keyword.trim()
  if (keyword) summary.push(`关键词“${keyword}”`)

  const status = statusTabs.find((item) => item.value === filters.status)
  if (filters.status && status) summary.push(`状态：${status.label}`)

  const category = categoryFilter.options.value.find((item) => item.value === filters.categoryId)
  if (filters.categoryId) summary.push(`分类：${category?.label || `#${filters.categoryId}`}`)

  const tag = tagFilter.options.value.find((item) => item.value === filters.tagId)
  if (filters.tagId) summary.push(`标签：${tag?.label || `#${filters.tagId}`}`)
  return summary
})

function openProductDetail(product: ProductListItem) {
  selectedProductId.value = product.id
  isDetailOpen.value = true
}

function getProductDisplayLabel(product: ProductListItem) {
  const name = product.name_zh || product.name_en || `商品 #${product.id}`
  return product.sku ? `${name} · SKU ${product.sku}` : name
}

function clearProductSelection() {
  selectedProductIds.value = new Set()
}

function toggleSelectionMode() {
  if (!canBatchManage.value || isBatchSubmitting.value) return
  isSelectionMode.value = !isSelectionMode.value
  clearProductSelection()
}

function openExcelExport(scope: ProductExcelExportScope) {
  if (!canExportExcel.value) return
  if (scope === 'selected' && !selectedProductIds.value.size) return
  excelExportPreferredScope.value = scope
  isExcelExportOpen.value = true
}

function handleExcelAction(action: string) {
  if (action === 'import' && canImportExcel.value) isExcelImportOpen.value = true
  if (action === 'export') openExcelExport('filtered')
}

function handleMobileBatchAction(action: string) {
  if (!selectedProductIds.value.size || isBatchSubmitting.value) return
  if (action === 'relations') openBatchRelationDialog()
  if (action === 'export') openExcelExport('selected')
  if (action === 'enable') openBatchStatusConfirm('active')
  if (action === 'disable') openBatchStatusConfirm('disabled')
  if (action === 'delete') openBatchDeleteConfirm()
}

function openBatchRelationDialog() {
  if (!canEdit.value || !selectedProductIds.value.size || isBatchSubmitting.value) return
  batchRelationErrorMessage.value = ''
  isBatchRelationOpen.value = true
}

async function submitBatchRelation(payload: {
  categoryIds: number[]
  tagIds: number[]
}) {
  const productIds = [...selectedProductIds.value]
  if (
    !canEdit.value
    || !productIds.length
    || (!payload.categoryIds.length && !payload.tagIds.length)
    || isBatchSubmitting.value
  ) return

  batchRelationErrorMessage.value = ''
  isBatchRelationSubmitting.value = true
  const productLabels = Object.fromEntries(
    products.value
      .filter((product) => selectedProductIds.value.has(product.id))
      .map((product) => [product.id, getProductDisplayLabel(product)]),
  )

  try {
    const operationResults: Array<{
      label: string
      result: ProductBatchOperationResult
    }> = []

    if (payload.categoryIds.length) {
      const response = await updateProductCategoriesBatch({
          product_ids: productIds,
          operation: 'add',
          category_ids: payload.categoryIds,
        })
      operationResults.push({ label: '分类', result: response.data })
    }

    if (payload.tagIds.length) {
      const response = await updateProductTagsBatch({
          product_ids: productIds,
          operation: 'add',
          tag_ids: payload.tagIds,
        })
      operationResults.push({ label: '标签', result: response.data })
    }

    const resultItems = productIds.map<ProductBatchItemResult>((productId) => {
      const items = operationResults.flatMap(({ label, result }) => result.results
        .filter((item) => item.product_id === productId)
        .map((item) => ({ label, item })))
      const failures = items.filter(({ item }) => item.result === 'failed')

      if (failures.length) {
        return {
          product_id: productId,
          result: 'failed',
          code: failures.map(({ item }) => item.code).filter(Boolean).join(',') || 'batch_relation_failed',
          message: failures.map(({ label, item }) => `${label}：${item.message}`).join('；'),
          details: Object.fromEntries(failures.map(({ label, item }) => [label, item.details])),
        }
      }

      return {
        product_id: productId,
        result: 'success',
        code: 'success',
        message: '分类与标签添加成功',
        details: {},
      }
    })
    const failedCount = resultItems.filter((item) => item.result === 'failed').length
    const result: ProductBatchOperationResult = {
      batch_id: operationResults.map(({ result: item }) => item.batch_id).join(','),
      requested_count: productIds.length,
      success_count: productIds.length - failedCount,
      failed_count: failedCount,
      results: resultItems,
    }
    const failedIds = new Set(
      result.results
        .filter((item) => item.result === 'failed')
        .map((item) => item.product_id),
    )
    const entityName = payload.categoryIds.length && payload.tagIds.length
      ? '分类与标签'
      : payload.categoryIds.length ? '分类' : '标签'

    isBatchRelationOpen.value = false
    batchResult.value = result
    batchResultLabels.value = productLabels
    batchResultTitle.value = `批量添加${entityName}结果`
    isBatchResultOpen.value = true

    if (result.failed_count) {
      message.warning(`批量操作完成：成功 ${result.success_count} 件，失败 ${result.failed_count} 件`)
    } else {
      message.success(`已为 ${result.success_count} 件商品添加${entityName}`)
    }

    await Promise.all([loadProducts(), loadStats()])
    selectedProductIds.value = new Set(
      products.value
        .filter((product) => failedIds.has(product.id))
        .map((product) => product.id),
    )
  } catch (error) {
    batchRelationErrorMessage.value = getApiErrorMessage(error)
  } finally {
    isBatchRelationSubmitting.value = false
  }
}

function toggleProductSelection(productId: number) {
  const nextSelection = new Set(selectedProductIds.value)
  if (nextSelection.has(productId)) nextSelection.delete(productId)
  else nextSelection.add(productId)
  selectedProductIds.value = nextSelection
}

function togglePageSelection() {
  if (areAllPageProductsSelected.value) {
    clearProductSelection()
    return
  }

  selectedProductIds.value = new Set(products.value.map((product) => product.id))
}

function handleProductCardClick(product: ProductListItem) {
  if (isSelectionMode.value) {
    toggleProductSelection(product.id)
    return
  }

  openProductDetail(product)
}

function openBatchStatusConfirm(status: ProductStatusTarget) {
  if (!canChangeStatus.value || !selectedProductIds.value.size) return
  batchTargetStatus.value = status
  batchStatusErrorMessage.value = ''
  isBatchStatusOpen.value = true
}

async function submitBatchStatusChange() {
  const targetStatusValue = batchTargetStatus.value
  const productIds = [...selectedProductIds.value]
  if (!targetStatusValue || !productIds.length || isBatchStatusSubmitting.value) return

  if (!canChangeStatus.value) {
    message.warning('当前账号没有修改商品状态的权限')
    return
  }

  batchStatusErrorMessage.value = ''
  isBatchStatusSubmitting.value = true
  const productLabels = Object.fromEntries(
    products.value
      .filter((product) => selectedProductIds.value.has(product.id))
      .map((product) => [product.id, getProductDisplayLabel(product)]),
  )

  try {
    const response = await updateProductStatusBatch({
      product_ids: productIds,
      status: targetStatusValue,
    })
    const result = response.data
    const failedIds = new Set(
      result.results
        .filter((item) => item.result === 'failed')
        .map((item) => item.product_id),
    )

    isBatchStatusOpen.value = false
    batchTargetStatus.value = null
    batchResult.value = result
    batchResultLabels.value = productLabels
    batchResultTitle.value = targetStatusValue === 'disabled' ? '批量停用结果' : '批量启用结果'
    isBatchResultOpen.value = true

    if (result.failed_count) {
      message.warning(`批量操作完成：成功 ${result.success_count} 件，失败 ${result.failed_count} 件`)
    } else {
      message.success(`已成功处理 ${result.success_count} 件商品`)
    }

    await Promise.all([loadProducts(), loadStats()])
    selectedProductIds.value = new Set(
      products.value
        .filter((product) => failedIds.has(product.id))
        .map((product) => product.id),
    )
  } catch (error) {
    batchStatusErrorMessage.value = getApiErrorMessage(error)
  } finally {
    isBatchStatusSubmitting.value = false
  }
}

function openBatchDeleteConfirm() {
  if (!canDelete.value || !selectedProductIds.value.size || isBatchSubmitting.value) return
  batchDeleteErrorMessage.value = ''
  isBatchDeleteOpen.value = true
}

async function submitBatchDelete() {
  const productIds = [...selectedProductIds.value]
  if (!productIds.length || isBatchDeleteSubmitting.value) return

  if (!canDelete.value) {
    message.warning('当前账号没有删除商品的权限')
    return
  }

  batchDeleteErrorMessage.value = ''
  isBatchDeleteSubmitting.value = true
  const productLabels = Object.fromEntries(
    products.value
      .filter((product) => selectedProductIds.value.has(product.id))
      .map((product) => [product.id, getProductDisplayLabel(product)]),
  )

  try {
    const response = await deleteProductsBatch({ product_ids: productIds })
    const result = response.data
    const failedIds = new Set(
      result.results
        .filter((item) => item.result === 'failed')
        .map((item) => item.product_id),
    )
    const deletedIds = new Set(
      result.results
        .filter((item) => item.result === 'success')
        .map((item) => item.product_id),
    )

    isBatchDeleteOpen.value = false
    batchResult.value = result
    batchResultLabels.value = productLabels
    batchResultTitle.value = '批量删除结果'
    isBatchResultOpen.value = true

    if (result.failed_count) {
      message.warning(`批量删除完成：成功 ${result.success_count} 件，失败 ${result.failed_count} 件`)
    } else {
      message.success(`已删除 ${result.success_count} 件商品`)
    }

    const remainingVisibleCount = products.value.filter((product) => !deletedIds.has(product.id)).length
    if (!remainingVisibleCount && filters.page > 1) filters.page -= 1
    await Promise.all([loadProducts(), loadStats()])
    selectedProductIds.value = new Set(
      products.value
        .filter((product) => failedIds.has(product.id))
        .map((product) => product.id),
    )
  } catch (error) {
    batchDeleteErrorMessage.value = getApiErrorMessage(error)
  } finally {
    isBatchDeleteSubmitting.value = false
  }
}

function getProductActionOptions(product: ProductListItem) {
  return [
    ...(canEdit.value ? [{ label: '编辑资料', value: 'edit' }] : []),
    ...(canEdit.value ? [{ label: '管理图片', value: 'manage-images' }] : []),
    ...(canOpenAttachments.value
      ? [{ label: canManageAttachments.value ? '管理附件' : '查看附件', value: 'attachments' }]
      : []),
    ...(canChangeStatus.value
      ? [{
          label: product.status === 'active' ? '停用商品' : '启用商品',
          value: 'status',
        }]
      : []),
    ...(canDelete.value ? [{ label: '删除商品', value: 'delete' }] : []),
  ]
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

async function loadProductForAction(
  product: ProductListItem,
  onLoaded: (detail: ProductDetail) => void,
) {
  if (actionLoadingProductId.value !== null) return

  const requestId = ++latestActionRequestId
  actionLoadingProductId.value = product.id

  try {
    const result = await getProductDetail(product.id)
    if (requestId !== latestActionRequestId) return
    onLoaded(result.data)
  } catch (error) {
    if (requestId !== latestActionRequestId) return

    if (getApiErrorStatus(error) === 404) {
      handleProductNotFound()
      return
    }

    message.error(getApiErrorMessage(error))
  } finally {
    if (requestId === latestActionRequestId) actionLoadingProductId.value = null
  }
}

function openProductEdit(product: ProductListItem) {
  if (!canEdit.value) return
  void loadProductForAction(product, openEditForm)
}

function openProductImageManager(product: ProductListItem) {
  if (!canEdit.value) return

  void loadProductForAction(product, (detail) => {
    imageManagerProduct.value = detail
    isImageManagerOpen.value = true
  })
}

function openProductAttachmentManager(product: ProductListItem) {
  if (!canOpenAttachments.value) return
  attachmentManagerProduct.value = product
  isAttachmentManagerOpen.value = true
}

function openStatusConfirm(product: ProductListItem) {
  if (!canChangeStatus.value) return

  statusTarget.value = product
  statusErrorMessage.value = ''
  statusMissingFields.value = []
  isStatusOpen.value = true
}

async function submitStatusChange() {
  const product = statusTarget.value
  const nextStatus = targetStatus.value
  if (!product || !nextStatus || isStatusSubmitting.value) return

  if (!canChangeStatus.value) {
    message.warning('当前账号没有修改商品状态的权限')
    return
  }

  statusErrorMessage.value = ''
  statusMissingFields.value = []
  isStatusSubmitting.value = true

  try {
    const result = await updateProductStatus(product.id, { status: nextStatus })
    isStatusOpen.value = false
    statusTarget.value = null
    message.success(result.message)
    await Promise.all([loadProducts(), loadStats()])
  } catch (error) {
    const responseStatus = getApiErrorStatus(error)
    const responseCode = getApiErrorCode(error)

    if (responseStatus === 404) {
      isStatusOpen.value = false
      statusTarget.value = null
      handleProductNotFound()
      return
    }

    if (responseCode === 'product_active_requirements_missing') {
      statusMissingFields.value = getApiErrorStringList(error, 'missing_fields')
        .map((field) => activeRequirementLabels[field] || field)
    }

    if (
      responseCode === 'product_status_not_changed'
      || responseCode === 'product_status_transition_invalid'
    ) {
      isStatusOpen.value = false
      statusTarget.value = null
      message.warning(getApiErrorMessage(error))
      await Promise.all([loadProducts(), loadStats()])
      return
    }

    statusErrorMessage.value = getApiErrorMessage(error)
  } finally {
    isStatusSubmitting.value = false
  }
}

function openDeleteConfirm(product: ProductListItem) {
  if (!canDelete.value) return

  deleteTarget.value = product
  deleteErrorMessage.value = ''
  isDeleteOpen.value = true
}

async function submitDelete() {
  const product = deleteTarget.value
  if (!product || isDeleteSubmitting.value) return

  if (!canDelete.value) {
    message.warning('当前账号没有删除商品的权限')
    return
  }

  deleteErrorMessage.value = ''
  isDeleteSubmitting.value = true

  try {
    const result = await deleteProduct(product.id)
    isDeleteOpen.value = false
    deleteTarget.value = null
    message.success(result.message)
    if (products.value.length === 1 && filters.page > 1) filters.page -= 1
    await Promise.all([loadProducts(), loadStats()])
  } catch (error) {
    if (getApiErrorStatus(error) === 404) {
      isDeleteOpen.value = false
      deleteTarget.value = null
      handleProductNotFound()
      return
    }

    deleteErrorMessage.value = getApiErrorMessage(error)
  } finally {
    isDeleteSubmitting.value = false
  }
}

function handleProductAction(action: string, product: ProductListItem) {
  if (action === 'edit') openProductEdit(product)
  if (action === 'manage-images') openProductImageManager(product)
  if (action === 'attachments') openProductAttachmentManager(product)
  if (action === 'status') openStatusConfirm(product)
  if (action === 'delete') openDeleteConfirm(product)
}

function handleProductSaved(product: ProductDetail) {
  formProduct.value = null
  selectedProductId.value = product.id
  isDetailOpen.value = true
  void Promise.all([loadProducts(), loadStats()])
}

function handleProductImagesSaved(updatedProduct: ProductDetail) {
  imageManagerProduct.value = updatedProduct
  isImageManagerOpen.value = false
  void loadProducts()
}

function handleImageProductNotFound() {
  imageManagerProduct.value = null
  isImageManagerOpen.value = false
  handleProductNotFound()
}

function handleAttachmentProductNotFound() {
  attachmentManagerProduct.value = null
  isAttachmentManagerOpen.value = false
  handleProductNotFound()
}

function handleAttachmentChanged() {
  void loadProducts()
}

function handleExcelImported() {
  filters.page = 1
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
  latestActionRequestId += 1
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
        <AppSelect v-if="excelActionOptions.length" class="excel-action-menu" model-value=""
          :options="excelActionOptions" placeholder="Excel" aria-label="商品 Excel 操作"
          @update:model-value="handleExcelAction" />
        <!-- 后台换页或筛选时保留工具栏原有视觉状态，避免禁用透明度造成闪烁。 -->
        <AppBatchModeButton v-if="canBatchManage" :active="isSelectionMode"
          :disabled="isLoading || isBatchSubmitting" @click="toggleSelectionMode" />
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
        <AppViewSwitch v-model="viewMode" aria-label="商品显示方式" :disabled="isLoading" />
      </template>
    </AppResponsiveFilterBar>

    <AppDataRegion
      class="product-content"
      :loading="isLoading"
      :updating="isUpdating"
      :error="errorMessage && !products.length ? errorMessage : ''"
      :empty="!products.length"
      :content-key="`${viewMode}-${contentVersion}`"
      loading-title="正在加载商品"
      loading-description="正在获取最新商品主档和关系摘要。"
      error-title="商品列表加载失败"
      :empty-title="hasActiveFilters ? '没有符合条件的商品' : '还没有商品'"
      :empty-description="hasActiveFilters
        ? '可以调整关键词、状态、分类或标签筛选。'
        : '创建商品后会在这里显示。'"
      empty-icon="bi bi-box-seam"
      aria-label="商品列表"
      @retry="loadProducts"
    >
      <div class="product-list" :class="`is-${viewMode}`">
        <article
          v-for="product in products"
          :key="product.id"
          class="product-row"
          :class="{
            'has-actions': !isSelectionMode && getProductActionOptions(product).length > 0,
          }"
        >
          <ProductListItemCard :product="product" :view-mode="viewMode" :selection-mode="isSelectionMode"
            :selected="selectedProductIds.has(product.id)" :disabled="isBatchSubmitting"
            :has-actions="!isSelectionMode && getProductActionOptions(product).length > 0"
            @activate="handleProductCardClick(product)" />

          <Transition name="app-fade">
            <AppSelect
              v-if="!isSelectionMode && getProductActionOptions(product).length"
              class="product-actions"
              model-value=""
              variant="icon"
              :aria-label="`操作商品：${product.name_zh || product.sku || product.id}`"
              :options="getProductActionOptions(product)"
              :disabled="actionLoadingProductId === product.id"
              @update:model-value="handleProductAction($event, product)"
            >
              <template #trigger>
                <i class="bi bi-three-dots" aria-hidden="true"></i>
              </template>
            </AppSelect>
          </Transition>
        </article>
      </div>

      <template #footer>
        <AppPagination
          :current-page="filters.page"
          :total-pages="pagination.totalPages"
          :total-items="pagination.count"
          :page-size="filters.pageSize"
          item-label="件商品"
          :disabled="isLoading || isUpdating"
          :loading="isLoading"
          aria-label="商品列表分页"
          @change="changePage"
        />
      </template>
    </AppDataRegion>

    <Transition name="app-fade">
      <AppBatchActionBar v-if="isSelectionMode" :selected-count="selectedProductIds.size" item-label="件商品"
        aria-label="商品批量操作">
        <div class="desktop-batch-actions">
          <AppButton variant="secondary" :disabled="!products.length || isBatchSubmitting"
            @click="togglePageSelection">
            {{ areAllPageProductsSelected ? '取消全选' : '全选本页' }}
          </AppButton>
          <AppButton variant="secondary" :disabled="!selectedProductIds.size || isBatchSubmitting"
            @click="clearProductSelection">
            清空选择
          </AppButton>
          <AppButton v-if="canEdit" variant="secondary" :disabled="!selectedProductIds.size || isBatchSubmitting"
            @click="openBatchRelationDialog">
            <template #icon><i class="bi bi-tags" aria-hidden="true"></i></template>
            分类与标签
          </AppButton>
          <AppButton v-if="canExportExcel" variant="secondary"
            :disabled="!selectedProductIds.size || isBatchSubmitting" @click="openExcelExport('selected')">
            <template #icon><i class="bi bi-download" aria-hidden="true"></i></template>
            导出所选
          </AppButton>
          <AppButton v-if="canChangeStatus" variant="secondary" :disabled="!selectedProductIds.size || isBatchSubmitting"
            @click="openBatchStatusConfirm('active')">
            <template #icon><i class="bi bi-check-circle" aria-hidden="true"></i></template>
            启用商品
          </AppButton>
          <AppButton v-if="canChangeStatus" variant="secondary" :disabled="!selectedProductIds.size || isBatchSubmitting"
            @click="openBatchStatusConfirm('disabled')">
            <template #icon><i class="bi bi-pause-circle" aria-hidden="true"></i></template>
            停用商品
          </AppButton>
          <AppButton v-if="canDelete" variant="danger" :disabled="!selectedProductIds.size || isBatchSubmitting"
            @click="openBatchDeleteConfirm">
            <template #icon><i class="bi bi-trash" aria-hidden="true"></i></template>
            删除所选
          </AppButton>
        </div>

        <div class="mobile-batch-actions">
          <AppIconButton :label="areAllPageProductsSelected ? '取消全选本页商品' : '全选本页商品'"
            :active="areAllPageProductsSelected" :disabled="!products.length || isBatchSubmitting"
            @click="togglePageSelection">
            <i :class="areAllPageProductsSelected ? 'bi bi-x-square' : 'bi bi-check2-all'" aria-hidden="true"></i>
          </AppIconButton>
          <AppIconButton label="清空商品选择" :disabled="!selectedProductIds.size || isBatchSubmitting"
            @click="clearProductSelection">
            <i class="bi bi-eraser" aria-hidden="true"></i>
          </AppIconButton>
          <AppSelect v-if="mobileBatchActionOptions.length" model-value="" variant="icon"
            :options="mobileBatchActionOptions" aria-label="更多商品批量操作"
            :disabled="!selectedProductIds.size || isBatchSubmitting"
            @update:model-value="handleMobileBatchAction">
            <template #trigger>
              <i class="bi bi-three-dots" aria-hidden="true"></i>
            </template>
          </AppSelect>
        </div>
      </AppBatchActionBar>
    </Transition>

    <ProductDetailDialog
      v-model="isDetailOpen"
      :product-id="selectedProductId"
      @not-found="handleProductNotFound"
    />

    <ProductFormDialog
      v-model="isFormOpen"
      :mode="formMode"
      :product="formProduct"
      @saved="handleProductSaved"
      @not-found="handleFormProductNotFound"
    />

    <ProductImageManagementDialog
      v-if="imageManagerProduct"
      v-model="isImageManagerOpen"
      :product="imageManagerProduct"
      @saved="handleProductImagesSaved"
      @not-found="handleImageProductNotFound"
    />

    <ProductAttachmentDialog
      v-if="attachmentManagerProduct"
      v-model="isAttachmentManagerOpen"
      :product="attachmentManagerProduct"
      @changed="handleAttachmentChanged"
      @not-found="handleAttachmentProductNotFound"
    />

    <ProductExcelImportDialog v-model="isExcelImportOpen" @imported="handleExcelImported" />

    <ProductExcelExportDialog v-model="isExcelExportOpen" :preferred-scope="excelExportPreferredScope"
      :selected-product-ids="selectedProductIdList" :filtered-count="pagination.count"
      :filters="excelExportFilters" :filter-summary="excelExportFilterSummary"
      :can-view-sensitive="canViewSensitive" />

    <AppConfirmModal
      v-if="statusTarget && targetStatus"
      v-model="isStatusOpen"
      :title="statusAction.title"
      :heading="statusAction.heading"
      :subject="statusTarget.name_zh || statusTarget.sku || `商品 #${statusTarget.id}`"
      :description="statusAction.description"
      :variant="statusAction.variant"
      :icon="statusAction.icon"
      :confirm-text="statusAction.confirmText"
      :loading="isStatusSubmitting"
      loading-text="正在处理"
      @confirm="submitStatusChange"
    >
      <div v-if="statusErrorMessage" class="confirm-error" role="alert">
        <p>{{ statusErrorMessage }}</p>
        <p v-if="statusMissingFields.length">请先补充：{{ statusMissingFields.join('、') }}</p>
      </div>
    </AppConfirmModal>

    <AppConfirmModal v-if="batchTargetStatus" v-model="isBatchStatusOpen" :title="batchStatusAction.title"
      :heading="batchStatusAction.heading" :subject="`${selectedProductIds.size} 件商品`"
      :description="batchStatusAction.description" :variant="batchStatusAction.variant" :icon="batchStatusAction.icon"
      :confirm-text="batchStatusAction.confirmText" :loading="isBatchStatusSubmitting" loading-text="正在逐项处理"
      @confirm="submitBatchStatusChange">
      <div v-if="batchStatusErrorMessage" class="confirm-error" role="alert">
        <p>{{ batchStatusErrorMessage }}</p>
      </div>
    </AppConfirmModal>

    <AppConfirmModal v-model="isBatchDeleteOpen" title="批量删除商品" heading="确认永久删除所选商品？"
      :subject="`${selectedProductIds.size} 件商品`"
      description="系统会逐项删除商品主档及其分类、标签、图片、敏感资料和附件关系，并清理成功商品的附件文件；公共分类、标签和图片资源保留。存在库存、订单等受保护业务关联的商品会保留并在结果中说明原因。成功删除的商品无法恢复。"
      variant="danger" icon="bi bi-trash" confirm-text="确认批量删除" :loading="isBatchDeleteSubmitting"
      loading-text="正在逐项删除" @confirm="submitBatchDelete">
      <div v-if="batchDeleteErrorMessage" class="confirm-error" role="alert">
        <p>{{ batchDeleteErrorMessage }}</p>
      </div>
    </AppConfirmModal>

    <ProductBatchRelationDialog v-model="isBatchRelationOpen" :selected-count="selectedProductIds.size"
      :submitting="isBatchRelationSubmitting" :error-message="batchRelationErrorMessage"
      @submit="submitBatchRelation" />

    <ProductBatchResultDialog v-model="isBatchResultOpen" :title="batchResultTitle" :result="batchResult"
      :product-labels="batchResultLabels" :detail-labels="activeRequirementLabels" />

    <AppConfirmModal
      v-if="deleteTarget"
      v-model="isDeleteOpen"
      title="删除商品"
      heading="确认永久删除这个商品？"
      :subject="deleteSubject"
      description="删除后，商品主档及其分类、标签、图片、敏感资料和附件关系都会移除，附件文件也会清理；分类、标签和公共图片资源本身保留。若商品已有库存、订单等受保护业务关联，后端会拒绝删除，请改为停用。此操作不可撤销。"
      variant="danger"
      icon="bi bi-trash"
      confirm-text="确认删除"
      :loading="isDeleteSubmitting"
      loading-text="正在删除"
      @confirm="submitDelete"
    >
      <div v-if="deleteErrorMessage" class="confirm-error" role="alert">
        <p>{{ deleteErrorMessage }}</p>
      </div>
    </AppConfirmModal>
  </section>
</template>

<style scoped>
.product-page {
  display: flex;
  width: 100%;
  min-height: var(--admin-page-min-height);
  gap: var(--space-4);
  font-family: var(--font-family-base);
  flex-direction: column;
}

.page-header,
.header-actions {
  display: flex;
  align-items: center;
}

.page-header {
  justify-content: space-between;
  gap: var(--space-3);
}

.header-actions {
  min-width: 0;
  gap: var(--space-2);
  justify-content: flex-end;
}

.header-actions > :deep(.app-search-input) {
  width: min(320px, 100%);
}

.header-actions > .create-button {
  flex: 0 0 auto;
  white-space: nowrap;
}

.header-actions > .excel-action-menu {
  width: 118px;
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
  width: 100%;
  min-width: 0;
  min-height: 0;
  flex: 1 1 auto;
}

.product-list {
  display: grid;
  width: 100%;
  align-content: start;
  gap: var(--space-2);
}

.product-list.is-grid {
  gap: var(--space-2);
  grid-template-columns: repeat(8, minmax(0, 1fr));
}

.product-row {
  position: relative;
  min-width: 0;
}

.product-actions {
  position: absolute;
  z-index: 2;
  top: 50%;
  right: var(--space-3);
  transform: translateY(-50%);
}

.product-list.is-grid .product-actions {
  top: var(--space-3);
  transform: none;
}

.desktop-batch-actions,
.mobile-batch-actions {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.mobile-batch-actions {
  display: none;
}

.confirm-error {
  width: 100%;
  margin-top: var(--space-3);
  padding: var(--space-3);
  border: 1px solid var(--color-danger);
  border-radius: var(--radius-control);
  color: var(--color-danger);
  background: var(--color-danger-soft);
  font-size: var(--font-size-secondary);
  text-align: left;
}

.confirm-error p {
  margin: 0;
  line-height: 1.6;
}

.confirm-error p + p {
  margin-top: var(--space-1);
  font-weight: 600;
}

@media (min-width: 2200px) {
  .product-list.is-grid {
    grid-template-columns: repeat(10, minmax(0, 1fr));
  }
}

@media (min-width: 1101px) and (max-width: 1440px) {
  .product-list.is-grid {
    grid-template-columns: repeat(6, minmax(0, 1fr));
  }
}

@media (min-width: 821px) and (max-width: 1100px) {
  .product-list.is-grid {
    grid-template-columns: repeat(4, minmax(0, 1fr));
  }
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
}

@media (max-width: 820px) {
  .product-list.is-grid {
    grid-template-columns: repeat(4, minmax(0, 1fr));
  }

  .header-actions {
    display: grid;
    width: 100%;
    align-items: stretch;
    grid-template-columns: repeat(auto-fit, minmax(90px, 1fr));
  }

  .header-actions > :deep(.app-search-input),
  .taxonomy-filter {
    width: 100%;
  }

  .header-actions > :deep(.app-search-input) {
    grid-column: 1 / -1;
  }

  .header-actions > .excel-action-menu {
    width: 100%;
    min-width: 0;
  }

  .header-actions > :deep(.app-button) {
    width: 100%;
  }

}

@media (max-width: 640px) {
  .product-list.is-grid {
    gap: var(--space-2);
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .desktop-batch-actions {
    display: none;
  }

  .mobile-batch-actions {
    display: flex;
    gap: var(--space-1);
  }
}

</style>
