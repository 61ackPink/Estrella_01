<script setup lang="ts">
// 按当前仓库和 ERP SKU 读取商品详情，展示资料、图片和该仓库存。
import { ref, watch } from 'vue'

import { getApiErrorMessage } from '@/api/error'
import AppDataState from '@/components/data-display/AppDataState.vue'
import AppDetailFields from '@/components/data-display/AppDetailFields.vue'
import AppModal from '@/components/overlays/AppModal.vue'
import { getInventoryErpProductDetail } from '@/modules/inventory/api'
import { formatInventoryDateTime, formatInventoryQuantity } from '@/modules/inventory/format'
import type { InventoryErpProductDetail } from '@/modules/inventory/types'
import InventoryLiveStockStatus from './InventoryLiveStockStatus.vue'

const props = defineProps<{ sourceId: number; externalSku: string | null }>()
const emit = defineEmits<{ close: [] }>()

const detail = ref<InventoryErpProductDetail | null>(null)
const error = ref('')
const retryCount = ref(0)
const failedImages = ref(new Set<string>())

const specifications = [
  { field: 'length', label: '商品长' },
  { field: 'width', label: '商品宽' },
  { field: 'height', label: '商品高' },
  { field: 'weight', label: '商品重量' },
  { field: 'package_length', label: '包装长' },
  { field: 'package_width', label: '包装宽' },
  { field: 'package_height', label: '包装高' },
  { field: 'package_weight', label: '包装重量' },
] as const

const quantities = [
  { field: 'available', label: '可用库存' },
  { field: 'total', label: '总库存' },
  { field: 'waiting_for_shelf', label: '待上架' },
  { field: 'preparing', label: '备货' },
  { field: 'transferring', label: '调拨' },
] as const

// 关弹窗、换仓或换 SKU 时取消旧请求。重试仍使用弹窗当前的查询条件。
watch(
  () => [props.sourceId, props.externalSku, retryCount.value] as const,
  async ([sourceId, sku], _, onCleanup) => {
    detail.value = null
    error.value = ''
    failedImages.value = new Set()
    if (!sourceId || !sku) return

    const controller = new AbortController()
    onCleanup(() => controller.abort())
    try {
      const response = await getInventoryErpProductDetail(sourceId, sku, controller.signal)
      if (!controller.signal.aborted) detail.value = response.data
    } catch (cause) {
      if (!controller.signal.aborted) error.value = getApiErrorMessage(cause)
    }
  },
  { immediate: true },
)
</script>

<template>
  <AppModal
    :model-value="externalSku !== null"
    title="ERP 商品详情"
    size="large"
    @update:model-value="!$event && emit('close')"
  >
    <AppDataState
      v-if="error"
      title="ERP 商品详情加载失败"
      :description="error"
      variant="error"
      icon="bi bi-exclamation-circle"
      action-text="重试"
      embedded
      @action="retryCount += 1"
    />
    <AppDataState
      v-else-if="!detail"
      title="正在读取 ERP 商品详情"
      variant="loading"
      icon="bi bi-arrow-repeat"
      embedded
    />
    <div v-else class="erp-detail">
      <section>
        <h3>{{ detail.product.name || detail.product.external_sku }}</h3>
        <p class="detail-time">
          商品资料读取时间 {{ formatInventoryDateTime(detail.product_fetched_at) }}
        </p>
        <div v-if="detail.product.images.length" class="detail-images">
          <template v-for="url in detail.product.images" :key="url">
            <img
              v-if="!failedImages.has(url)"
              :src="url"
              :alt="detail.product.name || detail.product.external_sku"
              loading="lazy"
              decoding="async"
              referrerpolicy="no-referrer"
              @error="failedImages.add(url)"
            />
          </template>
        </div>
        <AppDetailFields>
          <div>
            <dt>ERP SKU</dt>
            <dd>{{ detail.product.external_sku }}</dd>
          </div>
          <div>
            <dt>英文名称</dt>
            <dd>{{ detail.product.english_name || '—' }}</dd>
          </div>
          <div>
            <dt>型号</dt>
            <dd>{{ detail.product.model || '—' }}</dd>
          </div>
          <div>
            <dt>单位</dt>
            <dd>{{ detail.product.unit || '—' }}</dd>
          </div>
          <div v-for="{ field, label } in specifications" :key="field">
            <dt>{{ label }}</dt>
            <dd>{{ detail.product.specifications[field] ?? '—' }}</dd>
          </div>
        </AppDetailFields>
      </section>
      <section>
        <h3>仓库 {{ detail.stock.warehouse_code }} 库存</h3>
        <InventoryLiveStockStatus :fetched-at="detail.stock.fetched_at" />
        <AppDataState
          v-if="!detail.stock.results.length"
          title="该仓库暂无此 SKU 的库存记录"
          embedded
          compact
        />
        <template v-else>
          <p v-if="detail.stock.count > detail.stock.results.length" class="detail-time">
            已显示前 {{ detail.stock.results.length }} 条，共
            {{ detail.stock.count }} 条。可在实时库存中按 SKU 翻页查询。
          </p>
          <AppDetailFields v-for="(row, index) in detail.stock.results" :key="index" :columns="3">
            <div>
              <dt>ERP 站点</dt>
              <dd>{{ row.external_site_code || '—' }}</dd>
            </div>
            <div v-for="{ field, label } in quantities" :key="field">
              <dt>{{ label }}</dt>
              <dd>{{ formatInventoryQuantity(row[field]) }}</dd>
            </div>
          </AppDetailFields>
        </template>
      </section>
    </div>
  </AppModal>
</template>

<style scoped>
.erp-detail {
  display: grid;
  gap: var(--space-6);
}

.erp-detail h3 {
  margin: 0 0 var(--space-2);
  font-size: var(--font-size-card-title);
  overflow-wrap: anywhere;
}

.detail-time {
  margin: var(--space-1) 0;
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

.detail-images {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(80px, 1fr));
  gap: var(--space-2);
  margin-block: var(--space-3);
}

.detail-images img {
  width: 100%;
  aspect-ratio: 1;
  border-radius: var(--radius-small);
  background: var(--color-surface-muted);
  object-fit: contain;
}
</style>
