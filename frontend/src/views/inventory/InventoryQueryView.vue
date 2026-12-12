<script setup lang="ts">
// 这个页面负责：读取所选仓的整仓库存，在页面内搜索、排序和翻页。

import { computed, reactive, ref, shallowRef, watch } from 'vue'

import { getApiErrorCode } from '@/api/error'
import AppRefreshButton from '@/components/actions/AppRefreshButton.vue'
import AppCopyText from '@/components/data-display/AppCopyText.vue'
import AppDataRegion from '@/components/data-display/AppDataRegion.vue'
import AppPagination from '@/components/data-display/AppPagination.vue'
import AppStatGroup, { type AppStatItem } from '@/components/data-display/AppStatGroup.vue'
import AppSearchInput from '@/components/forms/AppSearchInput.vue'
import AppSelect from '@/components/forms/AppSelect.vue'
import AppResponsiveFilterBar from '@/components/layout/AppResponsiveFilterBar.vue'
import AppViewSwitch from '@/components/navigation/AppViewSwitch.vue'
import { useCardPagination } from '@/composables/useCardPagination'
import { useMessage } from '@/composables/useMessage'
import { useStoredViewMode } from '@/composables/useStoredViewMode'
import {
  getInventoryStock,
  getInventoryStockAll,
} from '@/modules/inventory/api'
import type {
  InventoryStockPage,
  InventoryStockRow,
  InventoryStockSnapshot,
} from '@/modules/inventory/types'
import { useInventoryWarehouseSelection } from '@/modules/inventory/useInventoryWarehouseSelection'
import InventoryProductDetailDialog from '@/views/inventory/InventoryProductDetailDialog.vue'
import InventoryWarehouseFilters from '@/views/inventory/InventoryWarehouseFilters.vue'

const message = useMessage()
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
const needsRefresh = ref(false)
const contentVersion = ref(0)
let retryPagedStock = false

const {
  canView, denied, error, loading,
  connectionId, warehouseCode, connectionOptions, warehouseOptions, selectedWarehouseLabel,
  selectionEmptyTitle, selectionEmptyDescription,
  chooseConnection, chooseWarehouse, retryOptions,
  beginRequest, finishRequest, isCurrent, showError,
} = useInventoryWarehouseSelection({
  permissionCode: 'inventory.view',
  clearResults: clearStock,
  readFirstPage: loadFullStock,
})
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
const emptyTitle = computed(() => {
  if (selectionEmptyTitle.value) return selectionEmptyTitle.value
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
  needsRefresh.value = false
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

/** 打开仓库或刷新时读整仓，只有明确超限才改用按页查询。 */
async function loadFullStock() {
  if (connectionId.value === null || !warehouseCode.value || !canView.value || denied.value) return
  needsRefresh.value = false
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
    finishRequest(requestRevision)
  }
}

/** 整仓超限后才按页请求，越界时只回查一次第一页。 */
async function loadStockPage(page: number): Promise<boolean | undefined> {
  if (connectionId.value === null || !warehouseCode.value || !canView.value || denied.value) return
  needsRefresh.value = false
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
    finishRequest(requestRevision)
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
  if (retryOptions()) return
  if (retryPagedStock) void loadStockPage(pendingPage.value)
  else void loadFullStock()
}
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
          <InventoryWarehouseFilters :connection-id="connectionId" :warehouse-code="warehouseCode"
            :connection-options="connectionOptions" :warehouse-options="warehouseOptions"
            @change-connection="chooseConnection" @change-warehouse="chooseWarehouse" />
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
      :empty-title="emptyTitle" :empty-description="selectionEmptyDescription"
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

<style scoped src="./inventory-query.css"></style>
