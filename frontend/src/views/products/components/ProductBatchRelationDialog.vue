<script setup lang="ts">
// 这个弹窗负责：为当前页所选商品批量添加或移除分类、标签关系

import { computed, onUnmounted, ref, watch } from 'vue'

import { getApiErrorMessage } from '@/api/error'
import AppButton from '@/components/actions/AppButton.vue'
import AppIconButton from '@/components/actions/AppIconButton.vue'
import AppSelect from '@/components/forms/AppSelect.vue'
import AppTabs from '@/components/navigation/AppTabs.vue'
import AppModal from '@/components/overlays/AppModal.vue'
import { useMessage } from '@/composables/useMessage'
import { getProductCategoryList, getProductTagList } from '@/modules/products/api'
import type {
  ProductBatchRelationOperation,
  ProductRelationOption,
} from '@/modules/products/types'

type RelationKind = 'category' | 'tag'

const props = defineProps<{
  modelValue: boolean
  selectedCount: number
  submitting: boolean
  errorMessage?: string
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  submit: [payload: {
    kind: RelationKind
    operation: ProductBatchRelationOperation
    relationIds: number[]
  }]
}>()

const message = useMessage()
const relationKind = ref<RelationKind>('category')
const operation = ref<ProductBatchRelationOperation>('add')
const selectedRelations = ref<ProductRelationOption[]>([])
const searchValue = ref('')
const optionMap = ref(new Map<number, ProductRelationOption>())
const currentPage = ref(0)
const totalPages = ref(1)
const isLoading = ref(false)
const hasLoaded = ref(false)
let latestRequestId = 0
let searchTimer: ReturnType<typeof setTimeout> | null = null

const kindTabs = [
  { label: '商品分类', value: 'category' },
  { label: '商品标签', value: 'tag' },
]

const operationTabs = [
  { label: '添加关系', value: 'add' },
  { label: '移除关系', value: 'remove' },
]

const entityName = computed(() => relationKind.value === 'category' ? '分类' : '标签')
const operationName = computed(() => operation.value === 'add' ? '添加' : '移除')
const selectedIds = computed(() => new Set(selectedRelations.value.map((item) => item.id)))
const hasMore = computed(() => currentPage.value < totalPages.value)
const options = computed(() => Array.from(optionMap.value.values())
  .filter((item) => !selectedIds.value.has(item.id) && !item.is_system)
  .map((item) => ({
    label: `${item.name}${item.is_active ? '' : '（已停用）'}`,
    value: String(item.id),
  })))

const description = computed(() => {
  if (relationKind.value === 'category') {
    return operation.value === 'add'
      ? '向所选商品追加分类；已有关系和顺序保持不变，只有“未分类”的商品会以第一个新增分类作为主分类。'
      : '从所选商品移除指定分类；移除主分类后其余分类自动前移，移除最后一个普通分类后回退“未分类”。'
  }

  return operation.value === 'add'
    ? '向所选商品添加标签；已经存在的标签不会重复添加。'
    : '从所选商品移除指定标签；允许移除已停用标签，商品标签可以为空。'
})

function resetOptions() {
  latestRequestId += 1
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = null
  selectedRelations.value = []
  searchValue.value = ''
  optionMap.value = new Map()
  currentPage.value = 0
  totalPages.value = 1
  hasLoaded.value = false
  isLoading.value = false
}

async function loadOptions(reset = false) {
  if (!reset && (isLoading.value || !hasMore.value)) return

  const requestId = ++latestRequestId
  const nextPage = reset ? 1 : currentPage.value + 1
  isLoading.value = true

  try {
    const params = {
      keyword: searchValue.value.trim() || undefined,
      is_active: operation.value === 'add' ? true : undefined,
      page: nextPage,
      page_size: 50,
    }
    const response = relationKind.value === 'category'
      ? await getProductCategoryList(params)
      : await getProductTagList(params)
    if (requestId !== latestRequestId) return

    const nextOptions = reset
      ? new Map<number, ProductRelationOption>()
      : new Map(optionMap.value)

    response.data.results.forEach((item) => {
      nextOptions.set(item.id, {
        id: item.id,
        name: item.name,
        is_active: item.is_active,
        is_system: 'is_system' in item ? Boolean(item.is_system) : false,
      })
    })

    optionMap.value = nextOptions
    currentPage.value = response.data.page
    totalPages.value = Math.max(response.data.total_pages, 1)
    hasLoaded.value = true
  } catch (error) {
    message.error(getApiErrorMessage(error))
  } finally {
    if (requestId === latestRequestId) isLoading.value = false
  }
}

function openOptions() {
  if (!hasLoaded.value) void loadOptions(true)
}

function searchOptions(value: string) {
  searchValue.value = value
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(() => void loadOptions(true), 180)
}

function addRelation(value: string) {
  const relation = optionMap.value.get(Number(value))
  if (!relation || relation.is_system || selectedIds.value.has(relation.id)) return
  selectedRelations.value = [...selectedRelations.value, relation]
}

function removeRelation(relationId: number) {
  selectedRelations.value = selectedRelations.value.filter((item) => item.id !== relationId)
}

function submit() {
  if (!selectedRelations.value.length || props.submitting) return
  emit('submit', {
    kind: relationKind.value,
    operation: operation.value,
    relationIds: selectedRelations.value.map((item) => item.id),
  })
}

watch([relationKind, operation], resetOptions)

watch(() => props.modelValue, (isOpen) => {
  if (!isOpen) resetOptions()
})

onUnmounted(resetOptions)
</script>

<template>
  <AppModal :model-value="modelValue" title="批量分类与标签" size="medium" :close-disabled="submitting"
    @update:model-value="emit('update:modelValue', $event)">
    <div class="batch-relation-content">
      <div class="selection-summary">
        <span>操作范围</span>
        <strong>{{ selectedCount }} 件商品</strong>
      </div>

      <AppTabs v-model="relationKind" :options="kindTabs" aria-label="选择批量关系类型" />
      <AppTabs v-model="operation" :options="operationTabs" aria-label="选择批量关系操作" />

      <p class="operation-description">{{ description }}</p>

      <AppSelect model-value="" :options="options" remote :disabled="submitting" :search-value="searchValue"
        :search-placeholder="`搜索可用商品${entityName}`" :placeholder="`${operationName}商品${entityName}`"
        :aria-label="`${operationName}商品${entityName}`" :loading="isLoading" :has-more="hasMore"
        :empty-text="`没有可选择的商品${entityName}`" @open="openOptions" @search="searchOptions"
        @load-more="loadOptions(false)" @update:model-value="addRelation" />

      <div v-if="selectedRelations.length" class="selected-relations" :aria-label="`待${operationName}的商品${entityName}`">
        <span v-for="item in selectedRelations" :key="item.id" class="selected-relation">
          <span>{{ item.name }}</span>
          <small v-if="!item.is_active">已停用</small>
          <AppIconButton :label="`取消选择${entityName}：${item.name}`" size="small" :disabled="submitting"
            @click="removeRelation(item.id)">
            <i class="bi bi-x-lg" aria-hidden="true"></i>
          </AppIconButton>
        </span>
      </div>
      <p v-else class="selection-empty">请至少选择一个要{{ operationName }}的{{ entityName }}。</p>

      <div v-if="errorMessage" class="batch-relation-error" role="alert">{{ errorMessage }}</div>
    </div>

    <template #footer>
      <AppButton variant="secondary" :disabled="submitting" @click="emit('update:modelValue', false)">取消</AppButton>
      <AppButton :loading="submitting" loading-text="正在逐项处理" :disabled="!selectedRelations.length"
        @click="submit">
        确认{{ operationName }}
      </AppButton>
    </template>
  </AppModal>
</template>

<style scoped>
.batch-relation-content {
  display: grid;
  gap: var(--space-4);
}

.selection-summary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  padding: var(--space-3) var(--space-4);
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-control);
  background: var(--color-surface-muted);
}

.selection-summary span,
.operation-description,
.selection-empty,
.selected-relation small {
  color: var(--color-text-muted);
  font-size: var(--font-size-secondary);
}

.selection-summary strong {
  color: var(--color-heading);
}

.operation-description,
.selection-empty {
  margin: 0;
  line-height: 1.6;
}

.selected-relations {
  display: flex;
  max-height: 180px;
  padding: var(--space-2);
  overflow-y: auto;
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-control);
  background: var(--color-surface-muted);
  flex-wrap: wrap;
  gap: var(--space-2);
}

.selected-relation {
  display: inline-flex;
  max-width: 100%;
  min-height: var(--control-height-small);
  align-items: center;
  gap: var(--space-1);
  padding-left: var(--space-3);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-round);
  background: var(--color-surface);
}

.selected-relation > span {
  overflow: hidden;
  color: var(--color-heading);
  font-size: var(--font-size-secondary);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.batch-relation-error {
  padding: var(--space-3);
  border: 1px solid var(--color-danger);
  border-radius: var(--radius-control);
  color: var(--color-danger);
  background: var(--color-danger-soft);
  font-size: var(--font-size-secondary);
}

@media (max-width: 640px) {
  .batch-relation-content {
    gap: var(--space-3);
  }
}
</style>
