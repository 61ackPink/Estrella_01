<script setup lang="ts">
// 组合库存按仓读取一次，搜索、筛选和翻页在浏览器内完成。
import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { useCardPagination } from '@/composables/useCardPagination'
import { useMessage } from '@/composables/useMessage'
import { useStoredViewMode } from '@/composables/useStoredViewMode'
import { getApiErrorMessage } from '@/api/error'
import { usePermissionStore } from '@/stores/permission'
import InventoryBundleItems from './InventoryBundleItems.vue'
import { getBundleStock, syncBundles } from '@/modules/inventory/api'
import type { BundleStockSnapshot, InventoryBundle } from '@/modules/inventory/types'
import { useInventoryWarehouseSelection } from '@/modules/inventory/useInventoryWarehouseSelection'
import InventoryThumbnail from './InventoryThumbnail.vue'
import InventoryWarehouseFilters from './InventoryWarehouseFilters.vue'

const snapshot = shallowRef<BundleStockSnapshot | null>(null)
const keyword = ref('')
const availability = ref('all')
const sortOrder = ref('original')
const currentPage = ref(1)
const version = ref(0)
const viewMode = useStoredViewMode('estrella.inventory-bundles.view-mode', 'list')
const mobileScreen = window.matchMedia('(max-width: 820px)')
const narrowScreen = window.matchMedia('(max-width: 1199px)')
const listLimit = ref(3)
const previewLimit = computed(() => viewMode.value === 'list' ? listLimit.value : 3)

/** 窗口变窄时少放几张预览，给右边的可组套数留出位置。 */
function updatePreviewLimit() {
  listLimit.value = mobileScreen.matches ? 3 : narrowScreen.matches ? 4 : 8
}

updatePreviewLimit()
for (const screen of [mobileScreen, narrowScreen]) {
  screen.addEventListener('change', updatePreviewLimit)
  onBeforeUnmount(() => screen.removeEventListener('change', updatePreviewLimit))
}
const message = useMessage()
const { cardGridStyle, pageSize, pageSizeOptions, changePageSize } = useCardPagination(
  viewMode, [[2200, 10], [1940, 8], [1720, 7], [1510, 6], [1300, 5], [1100, 4], [661, 3], [0, 2]],
  [5, 20, 50, 100], 20,
)
const availabilityOptions = [
  { label: '全部状态', value: 'all' },
  { label: '可组套', value: 'available' },
  { label: '缺货', value: 'empty' },
]
const sortOptions = [
  { label: '默认排序', value: 'original' },
  { label: '组合名称 A-Z', value: 'name' },
  { label: '可组套数 高-低', value: 'high' },
  { label: '可组套数 低-高', value: 'low' },
]
const permissions = usePermissionStore()
const selectedBundle = shallowRef<InventoryBundle | null>(null)
const syncing = ref(new Set<number>())
let disposed = false
onBeforeUnmount(() => { disposed = true })

const nameOrder = new Intl.Collator('zh-CN', { numeric: true, sensitivity: 'base' })
const {
  canView, denied, error, loading, connectionId, warehouseCode, selectedWarehouseId,
  connectionOptions, warehouseOptions, selectedWarehouseLabel, selectionEmptyTitle,
  chooseConnection, chooseWarehouse, retryOptions, beginRequest, finishRequest, isCurrent, showError,
} = useInventoryWarehouseSelection({
  permissionCode: 'inventory.bundles.view',
  optionPermissions: ['integrations.connection.view', 'warehouse.catalog.view'],
  clearResults: clearStock, readFirstPage: loadStock,
})

const canSync = computed(() => permissions.hasPermission('inventory.bundles.sync'))
const isSyncing = computed(() => connectionId.value !== null && syncing.value.has(connectionId.value))
const normalizedKeyword = computed(() => keyword.value.trim().toLowerCase())
const filtered = computed(() => {
  const term = normalizedKeyword.value
  return (snapshot.value?.results ?? []).filter((row) => {
    if (availability.value === 'available' && row.available_sets === 0) return false
    if (availability.value === 'empty' && row.available_sets > 0) return false
    // 子商品命中时保留整个组合，展开后仍能看到其他子商品。
    return !term || row.bundle_sku.toLowerCase().includes(term)
      || row.bundle_name?.toLowerCase().includes(term)
      || row.items.some((item) => item.product_sku.toLowerCase().includes(term)
        || item.product_name?.toLowerCase().includes(term))
  })
})
const sorted = computed(() => {
  if (sortOrder.value === 'original') return filtered.value
  return [...filtered.value].sort((left, right) => {
    if (sortOrder.value === 'name') {
      return nameOrder.compare(left.bundle_name || left.bundle_sku, right.bundle_name || right.bundle_sku)
    }
    return (left.available_sets - right.available_sets) * (sortOrder.value === 'high' ? -1 : 1)
  })
})
const totalPages = computed(() => Math.max(1, Math.ceil(filtered.value.length / pageSize.value)))
const visibleRows = computed(() => sorted.value.slice(
  (currentPage.value - 1) * pageSize.value, currentPage.value * pageSize.value,
))
const statistics = computed(() => [
  { label: '组合总数', value: snapshot.value?.count, icon: 'bi bi-box-seam' },
  { label: '可组套', value: snapshot.value?.results.filter((row) => row.available_sets > 0).length,
    icon: 'bi bi-check-circle', variant: 'success' as const },
  { label: '缺货', value: snapshot.value?.results.filter((row) => row.available_sets === 0).length,
    icon: 'bi bi-exclamation-circle', variant: 'danger' as const },
])
const readTime = computed(() => snapshot.value
  ? new Date(snapshot.value.fetched_at).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai' }) : '')
const readClock = computed(() => snapshot.value
  ? new Date(snapshot.value.fetched_at).toLocaleTimeString('zh-CN', { timeZone: 'Asia/Shanghai' }) : '')
const emptyTitle = computed(() => selectionEmptyTitle.value ||
  (!warehouseCode.value ? '请选择仓库查看组合库存'
    : normalizedKeyword.value || availability.value !== 'all' ? '没有匹配的组合' : '该仓暂无组合'))

/** 每个连接单独防重，切到别的账号后不刷新它的仓库。 */
async function syncCurrentConnection() {
  const id = connectionId.value
  if (id === null || !canView.value || denied.value || !canSync.value || syncing.value.has(id)) return
  syncing.value.add(id)
  try {
    const { data } = await syncBundles(id)
    if (disposed || connectionId.value !== id || !canView.value || denied.value || !canSync.value) return
    message.success(`采集 ${data.count} 条，新增 ${data.created_count} 条，更新 ${data.updated_count} 条，未变化 ${data.unchanged_count} 条`,
      { duration: 5000 })
    // 同步按连接生效，同一账号下换仓后要刷新现在选中的仓。
    if (selectedWarehouseId.value !== undefined) await loadStock()
  } catch (cause) {
    if (!disposed && connectionId.value === id && canView.value) message.error(getApiErrorMessage(cause))
  } finally {
    syncing.value.delete(id)
  }
}

/** 换仓先清掉旧行和筛选条件。 */
function clearStock() {
  snapshot.value = null
  selectedBundle.value = null
  keyword.value = ''
  availability.value = 'all'
  currentPage.value = 1
}

/** 只使用这次选仓对应的新版 ID，忽略旧仓迟到的结果。 */
async function loadStock() {
  if (!canView.value || denied.value || connectionId.value === null || selectedWarehouseId.value === undefined) return
  const id = beginRequest()
  try {
    const { data } = await getBundleStock({ connection_id: connectionId.value, warehouse_id: selectedWarehouseId.value })
    if (!isCurrent(id)) return
    selectedBundle.value = null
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
  const notice = message.info('正在刷新组合库存')
  const refreshed = await loadStock()
  message.dismiss(notice)
  if (refreshed === true) message.success('组合库存已刷新')
  else if (refreshed === false) message.error(error.value)
}

/** 重试选项或当前仓库存，从失败的步骤继续。 */
function retry() {
  if (!loading.value && !denied.value && !retryOptions()) void loadStock()
}

watch([keyword, availability, sortOrder, pageSize, viewMode], () => { currentPage.value = 1 })
</script>

<template>
  <section class="inventory-page">
    <template v-if="canView && !denied">
      <header class="inventory-header">
        <AppStatGroup :items="statistics" aria-label="组合统计" />
        <AppSearchInput v-model="keyword" class="inventory-search" :disabled="!snapshot"
          placeholder="搜索组合或子商品的 SKU、名称" aria-label="搜索组合或子商品" />
        <AppButton v-if="canSync" class="bundle-sync" :loading="isSyncing" :disabled="connectionId === null || isSyncing"
          @click="syncCurrentConnection">
          <template #icon><i class="bi bi-arrow-repeat" aria-hidden="true"></i></template>
          {{ isSyncing ? '同步中' : '同步组合' }}
        </AppButton>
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
          <AppRefreshButton label="刷新组合库存" :disabled="selectedWarehouseId === undefined" :loading="loading"
            @refresh="refreshStock" />
          <AppViewSwitch v-model="viewMode" aria-label="组合显示方式" />
        </template>
      </AppResponsiveFilterBar>
      <div v-if="selectedWarehouseLabel" class="inventory-meta inventory-readout">
        <span class="inventory-current-warehouse">{{ selectedWarehouseLabel }}</span>
        <time v-if="snapshot" class="inventory-mobile-time" :datetime="snapshot.fetched_at"
          :title="`库存读取时间 ${readTime}`">读取 {{ readClock }}</time>
      </div>
    </template>

    <AppDataRegion class="inventory-data" :loading="loading && !snapshot" :updating="loading && !!snapshot"
      :error="canView ? error : '请联系管理员授予查看组合、第三方连接查看和仓库清单查看权限。'" :empty="!visibleRows.length"
      :content-key="`${version}-${viewMode}-${pageSize}-${currentPage}-${keyword}-${availability}-${sortOrder}`"
      aria-label="整仓组合库存" loading-title="正在读取库存数据" error-title="组合库存读取失败"
      :empty-title="emptyTitle"
      :retry-text="canView && !denied ? '重新加载' : ''" @retry="retry">
      <ul class="inventory-list" :class="`is-${viewMode}`" :style="cardGridStyle" aria-label="组合明细">
        <li v-for="row in visibleRows" :key="row.id" class="bundle-row" @click="selectedBundle = row">
          <InventoryThumbnail class="bundle-cover" :src="row.img_url" />
          <div class="bundle-label">
            <button type="button" aria-haspopup="dialog" :aria-label="`查看 ${row.bundle_sku} 组合详情`">
              {{ row.bundle_name || '未提供组合名称' }}
            </button>
            <AppCopyText :text="row.bundle_sku" :label="`复制 SKU ${row.bundle_sku}`" />
          </div>
          <div class="bundle-summary">
            <div class="bundle-preview" :title="`共 ${row.items.length} 种子商品`">
              <template v-for="item in row.items.slice(0, previewLimit)" :key="item.product_sku">
                <div v-if="previewLimit > 3" class="bundle-part"
                  :title="`${item.product_name || item.product_sku} · 每套用量 ${item.required_quantity}`">
                  <InventoryThumbnail :src="item.img_url" :alt="item.product_name || item.product_sku" />
                  <span>×{{ item.required_quantity }}</span>
                </div>
                <InventoryThumbnail v-else :src="item.img_url" :alt="item.product_name || item.product_sku" />
              </template>
              <span v-if="row.items.length > previewLimit" class="bundle-more">+{{ row.items.length - previewLimit }}</span>
              <span v-else-if="!row.items.length">暂无子商品</span>
            </div>
            <AppStatusBadge :variant="row.available_sets ? 'success' : 'danger'">
              可组 <span class="bundle-count">{{ row.available_sets }}</span> 套
            </AppStatusBadge>
          </div>
        </li>
      </ul>
      <template #footer>
        <AppPagination v-if="snapshot && !error" :current-page="currentPage" :total-pages="totalPages"
          :total-items="filtered.length" :page-size="pageSize" :disabled="loading" aria-label="组合分页"
          item-label="个组合" @change="currentPage = $event" />
      </template>
    </AppDataRegion>

    <AppModal :model-value="!!selectedBundle" title="组合详情" size="large" @close="selectedBundle = null">
      <InventoryBundleItems v-if="selectedBundle" :bundle="selectedBundle" />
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

.bundle-row {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  align-items: center;
  gap: var(--space-3);
  padding: var(--space-3) var(--space-4);
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-control);
  background: var(--color-surface);
  color: var(--color-text-secondary);
  font-size: var(--font-size-secondary);
  overflow-wrap: anywhere;
  cursor: pointer;
  transition: var(--transition-hover);
}

.bundle-row:hover, .bundle-row:focus-within {
  border-color: var(--color-primary);
  box-shadow: var(--shadow-card-hover);
}

.bundle-label button {
  padding: 0;
  border: 0;
  background: transparent;
  text-align: start;
  overflow-wrap: anywhere;
  cursor: pointer;
  display: block;
  margin-bottom: var(--space-1);
  color: var(--color-heading);
  font-size: var(--font-size-body);
  font-weight: 600;
}

.bundle-summary {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2);
}

.bundle-preview {
  display: flex;
  align-items: center;
  min-height: 32px;
  gap: var(--space-1);
  margin-right: auto;
  font-size: var(--font-size-caption);
}

.bundle-preview .inventory-thumbnail, .bundle-more {
  width: 32px;
  border-radius: var(--radius-small);
}

.bundle-more {
  display: grid;
  place-items: center;
  min-height: 32px;
  background: var(--color-surface-muted);
  font-weight: 600;
}

.bundle-count {
  margin-inline: var(--space-1);
}

.is-list .bundle-preview {
  min-width: 156px;
}

@media (min-width: 821px) {
  .is-list .bundle-row {
    grid-template-columns: auto minmax(0, calc(35% - 48px - var(--space-3))) minmax(0, 1fr);
  }

  .is-list .bundle-summary {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(92px, 23%);
    justify-items: end;
  }

  .is-list .bundle-preview {
    min-width: 0;
    flex-wrap: wrap;
    gap: var(--space-2);
  }

  .bundle-part {
    position: relative;
  }

  .bundle-part .inventory-thumbnail, .is-list .bundle-more {
    width: 40px;
    min-height: 40px;
  }

  .bundle-part span {
    position: absolute;
    right: -2px;
    bottom: -2px;
    padding-inline: var(--space-1);
    border: 1px solid var(--color-surface);
    border-radius: var(--radius-small);
    color: var(--color-primary);
    background: var(--color-primary-soft);
    font-weight: 600;
    line-height: 16px;
  }

  .is-list .bundle-count {
    font-size: var(--font-size-card-title);
    font-variant-numeric: tabular-nums;
  }
}

.is-grid .bundle-row {
  grid-template-columns: minmax(0, 1fr);
  grid-template-rows: auto 1fr auto;
  align-items: start;
  padding: var(--space-3);
}

.is-grid .bundle-cover {
  width: min(100%, 168px);
  justify-self: center;
}

.is-grid .bundle-summary {
  flex-direction: column;
  align-items: flex-start;
}

.is-grid .bundle-preview .inventory-thumbnail, .is-grid .bundle-more {
  width: 26px;
  min-height: 26px;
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

  .is-list .bundle-row {
    grid-template-columns: auto minmax(0, 1fr);
    padding: var(--space-3);
  }

  .is-list .bundle-summary {
    grid-column: 1 / -1;
  }

  .is-grid .bundle-summary {
    gap: var(--space-1);
  }

  .is-list .bundle-preview {
    min-width: 0;
  }

  .is-grid .bundle-preview {
    width: 100%;
  }

  .is-grid .bundle-preview .inventory-thumbnail, .is-grid .bundle-more {
    width: min(26px, calc((100% - 3 * var(--space-1)) / 4));
    min-height: 0;
    aspect-ratio: 1;
  }
}
</style>
