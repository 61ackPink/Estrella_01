<script setup lang="ts">
// 这个弹窗负责：选择库存行和内部商品，创建或改绑一条外部 SKU 映射。

import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import { getApiErrorMessage } from '@/api/error'
import AppButton from '@/components/actions/AppButton.vue'
import AppDataState from '@/components/data-display/AppDataState.vue'
import AppFormField from '@/components/forms/AppFormField.vue'
import AppSelect from '@/components/forms/AppSelect.vue'
import AppModal from '@/components/overlays/AppModal.vue'
import {
  createInventoryProductMapping,
  getInventoryStock,
  updateInventoryProductMapping,
} from '@/modules/inventory/api'
import type {
  InventoryProductMapping,
  InventoryStockRecord,
  InventoryStockSource,
} from '@/modules/inventory/types'
import { getProductList } from '@/modules/products/api'
import type { ProductListItem } from '@/modules/products/types'
import { usePermissionStore } from '@/stores/permission'

const props = defineProps<{
  modelValue: boolean
  mapping: InventoryProductMapping | null
  sources: InventoryStockSource[]
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  saved: []
}>()

const router = useRouter()
const permissionStore = usePermissionStore()
const settingsRoute = 'managed-page-inventory_settings'
const canConfigureSource = computed(
  () =>
    permissionStore.hasPage('inventory_settings') &&
    permissionStore.hasPermission('inventory_settings.view') &&
    permissionStore.hasPermission('inventory.manage_connections') &&
    router.hasRoute(settingsRoute),
)

const sourceId = ref('')
const recordId = ref('')
const productId = ref('')
const stockKeyword = ref('')
const productKeyword = ref('')
const records = ref<InventoryStockRecord[]>([])
const products = ref<ProductListItem[]>([])
const isLoadingRecords = ref(false)
const isLoadingProducts = ref(false)
const isSubmitting = ref(false)
const errorMessage = ref('')
const needsSnapshot = ref(false)
let recordRequest = 0

const isEdit = computed(() => Boolean(props.mapping))
const selectedSource = computed(() =>
  props.sources.find((item) => String(item.id) === sourceId.value),
)
const sourceNeedsSite = computed(() => selectedSource.value?.site_id === null)
const canReadRecords = computed(() => Boolean(selectedSource.value?.site_id))
const canSubmit = computed(
  () =>
    Boolean(productId.value) &&
    (isEdit.value || (canReadRecords.value && !needsSnapshot.value && Boolean(recordId.value))),
)
const sourceOptions = computed(() =>
  props.sources.map((item) => ({
    label: [
      item.warehouse_code,
      item.external_site_code,
      item.site_id === null ? '未绑定平台站点' : '',
    ]
      .filter(Boolean)
      .join(' · '),
    value: String(item.id),
  })),
)
const recordOptions = computed(() =>
  records.value.map((item) => ({ label: item.external_sku, value: String(item.id) })),
)
const productOptions = computed(() =>
  products.value.map((item) => ({
    label: `${item.sku || '无 SKU'} · ${item.name_zh}`,
    value: String(item.id),
    unavailable: item.status !== 'active' || !item.sku,
  })),
)

watch(
  () => props.modelValue,
  (open) => {
    recordRequest += 1
    isLoadingRecords.value = false
    if (!open) return
    sourceId.value = ''
    recordId.value = ''
    productId.value = props.mapping ? String(props.mapping.product_id) : ''
    stockKeyword.value = ''
    productKeyword.value = ''
    records.value = []
    products.value = []
    errorMessage.value = ''
    needsSnapshot.value = false
    if (isEdit.value) void loadProducts('')
  },
)

async function loadRecords(keyword = stockKeyword.value) {
  const source = selectedSource.value
  if (!source?.site_id) return
  const requestId = ++recordRequest
  isLoadingRecords.value = true
  try {
    const response = await getInventoryStock(source.id, {
      keyword: keyword.trim() || undefined,
      page_size: 100,
    })
    if (requestId !== recordRequest) return
    needsSnapshot.value = response.data.stock_status === 'not_synced'
    records.value = response.data.results
  } catch (error) {
    if (requestId === recordRequest) errorMessage.value = getApiErrorMessage(error)
  } finally {
    if (requestId === recordRequest) isLoadingRecords.value = false
  }
}

function handleSourceChange() {
  recordRequest += 1
  isLoadingRecords.value = false
  recordId.value = ''
  stockKeyword.value = ''
  records.value = []
  needsSnapshot.value = false
  errorMessage.value = ''
  void loadRecords()
}

function openSourceSettings() {
  emit('update:modelValue', false)
  void router.push({ name: settingsRoute, query: { tab: 'source' } })
}

async function loadProducts(keyword = productKeyword.value) {
  isLoadingProducts.value = true
  try {
    const response = await getProductList({
      keyword: keyword.trim() || undefined,
      status: 'active',
      page_size: 100,
    })
    products.value = response.data.results
  } catch (error) {
    errorMessage.value = getApiErrorMessage(error)
  } finally {
    isLoadingProducts.value = false
  }
}

async function submit() {
  if (!canSubmit.value || isSubmitting.value) return
  const selectedProductId = Number(productId.value)
  isSubmitting.value = true
  errorMessage.value = ''
  try {
    if (props.mapping) {
      await updateInventoryProductMapping(props.mapping.id, selectedProductId)
    } else {
      await createInventoryProductMapping({
        source_id: Number(sourceId.value),
        record_id: Number(recordId.value),
        product_id: selectedProductId,
      })
    }
    emit('update:modelValue', false)
    emit('saved')
  } catch (error) {
    errorMessage.value = getApiErrorMessage(error)
  } finally {
    isSubmitting.value = false
  }
}
</script>

<template>
  <AppModal
    :model-value="modelValue"
    :title="isEdit ? '改绑商品映射' : '新建商品映射'"
    size="medium"
    :close-disabled="isSubmitting"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <form id="inventory-mapping-form" class="mapping-form" @submit.prevent="submit">
      <AppDataState
        v-if="errorMessage"
        :title="errorMessage"
        icon="bi bi-exclamation-circle"
        variant="error"
        embedded
      />

      <template v-if="!isEdit">
        <AppFormField control-id="mapping-source" label="库存来源" required>
          <AppSelect
            v-model="sourceId"
            control-id="mapping-source"
            :options="sourceOptions"
            placeholder="选择仓库"
            aria-label="选择库存来源"
            @change="handleSourceChange"
          />
        </AppFormField>
        <AppDataState
          v-if="sourceNeedsSite"
          title="此仓库尚未绑定平台站点"
          :description="
            canConfigureSource
              ? '在库存设置的仓库来源中绑定平台站点，再从 ERP 刷新库存。'
              : '请联系库存管理员绑定平台站点并从 ERP 刷新库存。'
          "
          icon="bi bi-info-circle"
          :action-text="canConfigureSource ? '前往库存设置' : undefined"
          embedded
          @action="openSourceSettings"
        />
        <AppDataState
          v-else-if="needsSnapshot"
          title="此仓库当前没有可用快照"
          description="请回到单仓明细，从 ERP 刷新库存后再建立映射。"
          icon="bi bi-info-circle"
          embedded
        />
        <AppFormField
          control-id="mapping-record"
          label="外部 SKU"
          required
          helper="可在下拉框内搜索当前仓库快照中的 SKU。"
        >
          <AppSelect
            v-model="recordId"
            control-id="mapping-record"
            :options="recordOptions"
            remote
            v-model:search-value="stockKeyword"
            search-placeholder="搜索外部 SKU"
            :loading="isLoadingRecords"
            :disabled="!canReadRecords || needsSnapshot"
            aria-label="选择外部 SKU"
            @open="loadRecords()"
            @search="loadRecords"
          />
        </AppFormField>
      </template>

      <div v-else class="mapping-current">
        <span>当前外部 SKU</span>
        <strong>{{ mapping?.external_sku }}</strong>
      </div>

      <AppFormField
        control-id="mapping-product"
        label="内部商品"
        required
        helper="只列出启用商品；商品必须已有内部 SKU。"
      >
        <AppSelect
          v-model="productId"
          control-id="mapping-product"
          :options="productOptions"
          remote
          v-model:search-value="productKeyword"
          search-placeholder="搜索内部 SKU 或名称"
          :loading="isLoadingProducts"
          :disabled="!isEdit && (!canReadRecords || needsSnapshot)"
          aria-label="选择内部商品"
          @open="loadProducts()"
          @search="loadProducts"
        />
      </AppFormField>
    </form>

    <template #footer>
      <AppButton
        variant="secondary"
        :disabled="isSubmitting"
        @click="emit('update:modelValue', false)"
        >取消</AppButton
      >
      <AppButton
        type="submit"
        form="inventory-mapping-form"
        :loading="isSubmitting"
        :disabled="!canSubmit"
        >{{ isEdit ? '保存改绑' : '确认关联' }}</AppButton
      >
    </template>
  </AppModal>
</template>

<style scoped>
.mapping-form {
  display: grid;
  min-height: 340px;
  align-content: start;
  gap: var(--space-4);
}

.mapping-current {
  display: grid;
  gap: var(--space-1);
  padding: var(--space-3);
  border-radius: var(--radius-control);
  background: var(--color-surface-muted);
}

.mapping-current span {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

.mapping-current strong {
  color: var(--color-heading);
}
</style>
