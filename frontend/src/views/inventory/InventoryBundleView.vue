<script setup lang="ts">
// 组合库存按仓读取一次，搜索、筛选和翻页在浏览器内完成。
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useMessage } from '@/composables/useMessage'
import { getApiErrorMessage } from '@/api/error'
import { usePermissionStore } from '@/stores/permission'
import InventoryBundleItems from './InventoryBundleItems.vue'
import { getBundleStock, syncBundles } from '@/modules/inventory/api'
import type { InventoryBundle } from '@/modules/inventory/types'
import { useInventoryQuery } from '@/modules/inventory/useInventoryQuery'
import InventoryThumbnail from './InventoryThumbnail.vue'
import InventoryWarehouseFilters from './InventoryWarehouseFilters.vue'

const {
  canView, denied, error, loading, connectionId, warehouseCode, selectedWarehouseId,
  connectionOptions, warehouseOptions, selectedWarehouseLabel, selectionEmptyTitle,
  chooseConnection, chooseWarehouse, loadStock, refreshStock, retry,
  snapshot, selectedRow: selectedBundle, keyword, normalizedKeyword, availability, sortOrder, version,
  viewMode, cardGridStyle, pageSize, pageSizeOptions, changePageSize, currentPage,
  filtered, visibleRows, totalPages, readTime, readClock,
} = useInventoryQuery<InventoryBundle>({
  permissionCode: 'inventory.bundles.view',
  optionPermissions: ['integrations.connection.view', 'warehouse.catalog.view'],
  viewModeKey: 'estrella.inventory-bundles.view-mode',
  stockLabel: '组合库存',
  fetchStock: getBundleStock,
  nameOf: (row) => row.bundle_name || row.bundle_sku,
  quantityOf: (row) => row.available_sets,
  /** 按可组套数筛选，同时查找组合和子商品的名称及 SKU。 */
  matches(row, term, status) {
    if (status === 'available' && row.available_sets === 0) return false
    if (status === 'empty' && row.available_sets > 0) return false
    // 子商品命中时保留整个组合，展开后仍能看到其他子商品。
    return !term || row.bundle_sku.toLowerCase().includes(term)
      || row.bundle_name?.toLowerCase().includes(term)
      || row.items.some((item) => item.product_sku.toLowerCase().includes(term)
        || item.product_name?.toLowerCase().includes(term))
  },
})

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
const syncing = ref(new Set<number>())
let disposed = false
onBeforeUnmount(() => { disposed = true })

const canSync = computed(() => permissions.hasPermission('inventory.bundles.sync'))
const isSyncing = computed(() => connectionId.value !== null && syncing.value.has(connectionId.value))
const syncOptions = [
  { label: '增量同步', value: 'incremental' },
  { label: '全量同步', value: 'full' },
]
const confirmFullSync = ref(false)
const syncDisabled = computed(() => connectionId.value === null || isSyncing.value || confirmFullSync.value)

// 确认只对打开弹窗时的账号有效，切换账号或失去权限就取消。
watch([connectionId, canSync, canView, denied], () => { confirmFullSync.value = false })

const statistics = computed(() => [
  { label: '组合总数', value: snapshot.value?.count, icon: 'bi bi-box-seam' },
  { label: '可组套', value: snapshot.value?.results.filter((row) => row.available_sets > 0).length,
    icon: 'bi bi-check-circle', variant: 'success' as const },
  { label: '缺货', value: snapshot.value?.results.filter((row) => row.available_sets === 0).length,
    icon: 'bi bi-exclamation-circle', variant: 'danger' as const },
])
const emptyTitle = computed(() => selectionEmptyTitle.value ||
  (!warehouseCode.value ? '请选择仓库查看组合库存'
    : normalizedKeyword.value || availability.value !== 'all' ? '没有匹配的组合' : '该仓暂无组合'))

/** 主按钮和菜单里的增量同步直接执行，全量同步先等用户确认。 */
function chooseSyncMode(mode: string) {
  if (syncDisabled.value || !canSync.value || !canView.value || denied.value) return
  if (mode === 'full') confirmFullSync.value = true
  else if (mode === 'incremental') void syncCurrentConnection('incremental')
}

/** 确认后收起弹窗，让按钮显示同步进度。 */
function startFullSync() {
  if (!confirmFullSync.value) return
  confirmFullSync.value = false
  void syncCurrentConnection('full')
}

/** 两种同步共用连接级防重，切到别的账号后不刷新它的仓库。 */
async function syncCurrentConnection(mode: 'incremental' | 'full') {
  const id = connectionId.value
  if (id === null || !canView.value || denied.value || !canSync.value || syncing.value.has(id)) return
  syncing.value.add(id)
  try {
    const { data } = await syncBundles(id, mode)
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

// 组合页切换视图时，即使每页条数相同也回到第一页。
watch(viewMode, () => { currentPage.value = 1 })
</script>

<template>
  <section class="inventory-page">
    <template v-if="canView && !denied">
      <header class="inventory-header">
        <AppStatGroup :items="statistics" aria-label="组合统计" />
        <AppSearchInput v-model="keyword" class="inventory-search" :disabled="!snapshot"
          placeholder="搜索组合或子商品的 SKU、名称" aria-label="搜索组合或子商品" />
        <div v-if="canSync" class="bundle-sync-group" role="group" aria-label="组合同步">
          <AppButton class="bundle-sync" :loading="isSyncing" loading-text="同步中" :disabled="syncDisabled"
            title="增量同步" @click="chooseSyncMode('incremental')">
            <template #icon><i class="bi bi-arrow-repeat" aria-hidden="true"></i></template>
            同步组合
          </AppButton>
          <AppSelect variant="icon" model-value="" :options="syncOptions" :disabled="syncDisabled"
            aria-label="选择同步方式" @update:model-value="chooseSyncMode">
            <template #trigger>
              <span class="bundle-sync-arrow" aria-hidden="true"><i class="bi bi-chevron-down"></i></span>
            </template>
          </AppSelect>
        </div>
      </header>
      <AppConfirmModal v-if="canSync" v-model="confirmFullSync" title="全量同步" heading="确认全量同步组合？"
        description="将重新核对该连接的全部历史组合，耗时可能较长。" confirm-text="确认全量同步"
        @confirm="startFullSync" />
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
        <li v-for="row in visibleRows" :key="row.id" class="bundle-row" :class="`app-data-${viewMode}`" @click="selectedBundle = row">
          <InventoryThumbnail class="bundle-cover" :src="row.img_url" />
          <div class="bundle-label">
            <button class="bundle-name app-data-trigger" type="button" aria-haspopup="dialog" :aria-label="`查看 ${row.bundle_sku} 组合详情`">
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

<style scoped src="./inventory-query.css"></style>
<style scoped>
.bundle-sync-group {
  display: flex;
  align-items: stretch;
}

.bundle-sync {
  flex: 1;
  min-width: 108px;
  border-start-end-radius: 0;
  border-end-end-radius: 0;
}

.bundle-sync-arrow {
  display: grid;
  place-items: center;
  width: var(--control-height-default);
  align-self: stretch;
  border-inline-start: 1px solid color-mix(in srgb, var(--color-on-accent) 32%, transparent);
  border-radius: 0 var(--radius-control) var(--radius-control) 0;
  background: var(--color-primary);
  transition: var(--transition-hover);
}

.bundle-sync-arrow .bi {
  color: var(--color-on-accent);
}

.bundle-sync-arrow:hover {
  background: var(--color-primary-hover);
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

/* 只给组合名称设置样式，避免覆盖 SKU 复制组件的图标间距。 */
.bundle-name {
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

@media (max-width: 640px) {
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
