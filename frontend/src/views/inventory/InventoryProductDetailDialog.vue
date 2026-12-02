<script setup lang="ts">
// 展示 ERP 商品资料，库存数量直接使用用户点开的那一行。

import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue'

import { getApiErrorCode, getApiErrorMessage, getApiErrorStatus } from '@/api/error'
import AppDataState from '@/components/data-display/AppDataState.vue'
import AppDetailFields from '@/components/data-display/AppDetailFields.vue'
import AppImageViewer from '@/components/overlays/AppImageViewer.vue'
import AppModal from '@/components/overlays/AppModal.vue'
import { getInventoryProductDetail } from '@/modules/inventory/api'
import type { InventoryProductDetail, InventoryStockRow } from '@/modules/inventory/types'

const props = defineProps<{
  modelValue: boolean
  connectionId: number | null
  row: InventoryStockRow | null
  warehouseLabel: string
}>()
const emit = defineEmits<{ 'update:modelValue': [value: boolean] }>()

const product = shallowRef<InventoryProductDetail | null>(null)
const failure = shallowRef<{ title: string; description: string; canRetry: boolean } | null>(null)
const isLoading = ref(false)
const isImageViewerOpen = ref(false)
const activeImageIndex = ref(0)
const failedThumbnails = ref(new Set<number>())
let latestRequestId = 0

const stockFields = [
  ['总库存', 'total_quantity'],
  ['可用库存', 'available_quantity'],
  ['头程在途', 'in_transit_quantity'],
  ['待上架', 'waiting_for_shelf_quantity'],
] as const
const specificationFields = [
  ['商品长度', 'length'],
  ['商品宽度', 'width'],
  ['商品高度', 'height'],
  ['商品重量', 'weight'],
  ['包裹长度', 'package_length'],
  ['包裹宽度', 'package_width'],
  ['包裹高度', 'package_height'],
  ['包裹重量', 'package_weight'],
] as const

const productName = computed(() => product.value?.name || props.row?.product_name || '未提供商品名称')
const viewerImages = computed(() => (product.value?.images ?? []).map((src, index) => ({
  key: index,
  src,
  alt: `${productName.value} · 图片 ${index + 1}`,
})))

/** 读取当前库存行的商品资料，关闭弹窗或切换行后忽略之前的结果。 */
async function loadDetail() {
  const { modelValue, connectionId, row } = props
  if (!modelValue || connectionId === null || !row) return

  const requestId = ++latestRequestId
  product.value = null
  failure.value = null
  failedThumbnails.value.clear()
  isLoading.value = true

  /** 确认弹窗还是同一次打开，避免迟到的数据写进新商品的详情。 */
  const isCurrent = () => requestId === latestRequestId && props.modelValue
    && props.connectionId === connectionId && props.row === row

  try {
    const { data } = await getInventoryProductDetail(connectionId, row.external_sku)
    if (isCurrent()) product.value = data
  } catch (error) {
    if (!isCurrent()) return
    const notFound = getApiErrorStatus(error) === 404
    const missingTitle = getApiErrorCode(error) === 'connection_not_found'
      ? '海外仓连接不存在'
      : '未找到商品资料'
    failure.value = {
      title: notFound ? missingTitle : '商品资料读取失败',
      description: getApiErrorMessage(error),
      canRetry: !notFound,
    }
  } finally {
    if (isCurrent()) isLoading.value = false
  }
}

/** 点击缩略图后，从这张图开始用公共预览组件查看。 */
function openImage(index: number) {
  activeImageIndex.value = index
  isImageViewerOpen.value = true
}

watch([() => props.modelValue, () => props.connectionId, () => props.row], ([isOpen, id, row]) => {
  latestRequestId += 1
  isImageViewerOpen.value = false
  if (isOpen && id !== null && row) void loadDetail()
}, { immediate: true })

onBeforeUnmount(() => { latestRequestId += 1 })
</script>

<template>
  <AppModal
    :model-value="modelValue" title="库存商品详情" size="large" stable-body="tall"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <div v-if="row" class="inventory-detail">
      <header>
        <h3>{{ productName }}</h3>
        <p>SKU {{ row.external_sku }}</p>
      </header>

      <section aria-labelledby="inventory-detail-stock">
        <h4 id="inventory-detail-stock">当前仓库存</h4>
        <p v-if="warehouseLabel">{{ warehouseLabel }}</p>
        <AppDetailFields :columns="4">
          <div v-for="[label, field] in stockFields" :key="field">
            <dt>{{ label }}</dt>
            <dd>{{ row[field] ?? '—' }}</dd>
          </div>
        </AppDetailFields>
      </section>

      <AppDataState v-if="isLoading" title="正在读取商品资料"
        icon="bi bi-arrow-repeat" variant="loading" compact embedded />
      <AppDataState v-else-if="failure" :title="failure.title" :description="failure.description"
        variant="error" :action-text="failure.canRetry ? '重新加载' : ''" compact embedded @action="loadDetail" />
      <template v-else-if="product">
        <section aria-labelledby="inventory-detail-specs">
          <h4 id="inventory-detail-specs">规格信息</h4>
          <AppDetailFields :columns="4">
            <div v-for="[label, field] in specificationFields" :key="field">
              <dt>{{ label }}</dt>
              <dd>{{ product.specifications[field] ?? '—' }}</dd>
            </div>
          </AppDetailFields>
        </section>
        <section aria-labelledby="inventory-detail-images">
          <h4 id="inventory-detail-images">商品图片</h4>
          <ul v-if="viewerImages.length" class="inventory-detail-images">
            <li v-for="(image, index) in viewerImages" :key="image.key">
              <button type="button" :aria-label="`查看${image.alt}`" @click="openImage(index)">
                <img v-if="!failedThumbnails.has(index)" :src="image.src" :alt="image.alt" loading="lazy"
                  @error="failedThumbnails.add(index)" />
                <i v-else class="bi bi-image" aria-hidden="true"></i>
              </button>
            </li>
          </ul>
          <p v-else>暂无商品图片</p>
        </section>
      </template>
    </div>
  </AppModal>
  <AppImageViewer v-if="viewerImages.length" v-model="isImageViewerOpen"
    :images="viewerImages" :active-index="activeImageIndex" title="商品图片预览" @change="activeImageIndex = $event" />
</template>

<style scoped>
.inventory-detail {
  display: grid;
  gap: var(--space-4);
}

.inventory-detail h3,
.inventory-detail h4,
.inventory-detail p {
  margin: 0;
  overflow-wrap: anywhere;
}

.inventory-detail h3 {
  color: var(--color-heading);
  font-size: var(--font-size-section-title);
  font-weight: 600;
}

.inventory-detail h4 {
  color: var(--color-heading);
  font-size: var(--font-size-body);
  font-weight: 600;
}

.inventory-detail p {
  margin-block-start: var(--space-1);
  color: var(--color-text-muted);
  font-size: var(--font-size-secondary);
}

.inventory-detail-images {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(72px, 1fr));
  gap: var(--space-2);
  margin: var(--space-2) 0 0;
  padding: 0;
  list-style: none;
}

.inventory-detail-images button {
  display: grid;
  width: 100%;
  aspect-ratio: 1;
  grid-template: minmax(0, 1fr) / minmax(0, 1fr);
  overflow: hidden;
  padding: 0;
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-control);
  color: var(--color-text-muted);
  background: var(--color-surface-muted);
  cursor: zoom-in;
  place-items: center;
}

.inventory-detail-images img {
  width: 100%;
  height: 100%;
  object-fit: contain;
}
</style>
