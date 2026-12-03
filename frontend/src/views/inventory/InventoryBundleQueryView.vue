<script setup lang="ts">
// 这个页面负责：按所选仓库分页读取组合商品和当前可组套数。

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
import { useStoredViewMode } from '@/composables/useStoredViewMode'
import { getInventoryBundles } from '@/modules/inventory/api'
import type { InventoryBundleDetailQuery, InventoryBundlePage, InventoryBundleRow } from '@/modules/inventory/types'
import { useInventoryWarehouseSelection } from '@/modules/inventory/useInventoryWarehouseSelection'
import InventoryBundleDetailDialog from '@/views/inventory/InventoryBundleDetailDialog.vue'
import InventoryThumbnail from '@/views/inventory/InventoryThumbnail.vue'
import InventoryWarehouseFilters from '@/views/inventory/InventoryWarehouseFilters.vue'

const bundles = shallowRef<InventoryBundlePage | null>(null)
const detailSelection = shallowRef<InventoryBundleDetailQuery | null>(null)
const viewMode = useStoredViewMode('estrella.inventory-bundle-query.view-mode', 'list')
const { cardGridStyle, pageSize, pageSizeOptions, changePageSize } = useCardPagination(
  viewMode,
  [[2200, 10], [1940, 8], [1720, 7], [1510, 6], [1300, 5], [1100, 4], [661, 3], [0, 2]],
  [5, 20, 50, 100],
  20,
)
const pendingPage = ref(1)
const contentVersion = ref(0)
const keyword = ref('')
const availability = ref('all')
const filteredPage = ref(1)
const filterSnapshot = shallowRef<InventoryBundleRow[] | null>(null)
const availabilityOptions = [
  { label: '全部套数', value: 'all' },
  { label: '有可用套数', value: 'available' },
  { label: '无可用套数', value: 'unavailable' },
]
const {
  canView, denied, error, loading,
  connectionId, warehouseCode, connectionOptions, warehouseOptions, selectedWarehouseLabel,
  selectionEmptyTitle, selectionEmptyDescription,
  chooseConnection, chooseWarehouse, retryOptions,
  beginRequest, finishRequest, isCurrent, showError,
} = useInventoryWarehouseSelection({
  permissionCode: 'inventory_bundles.view',
  clearResults: clearBundles,
  readFirstPage: () => void loadPage(1),
})

const normalizedKeyword = computed(() => keyword.value.trim().toLowerCase())
const hasFilters = computed(() => !!normalizedKeyword.value || availability.value !== 'all')
const filteredRows = computed(() => (filterSnapshot.value ?? []).filter((item) => {
  const matchesKeyword = item.bundle_sku.toLowerCase().includes(normalizedKeyword.value) ||
    item.name.toLowerCase().includes(normalizedKeyword.value)
  if (!matchesKeyword) return false
  if (availability.value === 'available') return item.available_quantity > 0
  if (availability.value === 'unavailable') return item.available_quantity === 0
  return true
}))
const totalPages = computed(() => hasFilters.value
  ? Math.max(1, Math.ceil(filteredRows.value.length / pageSize.value))
  : (bundles.value?.total_pages ?? 1))
const currentPage = computed(() => hasFilters.value
  ? Math.min(filteredPage.value, totalPages.value)
  : (bundles.value?.page ?? 1))
const visibleRows = computed(() => {
  if (!hasFilters.value) return bundles.value?.results ?? []
  const start = (currentPage.value - 1) * pageSize.value
  return filteredRows.value.slice(start, start + pageSize.value)
})
const hasPageData = computed(() => hasFilters.value ? filterSnapshot.value !== null : bundles.value !== null)
const emptyTitle = computed(() =>
  selectionEmptyTitle.value || (!warehouseCode.value ? '请选择仓库查看组合'
    : hasFilters.value ? '没有符合条件的组合' : '该仓暂无组合商品'),
)
const statItems = computed(() => [
  { label: '组合总数', value: filterSnapshot.value?.length ?? bundles.value?.count, icon: 'bi bi-box-seam' },
])

/** 换账号或仓库时清掉旧结果，避免在新仓下显示上一个仓的套数。 */
function clearBundles() {
  detailSelection.value = null
  bundles.value = null
  pendingPage.value = 1
  keyword.value = ''
  availability.value = 'all'
  filterSnapshot.value = null
}

/** 打开当前仓列表里的组合，同时记下这次请求所用的仓库。 */
function openDetail(row: InventoryBundleRow) {
  if (!canView.value || denied.value || connectionId.value === null || !warehouseCode.value ||
    !visibleRows.value.includes(row)) return
  detailSelection.value = {
    connection_id: connectionId.value,
    warehouse_code: warehouseCode.value,
    bundle_id: row.bundle_id,
  }
}

/** 每次只读取所选仓的一页，忽略切仓前尚未完成的请求。 */
async function loadPage(page: number): Promise<void> {
  if (!canView.value || denied.value || connectionId.value === null || !warehouseCode.value) return
  const requestRevision = beginRequest()
  pendingPage.value = page
  try {
    const { data } = await getInventoryBundles({
      connection_id: connectionId.value,
      warehouse_code: warehouseCode.value,
      page,
      page_size: pageSize.value,
    })
    if (!isCurrent(requestRevision)) return
    // 组合总数可能缩小，后端会用空列表表示超出末页。回第一页重新读取。
    if (page > 1 && page > data.total_pages) return loadPage(1)
    bundles.value = data
    contentVersion.value += 1
  } catch (cause) {
    if (isCurrent(requestRevision)) showError(cause)
  } finally {
    finishRequest(requestRevision)
  }
}

/** 搜索和筛选需要全仓数据。只有翻齐且总数一致，才显示结果。 */
async function loadFilterSnapshot(forceRefresh = false) {
  if (!canView.value || denied.value || connectionId.value === null || !warehouseCode.value) return
  // 当前页已经包含全部组合时，可以直接筛选，省去一次请求。
  const firstPage = bundles.value
  if (!forceRefresh && firstPage?.page === 1 && firstPage.results.length === firstPage.count) {
    filterSnapshot.value = firstPage.results
    return
  }

  const requestRevision = beginRequest()
  const query = { connection_id: connectionId.value, warehouse_code: warehouseCode.value, page_size: 100 }
  const changedMessage = '组合清单在读取期间发生变化，请重新加载。'
  try {
    const { data: first } = await getInventoryBundles({ ...query, page: 1 })
    if (!isCurrent(requestRevision) || !hasFilters.value) return
    const results = [...first.results]
    for (let page = 2; page <= first.total_pages; page += 1) {
      const { data } = await getInventoryBundles({ ...query, page })
      if (!isCurrent(requestRevision) || !hasFilters.value) return
      if (data.count !== first.count || data.total_pages !== first.total_pages) {
        error.value = changedMessage
        return
      }
      results.push(...data.results)
    }
    if (results.length !== first.count || new Set(results.map((item) => item.bundle_id)).size !== first.count) {
      error.value = changedMessage
      return
    }
    filterSnapshot.value = results
    contentVersion.value += 1
  } catch (cause) {
    if (isCurrent(requestRevision) && hasFilters.value) showError(cause)
  } finally {
    finishRequest(requestRevision)
  }
}

watch([normalizedKeyword, availability], () => { filteredPage.value = 1 })
watch(hasFilters, (active) => {
  if (active && !filterSnapshot.value) void loadFilterSnapshot()
  if (!active && bundles.value) {
    // 筛选状态只在前端分页，返回普通列表时补读新的每页条数。
    if (bundles.value.page_size !== pageSize.value) void loadPage(1)
    else error.value = ''
  }
})

/** 按控件选中的有效值设置套数筛选条件。 */
function changeAvailability(value: string) {
  if (availabilityOptions.some((option) => option.value === value)) availability.value = value
}

/** 普通浏览按页查后端，筛选结果从已经读齐的数据中分页。 */
function changePage(page: number) {
  if (hasFilters.value) filteredPage.value = page
  else void loadPage(page)
}

// 切换视图、改档位或跨过卡片列数断点时，从新规格的第一页开始。
watch(pageSize, () => changePage(1))

/** 先重试失败的选项请求，选项已经就绪时重读刚才失败的页。 */
function retry() {
  if (!canView.value || denied.value || loading.value || retryOptions()) return
  if (hasFilters.value) void loadFilterSnapshot(true)
  else void loadPage(pendingPage.value)
}

/** 普通浏览刷新当前页，筛选时重新读取所有页。 */
function refresh() {
  if (loading.value) return
  if (hasFilters.value) {
    void loadFilterSnapshot(true)
    return
  }
  filterSnapshot.value = null
  void loadPage(error.value ? pendingPage.value : (bundles.value?.page ?? 1))
}
</script>

<template>
  <section class="bundle-page">
    <template v-if="canView && !denied">
      <header class="bundle-header">
        <AppStatGroup :items="statItems" aria-label="组合统计" />
        <AppSearchInput class="bundle-search" v-model="keyword" :disabled="!bundles"
          placeholder="搜索组合 SKU 或名称" aria-label="搜索组合 SKU 或名称" />
      </header>
      <AppResponsiveFilterBar mobile-filter-label="组合筛选" wrap-on-desktop
        :active-filter-count="availability === 'all' ? 0 : 1"
        :can-reset="availability !== 'all'" @reset="changeAvailability('all')">
        <template #filters>
          <InventoryWarehouseFilters :connection-id="connectionId" :warehouse-code="warehouseCode"
            :connection-options="connectionOptions" :warehouse-options="warehouseOptions"
            @change-connection="chooseConnection" @change-warehouse="chooseWarehouse" />
          <AppFilterField label="可用套数">
            <AppSelect class="bundle-availability" :model-value="availability" :options="availabilityOptions"
              :disabled="!bundles" aria-label="可用套数" @update:model-value="changeAvailability" />
          </AppFilterField>
        </template>
        <template #tools>
          <AppSelect class="bundle-page-size" :model-value="String(pageSize)" :options="pageSizeOptions"
            :disabled="!warehouseCode || loading" aria-label="每页组合条数"
            @update:model-value="changePageSize" />
          <AppRefreshButton label="刷新组合" :disabled="!warehouseCode" :loading="loading" @refresh="refresh" />
          <AppViewSwitch v-model="viewMode" aria-label="组合显示方式" />
        </template>
      </AppResponsiveFilterBar>
      <span v-if="selectedWarehouseLabel" class="bundle-current-warehouse">{{ selectedWarehouseLabel }}</span>
    </template>

    <AppDataRegion class="bundle-data" :loading="loading && !hasPageData" :updating="loading && hasPageData"
      :error="canView ? error : '当前账号没有组合查看权限。'" :empty="!visibleRows.length"
      :content-key="`${contentVersion}-${currentPage}-${normalizedKeyword}-${availability}`"
      aria-label="当前仓组合商品" loading-title="正在读取组合数据"
      :error-title="!canView || denied ? '无法查看组合' : '组合数据读取失败'"
      :empty-title="emptyTitle" :empty-description="selectionEmptyDescription"
      :retry-text="!canView || denied ? '' : '重新加载'" @retry="retry">
      <ul class="bundle-list" :class="`is-${viewMode}`" :style="cardGridStyle" aria-label="组合商品列表">
        <li v-for="item in visibleRows" :key="item.bundle_id" class="bundle-row">
          <!-- 整行是详情入口，SKU 复制按钮处理自己的点击。 -->
          <button type="button" class="bundle-detail-trigger" aria-haspopup="dialog"
            :aria-label="`查看详情：${item.bundle_sku}`" @click="openDetail(item)" />
          <div class="bundle-product">
            <InventoryThumbnail class="bundle-thumbnail" :src="item.image_url" />
            <div>
              <strong>{{ item.name || '未命名组合' }}</strong>
              <AppCopyText class="bundle-sku" :text="item.bundle_sku" :label="`复制组合 SKU ${item.bundle_sku}`" />
            </div>
          </div>
          <dl class="bundle-quantity">
            <dt class="bundle-label">可用套数</dt>
            <dd :class="{ 'has-stock': item.available_quantity > 0 }">{{ item.available_quantity }}</dd>
          </dl>
        </li>
      </ul>
      <template #footer>
        <AppPagination v-if="hasPageData && !error" :current-page="currentPage" :total-pages="totalPages"
          :total-items="hasFilters ? filteredRows.length : (bundles?.count ?? 0)"
          :page-size="hasFilters ? pageSize : (bundles?.page_size ?? pageSize)" :disabled="loading"
          item-label="条组合" aria-label="组合分页" @change="changePage" />
      </template>
    </AppDataRegion>
    <InventoryBundleDetailDialog :selection="detailSelection" :warehouse-label="selectedWarehouseLabel ?? ''"
      @close="detailSelection = null" />
  </section>
</template>

<style scoped>
.bundle-page {
  display: flex;
  width: 100%;
  min-height: var(--admin-page-min-height);
  flex-direction: column;
  gap: var(--space-4);
  font-family: var(--font-family-base);
}

.bundle-page-size {
  width: 150px;
}

.bundle-header {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
}

.bundle-search {
  width: min(320px, 100%);
  min-width: 0;
  margin-inline-start: auto;
}

.bundle-availability {
  width: 148px;
}

.bundle-current-warehouse {
  display: none;
  color: var(--color-text-secondary);
  font-size: var(--font-size-secondary);
  overflow-wrap: anywhere;
}

.bundle-data {
  overflow-x: clip;
}

.bundle-list {
  display: grid;
  gap: var(--space-3);
  margin: 0;
  padding: 0;
  list-style: none;
}

.bundle-list.is-grid {
  grid-template-columns: repeat(var(--card-columns), minmax(0, 1fr));
}

.bundle-row {
  position: relative;
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 12rem);
  align-items: center;
  gap: var(--space-3) var(--space-4);
  padding: var(--space-3) var(--space-4);
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-control);
  background: var(--color-surface);
  overflow-wrap: anywhere;
  transition: var(--transition-hover);
}

.bundle-product {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  align-items: center;
  gap: var(--space-2);
}

.bundle-detail-trigger {
  position: absolute;
  inset: 0;
  padding: 0;
  border: 0;
  border-radius: inherit;
  background: transparent;
  cursor: pointer;
}

.is-grid .bundle-row:has(.bundle-detail-trigger:is(:hover, :focus-visible)) {
  border-color: var(--color-hover-border);
  box-shadow: var(--shadow-card-hover);
}

.is-list .bundle-row:has(.bundle-detail-trigger:is(:hover, :focus-visible)) {
  background: var(--color-hover-background);
  box-shadow: inset 3px 0 0 var(--color-primary), inset 0 0 0 1px var(--color-hover-border);
}

.bundle-sku {
  position: relative;
  z-index: 1;
}

.is-grid .bundle-row {
  grid-template-columns: minmax(0, 1fr);
  grid-template-rows: 1fr auto;
  align-items: start;
  padding: var(--space-3);
}

.is-grid .bundle-product {
  grid-template-columns: minmax(0, 1fr);
}

.is-grid .bundle-thumbnail {
  width: min(100%, 168px);
  justify-self: center;
}

.bundle-product strong {
  display: block;
  margin-bottom: var(--space-1);
  color: var(--color-heading);
  font-size: var(--font-size-body);
}

.bundle-label {
  color: var(--list-label-color);
  font-size: var(--font-size-caption);
}

.bundle-quantity {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: var(--space-2);
}

.is-grid .bundle-quantity {
  justify-content: space-between;
}

.bundle-quantity,
.bundle-quantity dd {
  margin: 0;
}

.bundle-quantity dd {
  padding: var(--space-1) var(--space-2);
  border-radius: var(--radius-small);
  color: var(--color-status-disabled);
  background: var(--color-status-disabled-background);
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  text-align: center;
}

.bundle-quantity dd.has-stock {
  color: var(--color-status-success);
  background: var(--color-status-success-background);
}

@media (max-width: 820px) {
  .bundle-header {
    flex-direction: column;
    align-items: stretch;
  }

  .bundle-search,
  .bundle-availability {
    width: 100%;
  }

  .bundle-page-size {
    display: none;
  }

  .bundle-current-warehouse {
    display: inline;
  }
}

@media (max-width: 640px) {
  .bundle-list.is-grid {
    gap: var(--space-2);
  }

  .is-list .bundle-row {
    grid-template-columns: minmax(0, 1fr) auto;
  }

}

@media (hover: none) {
  .bundle-list:is(.is-grid, .is-list) .bundle-row:has(.bundle-detail-trigger:hover:not(:focus-visible)) {
    border-color: var(--color-divider);
    background: var(--color-surface);
    box-shadow: none;
  }
}

@media (prefers-reduced-motion: reduce) {
  .bundle-row {
    transition: none;
  }
}
</style>
