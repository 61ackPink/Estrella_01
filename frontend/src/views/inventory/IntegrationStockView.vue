<script setup lang="ts">
// 新版库存按仓读取一次，搜索、筛选和翻页在浏览器内完成。
import { computed, ref, shallowRef, watch } from 'vue'
import { usePermissionStore } from '@/stores/permission'
import { useMessage } from '@/composables/useMessage'
import { getIntegrationStock } from '@/modules/inventory/api'
import type { IntegrationStockRow, ProductMapping, StockMappingFields } from '@/modules/inventory/types'
import { useInventoryQuery } from '@/modules/inventory/useInventoryQuery'
import InventoryThumbnail from './InventoryThumbnail.vue'
import InventoryWarehouseFilters from './InventoryWarehouseFilters.vue'
import InventoryMappingDialog from './InventoryMappingDialog.vue'

const permissions = usePermissionStore()
const message = useMessage()
const mappingFilter = ref('all')
const mappingOptions = [
  { label: '全部关联状态', value: 'all' },
  { label: '已关联', value: 'mapped' },
  { label: '未关联', value: 'unmapped' },
]

const {
  canView, denied, error, loading, connectionId, warehouseCode, selectedWarehouseId,
  connectionOptions, warehouseOptions, selectedWarehouseLabel, selectionEmptyTitle,
  chooseConnection, chooseWarehouse, refreshStock, retry,
  snapshot, selectedRow: selectedProduct, keyword, availability, sortOrder, version,
  viewMode, cardGridStyle, pageSize, pageSizeOptions, changePageSize, currentPage,
  filtered, visibleRows, totalPages, readTime, readClock,
} = useInventoryQuery<IntegrationStockRow>({
  permissionCode: 'inventory.stock.view',
  viewModeKey: 'estrella.integration-stock.view-mode',
  stockLabel: '库存',
  fetchStock: getIntegrationStock,
  nameOf: (row) => row.product_name || row.product_name_en || row.product_sku,
  quantityOf: (row) => row.available_quantity,
  /** 海外仓和内部商品都能搜到，关联状态和库存状态同时生效。 */
  matches(item, term, status) {
    if (mappingFilter.value !== 'all' && item.is_mapped !== (mappingFilter.value === 'mapped')) return false
    const matches = item.product_sku.toLowerCase().includes(term) ||
      (item.internal_sku ?? '').toLowerCase().includes(term) ||
      (item.internal_name ?? '').toLowerCase().includes(term) ||
      (item.product_name ?? '').toLowerCase().includes(term) ||
      (item.product_name_en ?? '').toLowerCase().includes(term)
    if (!matches) return false
    if (status === 'available') return (item.available_quantity ?? 0) > 0
    if (status === 'empty') return item.available_quantity !== null && item.available_quantity <= 0
    return true
  },
})

const mappingTarget = shallowRef<IntegrationStockRow | null>(null)
const canManage = computed(() => permissions.hasPermission('inventory.product_mapping.manage'))
const siteCode = computed(() => snapshot.value?.warehouse.site_code?.trim() || '')
const filterCount = computed(() => Number(availability.value !== 'all') + Number(mappingFilter.value !== 'all'))

watch(mappingFilter, () => { currentPage.value = 1 })
watch([connectionId, warehouseCode], () => { mappingFilter.value = 'all' })
// 换仓或权限变化时关闭关联弹窗，避免操作旧仓里的商品。
watch([snapshot, canManage], () => { mappingTarget.value = null })

/** 手机筛选弹窗一次重置两项状态，保留当前仓库。 */
function resetFilters() {
  availability.value = 'all'
  mappingFilter.value = 'all'
}

/** 当前快照只属于一个连接和站点，所有相同海外仓 SKU 的行一起更新。 */
function applyMapping(mapping: ProductMapping | null) {
  const stock = snapshot.value
  const row = mappingTarget.value
  if (!stock || !row || !canManage.value) return
  // 保存响应里的 product_name 是内部商品名，不能覆盖海外仓原名。
  const fields: StockMappingFields = {
    is_mapped: !!mapping,
    mapping_id: mapping?.id ?? null,
    product_id: mapping?.product_id ?? null,
    internal_sku: mapping?.internal_sku ?? null,
    internal_name: mapping?.product_name ?? null,
  }
  // 与后端匹配规则一致，只在比较时去掉首尾空格，不改显示、复制和提交的原值。
  const sku = row.product_sku.trim()
  const results = stock.results.map(item => item.product_sku.trim() === sku ? { ...item, ...fields } : item)
  snapshot.value = { ...stock, results }
  // 关联状态变化后，原来的最后一页可能已经没有匹配项。
  currentPage.value = Math.min(currentPage.value, totalPages.value)
  message.success(mapping ? '商品关联已保存' : '已解除商品关联')
}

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
const statistics = computed(() => [
  { label: '商品总数', value: snapshot.value?.count, icon: 'bi bi-box-seam' },
  { label: '可用', value: snapshot.value?.results.filter((row) => (row.available_quantity ?? 0) > 0).length,
    icon: 'bi bi-check-circle', variant: 'success' as const },
  { label: '缺货', value: snapshot.value?.results.filter((row) => row.available_quantity !== null && row.available_quantity <= 0).length,
    icon: 'bi bi-exclamation-circle', variant: 'danger' as const },
])
const emptyTitle = computed(() => selectionEmptyTitle.value ||
  (!warehouseCode.value ? '请选择仓库查看实时库存'
    : keyword.value || filterCount.value ? '没有匹配的库存明细' : '该仓暂无库存明细'))
</script>

<template>
  <section class="inventory-page">
    <template v-if="canView && !denied">
      <header class="inventory-header">
        <AppStatGroup :items="statistics" aria-label="库存统计" />
        <AppSearchInput v-model="keyword" class="inventory-search" :disabled="!snapshot"
          placeholder="搜索海外仓或内部商品的 SKU、名称" aria-label="搜索库存 SKU 或商品名" />
      </header>
      <AppResponsiveFilterBar mobile-filter-label="库存筛选" wrap-on-desktop
        :active-filter-count="filterCount" :can-reset="filterCount > 0" @reset="resetFilters">
        <template #filters>
          <InventoryWarehouseFilters :connection-id="connectionId" :warehouse-code="warehouseCode"
            :connection-options="connectionOptions" :warehouse-options="warehouseOptions"
            @change-connection="chooseConnection" @change-warehouse="chooseWarehouse" />
          <AppFilterField label="库存状态">
            <AppSelect v-model="availability" class="inventory-availability" :options="availabilityOptions"
              :disabled="!snapshot" aria-label="库存状态" />
          </AppFilterField>
          <AppFilterField label="关联状态">
            <AppSelect v-model="mappingFilter" class="inventory-availability" :options="mappingOptions"
              :disabled="!snapshot" aria-label="关联状态" />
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
      :content-key="`${version}-${viewMode}-${pageSize}-${currentPage}-${keyword}-${availability}-${mappingFilter}-${sortOrder}`"
      aria-label="单仓实时库存" loading-title="正在读取库存数据" error-title="库存数据读取失败"
      :empty-title="emptyTitle"
      :retry-text="canView && !denied ? '重新加载' : ''" @retry="retry">
      <ul class="inventory-list" :class="`is-${viewMode}`" :style="cardGridStyle" aria-label="库存明细">
        <li v-for="(item, index) in visibleRows" :key="index" class="inventory-row"
          :class="`app-data-${viewMode}`" @click="selectedProduct = item">
          <div class="inventory-product">
            <InventoryThumbnail :src="item.image_url" />
            <div>
              <div class="stock-title">
                <button type="button" class="app-data-trigger" aria-haspopup="dialog"
                  :aria-label="`查看 ${item.product_sku} 商品详情`">
                  {{ item.product_name || item.product_name_en || '未提供商品名称' }}
                </button>
                <!-- 关联操作单独打开，不触发整行的商品详情。 -->
                <AppIconButton v-if="canManage && siteCode" class="mapping-trigger" size="small"
                  :label="(item.is_mapped ? '修改关联' : '建立关联') + ' · ' + item.product_sku"
                  aria-haspopup="dialog" :disabled="loading" @click.stop="mappingTarget = item">
                  <i class="bi bi-link-45deg" :class="{ 'is-mapped': item.is_mapped }" aria-hidden="true"></i>
                </AppIconButton>
              </div>
              <AppCopyText :text="item.product_sku" :label="`复制 SKU ${item.product_sku}`" />
            </div>
          </div>
          <div class="stock-mapping">
            <AppStatusBadge :variant="item.is_mapped ? 'success' : 'neutral'" compact>
              {{ item.is_mapped ? '已关联' : '未关联' }}
            </AppStatusBadge>
            <span v-if="item.is_mapped">{{ item.internal_sku || item.internal_name }}</span>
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
          <div><dt>关联状态</dt><dd>{{ selectedProduct.is_mapped ? '已关联' : '未关联' }}</dd></div>
          <div><dt>仓库站点</dt><dd>{{ siteCode || '缺少站点编码，无法关联' }}</dd></div>
          <div><dt>内部商品名称</dt><dd>{{ selectedProduct.internal_name || '—' }}</dd></div>
          <div><dt>内部 SKU</dt><dd>{{ selectedProduct.internal_sku || '—' }}</dd></div>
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
    <!-- 同一仓内保留公共弹窗，让它自己播放打开和关闭动画。 -->
    <InventoryMappingDialog v-if="snapshot && canManage" :key="`${snapshot.connection_id}-${snapshot.warehouse.id}`"
      :row="mappingTarget" :connection-id="snapshot.connection_id"
      :warehouse-id="snapshot.warehouse.id" :site-code="siteCode"
      @close="mappingTarget = null" @saved="applyMapping" />
  </section>
</template>

<style scoped src="./inventory-query.css"></style>
<style scoped>
.inventory-row {
  cursor: pointer;
  position: relative;
  display: grid;
  grid-template-columns: minmax(0, 2fr) minmax(0, 1fr) minmax(0, 3fr);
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

.stock-title {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-1);
}

.stock-title .app-data-trigger {
  min-width: 0;
}

.mapping-trigger {
  margin: calc(-1 * var(--space-1)) calc(-1 * var(--space-1)) 0 0;
}

.mapping-trigger i {
  color: var(--color-danger);
  font-size: var(--font-size-section-title);
}

.mapping-trigger .is-mapped {
  color: var(--color-success);
}

.stock-mapping {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-1) var(--space-2);
  font-size: var(--font-size-secondary);
  color: var(--color-text-secondary);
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

@media (max-width: 820px) {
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
