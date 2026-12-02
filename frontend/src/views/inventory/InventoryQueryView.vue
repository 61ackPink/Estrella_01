<script setup lang="ts">
// 这个页面负责：读取所选仓的整仓库存，在页面内搜索、排序和翻页。

import { computed, onBeforeUnmount, reactive, ref, shallowRef, watch } from 'vue'

import { getApiErrorCode, getApiErrorMessage, getApiErrorStatus } from '@/api/error'
import AppRefreshButton from '@/components/actions/AppRefreshButton.vue'
import AppCopyText from '@/components/data-display/AppCopyText.vue'
import AppDataRegion from '@/components/data-display/AppDataRegion.vue'
import AppPagination from '@/components/data-display/AppPagination.vue'
import AppStatGroup, { type AppStatItem } from '@/components/data-display/AppStatGroup.vue'
import AppFilterField from '@/components/forms/AppFilterField.vue'
import AppSearchInput from '@/components/forms/AppSearchInput.vue'
import AppSelect from '@/components/forms/AppSelect.vue'
import AppResponsiveFilterBar from '@/components/layout/AppResponsiveFilterBar.vue'
import AppViewSwitch from '@/components/navigation/AppViewSwitch.vue'
import { useCardPagination } from '@/composables/useCardPagination'
import { useMessage } from '@/composables/useMessage'
import { useStoredViewMode } from '@/composables/useStoredViewMode'
import {
  getInventoryConnectionOptions,
  getInventoryStock,
  getInventoryStockAll,
  getInventoryWarehouseOptions,
} from '@/modules/inventory/api'
import type {
  InventoryConnectionOptions,
  InventoryStockPage,
  InventoryStockRow,
  InventoryStockSnapshot,
  InventoryWarehouseOptions,
} from '@/modules/inventory/types'
import { usePermissionStore } from '@/stores/permission'
import InventoryProductDetailDialog from '@/views/inventory/InventoryProductDetailDialog.vue'

const permissionStore = usePermissionStore()
const message = useMessage()
const canView = computed(() => permissionStore.hasPermission('inventory.view'))
const connections = shallowRef<InventoryConnectionOptions | null>(null)
const warehouses = shallowRef<InventoryWarehouseOptions | null>(null)
const fullStock = shallowRef<InventoryStockSnapshot | null>(null)
const pagedStock = shallowRef<InventoryStockPage | null>(null)
// 只记住本次结果里加载失败的行。刷新拿到新结果后，图片可以重新尝试加载。
const failedImages = reactive(new WeakSet<InventoryStockRow>())
const detailRow = shallowRef<InventoryStockRow | null>(null)
const isDetailOpen = ref(false)
const pagedFallback = computed(() => pagedStock.value !== null)
const viewMode = useStoredViewMode('estrella.inventory-query.view-mode', 'list')
const { cardGridStyle, pageSize, pageSizeOptions, changePageSize } = useCardPagination(
  viewMode,
  [[2200, 10], [1940, 8], [1720, 7], [1510, 6], [1300, 5], [1100, 4], [661, 3], [0, 2]],
  [5, 20, 50, 100],
  20,
)
const connectionId = ref<number | null>(null)
const warehouseCode = ref('')
const keyword = ref('')
const sortOptions = [
  { label: '默认排序', value: 'original' },
  { label: '商品名称 A-Z', value: 'name', field: 'product_name', direction: 1 },
  { label: '总库存 高-低', value: 'total-high', field: 'total_quantity', direction: -1 },
  { label: '总库存 低-高', value: 'total-low', field: 'total_quantity', direction: 1 },
] as const
const sortSelectOptions = sortOptions.map(({ label, value }) => ({ label, value }))
const sortOrder = ref<(typeof sortOptions)[number]['value']>('original')
const textSorter = new Intl.Collator('zh-CN', { numeric: true, sensitivity: 'base' })
const localPage = ref(1)
const pendingPage = ref(1)
const loading = ref(false)
const denied = ref(false)
const error = ref('')
const needsRefresh = ref(false)
const contentVersion = ref(0)
let revision = 0
let retryPagedStock = false

const regionNames = new Intl.DisplayNames('zh-CN', { type: 'region', fallback: 'none' })
const fetchedTimeFormatter = new Intl.DateTimeFormat('zh-CN', {
  timeZone: 'Asia/Shanghai',
  dateStyle: 'short',
  timeStyle: 'medium',
})
const fetchedClockFormatter = new Intl.DateTimeFormat('zh-CN', {
  timeZone: 'Asia/Shanghai',
  timeStyle: 'medium',
})
const stock = computed(() => fullStock.value ?? pagedStock.value)
const stockReadTime = computed(() => stock.value && formatFetchedTime(stock.value.fetched_at))
const stockReadClock = computed(() => stock.value && formatFetchedTime(stock.value.fetched_at, fetchedClockFormatter))
const statItems = computed<AppStatItem[]>(() => {
  // 统计按全仓明细行计算，分页回退时只有接口给出的总数可用。
  const rows = fullStock.value?.results
  return [
    { label: '商品总数', value: stock.value?.count, icon: 'bi bi-box-seam' },
    {
      label: '可用',
      value: rows?.filter((item) => Number(item.available_quantity) > 0).length,
      icon: 'bi bi-check-circle',
      variant: 'success',
    },
    {
      label: '缺货',
      // 后端用空值表示未提供可用数量，不能按零库存统计。
      value: rows?.filter((item) =>
        item.available_quantity !== null && Number(item.available_quantity) <= 0,
      ).length,
      icon: 'bi bi-exclamation-circle',
      variant: 'danger',
    },
    {
      label: '在途',
      value: rows?.filter((item) => Number(item.in_transit_quantity) > 0).length,
      icon: 'bi bi-truck',
      variant: 'warning',
    },
  ]
})
const normalizedKeyword = computed(() => keyword.value.trim().toLowerCase())
const filteredStock = computed(() => {
  const rows = fullStock.value?.results ?? []
  const term = normalizedKeyword.value
  return term
    ? rows.filter(
      (item) =>
        item.external_sku.toLowerCase().includes(term) ||
        item.product_name?.toLowerCase().includes(term),
    )
    : rows
})
const sortedStock = computed(() => {
  const rows = filteredStock.value
  const option = sortOptions.find((item) => item.value === sortOrder.value)
  if (!option || !('field' in option)) return rows

  const { field, direction } = option
  return [...rows].sort((first, second) => {
    const left = first[field]
    const right = second[field]
    // 空值始终放在末尾，数量为零的明细参与正常排序。
    if (left === null || right === null) return Number(left === null) - Number(right === null)
    const comparison = field === 'product_name'
      ? textSorter.compare(left, right)
      : compareStockQuantity(left, right)
    return direction * comparison
  })
})
const currentPage = computed(() => pagedStock.value?.page ?? localPage.value)
const displayedPageSize = computed(() => pagedStock.value?.page_size ?? pageSize.value)
const totalItems = computed(() => pagedStock.value?.count ?? filteredStock.value.length)
const totalPages = computed(
  () => pagedStock.value?.total_pages ?? Math.max(1, Math.ceil(totalItems.value / pageSize.value)),
)
const visibleRows = computed(() => {
  if (pagedStock.value) return pagedStock.value.results
  const start = (localPage.value - 1) * pageSize.value
  return sortedStock.value.slice(start, start + pageSize.value)
})
const connectionOptions = computed(() =>
  (connections.value?.connections ?? []).map((item) => ({
    value: String(item.id),
    label: item.name,
  })),
)
const warehouseOptions = computed(() =>
  (warehouses.value?.warehouses ?? []).map((item) => ({
    value: item.warehouse_code,
    label: `${item.name || `仓库 ${item.warehouse_code}`} · ${regionLabel(item.site_code)}`,
  })),
)
const selectedWarehouseLabel = computed(() =>
  warehouseOptions.value.find((option) => option.value === warehouseCode.value)?.label,
)
const emptyTitle = computed(() => {
  if (!connectionOptions.value.length) return '暂无启用的海外仓账号'
  if (connectionId.value === null) return '请选择库存账号'
  if (warehouses.value?.synced_at === null) return '尚未同步仓库'
  if (!warehouseOptions.value.length) return '该账号暂无可用仓库'
  if (!warehouseCode.value) return '请选择仓库查看实时库存'
  if (normalizedKeyword.value && fullStock.value?.results.length) return '没有匹配的库存明细'
  return '该仓暂无库存明细'
})

/** 把小数位补齐后按整数比较，避免把精确的库存数量转成浮点数。 */
function compareStockQuantity(left: string, right: string) {
  const [leftWhole, leftFraction = ''] = left.split('.')
  const [rightWhole, rightFraction = ''] = right.split('.')
  const precision = Math.max(leftFraction.length, rightFraction.length)
  const leftValue = BigInt(leftWhole + leftFraction.padEnd(precision, '0'))
  const rightValue = BigInt(rightWhole + rightFraction.padEnd(precision, '0'))
  return Number(leftValue > rightValue) - Number(leftValue < rightValue)
}

/** 按上海时区显示接口返回的读取完成时间。 */
function formatFetchedTime(value: string, formatter = fetchedTimeFormatter) {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : formatter.format(date)
}

/** 清空当前仓的查询结果和搜索词，换仓时不沿用旧仓状态。 */
function clearStock() {
  isDetailOpen.value = false
  detailRow.value = null
  fullStock.value = null
  pagedStock.value = null
  keyword.value = ''
  localPage.value = 1
  pendingPage.value = 1
}

/** 只打开当前列表的行，切仓过渡期间还留在画面上的旧行不能打开。 */
function openProductDetail(row: InventoryStockRow) {
  if (!canView.value || denied.value || !visibleRows.value.includes(row)) return
  detailRow.value = row
  isDetailOpen.value = true
}

/** 地区有对应的中文名称就展示名称，缺失时给出清楚的提示。 */
function regionLabel(code: string | null) {
  if (!code) return '地区未提供'
  return /^[a-z]{2}$/i.test(code) ? (regionNames.of(code.toUpperCase()) ?? code) : code
}

/** 开启一次新查询，之前排队返回的数据都不能再更新页面。 */
function beginRequest() {
  loading.value = true
  error.value = ''
  needsRefresh.value = false
  return ++revision
}

/** 只有最新且仍有权限的请求可以更新页面。 */
function isCurrent(requestRevision: number) {
  return requestRevision === revision && canView.value
}

/** 权限失效后清掉已显示的数据，普通错误保留后端提示供重试。 */
function showError(cause: unknown) {
  error.value = getApiErrorMessage(cause)
  const status = getApiErrorStatus(cause)
  if (status === 401 || status === 403) {
    denied.value = true
    connections.value = null
    warehouses.value = null
    clearStock()
  }
}

/** 读取账号选项，只自动选中后端确认有效的默认账号。 */
async function loadConnections() {
  const requestRevision = beginRequest()
  try {
    const { data } = await getInventoryConnectionOptions()
    if (!isCurrent(requestRevision)) return
    connections.value = data
    const defaultId = data.default_connection_id
    if (defaultId !== null && data.connections.some((item) => item.id === defaultId)) {
      void loadWarehouses(defaultId)
    }
  } catch (cause) {
    if (isCurrent(requestRevision)) showError(cause)
  } finally {
    if (isCurrent(requestRevision)) loading.value = false
  }
}

/** 换账号先清空旧仓库和库存，再读取新账号下的全部可用仓。 */
async function loadWarehouses(id: number) {
  const requestRevision = beginRequest()
  connectionId.value = id
  warehouses.value = null
  warehouseCode.value = ''
  clearStock()
  try {
    const { data } = await getInventoryWarehouseOptions(id)
    if (!isCurrent(requestRevision)) return
    warehouses.value = data
    const defaultCode = data.default_warehouse_code
    if (defaultCode && data.warehouses.some((item) => item.warehouse_code === defaultCode)) {
      chooseWarehouse(defaultCode)
    }
  } catch (cause) {
    if (isCurrent(requestRevision)) showError(cause)
  } finally {
    if (isCurrent(requestRevision)) loading.value = false
  }
}

/** 打开仓库或刷新时读整仓，只有明确超限才改用按页查询。 */
async function loadFullStock() {
  if (connectionId.value === null || !warehouseCode.value || !canView.value || denied.value) return
  const requestRevision = beginRequest()
  retryPagedStock = false
  try {
    const { data } = await getInventoryStockAll({
      connection_id: connectionId.value,
      warehouse_code: warehouseCode.value,
    })
    if (!isCurrent(requestRevision)) return
    fullStock.value = data
    pagedStock.value = null
    localPage.value = 1
    contentVersion.value += 1
    return true
  } catch (cause) {
    if (!isCurrent(requestRevision)) return
    const code = getApiErrorCode(cause)
    if (code === 'stock_full_limit_exceeded') {
      // 等到分页结果回来再替换旧内容，避免刷新中间闪回首次加载。
      return loadStockPage(1)
    }
    if (code === 'stock_total_changed') {
      needsRefresh.value = true
      error.value = '读取期间库存明细总数发生变化，请刷新库存。'
      return false
    }
    showError(cause)
    return false
  } finally {
    if (isCurrent(requestRevision)) loading.value = false
  }
}

/** 整仓超限后才按页请求，越界时只回查一次第一页。 */
async function loadStockPage(page: number): Promise<boolean | undefined> {
  if (connectionId.value === null || !warehouseCode.value || !canView.value || denied.value) return
  const requestRevision = beginRequest()
  retryPagedStock = true
  pendingPage.value = page
  try {
    const { data } = await getInventoryStock({
      connection_id: connectionId.value,
      warehouse_code: warehouseCode.value,
      page,
      page_size: pageSize.value,
    })
    if (!isCurrent(requestRevision)) return
    // 回退后只能按页查看，原整仓结果和搜索词都不能再用于展示。
    fullStock.value = null
    keyword.value = ''
    pagedStock.value = data
    contentVersion.value += 1
    return true
  } catch (cause) {
    if (!isCurrent(requestRevision)) return
    if (page > 1 && getApiErrorCode(cause) === 'stock_page_out_of_range') {
      // 实时总数可能缩小，旧页已无效，回第一页重新取总数和数据。
      return loadStockPage(1)
    }
    showError(cause)
    return false
  } finally {
    if (isCurrent(requestRevision)) loading.value = false
  }
}

/** 只有点刷新才发消息，切仓和自动加载继续用页面里的状态提示。 */
async function refreshStock() {
  if (loading.value || !warehouseCode.value || !canView.value || denied.value) return
  const notice = message.info('正在刷新库存')
  const refreshed = await loadFullStock()
  message.dismiss(notice)
  // 切仓或离开页面后，旧请求不会再弹出结果提示。
  if (refreshed === true) message.success('库存已刷新')
  else if (refreshed === false) message.error(error.value)
}

/** 下拉框只接收服务端返回的账号编号。 */
function chooseConnection(value: string) {
  const id = connections.value?.connections.find((item) => String(item.id) === value)?.id
  if (id !== undefined && id !== connectionId.value) void loadWarehouses(id)
}

/** 换仓后马上清掉旧库存，以新仓的第一页重新开始。 */
function chooseWarehouse(code: string) {
  if (code === warehouseCode.value || !warehouseOptions.value.some((item) => item.value === code))
    return
  warehouseCode.value = code
  clearStock()
  void loadFullStock()
}

/** 搜索在完整清单上进行，词变了就从搜索结果第一页开始。 */
function changeKeyword(value: string) {
  keyword.value = value
  localPage.value = 1
}

/** 按新顺序重排当前搜索结果，从第一页开始。 */
function changeSortOrder(value: string) {
  const option = sortOptions.find((item) => item.value === value)
  if (!fullStock.value || !option || option.value === sortOrder.value) return
  sortOrder.value = option.value
  localPage.value = 1
}

/** 整仓本地翻页，超限回退时才请求下一页。 */
function changePage(page: number) {
  if (pagedFallback.value) void loadStockPage(page)
  else localPage.value = page
}

// 改每页条数、切换视图或跨过屏幕断点时，从新规格的第一页开始。
watch(pageSize, () => changePage(1))

/** 从上次失败的步骤继续，已经成功的选项无需重新读取。 */
function retry() {
  if (denied.value || !canView.value || loading.value) return
  if (!connections.value) void loadConnections()
  else if (!warehouses.value && connectionId.value !== null) void loadWarehouses(connectionId.value)
  else if (retryPagedStock) void loadStockPage(pendingPage.value)
  else void loadFullStock()
}

/** 权限变化时作废旧请求，取得查看权限后从账号选项开始。 */
function resetAccess(allowed: boolean) {
  revision += 1
  connections.value = null
  warehouses.value = null
  clearStock()
  connectionId.value = null
  warehouseCode.value = ''
  loading.value = false
  denied.value = false
  error.value = ''
  needsRefresh.value = false
  if (allowed) void loadConnections()
}

watch(canView, resetAccess, { immediate: true })
onBeforeUnmount(() => {
  revision += 1
})
</script>

<template>
  <section class="inventory-page">
    <template v-if="canView && !denied">
      <header class="inventory-header">
        <AppStatGroup :items="statItems" aria-label="整仓库存明细统计" />
        <AppSearchInput class="inventory-search" :model-value="keyword" :disabled="!fullStock || pagedFallback"
          placeholder="搜索 SKU 或商品名" aria-label="搜索库存 SKU 或商品名" @update:model-value="changeKeyword" />
      </header>

      <AppResponsiveFilterBar mobile-filter-label="库存筛选" wrap-on-desktop>
        <template #filters>
          <AppFilterField label="库存账号">
            <AppSelect class="inventory-account-filter" :model-value="connectionId === null ? '' : String(connectionId)"
              :options="connectionOptions" :disabled="!connectionOptions.length" placeholder="选择库存账号" aria-label="库存账号"
              @update:model-value="chooseConnection" />
          </AppFilterField>
          <AppFilterField label="仓库">
            <AppSelect class="inventory-warehouse-filter" :model-value="warehouseCode" :options="warehouseOptions"
              :disabled="!warehouseOptions.length" placeholder="选择仓库" aria-label="选择库存仓库"
              @update:model-value="chooseWarehouse" />
          </AppFilterField>
          <time v-if="stock" class="inventory-meta inventory-filter-time" data-desktop-filter-only
            :datetime="stock.fetched_at" :title="`库存读取时间 ${stockReadTime}`" :aria-label="`库存读取时间 ${stockReadTime}`">
            <span class="inventory-full-time">读取 {{ stockReadTime }}</span>
            <span class="inventory-short-time">{{ stockReadClock }}</span>
          </time>
        </template>
        <template #mobile-filter-actions>
          <AppSelect class="inventory-sort-mobile" :model-value="pagedFallback ? '' : sortOrder" :options="sortSelectOptions"
            :disabled="!fullStock || pagedFallback" placeholder="不可排序" aria-label="库存排序"
            @update:model-value="changeSortOrder" />
        </template>
        <template #tools>
          <AppSelect class="inventory-sort-desktop" :model-value="pagedFallback ? '' : sortOrder" :options="sortSelectOptions"
            :disabled="!fullStock || pagedFallback" placeholder="不可排序" aria-label="库存排序"
            @update:model-value="changeSortOrder" />
          <AppSelect class="inventory-page-size-filter" :model-value="String(pageSize)" :options="pageSizeOptions"
            :disabled="!warehouseCode || (pagedFallback && loading)" aria-label="每页库存条数"
            @update:model-value="changePageSize" />
          <AppRefreshButton label="刷新库存" :disabled="!warehouseCode" :loading="loading" @refresh="refreshStock" />
          <AppViewSwitch v-model="viewMode" aria-label="库存显示方式" />
        </template>
      </AppResponsiveFilterBar>

      <div v-if="selectedWarehouseLabel" class="inventory-meta inventory-readout">
        <span class="inventory-current-warehouse">
          {{ selectedWarehouseLabel }}
        </span>
        <time v-if="stock" class="inventory-mobile-time" :datetime="stock.fetched_at">读取 {{ stockReadTime }}</time>
      </div>
      <p v-if="pagedFallback" class="inventory-meta" role="status">
        该仓库存超过整仓读取上限，当前按页查看，整仓搜索已停用，排序也已停用。
      </p>
    </template>

    <AppDataRegion class="inventory-data" :loading="loading && !stock" :updating="loading && !!stock"
      :error="canView ? error : '当前账号没有库存查看权限。'" :empty="!visibleRows.length"
      :content-key="`${viewMode}-${connectionId}-${warehouseCode}-${contentVersion}-${currentPage}-${displayedPageSize}-${normalizedKeyword}-${sortOrder}`"
      aria-label="单仓实时库存" loading-title="正在读取库存数据" :error-title="!canView || denied ? '无法查看库存' : '库存数据读取失败'"
      :empty-title="emptyTitle" :empty-description="warehouses?.synced_at === null ? '请联系管理员同步仓库。' : ''"
      :retry-text="!canView || denied ? '' : needsRefresh ? '刷新库存' : '重新加载'" @retry="retry">
      <ul class="inventory-list" :class="`is-${viewMode}`" :style="cardGridStyle" aria-label="库存明细">
        <!-- 元仓可能返回重复 SKU，每条明细都各自展示。 -->
        <li v-for="(item, index) in visibleRows" :key="index" class="inventory-row">
          <button type="button" class="inventory-detail-trigger" aria-haspopup="dialog"
            :aria-label="`查看库存商品详情：${item.external_sku}`" @click="openProductDetail(item)" />
          <div class="inventory-product">
            <div class="inventory-thumbnail" aria-hidden="true">
              <img v-if="item.image_url && !failedImages.has(item)" :key="item.image_url" :src="item.image_url" alt=""
                loading="lazy" decoding="async" @error="failedImages.add(item)" />
              <i v-else class="bi bi-image"></i>
            </div>
            <div>
              <strong>{{ item.product_name || '未提供商品名称' }}</strong>
              <AppCopyText class="inventory-sku" :text="item.external_sku" :label="`复制 SKU ${item.external_sku}`" />
            </div>
          </div>
          <dl class="inventory-quantities">
            <div class="quantity-total">
              <dt>总库存</dt>
              <dd>{{ item.total_quantity ?? '—' }}</dd>
            </div>
            <div class="quantity-available">
              <dt>可用库存</dt>
              <dd>{{ item.available_quantity ?? '—' }}</dd>
            </div>
            <div class="quantity-transit">
              <dt>头程在途</dt>
              <dd>{{ item.in_transit_quantity ?? '—' }}</dd>
            </div>
            <div class="quantity-pending">
              <dt>待上架</dt>
              <dd>{{ item.waiting_for_shelf_quantity ?? '—' }}</dd>
            </div>
          </dl>
        </li>
      </ul>
      <template #footer>
        <AppPagination v-if="stock && !error" :current-page="currentPage" :total-pages="totalPages"
          :total-items="totalItems" :page-size="displayedPageSize" :disabled="loading" item-label="条库存明细"
          aria-label="库存分页" @change="changePage" />
      </template>
    </AppDataRegion>

    <InventoryProductDetailDialog v-model="isDetailOpen"
      :connection-id="connectionId" :row="detailRow" :warehouse-label="selectedWarehouseLabel ?? ''" />
  </section>
</template>

<style scoped>
.inventory-page {
  display: flex;
  width: 100%;
  min-height: var(--admin-page-min-height);
  flex-direction: column;
  gap: var(--space-4);
  font-family: var(--font-family-base);
}

.inventory-header {
  display: flex;
  min-width: 0;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: var(--space-3);
}

.inventory-search {
  width: min(320px, 100%);
  min-width: 0;
  margin-inline-start: auto;
}

.inventory-sort-desktop {
  width: 172px;
  flex: 0 0 auto;
}

.inventory-sort-mobile {
  width: 100%;
  min-width: 0;
}

.inventory-account-filter {
  width: 180px;
}

.inventory-warehouse-filter {
  width: 220px;
}

.inventory-page-size-filter {
  width: 150px;
}

.inventory-meta {
  min-width: 0;
  margin: 0;
  color: var(--color-text-secondary);
  font-size: var(--font-size-secondary);
}

.inventory-filter-time,
.inventory-mobile-time {
  white-space: nowrap;
}

.inventory-short-time,
.inventory-readout {
  display: none;
}

.inventory-filter-time {
  flex: 0 0 auto;
}

.inventory-list {
  display: grid;
  gap: var(--space-3);
  margin: 0;
  padding: 0;
  list-style: none;
}

.inventory-list.is-grid {
  grid-template-columns: repeat(var(--card-columns), minmax(0, 1fr));
  align-content: start;
}

/* 切仓时的淡入位移留在数据区内，手机页面不会被向右撑宽。 */
.inventory-data {
  overflow-x: clip;
}

.inventory-row {
  position: relative;
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 2fr);
  align-items: center;
  gap: var(--space-4);
  padding: var(--space-3) var(--space-4);
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-control);
  background: var(--color-surface);
  overflow-wrap: anywhere;
  transition: var(--transition-hover);
}

.inventory-detail-trigger {
  position: absolute;
  inset: 0;
  padding: 0;
  border: 0;
  border-radius: inherit;
  background: transparent;
  cursor: pointer;
}

.is-grid .inventory-row:has(.inventory-detail-trigger:is(:hover, :focus-visible)) {
  border-color: var(--color-hover-border);
  box-shadow: var(--shadow-card-hover);
}

.is-list .inventory-row:has(.inventory-detail-trigger:is(:hover, :focus-visible)) {
  background: var(--color-hover-background);
  box-shadow: inset 3px 0 0 var(--color-primary), inset 0 0 0 1px var(--color-hover-border);
}

@media (hover: none) {
  .inventory-list:is(.is-grid, .is-list)
    .inventory-row:has(.inventory-detail-trigger:hover:not(:focus-visible)) {
    border-color: var(--color-divider);
    background: var(--color-surface);
    box-shadow: none;
  }
}

@media (prefers-reduced-motion: reduce) {
  .inventory-row {
    transition: none;
  }
}

/* 复制 SKU 仍由自己的入口处理，不会同时打开详情。 */
.inventory-sku {
  position: relative;
  z-index: 1;
}

.is-grid .inventory-row {
  grid-template-columns: minmax(0, 1fr);
  align-content: start;
  gap: var(--space-3);
  padding: var(--space-3);
}

.inventory-product {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  align-items: center;
  gap: var(--space-3);
  color: var(--color-text-secondary);
  font-size: var(--font-size-secondary);
}

.inventory-thumbnail {
  display: grid;
  width: 48px;
  height: 48px;
  overflow: hidden;
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-control);
  color: var(--color-text-muted);
  background: var(--color-surface-muted);
  font-size: var(--font-size-section-title);
  place-items: center;
}

.inventory-thumbnail img {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: contain;
}

.is-grid .inventory-product {
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-2);
}

.is-grid .inventory-thumbnail {
  width: 100%;
  height: auto;
  aspect-ratio: 1;
  grid-template: minmax(0, 1fr) / minmax(0, 1fr);
}

.inventory-quantities {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--space-2) var(--space-3);
  margin: 0;
}

.inventory-quantities dd {
  display: inline-block;
  max-width: 100%;
  margin: 0;
  padding: 0 var(--space-1);
  border-radius: var(--radius-small);
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}

.quantity-total dd {
  color: var(--color-heading);
  background: var(--color-surface-muted);
}

.quantity-available dd {
  color: var(--color-status-success);
  background: var(--color-status-success-background);
}

.quantity-transit dd {
  color: var(--color-status-info);
  background: var(--color-status-info-background);
}

.quantity-pending dd {
  color: var(--color-status-warning);
  background: var(--color-status-warning-background);
}

.is-grid .inventory-quantities {
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

.inventory-quantities dt {
  color: var(--list-label-color);
  font-size: var(--font-size-caption);
}

.inventory-product strong,
.inventory-quantities dt {
  display: block;
  margin-bottom: var(--space-1);
}

.inventory-product strong {
  color: var(--color-heading);
  font-size: var(--font-size-body);
  font-weight: 600;
}

@media (min-width: 821px) {
  .is-grid .inventory-thumbnail {
    width: min(100%, 168px);
    justify-self: center;
  }
}

@media (min-width: 821px) and (max-width: 1150px) {

  .inventory-account-filter,
  .inventory-warehouse-filter {
    width: 124px;
    min-width: 0;
  }

  .inventory-page-size-filter {
    width: 110px;
    min-width: 0;
  }
}

@media (min-width: 821px) and (max-width: 960px) {
  .inventory-account-filter {
    width: 104px;
  }

  .inventory-warehouse-filter {
    width: 116px;
  }

  .inventory-page-size-filter {
    width: 102px;
  }

  .inventory-full-time {
    display: none;
  }

  .inventory-short-time {
    display: inline;
  }
}

@media (max-width: 820px) {
  .inventory-header {
    flex-direction: column;
    align-items: stretch;
  }

  .inventory-search,
  .inventory-account-filter,
  .inventory-warehouse-filter {
    width: 100%;
    min-width: 0;
  }

  .inventory-page-size-filter,
  .inventory-sort-desktop,
  .inventory-filter-time {
    display: none;
  }

  .inventory-readout {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-1) var(--space-3);
  }

  .inventory-current-warehouse {
    overflow-wrap: anywhere;
  }
}

@media (max-width: 640px) {
  .inventory-list.is-grid {
    gap: var(--space-2);
  }

  .is-list .inventory-row {
    grid-template-columns: minmax(0, 1fr);
    gap: var(--space-2) var(--space-3);
    padding: var(--space-3);
  }
}

@media (max-width: 480px) {
  .is-list .inventory-quantities {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
