<script setup lang="ts">
// 这个页面负责：按所选仓库分页读取组合商品和当前可组套数。

import { computed, ref, shallowRef } from 'vue'

import AppRefreshButton from '@/components/actions/AppRefreshButton.vue'
import AppCopyText from '@/components/data-display/AppCopyText.vue'
import AppDataRegion from '@/components/data-display/AppDataRegion.vue'
import AppPagination from '@/components/data-display/AppPagination.vue'
import AppStatGroup from '@/components/data-display/AppStatGroup.vue'
import AppStatusBadge from '@/components/data-display/AppStatusBadge.vue'
import AppSelect from '@/components/forms/AppSelect.vue'
import AppResponsiveFilterBar from '@/components/layout/AppResponsiveFilterBar.vue'
import { getInventoryBundles } from '@/modules/inventory/api'
import type { InventoryBundlePage } from '@/modules/inventory/types'
import { useInventoryWarehouseSelection } from '@/modules/inventory/useInventoryWarehouseSelection'
import InventoryWarehouseFilters from '@/views/inventory/InventoryWarehouseFilters.vue'

const bundles = shallowRef<InventoryBundlePage | null>(null)
const pageSize = ref(20)
const pendingPage = ref(1)
const contentVersion = ref(0)
const pageSizeOptions = [5, 20, 50, 100].map((size) => ({
  label: `每页 ${size} 条`, value: String(size),
}))
const {
  canView, denied, error, loading,
  connectionId, warehouseCode, connectionOptions, warehouseOptions, selectedWarehouseLabel,
  selectionEmptyTitle, selectionEmptyDescription,
  chooseConnection, chooseWarehouse, retryOptions,
  beginRequest, finishRequest, isCurrent, showError,
} = useInventoryWarehouseSelection({ clearResults: clearBundles, readFirstPage: () => void loadPage(1) })

const emptyTitle = computed(() =>
  selectionEmptyTitle.value || (warehouseCode.value ? '该仓暂无组合商品' : '请选择仓库查看组合'),
)
const statItems = computed(() => [
  { label: '组合总数', value: bundles.value?.count, icon: 'bi bi-box-seam' },
])

/** 换账号或仓库时清掉旧结果，避免在新仓下显示上一个仓的套数。 */
function clearBundles() {
  bundles.value = null
  pendingPage.value = 1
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

/** 改每页条数后重新读取第一页，手机沿用当前页大小。 */
function changePageSize(value: string) {
  if (loading.value || !pageSizeOptions.some((option) => option.value === value)) return
  pageSize.value = Number(value)
  void loadPage(1)
}

/** 先重试失败的选项请求，选项已经就绪时重读刚才失败的页。 */
function retry() {
  if (!canView.value || denied.value || loading.value || retryOptions()) return
  void loadPage(pendingPage.value)
}

/** 手动刷新重新查询当前页，接口返回前保留正在看的结果。 */
function refresh() {
  if (!loading.value) void loadPage(error.value ? pendingPage.value : (bundles.value?.page ?? 1))
}
</script>

<template>
  <section class="bundle-page">
    <template v-if="canView && !denied">
      <AppStatGroup :items="statItems" aria-label="组合统计" />
      <AppResponsiveFilterBar mobile-filter-label="组合筛选" wrap-on-desktop>
        <template #filters>
          <InventoryWarehouseFilters :connection-id="connectionId" :warehouse-code="warehouseCode"
            :connection-options="connectionOptions" :warehouse-options="warehouseOptions"
            @change-connection="chooseConnection" @change-warehouse="chooseWarehouse" />
        </template>
        <template #tools>
          <AppSelect class="bundle-page-size" :model-value="String(pageSize)" :options="pageSizeOptions"
            :disabled="!warehouseCode || loading" aria-label="每页组合条数"
            @update:model-value="changePageSize" />
          <AppRefreshButton label="刷新组合" :disabled="!warehouseCode" :loading="loading" @refresh="refresh" />
        </template>
      </AppResponsiveFilterBar>
      <span v-if="selectedWarehouseLabel" class="bundle-current-warehouse">{{ selectedWarehouseLabel }}</span>
    </template>

    <AppDataRegion class="bundle-data" :loading="loading && !bundles" :updating="loading && !!bundles"
      :error="canView ? error : '当前账号没有库存查看权限。'" :empty="!bundles?.results.length"
      :content-key="contentVersion" aria-label="当前仓组合商品" loading-title="正在读取组合数据"
      :error-title="!canView || denied ? '无法查看组合' : '组合数据读取失败'"
      :empty-title="emptyTitle" :empty-description="selectionEmptyDescription"
      :retry-text="!canView || denied ? '' : '重新加载'" @retry="retry">
      <ul class="bundle-list" aria-label="组合商品列表">
        <li v-for="item in bundles?.results" :key="item.bundle_id" class="bundle-row">
          <div class="bundle-product">
            <strong>{{ item.name || '未命名组合' }}</strong>
            <AppCopyText :text="item.bundle_sku" :label="`复制组合 SKU ${item.bundle_sku}`" />
          </div>
          <div class="bundle-requirements">
            <div class="bundle-label">每套子件用量</div>
            <ul v-if="Object.keys(item.required_quantities).length" class="bundle-components" aria-label="每套子件用量">
              <li v-for="(quantity, sku) in item.required_quantities" :key="sku">
                <AppStatusBadge variant="neutral">{{ sku }} × {{ quantity }}</AppStatusBadge>
              </li>
            </ul>
            <span v-else>—</span>
          </div>
          <dl class="bundle-quantity">
            <dt class="bundle-label">当前仓可组套数</dt>
            <dd>{{ item.available_quantity }}</dd>
          </dl>
        </li>
      </ul>
      <template #footer>
        <AppPagination v-if="bundles && !error" :current-page="bundles.page" :total-pages="bundles.total_pages"
          :total-items="bundles.count" :page-size="bundles.page_size" :disabled="loading"
          item-label="条组合" aria-label="组合分页" @change="loadPage" />
      </template>
    </AppDataRegion>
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

.bundle-current-warehouse {
  display: none;
  color: var(--color-text-secondary);
  font-size: var(--font-size-secondary);
  overflow-wrap: anywhere;
}

.bundle-data {
  overflow-x: clip;
}

.bundle-list,
.bundle-components {
  margin: 0;
  padding: 0;
  list-style: none;
}

.bundle-list {
  display: grid;
  gap: var(--space-3);
}

.bundle-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 2fr) minmax(0, 8rem);
  align-items: center;
  gap: var(--space-3) var(--space-4);
  padding: var(--space-3) var(--space-4);
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-control);
  background: var(--color-surface);
  overflow-wrap: anywhere;
}

.bundle-product strong {
  display: block;
  margin-bottom: var(--space-1);
  color: var(--color-heading);
  font-size: var(--font-size-body);
}

.bundle-label {
  margin-bottom: var(--space-1);
  color: var(--list-label-color);
  font-size: var(--font-size-caption);
}

.bundle-components {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-1) var(--space-2);
}

.bundle-components li {
  min-width: 0;
  max-width: 100%;
}

.bundle-components :deep(.app-status-badge) {
  white-space: normal;
}

.bundle-quantity,
.bundle-quantity dd {
  margin: 0;
}

.bundle-quantity dd {
  color: var(--color-heading);
  font-weight: 600;
}

@media (max-width: 820px) {
  .bundle-page-size {
    display: none;
  }

  .bundle-current-warehouse {
    display: inline;
  }
}

@media (max-width: 640px) {
  .bundle-row {
    grid-template-columns: minmax(0, 1fr) auto;
  }

  .bundle-quantity {
    grid-column: 2;
    grid-row: 1;
  }

  .bundle-requirements {
    grid-column: 1 / -1;
  }
}
</style>
