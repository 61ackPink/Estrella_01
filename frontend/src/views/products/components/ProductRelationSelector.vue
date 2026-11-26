<script setup lang="ts">
// 这个组件负责：通过公共可搜索多选框维护商品分类、标签及分类顺序。

import { computed, onUnmounted, ref } from 'vue'

import { getApiErrorMessage } from '@/api/error'
import AppStatusBadge from '@/components/data-display/AppStatusBadge.vue'
import AppMultiSelect from '@/components/forms/AppMultiSelect.vue'
import type { MultiSelectOption } from '@/components/forms/AppMultiSelect.vue'
import { useMessage } from '@/composables/useMessage'
import {
  createProductCategory,
  createProductTag,
  getProductCategoryList,
  getProductTagList,
} from '@/modules/products/api'
import type { ProductRelationOption } from '@/modules/products/types'
import { usePermissionStore } from '@/stores/permission'

type RelationKind = 'category' | 'tag'

const props = defineProps<{
  modelValue: ProductRelationOption[]
  kind: RelationKind
  controlId: string
  ariaDescribedby?: string
  ariaInvalid?: boolean
  disabled?: boolean
}>()

const emit = defineEmits<{
  'update:modelValue': [value: ProductRelationOption[]]
}>()

const message = useMessage()
const permissionStore = usePermissionStore()
const searchValue = ref('')
const optionMap = ref(new Map<number, ProductRelationOption>())
const currentPage = ref(0)
const totalPages = ref(1)
const isLoading = ref(false)
const isCreating = ref(false)
const hasLoaded = ref(false)
let latestRequestId = 0
let searchTimer: ReturnType<typeof setTimeout> | null = null

const entityName = computed(() => props.kind === 'category' ? '分类' : '标签')
const canCreateTaxonomy = computed(() => permissionStore.hasPermission('products.manage_taxonomy'))
const selectedOptions = computed<MultiSelectOption[]>(() => props.modelValue.map((item) => ({
  label: item.name,
  value: String(item.id),
  unavailable: !item.is_active,
})))
const options = computed<MultiSelectOption[]>(() => Array.from(optionMap.value.values())
  .filter((item) => !item.is_system)
  .map((item) => ({
    label: item.name,
    value: String(item.id),
    unavailable: !item.is_active,
  })))
const hasMore = computed(() => currentPage.value < totalPages.value)

async function loadOptions(reset = false) {
  if (!reset && (isLoading.value || !hasMore.value)) return

  const requestId = ++latestRequestId
  const nextPage = reset ? 1 : currentPage.value + 1
  isLoading.value = true

  try {
    const params = {
      keyword: searchValue.value.trim() || undefined,
      is_active: true,
      page: nextPage,
      page_size: 50,
    }
    const result = props.kind === 'category'
      ? await getProductCategoryList(params)
      : await getProductTagList(params)
    if (requestId !== latestRequestId) return

    const nextOptions = reset
      ? new Map<number, ProductRelationOption>()
      : new Map(optionMap.value)
    result.data.results.forEach((item) => {
      nextOptions.set(item.id, {
        id: item.id,
        name: item.name,
        is_active: item.is_active,
        is_system: 'is_system' in item ? Boolean(item.is_system) : false,
      })
    })

    optionMap.value = nextOptions
    currentPage.value = result.data.page
    totalPages.value = Math.max(result.data.total_pages, 1)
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

function updateRelations(value: MultiSelectOption[]) {
  const relationMap = new Map<number, ProductRelationOption>()
  props.modelValue.forEach((item) => relationMap.set(item.id, item))
  optionMap.value.forEach((item) => relationMap.set(item.id, item))

  const nextValue = value.flatMap((item) => {
    const relation = relationMap.get(Number(item.value))
    return relation && !relation.is_system ? [relation] : []
  })
  emit('update:modelValue', nextValue)
}

async function createRelation(name: string) {
  if (!canCreateTaxonomy.value || isCreating.value) {
    message.warning(`当前账号没有新建商品${entityName.value}的权限`)
    return
  }

  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = null
  isCreating.value = true

  try {
    const response = props.kind === 'category'
      ? await createProductCategory({ name, description: '', sort_order: 0, is_active: true })
      : await createProductTag({ name, description: '', is_active: true })
    const createdRelation: ProductRelationOption = {
      id: response.data.id,
      name: response.data.name,
      is_active: response.data.is_active,
      is_system: 'is_system' in response.data ? Boolean(response.data.is_system) : false,
    }

    optionMap.value.set(createdRelation.id, createdRelation)
    emit('update:modelValue', [...props.modelValue, createdRelation])
    searchValue.value = ''
    message.success(`已创建并选择商品${entityName.value}`)
    await loadOptions(true)
  } catch (error) {
    message.error(getApiErrorMessage(error))
  } finally {
    isCreating.value = false
  }
}

onUnmounted(() => {
  latestRequestId += 1
  if (searchTimer) clearTimeout(searchTimer)
})
</script>

<template>
  <div class="product-relation-selector">
    <AppMultiSelect
      :model-value="selectedOptions"
      :options="options"
      :control-id="controlId"
      :disabled="disabled"
      :sortable="kind === 'category'"
      :allow-create="canCreateTaxonomy"
      :creating="isCreating"
      :create-text="`创建商品${entityName}`"
      :search-value="searchValue"
      :placeholder="`搜索并添加商品${entityName}`"
      :aria-label="`搜索并添加商品${entityName}`"
      :aria-describedby="ariaDescribedby"
      :aria-invalid="ariaInvalid"
      :loading="isLoading"
      :loaded="hasLoaded"
      :has-more="hasMore"
      :empty-text="`没有可添加的商品${entityName}`"
      @open="openOptions"
      @search="searchOptions"
      @load-more="loadOptions(false)"
      @create="createRelation"
      @update:model-value="updateRelations"
      @update:search-value="searchValue = $event"
    >
      <template v-if="kind === 'category'" #selected="{ option, index, remove }">
        <AppStatusBadge :variant="option.unavailable ? 'neutral' : 'info'" compact class="category-badge">
          <i class="bi bi-grip-vertical drag-handle" aria-hidden="true"></i>
          <span class="relation-label">{{ option.label }}</span>
          <small v-if="index === 0">主分类</small>
          <button type="button" class="relation-remove" :aria-label="`移除分类：${option.label}`" :disabled="disabled" @click.stop="remove()">
            <i class="bi bi-x-lg" aria-hidden="true"></i>
          </button>
        </AppStatusBadge>
      </template>
    </AppMultiSelect>
  </div>
</template>

<style scoped>
.product-relation-selector {
  display: grid;
  gap: var(--space-2);
}

.category-badge {
  max-width: 100%;
  gap: var(--space-1);
}

.drag-handle {
  cursor: grab;
  font-size: 13px;
}

.relation-label {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.category-badge small {
  color: inherit;
  font-size: var(--font-size-caption);
  opacity: .75;
}

.relation-remove {
  display: grid;
  width: 18px;
  height: 18px;
  padding: 0;
  border: 0;
  border-radius: var(--radius-round);
  color: inherit;
  background: transparent;
  cursor: pointer;
  font-size: 10px;
  place-items: center;
}

.relation-remove:hover:not(:disabled),
.relation-remove:focus-visible {
  background: color-mix(in srgb, currentColor 12%, transparent);
  outline: none;
}

</style>
