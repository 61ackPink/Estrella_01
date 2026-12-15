<script setup lang="ts">
// 新增和修改共用候选列表。解除前单独确认，取消后保留原来的搜索和选择。
import { onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { getApiErrorMessage } from '@/api/error'
import { useMessage } from '@/composables/useMessage'
import {
  createProductMapping, deleteProductMapping, getMappingOptions, updateProductMapping,
} from '@/modules/inventory/api'
import type { IntegrationStockRow, ProductMapping, ProductMappingPage } from '@/modules/inventory/types'

const props = defineProps<{
  row: IntegrationStockRow | null
  connectionId: number
  warehouseId: number
  siteCode: string
}>()
const emit = defineEmits<{ close: []; saved: [mapping: ProductMapping | null] }>()
const message = useMessage()
const scope = { connection_id: props.connectionId, warehouse_id: props.warehouseId }
const keyword = ref('')
const page = shallowRef<ProductMappingPage | null>(null)
const selectedId = ref<number | null>(null)
const loading = ref(false)
const saving = ref(false)
const confirmingRemoval = ref(false)
const error = ref('')
let requestedPage = 1
let revision = 0
let timer: ReturnType<typeof setTimeout> | undefined
let disposed = false

/** 翻页或重新搜索后清掉旧选择，慢请求不能替换新关键词的结果。 */
async function loadOptions(target: number) {
  clearTimeout(timer)
  if (saving.value || keyword.value.trim().length > 100) return
  const current = ++revision
  requestedPage = target
  selectedId.value = null
  error.value = ''
  loading.value = true
  try {
    const { data } = await getMappingOptions({ ...scope, keyword: keyword.value.trim(), page: target, page_size: 20 })
    if (current === revision) page.value = data
  } catch (cause) {
    if (current === revision) error.value = getApiErrorMessage(cause)
  } finally {
    if (current === revision) loading.value = false
  }
}

watch(keyword, () => {
  // 输入时立即作废上次查询，等用户停顿后再请求第一页。
  revision++
  clearTimeout(timer)
  selectedId.value = null
  if (keyword.value.trim().length > 100) {
    loading.value = false
    error.value = '搜索内容最多 100 个字符，请缩短后再试。'
    return
  }
  loading.value = true
  timer = setTimeout(() => { void loadOptions(1) }, 300)
}, { flush: 'sync' })

// 关闭时作废旧查询，重新打开时从空搜索开始，不沿用上个商品的选择。
watch(() => props.row, (row) => {
  revision++
  clearTimeout(timer)
  confirmingRemoval.value = false
  if (!row) return
  keyword.value = ''
  page.value = null
  void loadOptions(1)
}, { immediate: true })
onBeforeUnmount(() => {
  disposed = true
  revision++
  clearTimeout(timer)
})

/** 只提交当前页未被占用的内部商品，保存失败时留在弹窗里。 */
async function save(remove: boolean) {
  // 解除只需要已有的关联 ID，候选商品查询失败也能继续。
  if (!props.row || saving.value || (!remove && (loading.value || error.value))) return
  const { mapping_id: mappingId, product_sku: sku, is_mapped: mapped } = props.row
  const option = page.value?.results.find(item => item.id === selectedId.value)
  if (!remove && (!option || option.is_mapped)) return
  if ((mapped || remove) && mappingId == null) return
  saving.value = true
  try {
    if (remove && mappingId != null) {
      await deleteProductMapping(scope.connection_id, mappingId)
      if (!disposed) emit('saved', null)
    } else if (option) {
      const body = { ...scope, product_id: option.id }
      const { data } = mapped && mappingId != null
        ? await updateProductMapping(mappingId, body)
        : await createProductMapping({ ...body, product_sku: sku })
      if (!disposed) emit('saved', data)
    }
  } catch (cause) {
    if (!disposed) message.error(getApiErrorMessage(cause))
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <AppModal :model-value="!!row" :suspended="confirmingRemoval" :title="row?.is_mapped ? '修改商品关联' : '建立商品关联'"
    stable-body :close-disabled="saving" @close="emit('close')">
    <div v-if="row" class="mapping-picker">
      <div class="mapping-context">
        <strong>{{ row.product_sku }} · {{ row.product_name || row.product_name_en || '未提供商品名称' }}</strong>
        <div v-if="row.is_mapped" class="mapping-current">
          <span>当前关联 {{ row.internal_sku }} · {{ row.internal_name }}</span>
          <AppButton variant="secondary" :disabled="saving" @click="confirmingRemoval = true">解除关联</AppButton>
        </div>
        <span>当前连接下 {{ siteCode }} 站点的所有仓库共用此关联。</span>
      </div>
      <AppSearchInput v-model="keyword" class="mapping-search" :disabled="saving" aria-label="搜索内部商品"
        placeholder="搜索内部 SKU、中文名或英文名" @search="loadOptions(1)" />
      <div class="mapping-results">
        <AppDataState v-if="loading" embedded variant="loading" title="正在查询内部商品" />
        <AppDataState v-else-if="error" embedded variant="error" title="查询失败" :description="error"
          :action-text="keyword.trim().length > 100 ? '' : '重试'" @action="loadOptions(requestedPage)" />
        <AppDataState v-else-if="!page?.results.length" embedded title="没有匹配的内部商品" />
        <template v-else>
          <label v-for="item in page.results" :key="item.id" class="mapping-option">
            <i class="mapping-symbol bi bi-box-seam" aria-hidden="true"></i>
            <span class="mapping-info"><strong>{{ item.name_zh }}</strong><small>{{ item.sku || '暂无 SKU' }}</small></span>
            <AppStatusBadge v-if="item.is_mapped" compact>{{ item.id === row.product_id ? '当前关联' : '已关联' }}</AppStatusBadge>
            <input v-else v-model="selectedId" type="radio" name="mapping-product" :value="item.id"
              :disabled="saving" class="bi bi-check-lg" />
          </label>
        </template>
      </div>
      <AppPagination v-if="page && page.total_pages > 1 && !error && !loading" aria-label="内部商品分页"
        :current-page="page.page" :page-size="page.page_size" :total-pages="page.total_pages"
        :total-items="page.count" :disabled="saving" item-label="件商品" @change="loadOptions" />
    </div>
    <template #footer>
      <AppButton variant="secondary" :disabled="saving" @click="emit('close')">取消</AppButton>
      <AppButton :disabled="selectedId === null || loading" :loading="saving" loading-text="保存中"
        @click="save(false)">保存关联</AppButton>
    </template>
  </AppModal>
  <AppConfirmModal v-model="confirmingRemoval" handoff title="解除商品关联"
    heading="确认解除关联？" :subject="row ? row.product_sku + ' → ' + (row.internal_sku || row.internal_name) : ''"
    :description="`此操作会解除当前连接下 ${siteCode} 站点所有仓库中该 SKU 的关联，内部商品会保留。`"
    variant="danger" confirm-text="解除关联" :loading="saving" @confirm="save(true)" />
</template>

<style scoped>
.mapping-picker {
  display: flex;
  flex-direction: column;
  height: 100%;
  gap: var(--space-2);
}

.mapping-current {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
}

.mapping-current button {
  flex: none;
}

.mapping-context, .mapping-info {
  display: grid;
  gap: var(--space-1);
  overflow-wrap: anywhere;
}

.mapping-context span, .mapping-option small {
  color: var(--color-text-secondary);
  font-size: var(--font-size-secondary);
}

.mapping-search {
  width: 100%;
}

.mapping-results {
  flex: 1 0 120px;
  overflow-y: auto;
}

.mapping-option {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  align-items: center;
  gap: var(--space-2);
  padding: var(--space-3);
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-control);
  color: var(--color-heading);
  cursor: pointer;
  transition: var(--transition-hover);
}

.mapping-option + .mapping-option {
  margin-top: var(--space-2);
}

.mapping-symbol, .mapping-option input {
  display: grid;
  place-items: center;
}

.mapping-symbol {
  width: var(--control-height-default);
  aspect-ratio: 1;
  border-radius: var(--radius-control);
  background: var(--color-primary-soft);
  color: var(--color-primary);
}

.mapping-option input {
  appearance: none;
  margin: 0;
  width: 20px;
  height: 20px;
  border: 1px solid var(--color-border);
  border-radius: 50%;
  background: var(--color-surface);
  color: transparent;
  cursor: inherit;
}

.mapping-option input:checked {
  color: var(--color-surface);
  background: var(--color-primary);
  border-color: var(--color-primary);
}

.mapping-option:not(:has(input)), .mapping-option:has(:disabled) {
  color: var(--color-text-muted);
  background: var(--color-surface-muted);
  cursor: not-allowed;
}

.mapping-option:has(:enabled):hover {
  border-color: var(--color-hover-border);
  background: var(--color-hover-background);
}

.mapping-option:has(input:checked), .mapping-option:focus-within {
  background: var(--color-primary-soft);
  border-color: var(--color-primary);
}
</style>
