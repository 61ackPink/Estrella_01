<script setup lang="ts">
// 弹窗只读取当前打开的组合和仓库，显示可组套数和子商品可用库存。

import { onBeforeUnmount, ref, shallowRef, watch } from 'vue'

import { getApiErrorMessage } from '@/api/error'
import AppCopyText from '@/components/data-display/AppCopyText.vue'
import AppDataState from '@/components/data-display/AppDataState.vue'
import AppDetailFields from '@/components/data-display/AppDetailFields.vue'
import AppModal from '@/components/overlays/AppModal.vue'
import { getInventoryBundleDetail } from '@/modules/inventory/api'
import type { InventoryBundleDetail, InventoryBundleDetailQuery } from '@/modules/inventory/types'
import InventoryThumbnail from '@/views/inventory/InventoryThumbnail.vue'

const props = defineProps<{ selection: InventoryBundleDetailQuery | null; warehouseLabel: string }>()
const emit = defineEmits<{ close: [] }>()
const detail = shallowRef<InventoryBundleDetail | null>(null)
const error = ref('')
const loading = ref(false)
let revision = 0

/** 读取或重试当前组合。关窗、切仓或切换组合后，忽略旧请求。 */
async function loadDetail() {
  const selection = props.selection
  if (!selection) return

  const requestRevision = ++revision
  detail.value = null
  error.value = ''
  loading.value = true

  /** 比对本次请求和当前选择，防止旧仓库存写到新弹窗里。 */
  const isCurrent = () => requestRevision === revision && props.selection === selection
  try {
    const { data } = await getInventoryBundleDetail(selection)
    if (isCurrent()) detail.value = data
  } catch (cause) {
    if (isCurrent()) error.value = getApiErrorMessage(cause)
  } finally {
    if (isCurrent()) loading.value = false
  }
}

watch(() => props.selection, (selection) => {
  // 关闭就作废旧请求。再开同一行，也需要用这次选择重新读。
  revision += 1
  if (selection) void loadDetail()
  else {
    detail.value = null
    error.value = ''
    loading.value = false
  }
}, { immediate: true })

onBeforeUnmount(() => { revision += 1 })
</script>

<template>
  <AppModal :model-value="selection !== null" title="组合详情" size="large" stable-body="tall"
    @update:model-value="!$event && emit('close')">
    <AppDataState v-if="loading" title="正在读取组合详情"
      icon="bi bi-arrow-repeat" variant="loading" compact embedded />
    <AppDataState v-else-if="error" title="组合详情读取失败" :description="error"
      variant="error" action-text="重新加载" compact embedded @action="loadDetail" />
    <div v-else-if="detail" class="bundle-detail">
      <header class="bundle-detail-heading">
        <InventoryThumbnail class="bundle-detail-thumbnail" :src="detail.image_url"
          :alt="detail.name || detail.bundle_sku" />
        <div>
          <h3>{{ detail.name || '未命名组合' }}</h3>
          <AppCopyText :text="detail.bundle_sku" :label="`复制组合 SKU ${detail.bundle_sku}`" />
          <p v-if="warehouseLabel">{{ warehouseLabel }}</p>
        </div>
      </header>

      <AppDetailFields>
        <div class="bundle-detail-quantity is-full">
          <dt>当前仓可组套数</dt>
          <dd>{{ detail.available_quantity }}</dd>
        </div>
      </AppDetailFields>

      <section class="bundle-detail-items" aria-labelledby="bundle-items-title">
        <h4 id="bundle-items-title">子商品</h4>
        <ul v-if="detail.items.length" class="bundle-item-list">
          <li v-for="item in detail.items" :key="item.customer_sku" class="bundle-item">
            <div class="bundle-item-product">
              <InventoryThumbnail :src="item.image_url" />
              <AppCopyText :text="item.customer_sku" :label="`复制子商品 SKU ${item.customer_sku}`" />
            </div>
            <dl class="bundle-item-quantities">
              <div>
                <dt>每套用量</dt>
                <dd>{{ item.required_quantity }}</dd>
              </div>
              <div>
                <dt>当前仓可用数量</dt>
                <dd>{{ item.available_quantity }}</dd>
              </div>
            </dl>
          </li>
        </ul>
        <AppDataState v-else title="该组合暂无子商品" compact embedded />
      </section>
    </div>
  </AppModal>
</template>

<style scoped>
.bundle-detail,
.bundle-detail-items,
.bundle-item-list {
  display: grid;
  gap: var(--space-3);
}

.bundle-detail-heading,
.bundle-item-product {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  align-items: center;
  gap: var(--space-3);
}

.bundle-detail-thumbnail {
  width: 80px;
}

.bundle-detail h3,
.bundle-detail h4,
.bundle-detail p,
.bundle-item-quantities,
.bundle-item-quantities dd,
.bundle-item-list {
  margin: 0;
}

.bundle-detail h3 {
  color: var(--color-heading);
  font-size: var(--font-size-section-title);
  overflow-wrap: anywhere;
}

.bundle-detail p,
.bundle-item-quantities dt {
  color: var(--color-text-secondary);
  font-size: var(--font-size-secondary);
}

.bundle-item-list {
  padding: 0;
  list-style: none;
}

.bundle-item {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  align-items: center;
  gap: var(--space-2) var(--space-4);
  padding: var(--space-3);
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-control);
}

.bundle-item-quantities {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--space-2);
}

.bundle-item-quantities dd {
  font-weight: 600;
}

@media (max-width: 640px) {
  .bundle-item {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
