<script setup lang="ts">
// 按仓库实时查询库存，点击库存行可查看该仓的 ERP 商品详情。

import { computed, onScopeDispose, ref } from 'vue'

import { getApiErrorMessage } from '@/api/error'
import { downloadBlob } from '@/api/file'
import AppButton from '@/components/actions/AppButton.vue'
import AppItemActionSlot from '@/components/actions/AppItemActionSlot.vue'
import AppRefreshButton from '@/components/actions/AppRefreshButton.vue'
import AppDataRegion from '@/components/data-display/AppDataRegion.vue'
import AppPagination from '@/components/data-display/AppPagination.vue'
import AppStatGroup from '@/components/data-display/AppStatGroup.vue'
import AppStatusBadge from '@/components/data-display/AppStatusBadge.vue'
import AppSearchInput from '@/components/forms/AppSearchInput.vue'
import AppSelect from '@/components/forms/AppSelect.vue'
import AppResponsiveFilterBar from '@/components/layout/AppResponsiveFilterBar.vue'
import AppViewSwitch from '@/components/navigation/AppViewSwitch.vue'
import { useMessage } from '@/composables/useMessage'
import { useStoredViewMode } from '@/composables/useStoredViewMode'
import { exportInventoryStockPage, getInventoryLiveStock } from '@/modules/inventory/api'
import { formatInventoryQuantity } from '@/modules/inventory/format'
import type { InventoryLiveStockPage } from '@/modules/inventory/types'
import { usePermissionStore } from '@/stores/permission'
import InventoryErpProductDialog from './components/InventoryErpProductDialog.vue'
import InventoryLiveStockStatus from './components/InventoryLiveStockStatus.vue'
import InventoryStockNavigation from './components/InventoryStockNavigation.vue'
import InventoryStockThumbnail from './components/InventoryStockThumbnail.vue'

// ============ 仓库、搜索和分页状态 ============
const viewMode = useStoredViewMode('estrella.inventory-management.view-mode', 'list')
const permissionStore = usePermissionStore()
const message = useMessage()
const selectedSourceId = ref('')
const isLoadingStockOptions = ref(true)
const searchInput = ref('')
// 刷新、翻页和重试沿用已提交的 SKU。
const submittedSku = ref('')
const page = ref(1)
const pageSize = ref(20)
const stock = ref<InventoryLiveStockPage | null>(null)
const detailSku = ref<string | null>(null)
const isLoading = ref(false)
const isUpdating = ref(false)
const isExporting = ref(false)
const errorMessage = ref('')
const contentVersion = ref(0)
let requestController: AbortController | undefined
let exportController: AbortController | undefined

onScopeDispose(() => {
  requestController?.abort()
  exportController?.abort()
})

const canExport = computed(
  () =>
    permissionStore.hasPermission('inventory.view') &&
    permissionStore.hasPermission('inventory.export_stock'),
)
const canExportCurrentPage = computed(
  () => canExport.value && stock.value !== null && !isLoading.value && !isUpdating.value,
)

const pageSizeOptions = [10, 20, 50, 100].map((value) => ({
  label: `每页 ${value} 条`,
  value: String(value),
}))
const statItems = computed(() => [
  { label: '库存记录', value: stock.value?.count, icon: 'bi bi-boxes' },
])
const rows = computed(() =>
  (stock.value?.results ?? []).map((row) => ({ ...row, badge: availableBadge(row.available) })),
)

function availableBadge(quantity: string | null) {
  const available = quantity === null ? NaN : Number(quantity)
  if (available > 0) return { label: '有库存', variant: 'success' } as const
  if (available < 0) return { label: '负库存', variant: 'danger' } as const
  if (available === 0) return { label: '无库存', variant: 'danger' } as const
  return { label: '未知', variant: 'neutral' } as const
}

// ============ 请求实时库存与切换仓库 ============
async function loadStock() {
  const sourceId = Number(selectedSourceId.value)
  if (!sourceId) return

  requestController?.abort()
  exportController?.abort()
  const controller = new AbortController()
  requestController = controller
  isUpdating.value = stock.value !== null
  isLoading.value = !isUpdating.value
  errorMessage.value = ''
  try {
    const response = await getInventoryLiveStock(
      sourceId,
      {
        external_sku: submittedSku.value || undefined,
        page: page.value,
        page_size: pageSize.value,
      },
      controller.signal,
    )
    // 即使已取消的请求后来返回，也不能更新当前仓库。
    if (controller.signal.aborted) return
    stock.value = response.data
    page.value = response.data.page
    contentVersion.value += 1
  } catch (error) {
    if (controller.signal.aborted) return
    stock.value = null
    errorMessage.value = getApiErrorMessage(error)
  } finally {
    if (!controller.signal.aborted) {
      requestController = undefined
      isLoading.value = false
      isUpdating.value = false
    }
  }
}

function changeSource(value: string) {
  if (value === selectedSourceId.value) return
  // 先取消旧仓请求并关闭详情，再开始读取新仓。
  requestController?.abort()
  exportController?.abort()
  selectedSourceId.value = value
  stock.value = null
  page.value = 1
  detailSku.value = null
  isLoading.value = false
  isUpdating.value = false
  errorMessage.value = ''
  contentVersion.value += 1
  if (value) void loadStock()
}

function submitSearch() {
  submittedSku.value = searchInput.value.trim()
  changePage(1)
}

function changePageSize(value: string) {
  pageSize.value = Number(value)
  changePage(1)
}

function changePage(value: number) {
  page.value = value
  void loadStock()
}

// ============ 导出当前已加载的库存页 ============
async function exportCurrentPage() {
  const currentStock = stock.value
  if (!canExportCurrentPage.value || !currentStock || isExporting.value) return

  const controller = new AbortController()
  exportController = controller
  isExporting.value = true
  try {
    const result = await exportInventoryStockPage(
      currentStock.source_id,
      {
        page: currentStock.page,
        page_size: currentStock.page_size,
        external_sku: submittedSku.value || undefined,
      },
      controller.signal,
    )
    // 切仓、翻页或重新查询时，取消旧范围的下载。
    if (!controller.signal.aborted && canExport.value) downloadBlob(result.blob, result.filename)
  } catch (error) {
    if (!controller.signal.aborted) {
      message.error(getApiErrorMessage(error), { title: '库存导出失败', duration: 5000 })
    }
  } finally {
    exportController = undefined
    isExporting.value = false
  }
}
</script>

<template>
  <section class="inventory-page">
    <header class="page-header">
      <AppStatGroup :items="statItems" aria-label="库存统计" />
      <div class="inventory-actions">
        <AppSearchInput
          v-model="searchInput"
          class="inventory-search"
          placeholder="精确搜索 ERP SKU"
          aria-label="精确搜索 ERP SKU"
          @search="submitSearch"
          @clear="submitSearch"
        />
        <AppButton
          v-if="canExport"
          variant="secondary"
          :disabled="!canExportCurrentPage"
          :loading="isExporting"
          loading-text="正在导出"
          @click="exportCurrentPage"
        >
          <template #icon><i class="bi bi-file-earmark-excel" aria-hidden="true"></i></template>
          导出当前页
        </AppButton>
      </div>
    </header>

    <AppResponsiveFilterBar :mobile-filters="false">
      <template #primary>
        <div class="stock-context">
          <InventoryStockNavigation
            :source-id="selectedSourceId"
            @update:source-id="changeSource"
            @update:loading="isLoadingStockOptions = $event"
          />
          <InventoryLiveStockStatus v-if="stock" :fetched-at="stock.fetched_at" />
        </div>
      </template>
      <template #filters>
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
          :disabled="isLoading || !selectedSourceId"
          :loading="isUpdating"
          @refresh="loadStock"
        />
      </template>
    </AppResponsiveFilterBar>

    <AppDataRegion
      scrollable
      :loading="isLoading || isLoadingStockOptions"
      :updating="isUpdating"
      :error="errorMessage"
      :empty="!rows.length"
      :content-key="`${viewMode}-${contentVersion}`"
      loading-title="正在加载库存"
      loading-description="正在查询当前仓库的 ERP 库存。"
      error-title="库存加载失败"
      retry-text="重试"
      :empty-title="selectedSourceId ? '暂无库存' : '请选择库存仓库'"
      :empty-description="
        selectedSourceId
          ? submittedSku
            ? '可以核对 ERP SKU 或清空搜索。'
            : ''
          : '可以在工具栏的下拉框中选定库存范围。'
      "
      empty-icon="bi bi-boxes"
      aria-label="库存数据列表"
      @retry="loadStock"
    >
      <div class="data-list stock-list" :class="`is-${viewMode}`">
        <div v-if="viewMode === 'list'" class="inventory-columns" aria-hidden="true">
          <span>ERP 商品</span>
          <span>可用库存</span>
          <span>总库存</span>
          <span class="secondary-metric">待上架</span>
          <span class="secondary-metric">备货 / 调拨</span>
          <span>状态</span>
        </div>
        <article
          v-for="(record, index) in rows"
          :key="`${record.external_sku}-${index}`"
          class="data-row"
          @click="detailSku = record.external_sku"
        >
          <div class="stock-product">
            <InventoryStockThumbnail :url="record.image_url" />
            <button type="button" class="row-identity stock-detail-trigger" aria-haspopup="dialog">
              <strong :title="record.product_name || record.external_sku">{{
                record.product_name || record.external_sku
              }}</strong>
              <span :title="record.external_sku">{{
                record.product_name
                  ? record.external_sku
                  : `ERP 站点 ${record.external_site_code || '—'}`
              }}</span>
            </button>
          </div>
          <div class="metric available-metric">
            <span>可用</span><strong>{{ formatInventoryQuantity(record.available) }}</strong>
          </div>
          <div class="metric total-metric">
            <span>总库存</span><strong>{{ formatInventoryQuantity(record.total) }}</strong>
          </div>
          <div class="metric secondary-metric waiting-metric">
            <span>待上架</span
            ><strong>{{ formatInventoryQuantity(record.waiting_for_shelf) }}</strong>
          </div>
          <div class="metric secondary-metric movement-metric">
            <span>备货 / 调拨</span>
            <strong>
              {{ formatInventoryQuantity(record.preparing) }} /
              {{ formatInventoryQuantity(record.transferring) }}
            </strong>
          </div>
          <AppStatusBadge
            v-if="viewMode === 'list'"
            class="row-state"
            :variant="record.badge.variant"
          >
            {{ record.badge.label }}
          </AppStatusBadge>
          <AppItemActionSlot v-else view-mode="grid">
            <AppStatusBadge :variant="record.badge.variant">{{
              record.badge.label
            }}</AppStatusBadge>
          </AppItemActionSlot>
        </article>
      </div>

      <template #footer>
        <AppPagination
          :current-page="page"
          :total-pages="Math.min(stock?.total_pages ?? 1, 2000)"
          :total-items="stock?.count ?? 0"
          :page-size="pageSize"
          item-label="条库存"
          :disabled="isLoading || isUpdating || !stock"
          :loading="isLoading"
          aria-label="库存列表分页"
          @change="changePage"
        />
      </template>
    </AppDataRegion>

    <InventoryErpProductDialog
      :source-id="Number(selectedSourceId)"
      :external-sku="detailSku"
      @close="detailSku = null"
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

.page-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-4);
}

.inventory-search {
  flex: 1 1 12rem;
  width: 100%;
  max-width: 330px;
  min-width: min(100%, 12rem);
}

.inventory-actions {
  display: flex;
  flex: 1;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: var(--space-2);
}

.page-size-filter {
  width: 128px;
}

.stock-context {
  display: flex;
  min-width: 0;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--space-2) var(--space-4);
}

.data-list {
  display: grid;
  gap: var(--space-2);
  --inventory-status-width: calc(var(--space-10) + var(--space-5));
}

.stock-list.is-list {
  --inventory-columns: minmax(0, 1.7fr) repeat(4, minmax(0, 1fr))
    minmax(var(--inventory-status-width), 1fr);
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

.data-list.is-list .metric > span {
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

.row-state {
  justify-self: start;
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
  cursor: pointer;
}

.row-identity,
.metric {
  display: grid;
  min-width: 0;
  gap: var(--space-1);
}

.row-identity strong {
  overflow: hidden;
  color: var(--color-heading);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.row-identity span,
.metric span {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

.metric strong {
  color: var(--color-heading);
  font-size: var(--font-size-body);
}

@media (min-width: 761px) {
  .stock-list.is-grid {
    height: 100%;
    grid-auto-rows: minmax(max-content, calc((100% - 2 * var(--space-3)) / 3));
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

  .is-list .secondary-metric {
    display: none;
  }

  .stock-list.is-list {
    --inventory-columns: minmax(0, 1.6fr) repeat(2, minmax(0, 1fr))
      minmax(var(--inventory-status-width), 1fr);
  }
}

@media (max-width: 640px) {
  .inventory-page {
    gap: var(--space-3);
  }

  .inventory-search {
    max-width: none;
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

  .stock-detail-trigger > span {
    display: block;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .data-list.is-list .data-row,
  .inventory-columns {
    gap: var(--space-2);
    padding-inline: var(--space-2);
  }
}
</style>
