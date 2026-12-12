<script setup lang="ts">
// 新版库存按仓读取一次，搜索、筛选和翻页在浏览器内完成。
import { computed, ref, shallowRef, watch } from 'vue'
import AppRefreshButton from '@/components/actions/AppRefreshButton.vue'
import AppCopyText from '@/components/data-display/AppCopyText.vue'
import AppDataRegion from '@/components/data-display/AppDataRegion.vue'
import AppPagination from '@/components/data-display/AppPagination.vue'
import AppStatGroup from '@/components/data-display/AppStatGroup.vue'
import AppFilterField from '@/components/forms/AppFilterField.vue'
import AppSearchInput from '@/components/forms/AppSearchInput.vue'
import AppSelect from '@/components/forms/AppSelect.vue'
import AppResponsiveFilterBar from '@/components/layout/AppResponsiveFilterBar.vue'
import AppViewSwitch from '@/components/navigation/AppViewSwitch.vue'
import { useCardPagination } from '@/composables/useCardPagination'
import { useMessage } from '@/composables/useMessage'
import { useStoredViewMode } from '@/composables/useStoredViewMode'
import { getIntegrationStock, getIntegrationStockConnections, getIntegrationStockWarehouses } from '@/modules/inventory/api'
import type { IntegrationStockSnapshot } from '@/modules/inventory/types'
import { useInventoryWarehouseSelection } from '@/modules/inventory/useInventoryWarehouseSelection'
import InventoryThumbnail from './InventoryThumbnail.vue'
import InventoryWarehouseFilters from './InventoryWarehouseFilters.vue'

const snapshot = shallowRef<IntegrationStockSnapshot | null>(null)
const keyword = ref('')
const availability = ref('all')
const sortOrder = ref('original')
const currentPage = ref(1)
const version = ref(0)
const viewMode = useStoredViewMode('estrella.integration-stock.view-mode', 'list')
const message = useMessage()
const { cardGridStyle, pageSize, pageSizeOptions, changePageSize } = useCardPagination(
  viewMode, [[2200, 10], [1940, 8], [1720, 7], [1510, 6], [1300, 5], [1100, 4], [661, 3], [0, 2]],
  [5, 20, 50, 100], 20,
)
const availabilityOptions = [
  { label: '全部库存', value: 'all' },
  { label: '有可用库存', value: 'available' },
  { label: '缺货', value: 'empty' },
]
const sortOptions = [
  { label: '默认排序', value: 'original' },
  { label: '商品名称 A-Z', value: 'name' },
  { label: '可用库存 高-低', value: 'high' },
  { label: '可用库存 低-高', value: 'low' },
]
const nameOrder = new Intl.Collator('zh-CN', { numeric: true, sensitivity: 'base' })
const {
  canView, denied, error, loading, connectionId, warehouseCode, selectedWarehouseId,
  connectionOptions, warehouseOptions, selectedWarehouseLabel, selectionEmptyTitle, selectionEmptyDescription,
  chooseConnection, chooseWarehouse, retryOptions, beginRequest, finishRequest, isCurrent, showError,
} = useInventoryWarehouseSelection({
  permissionCode: 'inventory.view', clearResults: clearStock, readFirstPage: loadStock,
  readConnections: getIntegrationStockConnections, readWarehouses: getIntegrationStockWarehouses,
})

const normalizedKeyword = computed(() => keyword.value.trim().toLowerCase())
const filtered = computed(() => (snapshot.value?.results ?? []).filter((item) => {
  const matches = item.product_sku.toLowerCase().includes(normalizedKeyword.value) ||
    (item.product_name ?? '').toLowerCase().includes(normalizedKeyword.value) ||
    (item.product_name_en ?? '').toLowerCase().includes(normalizedKeyword.value)
  if (!matches) return false
  if (availability.value === 'available') return (item.available_quantity ?? 0) > 0
  if (availability.value === 'empty') return item.available_quantity !== null && item.available_quantity <= 0
  return true
}))
const sorted = computed(() => {
  if (sortOrder.value === 'original') return filtered.value
  return [...filtered.value].sort((left, right) => {
    if (sortOrder.value === 'name') {
      return nameOrder.compare(left.product_name || left.product_name_en || left.product_sku,
        right.product_name || right.product_name_en || right.product_sku)
    }
    // 缺失数量始终排在末尾，零库存仍参与排序。
    if (left.available_quantity === null || right.available_quantity === null)
      return Number(left.available_quantity === null) - Number(right.available_quantity === null)
    return (left.available_quantity - right.available_quantity) * (sortOrder.value === 'high' ? -1 : 1)
  })
})
const totalPages = computed(() => Math.max(1, Math.ceil(filtered.value.length / pageSize.value)))
const visibleRows = computed(() => sorted.value.slice(
  (currentPage.value - 1) * pageSize.value, currentPage.value * pageSize.value,
))
const statistics = computed(() => [
  { label: '商品总数', value: snapshot.value?.count, icon: 'bi bi-box-seam' },
  { label: '可用', value: snapshot.value?.results.filter((row) => (row.available_quantity ?? 0) > 0).length,
    icon: 'bi bi-check-circle', variant: 'success' as const },
  { label: '缺货', value: snapshot.value?.results.filter((row) => row.available_quantity !== null && row.available_quantity <= 0).length,
    icon: 'bi bi-exclamation-circle', variant: 'danger' as const },
])
const readTime = computed(() => snapshot.value
  ? new Date(snapshot.value.fetched_at).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai' }) : '')
const emptyTitle = computed(() => selectionEmptyTitle.value ||
  (!warehouseCode.value ? '请选择仓库查看实时库存'
    : keyword.value || availability.value !== 'all' ? '没有匹配的库存明细' : '该仓暂无库存明细'))

/** 换仓先清掉旧行和筛选条件。 */
function clearStock() {
  snapshot.value = null
  keyword.value = ''
  availability.value = 'all'
  currentPage.value = 1
}

/** 只使用这次选仓对应的新版 ID，忽略旧仓迟到的结果。 */
async function loadStock() {
  if (!canView.value || denied.value || connectionId.value === null || selectedWarehouseId.value === undefined) return
  const id = beginRequest()
  try {
    const { data } = await getIntegrationStock({ connection_id: connectionId.value, warehouse_id: selectedWarehouseId.value })
    if (!isCurrent(id)) return
    snapshot.value = data
    currentPage.value = 1
    version.value += 1
    return true
  } catch (cause) {
    if (isCurrent(id)) {
      showError(cause)
      return false
    }
  } finally {
    finishRequest(id)
  }
}

/** 只有手动刷新显示消息，切仓继续用数据区的加载状态。 */
async function refreshStock() {
  if (loading.value || selectedWarehouseId.value === undefined) return
  const notice = message.info('正在刷新库存')
  const refreshed = await loadStock()
  message.dismiss(notice)
  if (refreshed === true) message.success('库存已刷新')
  else if (refreshed === false) message.error(error.value)
}

/** 重试选项或当前仓库存，从失败的步骤继续。 */
function retry() {
  if (!loading.value && !denied.value && !retryOptions()) void loadStock()
}

watch([keyword, availability, sortOrder, pageSize], () => { currentPage.value = 1 })
</script>

<template>
  <section class="inventory-page">
    <template v-if="canView && !denied">
      <header class="inventory-header">
        <AppStatGroup :items="statistics" aria-label="库存统计" />
        <AppSearchInput v-model="keyword" class="inventory-search" :disabled="!snapshot"
          placeholder="搜索 SKU 或商品名" aria-label="搜索库存 SKU 或商品名" />
      </header>
      <AppResponsiveFilterBar mobile-filter-label="库存筛选" wrap-on-desktop>
        <template #filters>
          <InventoryWarehouseFilters :connection-id="connectionId" :warehouse-code="warehouseCode"
            :connection-options="connectionOptions" :warehouse-options="warehouseOptions"
            @change-connection="chooseConnection" @change-warehouse="chooseWarehouse" />
          <AppFilterField label="库存状态">
            <AppSelect v-model="availability" :options="availabilityOptions" :disabled="!snapshot" aria-label="库存状态" />
          </AppFilterField>
          <time v-if="snapshot" data-desktop-filter-only class="inventory-meta" :datetime="snapshot.fetched_at">读取 {{ readTime }}</time>
        </template>
        <template #mobile-filter-actions>
          <AppSelect v-model="sortOrder" class="inventory-sort-mobile" :options="sortOptions"
            :disabled="!snapshot" aria-label="库存排序" />
        </template>
        <template #tools>
          <AppSelect v-model="sortOrder" class="inventory-sort-desktop" :options="sortOptions"
            :disabled="!snapshot" aria-label="库存排序" />
          <AppSelect class="inventory-page-size-filter" :model-value="String(pageSize)" :options="pageSizeOptions"
            aria-label="每页库存条数" @update:model-value="changePageSize" />
          <AppRefreshButton label="刷新库存" :disabled="selectedWarehouseId === undefined" :loading="loading"
            @refresh="refreshStock" />
          <AppViewSwitch v-model="viewMode" aria-label="库存显示方式" />
        </template>
      </AppResponsiveFilterBar>
      <div v-if="selectedWarehouseLabel" class="inventory-meta inventory-readout">
        <span>{{ selectedWarehouseLabel }}</span>
        <time v-if="snapshot" :datetime="snapshot.fetched_at">读取 {{ readTime }}</time>
      </div>
    </template>

    <AppDataRegion class="inventory-data" :loading="loading && !snapshot" :updating="loading && !!snapshot"
      :error="canView ? error : '当前账号没有库存查看权限。'" :empty="!visibleRows.length"
      :content-key="`${version}-${viewMode}-${pageSize}-${currentPage}-${keyword}-${availability}-${sortOrder}`"
      aria-label="单仓实时库存" loading-title="正在读取库存数据" error-title="库存数据读取失败"
      :empty-title="emptyTitle" :empty-description="selectionEmptyDescription"
      :retry-text="canView && !denied ? '重新加载' : ''" @retry="retry">
      <ul class="inventory-list" :class="`is-${viewMode}`" :style="cardGridStyle" aria-label="库存明细">
        <li v-for="(item, index) in visibleRows" :key="index" class="inventory-row">
          <div class="inventory-product">
            <InventoryThumbnail :src="item.image_url" />
            <div>
              <strong>{{ item.product_name || item.product_name_en || '未提供商品名称' }}</strong>
              <AppCopyText :text="item.product_sku" :label="`复制 SKU ${item.product_sku}`" />
            </div>
          </div>
          <dl class="inventory-quantities">
            <div class="quantity-available"><dt>可用库存</dt><dd>{{ item.available_quantity ?? '—' }}</dd></div>
            <div class="quantity-transit"><dt>在途</dt><dd>{{ item.prepare_quantity ?? '—' }}</dd></div>
            <div class="quantity-pending"><dt>待上架</dt><dd>{{ item.pending_quantity ?? '—' }}</dd></div>
            <div class="quantity-total"><dt>占用库存</dt><dd>{{ item.occupied_quantity ?? '—' }}</dd></div>
          </dl>
        </li>
      </ul>
      <template #footer>
        <AppPagination v-if="snapshot && !error" :current-page="currentPage" :total-pages="totalPages"
          :total-items="filtered.length" :page-size="pageSize" :disabled="loading" aria-label="库存分页"
          item-label="条库存明细" @change="currentPage = $event" />
      </template>
    </AppDataRegion>
  </section>
</template>

<style scoped src="./inventory-query.css"></style>
