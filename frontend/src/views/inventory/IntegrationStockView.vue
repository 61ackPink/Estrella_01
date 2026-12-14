<script setup lang="ts">
// 新版库存按仓读取一次，搜索、筛选和翻页在浏览器内完成。
import { computed, ref, shallowRef, watch } from 'vue'
import { useCardPagination } from '@/composables/useCardPagination'
import { useMessage } from '@/composables/useMessage'
import { useStoredViewMode } from '@/composables/useStoredViewMode'
import { getIntegrationStock } from '@/modules/inventory/api'
import type { IntegrationStockRow, IntegrationStockSnapshot } from '@/modules/inventory/types'
import { useInventoryWarehouseSelection } from '@/modules/inventory/useInventoryWarehouseSelection'
import InventoryThumbnail from './InventoryThumbnail.vue'
import InventoryWarehouseFilters from './InventoryWarehouseFilters.vue'

const snapshot = shallowRef<IntegrationStockSnapshot | null>(null)
// 直接展示点中的库存行，避免同一 SKU 在不同仓库的数量混在一起。
const selectedProduct = shallowRef<IntegrationStockRow | null>(null)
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
  connectionOptions, warehouseOptions, selectedWarehouseLabel, selectionEmptyTitle,
  chooseConnection, chooseWarehouse, retryOptions, beginRequest, finishRequest, isCurrent, showError,
} = useInventoryWarehouseSelection({
  permissionCode: 'inventory.stock.view', clearResults: clearStock, readFirstPage: loadStock,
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
const readClock = computed(() => snapshot.value
  ? new Date(snapshot.value.fetched_at).toLocaleTimeString('zh-CN', { timeZone: 'Asia/Shanghai' }) : '')
const emptyTitle = computed(() => selectionEmptyTitle.value ||
  (!warehouseCode.value ? '请选择仓库查看实时库存'
    : keyword.value || availability.value !== 'all' ? '没有匹配的库存明细' : '该仓暂无库存明细'))

/** 切换仓库或失去权限时，关闭商品详情并清掉旧库存和筛选条件。 */
function clearStock() {
  selectedProduct.value = null
  snapshot.value = null
  keyword.value = ''
  availability.value = 'all'
  currentPage.value = 1
}

/** 只读取当前仓的库存，刷新后不再展示上一批商品的详情。 */
async function loadStock() {
  if (!canView.value || denied.value || connectionId.value === null || selectedWarehouseId.value === undefined) return
  const id = beginRequest()
  try {
    const { data } = await getIntegrationStock({ connection_id: connectionId.value, warehouse_id: selectedWarehouseId.value })
    if (!isCurrent(id)) return
    selectedProduct.value = null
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
      <AppResponsiveFilterBar mobile-filter-label="库存筛选" wrap-on-desktop
        :active-filter-count="availability === 'all' ? 0 : 1" :can-reset="availability !== 'all'" @reset="availability = 'all'">
        <template #filters>
          <InventoryWarehouseFilters :connection-id="connectionId" :warehouse-code="warehouseCode"
            :connection-options="connectionOptions" :warehouse-options="warehouseOptions"
            @change-connection="chooseConnection" @change-warehouse="chooseWarehouse" />
          <AppFilterField label="库存状态">
            <AppSelect v-model="availability" class="inventory-availability" :options="availabilityOptions"
              :disabled="!snapshot" aria-label="库存状态" />
          </AppFilterField>
          <time v-if="snapshot" data-desktop-filter-only class="inventory-meta inventory-filter-time"
            :datetime="snapshot.fetched_at" :title="`库存读取时间 ${readTime}`">
            <span class="inventory-full-time">读取 {{ readTime }}</span>
            <span class="inventory-short-time">读取 {{ readClock }}</span>
          </time>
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
        <span class="inventory-current-warehouse">{{ selectedWarehouseLabel }}</span>
        <time v-if="snapshot" class="inventory-mobile-time" :datetime="snapshot.fetched_at"
          :title="`库存读取时间 ${readTime}`">读取 {{ readClock }}</time>
      </div>
    </template>

    <AppDataRegion class="inventory-data" :loading="loading && !snapshot" :updating="loading && !!snapshot"
      :error="canView ? error : '当前账号没有库存查看权限。'" :empty="!visibleRows.length"
      :content-key="`${version}-${viewMode}-${pageSize}-${currentPage}-${keyword}-${availability}-${sortOrder}`"
      aria-label="单仓实时库存" loading-title="正在读取库存数据" error-title="库存数据读取失败"
      :empty-title="emptyTitle"
      :retry-text="canView && !denied ? '重新加载' : ''" @retry="retry">
      <ul class="inventory-list" :class="`is-${viewMode}`" :style="cardGridStyle" aria-label="库存明细">
        <li v-for="(item, index) in visibleRows" :key="index" class="inventory-row"
          :class="`app-data-${viewMode}`" @click="selectedProduct = item">
          <div class="inventory-product">
            <InventoryThumbnail :src="item.image_url" />
            <div>
              <button type="button" class="app-data-trigger" aria-haspopup="dialog"
                :aria-label="`查看 ${item.product_sku} 商品详情`">
                {{ item.product_name || item.product_name_en || '未提供商品名称' }}
              </button>
              <AppCopyText :text="item.product_sku" :label="`复制 SKU ${item.product_sku}`" />
            </div>
          </div>
          <dl class="inventory-quantities">
            <div class="quantity-available"><dt>可用库存</dt>
              <dd :class="{ 'is-empty': item.available_quantity !== null && item.available_quantity <= 0,
                'is-missing': item.available_quantity == null }">{{ item.available_quantity ?? '—' }}</dd>
            </div>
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

    <AppModal :model-value="!!selectedProduct" title="商品详情" @close="selectedProduct = null">
      <template v-if="selectedProduct && snapshot">
        <div class="inventory-product stock-heading">
          <InventoryThumbnail :src="selectedProduct.image_url" />
          <div>
            <strong>{{ selectedProduct.product_name || selectedProduct.product_name_en || '未提供商品名称' }}</strong>
            <AppCopyText :text="selectedProduct.product_sku" :label="`复制 SKU ${selectedProduct.product_sku}`" />
          </div>
        </div>
        <AppDetailFields>
          <div><dt>英文名称</dt><dd>{{ selectedProduct.product_name_en || '—' }}</dd></div>
          <div><dt>ERP SKU</dt><dd>{{ selectedProduct.erp_sku || '—' }}</dd></div>
          <div><dt>当前仓库</dt><dd>{{ selectedWarehouseLabel }}（{{ snapshot.warehouse.warehouse_code }}）</dd></div>
          <div><dt>库存读取时间</dt><dd>{{ readTime }}</dd></div>
          <div><dt>可用库存</dt><dd>{{ selectedProduct.available_quantity ?? '—' }}</dd></div>
          <div><dt>在途</dt><dd>{{ selectedProduct.prepare_quantity ?? '—' }}</dd></div>
          <div><dt>待上架</dt><dd>{{ selectedProduct.pending_quantity ?? '—' }}</dd></div>
          <div><dt>占用库存</dt><dd>{{ selectedProduct.occupied_quantity ?? '—' }}</dd></div>
        </AppDetailFields>
      </template>
    </AppModal>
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

.inventory-page-size-filter {
  width: 150px;
}

.inventory-availability {
  width: 148px;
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
  cursor: pointer;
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

.quantity-available dd.is-empty,
.quantity-available dd.is-missing {
  color: var(--color-status-disabled);
  background: var(--color-status-disabled-background);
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

.inventory-product .app-data-trigger {
  padding: 0;
  border: 0;
  background: transparent;
  text-align: start;
  cursor: pointer;
}

.stock-heading {
  margin-bottom: var(--space-3);
}

.stock-heading .inventory-thumbnail {
  width: clamp(64px, 18vw, 96px);
  height: auto;
}

.inventory-product :is(strong, .app-data-trigger),
.inventory-quantities dt {
  display: block;
  margin-bottom: var(--space-1);
}

.inventory-product :is(strong, .app-data-trigger) {
  overflow-wrap: anywhere;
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
  .inventory-page-size-filter,
  .inventory-availability {
    width: 110px;
    min-width: 0;
  }
}

@media (min-width: 821px) and (max-width: 960px) {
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
  .inventory-availability {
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
