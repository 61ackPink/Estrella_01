<script setup lang="ts">
// 这个页面负责：查询单仓实时库存、导出快照、跨仓固定数据集和商品映射。

import { computed, onScopeDispose, ref, watch } from 'vue'

import { downloadBlob } from '@/api/file'
import { getApiErrorCode, getApiErrorMessage, getApiErrorStatus } from '@/api/error'
import AppBatchActionBar from '@/components/actions/AppBatchActionBar.vue'
import AppBatchModeButton from '@/components/actions/AppBatchModeButton.vue'
import AppButton from '@/components/actions/AppButton.vue'
import AppIconButton from '@/components/actions/AppIconButton.vue'
import AppItemActionSlot from '@/components/actions/AppItemActionSlot.vue'
import AppRefreshButton from '@/components/actions/AppRefreshButton.vue'
import AppDataRegion from '@/components/data-display/AppDataRegion.vue'
import AppPagination from '@/components/data-display/AppPagination.vue'
import AppSelectionIndicator from '@/components/data-display/AppSelectionIndicator.vue'
import AppStatGroup from '@/components/data-display/AppStatGroup.vue'
import AppStatusBadge from '@/components/data-display/AppStatusBadge.vue'
import AppFilterField from '@/components/forms/AppFilterField.vue'
import AppSearchInput from '@/components/forms/AppSearchInput.vue'
import AppSelect from '@/components/forms/AppSelect.vue'
import AppResponsiveFilterBar from '@/components/layout/AppResponsiveFilterBar.vue'
import AppTabs from '@/components/navigation/AppTabs.vue'
import AppViewSwitch from '@/components/navigation/AppViewSwitch.vue'
import AppConfirmModal from '@/components/overlays/AppConfirmModal.vue'
import { useMessage } from '@/composables/useMessage'
import { useStoredViewMode } from '@/composables/useStoredViewMode'
import {
  createInventorySummaryDataset,
  deleteInventoryProductMapping,
  exportInventoryStock,
  exportInventorySummary,
  getInventoryLiveStock,
  getInventoryStock,
  getInventorySummaryDataset,
  listInventoryProductMappings,
  listInventoryStockSources,
  refreshInventoryStock,
} from '@/modules/inventory/api'
import {
  formatInventoryDateTime as formatDateTime,
  formatInventoryQuantity as formatQuantity,
} from '@/modules/inventory/format'
import type {
  InventoryAvailabilityFilter,
  InventoryAvailabilityStatus,
  InventoryLiveStockPage,
  InventoryLiveStockRow,
  InventoryProductMapping,
  InventoryStockExportField,
  InventoryStockListData,
  InventoryStockRecord,
  InventoryStockSource,
  InventorySummaryExportField,
  InventorySummaryRow,
} from '@/modules/inventory/types'
import { usePermissionStore } from '@/stores/permission'
import InventoryErpProductDialog from './components/InventoryErpProductDialog.vue'
import InventoryExportDialog, {
  type InventoryExportFieldOption,
} from './components/InventoryExportDialog.vue'
import InventoryMappingDialog from './components/InventoryMappingDialog.vue'
import InventoryLiveStockStatus from './components/InventoryLiveStockStatus.vue'
import InventoryStockNavigation from './components/InventoryStockNavigation.vue'
import InventoryStockThumbnail from './components/InventoryStockThumbnail.vue'

type PageTab = 'live' | 'stock' | 'summary' | 'mapping'

// 保留原工具以便后续单独接入，动态路由默认只提供实时库存。
const props = defineProps<{ showLegacyTools?: boolean }>()

const message = useMessage()
const permissionStore = usePermissionStore()

const activeTab = ref<PageTab>('live')
const viewMode = useStoredViewMode('estrella.inventory-management.view-mode', 'list')

// ============ 实时查询范围、已提交条件和详情 ============
const selectedSourceId = ref('')
const isLoadingStockOptions = ref(true)
const liveSearch = ref('')
// 翻页、刷新和重试沿用上次提交的 SKU，避免使用输入框里的草稿。
const liveSku = ref('')
const livePage = ref(1)
const liveStock = ref<InventoryLiveStockPage | null>(null)
const isLoadingLiveStock = ref(false)
const isUpdatingLiveStock = ref(false)
const liveStockError = ref('')
const detailSku = ref<string | null>(null)
let liveRequest: AbortController | undefined
onScopeDispose(() => liveRequest?.abort())
// ============ 保留的快照、汇总和映射工具 ============
const sources = ref<InventoryStockSource[]>([])
const isLoadingMappingSources = ref(false)
const stockKeyword = ref('')
const availability = ref<InventoryAvailabilityFilter>('')
const lowStockThreshold = ref('10')
const stockPage = ref(1)
const pageSize = ref(20)
const stockData = ref<InventoryStockListData | null>(null)
const stockRows = computed(() => stockData.value?.results ?? [])
const stockStats = ref({ positive: 0, low: 0, zero: 0 })
let stockRequest = 0
let stockScopeVersion = 0

const summaryKeyword = ref('')
const summaryAvailability = ref<'' | InventoryAvailabilityStatus>('')
const summaryDatasetId = ref('')
const summaryRows = ref<InventorySummaryRow[]>([])
const summaryCount = ref(0)
const summaryPage = ref(1)
const summaryTotalPages = ref(1)

const mappingKeyword = ref('')
const mappings = ref<InventoryProductMapping[]>([])
const mappingCount = ref(0)
const mappingPage = ref(1)
const mappingTotalPages = ref(1)

const isLoading = ref(false)
const isUpdating = ref(false)
const isRefreshing = ref(false)
const isExporting = ref(false)
const errorMessage = ref('')
const contentVersion = ref(0)
const selectedIds = ref(new Set<number>())
const isSelectionMode = ref(false)
const isExportOpen = ref(false)
const isMappingOpen = ref(false)
const mappingToEdit = ref<InventoryProductMapping | null>(null)
const mappingToDelete = ref<InventoryProductMapping | null>(null)
const isDeletingMapping = ref(false)

// ============ 权限和当前视图的展示数据 ============
const canExport = computed(() => permissionStore.hasPermission('inventory.export_excel'))
const canManageMappings = computed(
  () =>
    permissionStore.hasPermission('inventory.manage_mappings') &&
    permissionStore.hasPermission('products.view'),
)
const isWarehouseTab = computed(() => activeTab.value === 'live' || activeTab.value === 'stock')
const isPageLoading = computed(() =>
  activeTab.value === 'live' ? isLoadingLiveStock.value : isLoading.value,
)
const isPageUpdating = computed(() =>
  activeTab.value === 'live' ? isUpdatingLiveStock.value : isUpdating.value,
)
const pageError = computed(() =>
  activeTab.value === 'live' ? liveStockError.value : errorMessage.value,
)
const warehouseRows = computed(() =>
  activeTab.value === 'live' ? (liveStock.value?.results ?? []) : stockRows.value,
)
const currentRows = computed(() =>
  isWarehouseTab.value
    ? warehouseRows.value
    : activeTab.value === 'summary'
      ? summaryRows.value
      : mappings.value,
)
const currentCount = computed(() =>
  activeTab.value === 'live'
    ? (liveStock.value?.count ?? 0)
    : activeTab.value === 'stock'
      ? stockData.value?.count || 0
      : activeTab.value === 'summary'
        ? summaryCount.value
        : mappingCount.value,
)
const currentPage = computed(() =>
  activeTab.value === 'live'
    ? livePage.value
    : activeTab.value === 'stock'
      ? stockPage.value
      : activeTab.value === 'summary'
        ? summaryPage.value
        : mappingPage.value,
)
const currentTotalPages = computed(() =>
  activeTab.value === 'live'
    ? Math.min(liveStock.value?.total_pages ?? 1, 2000)
    : activeTab.value === 'stock'
      ? stockData.value?.total_pages || 1
      : activeTab.value === 'summary'
        ? summaryTotalPages.value
        : mappingTotalPages.value,
)
const currentItemLabel = computed(() =>
  activeTab.value === 'mapping' ? '条映射' : activeTab.value === 'summary' ? '件商品' : '条库存',
)

const tabOptions = [
  { label: '实时库存', value: 'live' },
  { label: '库存快照', value: 'stock' },
  { label: '跨仓汇总', value: 'summary' },
  { label: '商品映射', value: 'mapping' },
]
const availabilityOptions = [
  { label: '全部库存状态', value: '' },
  { label: '正库存', value: 'positive' },
  { label: '低库存', value: 'low' },
  { label: '无库存', value: 'zero' },
  { label: '负库存', value: 'negative' },
  { label: '未知', value: 'unknown' },
]
const summaryAvailabilityOptions = [
  { label: '全部库存状态', value: '' },
  { label: '有库存', value: 'available' },
  { label: '低库存', value: 'low_stock' },
  { label: '无库存', value: 'out_of_stock' },
  { label: '负库存', value: 'negative' },
  { label: '未知', value: 'unknown' },
]
const pageSizeOptions = [10, 20, 50, 100].map((value) => ({
  label: `每页 ${value} 条`,
  value: String(value),
}))

const statItems = computed(() => {
  if (activeTab.value === 'live')
    return [{ label: '库存记录', value: liveStock.value?.count, icon: 'bi bi-boxes' }]
  if (activeTab.value === 'stock')
    return [
      { label: '库存记录', value: stockData.value?.count, icon: 'bi bi-boxes' },
      {
        label: '正库存',
        value: stockData.value ? stockStats.value.positive : null,
        icon: 'bi bi-check-circle',
        variant: 'success' as const,
      },
      {
        label: '低库存',
        value: stockData.value ? stockStats.value.low : null,
        icon: 'bi bi-exclamation-triangle',
        variant: 'warning' as const,
      },
      {
        label: '无库存',
        value: stockData.value ? stockStats.value.zero : null,
        icon: 'bi bi-x-circle',
        variant: 'danger' as const,
      },
    ]
  if (activeTab.value === 'summary')
    return [
      {
        label: '汇总商品',
        value: summaryDatasetId.value ? summaryCount.value : null,
        icon: 'bi bi-diagram-3',
      },
      {
        label: '完整',
        value: summaryRows.value.filter((row) => row.data_status === 'complete').length,
        icon: 'bi bi-check-circle',
        variant: 'success' as const,
      },
      {
        label: '部分数据',
        value: summaryRows.value.filter((row) => row.data_status === 'partial').length,
        icon: 'bi bi-exclamation-circle',
        variant: 'warning' as const,
      },
      {
        label: '无数据',
        value: summaryRows.value.filter((row) => row.data_status === 'no_data').length,
        icon: 'bi bi-dash-circle',
        variant: 'neutral' as const,
      },
    ]
  return [
    { label: '商品映射', value: mappingCount.value, icon: 'bi bi-link-45deg' },
    {
      label: '本页站点',
      value: new Set(mappings.value.map((item) => item.site_id)).size,
      icon: 'bi bi-geo-alt',
      variant: 'neutral' as const,
    },
  ]
})

const stockExportFields: InventoryExportFieldOption[] = [
  { value: 'external_sku', label: '外部 SKU' },
  { value: 'external_site_code', label: 'ERP 站点' },
  { value: 'total', label: '总库存' },
  { value: 'available', label: '可用库存' },
  { value: 'waiting_for_shelf', label: '待上架' },
  { value: 'preparing', label: '备货数量' },
  { value: 'transferring', label: '调拨数量' },
  { value: 'availability_status', label: '库存状态' },
  { value: 'position', label: '原始行号' },
]
const summaryExportFields: InventoryExportFieldOption[] = [
  { value: 'product_sku', label: '内部 SKU' },
  { value: 'product_name', label: '商品名称' },
  { value: 'product_status', label: '商品状态' },
  { value: 'totals.total', label: '总库存' },
  { value: 'totals.available', label: '可用库存' },
  { value: 'totals.waiting_for_shelf', label: '待上架' },
  { value: 'data_status', label: '覆盖状态' },
  { value: 'availability_status', label: '库存状态' },
  { value: 'expected_source_count', label: '预期仓数' },
  { value: 'matched_source_count', label: '匹配仓数' },
  { value: 'fallback_source_count', label: '回退仓数' },
  { value: 'newest_fetched_at', label: '最新读取时间' },
]

const activeSecondaryFilterCount = computed(() => {
  if (activeTab.value === 'stock')
    return (
      Number(Boolean(availability.value)) +
      Number(availability.value === 'low' && lowStockThreshold.value !== '10')
    )
  if (activeTab.value === 'summary') return Number(Boolean(summaryAvailability.value))
  return 0
})
const selectableIds = computed(() =>
  activeTab.value === 'stock'
    ? stockRows.value.map((row) => row.id)
    : activeTab.value === 'summary'
      ? summaryRows.value.map((row) => row.product_id)
      : [],
)
const selectedAllPage = computed(
  () =>
    selectableIds.value.length > 0 && selectableIds.value.every((id) => selectedIds.value.has(id)),
)

function warehouseRowStatus(
  record: InventoryLiveStockRow | InventoryStockRecord,
): InventoryAvailabilityStatus {
  if ('availability_status' in record) return record.availability_status
  if (record.available === null) return 'unknown'
  const available = Number(record.available)
  if (available > 0) return 'available'
  if (available < 0) return 'negative'
  return available === 0 ? 'out_of_stock' : 'unknown'
}

function availabilityLabel(status: string) {
  return (
    (
      {
        available: '有库存',
        low_stock: '低库存',
        out_of_stock: '无库存',
        negative: '负库存',
        unknown: '未知',
      } as Record<string, string>
    )[status] || status
  )
}

function availabilityVariant(status: string): 'success' | 'warning' | 'danger' | 'neutral' {
  if (status === 'available') return 'success'
  if (status === 'low_stock') return 'warning'
  if (status === 'out_of_stock' || status === 'negative') return 'danger'
  return 'neutral'
}

function stockParams(page = stockPage.value) {
  return {
    snapshot_id: stockData.value?.snapshot?.id,
    keyword: stockKeyword.value.trim() || undefined,
    availability: availability.value || undefined,
    low_stock_threshold: availability.value === 'low' ? lowStockThreshold.value : undefined,
    page,
    page_size: pageSize.value,
  }
}

// ============ 实时查询 ============
async function loadLiveStock(background = false) {
  const sourceId = Number(selectedSourceId.value)
  if (!sourceId || activeTab.value !== 'live') return
  liveRequest?.abort()
  const controller = new AbortController()
  liveRequest = controller
  isUpdatingLiveStock.value = background && Boolean(liveStock.value)
  isLoadingLiveStock.value = !isUpdatingLiveStock.value
  liveStockError.value = ''
  try {
    const response = await getInventoryLiveStock(
      sourceId,
      { external_sku: liveSku.value || undefined, page: livePage.value, page_size: pageSize.value },
      controller.signal,
    )
    // 即使已取消的请求后来返回，也不能更新当前仓库。
    if (controller.signal.aborted) return
    liveStock.value = response.data
    livePage.value = response.data.page
    contentVersion.value += 1
  } catch (error) {
    if (controller.signal.aborted) return
    liveStock.value = null
    liveStockError.value = getApiErrorMessage(error)
  } finally {
    if (!controller.signal.aborted) {
      liveRequest = undefined
      isLoadingLiveStock.value = false
      isUpdatingLiveStock.value = false
    }
  }
}

// ============ 固定快照、跨仓汇总与映射查询 ============
async function loadStock(background = false, snapshotId = stockData.value?.snapshot?.id) {
  const sourceId = Number(selectedSourceId.value)
  if (!sourceId || activeTab.value !== 'stock') return
  const request = ++stockRequest
  isUpdating.value = background && Boolean(stockData.value)
  isLoading.value = !isUpdating.value
  errorMessage.value = ''
  try {
    const response = await getInventoryStock(sourceId, {
      ...stockParams(),
      snapshot_id: snapshotId,
    })
    if (request !== stockRequest) return
    stockData.value = response.data
    contentVersion.value += 1
    selectedIds.value = new Set(
      [...selectedIds.value].filter((id) => stockRows.value.some((row) => row.id === id)),
    )
    void loadStockStats(request, sourceId, response.data.snapshot?.id)
  } catch (error) {
    if (request !== stockRequest) return
    errorMessage.value = getApiErrorMessage(error)
    if (!stockRows.value.length) stockData.value = null
  } finally {
    if (request === stockRequest) {
      isLoading.value = false
      isUpdating.value = false
    }
  }
}

async function loadStockStats(request: number, sourceId: number, snapshotId?: number) {
  if (!snapshotId) return
  try {
    const shared = { snapshot_id: snapshotId, page: 1, page_size: 1 }
    const [positive, low, zero] = await Promise.all([
      getInventoryStock(sourceId, { ...shared, availability: 'positive' }),
      getInventoryStock(sourceId, {
        ...shared,
        availability: 'low',
        low_stock_threshold: lowStockThreshold.value,
      }),
      getInventoryStock(sourceId, { ...shared, availability: 'zero' }),
    ])
    if (request === stockRequest) {
      stockStats.value = {
        positive: positive.data.count,
        low: low.data.count,
        zero: zero.data.count,
      }
    }
  } catch {
    // 统计失败不覆盖主列表；主查询仍可继续使用。
  }
}

async function refreshStock() {
  const sourceId = Number(selectedSourceId.value)
  if (!sourceId || isRefreshing.value) return
  const scopeVersion = stockScopeVersion
  isRefreshing.value = true
  try {
    const response = await refreshInventoryStock(sourceId)
    if (scopeVersion !== stockScopeVersion) return
    selectedIds.value = new Set()
    stockPage.value = 1
    await loadStock(true, response.data.snapshot.id)
    if (scopeVersion !== stockScopeVersion) return
    if (response.data.is_stale)
      message.warning(`刷新失败，已回退到旧快照（${response.data.failure_code || '未知原因'}）`)
    else message.success('库存刷新成功')
  } catch (error) {
    if (scopeVersion !== stockScopeVersion) return
    const code = getApiErrorCode(error)
    if (code === 'inventory_stock_refresh_cooldown') message.warning('该仓库刚完成刷新，请稍后再试')
    else message.error(getApiErrorMessage(error))
  } finally {
    if (scopeVersion === stockScopeVersion) isRefreshing.value = false
  }
}

async function buildSummary(background = false) {
  if (background) isUpdating.value = true
  else isLoading.value = true
  errorMessage.value = ''
  try {
    const created = await createInventorySummaryDataset({
      keyword: summaryKeyword.value.trim() || undefined,
      availability_status: summaryAvailability.value || undefined,
      low_stock_threshold:
        summaryAvailability.value === 'low_stock' ? lowStockThreshold.value : undefined,
    })
    summaryDatasetId.value = created.data.dataset_id
    summaryPage.value = 1
    await loadSummaryPage(1)
  } catch (error) {
    errorMessage.value = getApiErrorMessage(error)
    summaryRows.value = []
  } finally {
    isLoading.value = false
    isUpdating.value = false
  }
}

async function loadSummaryPage(page: number) {
  if (!summaryDatasetId.value) return
  isUpdating.value = Boolean(summaryRows.value.length)
  try {
    const response = await getInventorySummaryDataset(summaryDatasetId.value, page, pageSize.value)
    summaryRows.value = response.data.results
    summaryCount.value = response.data.count
    summaryPage.value = response.data.page
    summaryTotalPages.value = response.data.total_pages
    contentVersion.value += 1
  } catch (error) {
    const code = getApiErrorCode(error)
    const status = getApiErrorStatus(error)
    if (code === 'inventory_dataset_scope_changed' || status === 404) {
      message.warning(
        code === 'inventory_dataset_scope_changed'
          ? '库存来源范围已变化，正在重新生成汇总'
          : '汇总数据集已过期，正在重新生成',
      )
      await buildSummary(true)
      return
    }
    errorMessage.value = getApiErrorMessage(error)
  } finally {
    isUpdating.value = false
  }
}

async function loadMappings(background = false) {
  if (background) isUpdating.value = true
  else isLoading.value = true
  errorMessage.value = ''
  try {
    const response = await listInventoryProductMappings({
      keyword: mappingKeyword.value.trim() || undefined,
      page: mappingPage.value,
      page_size: pageSize.value,
    })
    mappings.value = response.data.results
    mappingCount.value = response.data.count
    mappingTotalPages.value = response.data.total_pages
    contentVersion.value += 1
  } catch (error) {
    errorMessage.value = getApiErrorMessage(error)
  } finally {
    isLoading.value = false
    isUpdating.value = false
  }
}

// ============ 视图、搜索和分页交互 ============
function changeTab(value: string) {
  if (!props.showLegacyTools) return
  if (activeTab.value === value) return
  if (activeTab.value === 'live') {
    liveRequest?.abort()
    detailSku.value = null
  }
  if (activeTab.value === 'stock') {
    stockRequest += 1
    stockScopeVersion += 1
    isRefreshing.value = false
    isLoading.value = false
    isUpdating.value = false
  }
  activeTab.value = value as PageTab
  isSelectionMode.value = false
  isExportOpen.value = false
  selectedIds.value = new Set()
  errorMessage.value = ''
  if (value === 'live') void loadLiveStock(true)
  if (value === 'stock' && !stockData.value) void loadStock()
  if (value === 'summary' && !summaryDatasetId.value) void buildSummary()
  if (value === 'mapping' && !mappings.value.length) void loadMappings()
}

function submitSearch() {
  if (activeTab.value === 'live') {
    liveSku.value = liveSearch.value.trim()
    livePage.value = 1
    void loadLiveStock(true)
  } else if (activeTab.value === 'stock') {
    stockPage.value = 1
    void loadStock(true)
  } else if (activeTab.value === 'summary') void buildSummary(true)
  else {
    mappingPage.value = 1
    void loadMappings(true)
  }
}

function changeSource(value: string) {
  if (value === selectedSourceId.value) return
  // 先清掉旧仓数据和详情，再发起新仓请求，避免两个仓的数据出现在同一页。
  selectedSourceId.value = value
  liveRequest?.abort()
  liveStock.value = null
  livePage.value = 1
  detailSku.value = null
  isLoadingLiveStock.value = false
  isUpdatingLiveStock.value = false
  liveStockError.value = ''
  stockRequest += 1
  stockScopeVersion += 1
  stockPage.value = 1
  stockData.value = null
  stockStats.value = { positive: 0, low: 0, zero: 0 }
  if (!isWarehouseTab.value) return
  selectedIds.value = new Set()
  isSelectionMode.value = false
  isExportOpen.value = false
  isLoading.value = false
  isUpdating.value = false
  isRefreshing.value = false
  errorMessage.value = ''
  contentVersion.value += 1
  if (value) refreshCurrent()
}

function changePageSize(value: string) {
  pageSize.value = Number(value)
  if (activeTab.value === 'live') {
    livePage.value = 1
    void loadLiveStock(true)
  } else if (activeTab.value === 'stock') {
    stockPage.value = 1
    void loadStock(true)
  } else if (activeTab.value === 'summary') void loadSummaryPage(1)
  else {
    mappingPage.value = 1
    void loadMappings(true)
  }
}

function changePage(page: number) {
  if (activeTab.value === 'live') {
    livePage.value = page
    void loadLiveStock(true)
  } else if (activeTab.value === 'stock') {
    stockPage.value = page
    void loadStock(true)
  } else if (activeTab.value === 'summary') void loadSummaryPage(page)
  else {
    mappingPage.value = page
    void loadMappings(true)
  }
}

function refreshCurrent() {
  if (activeTab.value === 'live') void loadLiveStock(true)
  else if (activeTab.value === 'stock') void loadStock(true)
  else if (activeTab.value === 'summary') void buildSummary(true)
  else void loadMappings(true)
}

function resetFilters() {
  availability.value = ''
  summaryAvailability.value = ''
  lowStockThreshold.value = '10'
  submitSearch()
}

// ============ 保留工具的批量选择、导出和映射维护 ============
function toggleSelectionMode() {
  isSelectionMode.value = !isSelectionMode.value
  selectedIds.value = new Set()
}

function toggleRow(id: number) {
  if (!isSelectionMode.value) return
  const next = new Set(selectedIds.value)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  selectedIds.value = next
}

function toggleAllPage() {
  const next = new Set(selectedIds.value)
  selectableIds.value.forEach((id) => (selectedAllPage.value ? next.delete(id) : next.add(id)))
  selectedIds.value = next
}

function activateWarehouseRow(row: InventoryLiveStockRow | InventoryStockRecord) {
  if ('id' in row) toggleRow(row.id)
  else detailSku.value = row.external_sku
}

function openExport() {
  isExportOpen.value = true
}

async function submitExport(payload: { scope: 'all' | 'selected'; fields: string[] }) {
  isExporting.value = true
  try {
    if (activeTab.value === 'stock') {
      const snapshotId = stockData.value?.snapshot?.id
      if (!snapshotId) throw new Error('当前仓库还没有可导出的快照')
      const result = await exportInventoryStock(Number(selectedSourceId.value), {
        snapshot_id: snapshotId,
        keyword: stockKeyword.value.trim() || undefined,
        availability: availability.value || undefined,
        low_stock_threshold: availability.value === 'low' ? lowStockThreshold.value : undefined,
        record_ids: payload.scope === 'selected' ? [...selectedIds.value] : undefined,
        fields: payload.fields as InventoryStockExportField[],
      })
      downloadBlob(result.blob, result.filename)
    } else {
      if (!summaryDatasetId.value) throw new Error('请先生成跨仓汇总')
      const result = await exportInventorySummary(summaryDatasetId.value, {
        product_ids: payload.scope === 'selected' ? [...selectedIds.value] : undefined,
        fields: payload.fields as InventorySummaryExportField[],
      })
      downloadBlob(result.blob, result.filename)
    }
    isExportOpen.value = false
    message.success('库存 Excel 已开始下载')
  } catch (error) {
    message.error(error instanceof Error ? error.message : getApiErrorMessage(error))
  } finally {
    isExporting.value = false
  }
}

async function openCreateMapping() {
  if (isLoadingMappingSources.value) return
  isLoadingMappingSources.value = true
  try {
    const response = await listInventoryStockSources({ page_size: 100 })
    if (activeTab.value !== 'mapping') return
    sources.value = response.data.results
    mappingToEdit.value = null
    isMappingOpen.value = true
  } catch (error) {
    message.error(getApiErrorMessage(error))
  } finally {
    isLoadingMappingSources.value = false
  }
}

function openEditMapping(mapping: InventoryProductMapping) {
  mappingToEdit.value = mapping
  isMappingOpen.value = true
}

function handleMappingSaved() {
  message.success(mappingToEdit.value ? '商品映射已更新' : '商品映射已创建')
  void loadMappings(true)
}

async function confirmDeleteMapping() {
  if (!mappingToDelete.value) return
  isDeletingMapping.value = true
  try {
    await deleteInventoryProductMapping(mappingToDelete.value.id)
    mappingToDelete.value = null
    message.success('商品映射已解除')
    await loadMappings(true)
  } catch (error) {
    message.error(getApiErrorMessage(error))
  } finally {
    isDeletingMapping.value = false
  }
}

watch(availability, () => {
  if (activeTab.value === 'stock') {
    stockPage.value = 1
    void loadStock(true)
  }
})
watch(summaryAvailability, () => {
  if (activeTab.value === 'summary') void buildSummary(true)
})
</script>

<template>
  <section class="inventory-page">
    <header class="page-header">
      <AppStatGroup :items="statItems" aria-label="库存统计" />
      <div class="header-actions">
        <AppSearchInput
          class="inventory-search"
          :model-value="
            activeTab === 'live'
              ? liveSearch
              : activeTab === 'stock'
                ? stockKeyword
                : activeTab === 'summary'
                  ? summaryKeyword
                  : mappingKeyword
          "
          :placeholder="
            activeTab === 'live'
              ? '精确搜索 ERP SKU'
              : activeTab === 'stock'
                ? '搜索外部 SKU'
                : activeTab === 'summary'
                  ? '搜索内部 SKU 或商品名称'
                  : '搜索内外部 SKU'
          "
          :aria-label="activeTab === 'live' ? '精确搜索 ERP SKU' : '搜索库存'"
          @update:model-value="
            activeTab === 'live'
              ? (liveSearch = $event)
              : activeTab === 'stock'
                ? (stockKeyword = $event)
                : activeTab === 'summary'
                  ? (summaryKeyword = $event)
                  : (mappingKeyword = $event)
          "
          @search="submitSearch"
          @clear="submitSearch"
        />
        <AppButton
          v-if="activeTab === 'stock'"
          variant="secondary"
          :loading="isRefreshing"
          :disabled="!selectedSourceId"
          @click="refreshStock"
        >
          <template #icon><i class="bi bi-cloud-arrow-down" aria-hidden="true"></i></template>
          从 ERP 刷新
        </AppButton>
        <AppButton
          v-if="(activeTab === 'stock' || activeTab === 'summary') && canExport"
          variant="secondary"
          :disabled="!currentCount"
          @click="openExport"
        >
          <template #icon><i class="bi bi-file-earmark-excel" aria-hidden="true"></i></template>
          导出 Excel
        </AppButton>
        <AppBatchModeButton
          v-if="(activeTab === 'stock' || activeTab === 'summary') && canExport"
          :active="isSelectionMode"
          class="inventory-batch-toggle"
          :disabled="isLoading || (activeTab === 'stock' && !selectedSourceId)"
          @click="toggleSelectionMode"
        />
        <AppButton
          v-if="activeTab === 'mapping' && canManageMappings"
          :loading="isLoadingMappingSources"
          @click="openCreateMapping"
        >
          <template #icon><i class="bi bi-link-45deg" aria-hidden="true"></i></template>
          新建映射
        </AppButton>
      </div>
    </header>

    <AppResponsiveFilterBar
      :active-filter-count="activeSecondaryFilterCount"
      :mobile-filters="activeTab === 'stock' || activeTab === 'summary'"
      mobile-filter-label="库存筛选"
      :can-reset="activeSecondaryFilterCount > 0"
      @reset="resetFilters"
    >
      <template #primary>
        <div class="inventory-tools-primary">
          <AppTabs
            v-if="showLegacyTools"
            :model-value="activeTab"
            :options="tabOptions"
            aria-label="库存视图切换"
            @update:model-value="changeTab"
          />
          <div v-show="isWarehouseTab" class="stock-context">
            <InventoryStockNavigation
              :source-id="selectedSourceId"
              @update:source-id="changeSource"
              @update:loading="isLoadingStockOptions = $event"
            />
            <InventoryLiveStockStatus
              v-if="activeTab === 'live' && liveStock"
              :fetched-at="liveStock.fetched_at"
            />
            <div
              v-else-if="activeTab === 'stock' && stockData?.snapshot"
              class="snapshot-banner"
              :class="{ 'is-stale': Boolean(stockData.snapshot.last_fallback_at) }"
            >
              <i
                :class="
                  stockData.snapshot.last_fallback_at
                    ? 'bi bi-exclamation-triangle'
                    : 'bi bi-clock-history'
                "
                aria-hidden="true"
              ></i>
              <span
                >快照 {{ stockData.snapshot.id }} ·
                {{ formatDateTime(stockData.snapshot.fetched_at) }}</span
              >
              <span v-if="stockData.snapshot.last_fallback_at">
                最近回退 {{ formatDateTime(stockData.snapshot.last_fallback_at) }}（{{
                  stockData.snapshot.last_fallback_code
                }}）
              </span>
            </div>
          </div>
        </div>
      </template>
      <template #filters>
        <template v-if="activeTab === 'stock'">
          <AppFilterField label="库存状态">
            <AppSelect
              v-model="availability"
              class="status-filter"
              :options="availabilityOptions"
              aria-label="筛选库存状态"
            />
          </AppFilterField>
          <AppFilterField v-if="availability === 'low'" label="低库存阈值">
            <input
              v-model="lowStockThreshold"
              class="filter-input"
              inputmode="decimal"
              aria-label="低库存阈值"
              @change="loadStock(true)"
            />
          </AppFilterField>
        </template>
        <AppFilterField v-else-if="activeTab === 'summary'" label="库存状态">
          <AppSelect
            v-model="summaryAvailability"
            class="status-filter"
            :options="summaryAvailabilityOptions"
            aria-label="筛选汇总库存状态"
          />
        </AppFilterField>
        <AppSelect
          data-desktop-filter-only
          :model-value="String(pageSize)"
          class="page-size-filter"
          :options="pageSizeOptions"
          aria-label="选择每页库存数量"
          @update:model-value="changePageSize"
        />
      </template>
      <template #tools>
        <AppViewSwitch v-model="viewMode" aria-label="库存显示方式" />
        <AppRefreshButton
          label="刷新"
          :disabled="isPageLoading || (isWarehouseTab && !selectedSourceId)"
          :loading="isPageUpdating"
          @refresh="refreshCurrent"
        />
      </template>
    </AppResponsiveFilterBar>

    <AppDataRegion
      scrollable
      :loading="isPageLoading || (isWarehouseTab && isLoadingStockOptions)"
      :updating="isPageUpdating"
      :error="!currentRows.length ? pageError : ''"
      :empty="!currentRows.length"
      :content-key="`${activeTab}-${viewMode}-${contentVersion}`"
      loading-title="正在加载库存"
      :loading-description="
        activeTab === 'live'
          ? '正在查询当前仓库的 ERP 库存。'
          : '正在读取已保存库存和当前权限范围。'
      "
      error-title="库存加载失败"
      retry-text="重试"
      :empty-title="
        isWarehouseTab && !selectedSourceId
          ? '请选择库存仓库'
          : activeTab === 'live' && liveStock
            ? '暂无库存'
            : activeTab === 'stock' && stockData?.stock_status === 'not_synced'
              ? '该仓库尚未同步'
              : activeTab === 'mapping'
                ? '还没有商品映射'
                : '没有符合条件的库存数据'
      "
      :empty-description="
        isWarehouseTab && !selectedSourceId
          ? '可以在工具栏的下拉框中选定库存范围。'
          : activeTab === 'stock' && stockData?.stock_status === 'not_synced'
            ? '可以点击“从 ERP 刷新”获取首份完整快照。'
            : '可以调整搜索或筛选条件后重试。'
      "
      empty-icon="bi bi-boxes"
      aria-label="库存数据列表"
      @retry="refreshCurrent"
    >
      <div
        v-if="isWarehouseTab"
        class="data-list stock-list"
        :class="[
          `is-${viewMode}`,
          { 'can-select': activeTab === 'stock' && canExport, 'is-live': activeTab === 'live' },
        ]"
      >
        <div v-if="viewMode === 'list'" class="inventory-columns" aria-hidden="true">
          <span>{{ activeTab === 'live' ? 'ERP 商品' : '外部 SKU' }}</span>
          <span>可用库存</span>
          <span>总库存</span>
          <span class="secondary-metric">待上架</span>
          <span class="secondary-metric">备货 / 调拨</span>
          <span>状态</span>
        </div>
        <article
          v-for="(record, index) in warehouseRows"
          :key="'id' in record ? record.id : `${record.external_sku}-${index}`"
          class="data-row selectable-row"
          :class="{
            'is-selected': 'id' in record && selectedIds.has(record.id),
            'is-selecting': isSelectionMode,
          }"
          @click="activateWarehouseRow(record)"
        >
          <div class="stock-product">
            <InventoryStockThumbnail :url="record.image_url" />
            <button
              v-if="'product_name' in record"
              type="button"
              class="row-identity stock-detail-trigger"
              aria-haspopup="dialog"
            >
              <strong :title="record.product_name || record.external_sku">{{
                record.product_name || record.external_sku
              }}</strong>
              <span :title="record.external_sku">{{
                record.product_name
                  ? record.external_sku
                  : `ERP 站点 ${record.external_site_code || '—'}`
              }}</span>
            </button>
            <div v-else class="row-identity">
              <strong :title="record.external_sku">{{ record.external_sku }}</strong>
              <span>ERP 站点 {{ record.external_site_code || '—' }}</span>
            </div>
          </div>
          <div class="metric available-metric">
            <span>可用</span><strong>{{ formatQuantity(record.available) }}</strong>
          </div>
          <div class="metric total-metric">
            <span>总库存</span><strong>{{ formatQuantity(record.total) }}</strong>
          </div>
          <div class="metric secondary-metric waiting-metric">
            <span>待上架</span><strong>{{ formatQuantity(record.waiting_for_shelf) }}</strong>
          </div>
          <div class="metric secondary-metric movement-metric">
            <span>备货 / 调拨</span
            ><strong
              >{{ formatQuantity(record.preparing) }} /
              {{ formatQuantity(record.transferring) }}</strong
            >
          </div>
          <div v-if="viewMode === 'list'" class="row-state">
            <AppStatusBadge :variant="availabilityVariant(warehouseRowStatus(record))">{{
              availabilityLabel(warehouseRowStatus(record))
            }}</AppStatusBadge>
          </div>
          <Transition name="app-fade">
            <AppItemActionSlot v-if="viewMode === 'grid' || isSelectionMode" :view-mode="viewMode">
              <Transition name="app-fade" mode="out-in">
                <AppIconButton
                  v-if="isSelectionMode && 'id' in record"
                  :label="`选择 ${record.external_sku}`"
                  :aria-pressed="selectedIds.has(record.id)"
                  @click.stop="toggleRow(record.id)"
                >
                  <AppSelectionIndicator :selected="selectedIds.has(record.id)" inline />
                </AppIconButton>
                <AppStatusBadge v-else :variant="availabilityVariant(warehouseRowStatus(record))">
                  {{ availabilityLabel(warehouseRowStatus(record)) }}
                </AppStatusBadge>
              </Transition>
            </AppItemActionSlot>
          </Transition>
        </article>
      </div>

      <div
        v-else-if="activeTab === 'summary'"
        class="data-list summary-list"
        :class="[`is-${viewMode}`, { 'can-select': canExport }]"
      >
        <div v-if="viewMode === 'list'" class="inventory-columns" aria-hidden="true">
          <span>商品</span>
          <span>可用库存</span>
          <span>总库存</span>
          <span class="secondary-metric">待上架</span>
          <span class="coverage">仓库覆盖</span>
          <span>状态</span>
        </div>
        <article
          v-for="row in summaryRows"
          :key="row.product_id"
          class="data-row selectable-row"
          :class="{
            'is-selected': selectedIds.has(row.product_id),
            'is-selecting': isSelectionMode,
          }"
          @click="toggleRow(row.product_id)"
        >
          <div class="row-identity">
            <strong>{{ row.product_name }}</strong
            ><span>{{ row.product_sku || '无内部 SKU' }}</span>
          </div>
          <div class="metric available-metric">
            <span>可用</span><strong>{{ formatQuantity(row.totals.available) }}</strong>
          </div>
          <div class="metric total-metric">
            <span>总库存</span><strong>{{ formatQuantity(row.totals.total) }}</strong>
          </div>
          <div class="metric secondary-metric">
            <span>待上架</span><strong>{{ formatQuantity(row.totals.waiting_for_shelf) }}</strong>
          </div>
          <div class="coverage">
            <span>{{ row.matched_source_count }} / {{ row.expected_source_count }} 仓</span
            ><span v-if="row.fallback_source_count">{{ row.fallback_source_count }} 个回退</span>
          </div>
          <div class="row-state">
            <AppStatusBadge
              :variant="
                row.data_status === 'complete'
                  ? 'success'
                  : row.data_status === 'partial'
                    ? 'warning'
                    : 'neutral'
              "
            >
              {{
                row.data_status === 'complete'
                  ? '完整'
                  : row.data_status === 'partial'
                    ? '部分数据'
                    : '无数据'
              }}
            </AppStatusBadge>
          </div>
          <Transition name="app-fade">
            <AppItemActionSlot v-if="isSelectionMode" :view-mode="viewMode">
              <AppIconButton
                :label="`选择 ${row.product_sku || row.product_name}`"
                :aria-pressed="selectedIds.has(row.product_id)"
                @click.stop="toggleRow(row.product_id)"
              >
                <AppSelectionIndicator :selected="selectedIds.has(row.product_id)" inline />
              </AppIconButton>
            </AppItemActionSlot>
          </Transition>
        </article>
      </div>

      <div
        v-else
        class="data-list mapping-list"
        :class="[`is-${viewMode}`, { 'has-actions': canManageMappings }]"
      >
        <div v-if="viewMode === 'list'" class="inventory-columns" aria-hidden="true">
          <span>外部 SKU</span><span>内部商品</span><span class="mapping-time">更新时间</span>
          <span v-if="canManageMappings">操作</span>
        </div>
        <article v-for="mapping in mappings" :key="mapping.id" class="data-row">
          <div class="row-identity">
            <strong>{{ mapping.external_sku }}</strong
            ><span>站点编号 {{ mapping.site_id }}</span>
          </div>
          <div class="row-identity">
            <strong>{{ mapping.product_name }}</strong
            ><span>{{ mapping.product_sku }}</span>
          </div>
          <div class="mapping-time">
            <span>更新于</span><strong>{{ formatDateTime(mapping.updated_at) }}</strong>
          </div>
          <div v-if="canManageMappings" class="row-actions">
            <AppIconButton :label="`改绑 ${mapping.external_sku}`" @click="openEditMapping(mapping)"
              ><i class="bi bi-pencil" aria-hidden="true"></i
            ></AppIconButton>
            <AppIconButton
              :label="`解除 ${mapping.external_sku}`"
              variant="danger"
              @click="mappingToDelete = mapping"
              ><i class="bi bi-link-45deg" aria-hidden="true"></i
            ></AppIconButton>
          </div>
        </article>
      </div>

      <template #footer>
        <AppPagination
          :current-page="currentPage"
          :total-pages="currentTotalPages"
          :total-items="currentCount"
          :page-size="pageSize"
          :item-label="currentItemLabel"
          :disabled="isPageLoading || isPageUpdating"
          :loading="isPageLoading"
          aria-label="库存列表分页"
          @change="changePage"
        />
      </template>
    </AppDataRegion>

    <Transition name="app-fade">
      <AppBatchActionBar
        v-if="isSelectionMode"
        :selected-count="selectedIds.size"
        :item-label="currentItemLabel"
        aria-label="库存批量操作"
      >
        <div class="inventory-batch-actions">
          <AppButton variant="secondary" :disabled="!currentRows.length" @click="toggleAllPage">{{
            selectedAllPage ? '取消全选' : '全选本页'
          }}</AppButton>
          <AppButton
            variant="secondary"
            :disabled="!selectedIds.size"
            @click="selectedIds = new Set()"
          >
            清空选择
          </AppButton>
          <AppButton :disabled="!selectedIds.size" @click="openExport">
            <template #icon><i class="bi bi-download" aria-hidden="true"></i></template>
            导出所选
          </AppButton>
        </div>
        <div class="inventory-batch-actions-mobile">
          <AppIconButton
            :label="selectedAllPage ? '取消全选' : '全选本页'"
            :disabled="!currentRows.length"
            @click="toggleAllPage"
          >
            <i
              :class="selectedAllPage ? 'bi bi-square' : 'bi bi-check2-all'"
              aria-hidden="true"
            ></i>
          </AppIconButton>
          <AppIconButton
            label="清空选择"
            :disabled="!selectedIds.size"
            @click="selectedIds = new Set()"
          >
            <i class="bi bi-x-lg" aria-hidden="true"></i>
          </AppIconButton>
          <AppIconButton label="导出所选" :disabled="!selectedIds.size" @click="openExport">
            <i class="bi bi-download" aria-hidden="true"></i>
          </AppIconButton>
        </div>
      </AppBatchActionBar>
    </Transition>

    <InventoryErpProductDialog
      :source-id="Number(selectedSourceId)"
      :external-sku="detailSku"
      @close="detailSku = null"
    />
    <InventoryExportDialog
      v-if="showLegacyTools"
      v-model="isExportOpen"
      :title="activeTab === 'summary' ? '导出跨仓汇总' : '导出单仓库存'"
      :fields="activeTab === 'summary' ? summaryExportFields : stockExportFields"
      :default-fields="
        activeTab === 'summary'
          ? summaryExportFields.map((item) => item.value)
          : stockExportFields.map((item) => item.value)
      "
      :selected-count="selectedIds.size"
      :loading="isExporting"
      @submit="submitExport"
    />
    <InventoryMappingDialog
      v-if="showLegacyTools"
      v-model="isMappingOpen"
      :mapping="mappingToEdit"
      :sources="sources"
      @saved="handleMappingSaved"
    />
    <AppConfirmModal
      v-if="showLegacyTools"
      :model-value="Boolean(mappingToDelete)"
      title="解除商品映射"
      heading="确认解除这条商品映射？"
      :subject="
        mappingToDelete ? `${mappingToDelete.external_sku} → ${mappingToDelete.product_sku}` : ''
      "
      description="解除后该外部 SKU 不再参与对应内部商品的跨仓汇总，库存原始记录不会删除。"
      variant="danger"
      confirm-text="确认解除"
      :loading="isDeletingMapping"
      @update:model-value="$event || (mappingToDelete = null)"
      @confirm="confirmDeleteMapping"
    />
  </section>
</template>

<style scoped>
.inventory-page {
  display: flex;
  height: 100%;
  min-height: 0;
  flex-direction: column;
  gap: var(--space-4);
}

@media (max-width: 760px) {
  .inventory-page {
    height: auto;
    min-height: var(--admin-page-min-height);
  }
}

.page-header,
.header-actions,
.data-row,
.row-actions,
.coverage {
  display: flex;
  align-items: center;
}

.page-header {
  justify-content: space-between;
  gap: var(--space-4);
}

.header-actions {
  min-width: 0;
  justify-content: flex-end;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.inventory-search {
  flex: 1 1 12rem;
  width: 100%;
  max-width: 330px;
  min-width: min(100%, 12rem);
}

.status-filter {
  width: 170px;
}

.page-size-filter {
  width: 128px;
}

.filter-input {
  width: 120px;
  min-height: var(--control-height-default);
  box-sizing: border-box;
  padding: 0 var(--control-padding-inline);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  color: var(--color-text);
  background: var(--color-input-background);
  font: inherit;
}

.filter-input:focus {
  border-color: var(--color-primary);
  box-shadow: var(--shadow-focus);
  outline: none;
}

.inventory-tools-primary,
.stock-context {
  display: flex;
  min-width: 0;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--space-2) var(--space-4);
}

.inventory-tools-primary {
  max-width: min(100%, 58vw);
}

.stock-context {
  max-width: 100%;
}

@media (max-width: 1480px) {
  .inventory-tools-primary {
    max-width: 100%;
  }
}

.snapshot-banner {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--space-1) var(--space-2);
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

.snapshot-banner.is-stale {
  padding: var(--space-1) var(--space-2);
  border-radius: var(--radius-control);
  color: var(--color-warning);
  background: var(--color-warning-soft);
}

.data-list {
  display: grid;
  gap: var(--space-2);
  --inventory-status-width: calc(var(--space-10) + var(--space-5));
}

.data-list.can-select {
  --inventory-action-clearance: calc(var(--control-height-default) + var(--space-4));
}

.stock-list.is-list,
.summary-list.is-list {
  --inventory-columns: minmax(0, 1.7fr) repeat(4, minmax(0, 1fr))
    minmax(var(--inventory-status-width), 1fr);
}

.mapping-list.is-list {
  --inventory-columns: minmax(0, 1fr) minmax(0, 1fr) minmax(0, 1fr);
}

.data-list.is-list {
  gap: 0;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-card);
  background: var(--color-surface);
  box-shadow: var(--shadow-card);
}

.data-list.is-list .data-row,
.inventory-columns {
  display: grid;
  min-width: 0;
  grid-template-columns: var(--inventory-columns);
  align-items: center;
  column-gap: var(--space-3);
  padding-inline: var(--space-4);
}

.data-list.is-list.can-select .data-row,
.data-list.is-list.can-select .inventory-columns {
  padding-inline-end: var(--inventory-action-clearance);
}

.inventory-columns {
  min-height: var(--control-height-small);
  color: var(--color-text-secondary);
  font-size: var(--font-size-caption);
  font-weight: 600;
}

.data-list.is-list .data-row {
  min-height: calc(var(--control-height-default) + var(--space-2));
  padding-block: var(--space-2);
  border: 0;
  border-top: 1px solid var(--color-divider);
  border-radius: 0;
  box-shadow: none;
}

.data-list.is-list .data-row:last-child {
  border-end-start-radius: var(--radius-card);
  border-end-end-radius: var(--radius-card);
}

.data-list.is-list .metric > span,
.data-list.is-list .mapping-time > span {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip-path: inset(50%);
}

.data-list.is-grid {
  grid-template-columns: repeat(auto-fill, minmax(min(100%, 15rem), 1fr));
  gap: var(--space-3);
}

.data-list.is-grid .data-row {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  align-content: start;
  align-items: start;
  gap: var(--space-3);
}

.data-list.is-grid .row-identity,
.data-list.is-grid .row-state {
  grid-column: 1 / -1;
}

.mapping-list.is-grid .data-row {
  grid-template-columns: minmax(0, 1fr) auto;
}

.mapping-list.is-grid .data-row > .row-identity:first-child {
  grid-column: 1;
}

.mapping-list.is-grid .mapping-time {
  grid-column: 1 / -1;
}

.mapping-list.is-grid .row-actions {
  grid-column: 2;
  grid-row: 1;
}

.mapping-list.is-list .inventory-columns > :last-child,
.mapping-list.is-list .row-actions {
  justify-self: start;
}

.mapping-list.is-list.has-actions {
  --inventory-columns: minmax(0, 1fr) minmax(0, 1fr) minmax(0, 1fr)
    calc(2 * var(--control-height-default) + var(--space-1));
}

.row-state {
  display: flex;
  width: max-content;
  max-width: 100%;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: var(--space-1);
}

.data-list.is-grid .row-state {
  width: 100%;
}

.summary-list.is-grid.can-select .row-identity {
  padding-inline-end: calc(var(--control-height-default) + var(--space-2));
}

.stock-product {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: var(--space-2);
}

.stock-product .row-identity {
  flex: 1;
  gap: 0;
}

.stock-detail-trigger {
  padding: 0;
  border: 0;
  color: inherit;
  background: transparent;
  cursor: pointer;
  font: inherit;
  text-align: start;
}

.stock-detail-trigger:hover strong {
  color: var(--color-primary);
}

.stock-list.is-live .data-row {
  cursor: pointer;
}

.stock-product .stock-thumbnail {
  width: var(--stock-thumbnail-size, var(--control-height-small));
  flex: none;
}

.stock-list.is-grid .data-row {
  --stock-thumbnail-size: 3.25rem;
  grid-template-areas:
    'product product'
    'available total'
    'waiting movement';
  gap: var(--space-2) var(--space-3);
  padding: var(--space-3);
}

.stock-list.is-grid .stock-product {
  min-height: calc(var(--control-height-default) + var(--space-1));
  grid-area: product;
  padding-inline-end: calc(var(--control-height-default) + var(--space-4));
}

.stock-list.is-grid .row-identity strong {
  overflow-wrap: anywhere;
  white-space: normal;
}

.stock-list.is-grid .available-metric {
  grid-area: available;
}

.stock-list.is-grid .total-metric {
  grid-area: total;
}

.stock-list.is-grid .waiting-metric {
  grid-area: waiting;
}

.stock-list.is-grid .movement-metric {
  grid-area: movement;
}

.stock-list.is-grid .available-metric,
.stock-list.is-grid .total-metric {
  align-self: stretch;
  align-content: start;
  gap: 0;
  padding: var(--space-2);
  border-radius: var(--radius-small);
  background: var(--color-surface-muted);
}

.stock-list.is-grid .available-metric strong {
  font-size: var(--font-size-card-title);
}

.stock-list.is-grid .metric strong {
  font-variant-numeric: tabular-nums;
  overflow-wrap: anywhere;
}

.stock-list.is-grid .secondary-metric {
  padding-inline: var(--space-2);
  gap: 0;
}

.inventory-batch-actions {
  display: flex;
  gap: var(--space-2);
}

.inventory-batch-actions-mobile {
  display: none;
}

.data-row {
  position: relative;
  min-width: 0;
  min-height: 72px;
  gap: var(--space-4);
  padding: var(--space-3) var(--space-4);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-card);
  background: var(--color-surface);
  box-shadow: var(--shadow-card);
}

.stock-list .data-row {
  min-height: calc(var(--control-height-default) + var(--space-5));
  padding-block: var(--space-2);
}

.selectable-row.is-selecting {
  cursor: pointer;
}

.selectable-row.is-selecting:hover,
.selectable-row.is-selected {
  border-color: var(--color-primary);
  background: var(--color-primary-soft);
}

.row-identity,
.metric,
.mapping-time {
  display: grid;
  min-width: 0;
  gap: var(--space-1);
}

.row-identity {
  flex: 1 1 220px;
}

.row-identity strong {
  overflow: hidden;
  color: var(--color-heading);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.row-identity span,
.metric span,
.mapping-time span {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

.metric {
  flex: 0 1 110px;
}

.metric strong {
  color: var(--color-heading);
  font-size: var(--font-size-body);
}

.coverage {
  flex: 0 0 110px;
  flex-direction: column;
  align-items: flex-start;
  gap: var(--space-1);
  color: var(--color-text-secondary);
  font-size: var(--font-size-caption);
}

.mapping-time {
  flex: 0 0 160px;
}

.mapping-time strong {
  color: var(--color-text-secondary);
  font-size: var(--font-size-caption);
  font-weight: 500;
}

.row-actions {
  flex: 0 0 auto;
  gap: var(--space-1);
}

@media (min-width: 761px) {
  .stock-list.is-grid {
    height: 100%;
    grid-auto-rows: minmax(calc((100% - 2 * var(--space-3)) / 3), max-content);
    align-content: start;
  }

  .stock-list.is-grid .data-row {
    align-content: space-between;
    row-gap: var(--space-1);
    padding-block: var(--space-2);
  }

  .stock-list.is-grid .available-metric,
  .stock-list.is-grid .total-metric {
    padding-block: var(--space-1);
  }
}

@media (max-width: 1100px) {
  .page-header {
    align-items: stretch;
    flex-direction: column;
  }

  .header-actions {
    justify-content: flex-start;
  }

  .is-list .secondary-metric,
  .summary-list.is-grid .secondary-metric {
    display: none;
  }

  .stock-list.is-list {
    --inventory-columns: minmax(0, 1.6fr) repeat(2, minmax(0, 1fr))
      minmax(var(--inventory-status-width), 1fr);
  }

  .summary-list.is-list {
    --inventory-columns: minmax(0, 1.6fr) repeat(3, minmax(0, 1fr))
      minmax(var(--inventory-status-width), 1fr);
  }
}

@media (max-width: 640px) {
  .inventory-page {
    gap: var(--space-3);
  }

  .header-actions {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .inventory-search {
    grid-column: 1 / -1;
    max-width: none;
  }

  .inventory-batch-toggle {
    grid-column: 1 / -1;
  }

  .status-filter,
  .filter-input {
    width: 100%;
  }

  .data-list.is-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: var(--space-2);
  }

  .data-list.is-grid .data-row {
    padding: var(--space-2);
    gap: var(--space-2);
  }

  .stock-list.is-grid .data-row {
    --stock-thumbnail-size: 2rem;
    column-gap: var(--space-1);
  }

  .stock-list.is-list {
    --stock-thumbnail-size: 1.75rem;
    --inventory-columns: minmax(0, 1.8fr) minmax(0, 0.85fr) minmax(0, 0.75fr)
      var(--inventory-status-width);
  }

  .stock-product {
    gap: var(--space-1);
  }

  .stock-list.is-list .row-identity strong {
    overflow-wrap: anywhere;
    white-space: normal;
  }

  .stock-list.is-live.is-list .stock-detail-trigger > span,
  .stock-detail-trigger > span {
    display: block;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .summary-list.is-list {
    --inventory-columns: minmax(0, 1.8fr) minmax(0, 0.85fr) minmax(0, 0.75fr)
      var(--inventory-status-width);
  }

  .summary-list.is-list .coverage {
    display: none;
  }

  .mapping-list.is-list {
    --inventory-columns: repeat(2, minmax(0, 1fr));
  }

  .mapping-list.is-list.has-actions {
    --inventory-columns: repeat(2, minmax(0, 1fr))
      calc(2 * var(--control-height-default) + var(--space-1));
  }

  .mapping-list.is-list .mapping-time,
  .data-list.is-list .row-identity > span,
  .inventory-batch-actions {
    display: none;
  }

  .data-list.is-list .data-row,
  .inventory-columns {
    gap: var(--space-2);
    padding-inline: var(--space-2);
  }

  .inventory-batch-actions-mobile {
    display: flex;
    gap: var(--space-1);
  }
}
</style>
