<script setup lang="ts">
// 这个组件负责：远程添加商品分类或标签，并维护已选关系和分类顺序

import { computed, onUnmounted, ref } from 'vue'

import { getApiErrorMessage } from '@/api/error'
import AppIconButton from '@/components/actions/AppIconButton.vue'
import AppSelect from '@/components/forms/AppSelect.vue'
import { useMessage } from '@/composables/useMessage'
import { getProductCategoryList, getProductTagList } from '@/modules/products/api'
import type { ProductRelationOption } from '@/modules/products/types'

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
const searchValue = ref('')
const optionMap = ref(new Map<number, ProductRelationOption>())
const currentPage = ref(0)
const totalPages = ref(1)
const isLoading = ref(false)
const hasLoaded = ref(false)
let latestRequestId = 0
let searchTimer: ReturnType<typeof setTimeout> | null = null

const entityName = computed(() => props.kind === 'category' ? '分类' : '标签')
const selectedIds = computed(() => new Set(props.modelValue.map((item) => item.id)))
const options = computed(() => Array.from(optionMap.value.values())
  .filter((item) => !selectedIds.value.has(item.id) && !item.is_system)
  .map((item) => ({ label: item.name, value: String(item.id) })))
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

function addOption(value: string) {
  const option = optionMap.value.get(Number(value))
  if (!option || selectedIds.value.has(option.id) || option.is_system) return

  const current = props.kind === 'category'
    ? props.modelValue.filter((item) => !item.is_system)
    : [...props.modelValue]
  emit('update:modelValue', [...current, option])
}

function removeOption(optionId: number) {
  emit('update:modelValue', props.modelValue.filter((item) => item.id !== optionId))
}

function moveOption(index: number, direction: -1 | 1) {
  const targetIndex = index + direction
  if (targetIndex < 0 || targetIndex >= props.modelValue.length) return

  const nextValue = [...props.modelValue]
  const current = nextValue[index]
  const target = nextValue[targetIndex]
  if (!current || !target) return

  nextValue[index] = target
  nextValue[targetIndex] = current
  emit('update:modelValue', nextValue)
}

onUnmounted(() => {
  latestRequestId += 1
  if (searchTimer) clearTimeout(searchTimer)
})
</script>

<template>
  <div class="product-relation-selector" :class="{ 'is-disabled': disabled }">
    <AppSelect
      model-value=""
      :control-id="controlId"
      :options="options"
      remote
      :disabled="disabled"
      :search-value="searchValue"
      :search-placeholder="`搜索可用商品${entityName}`"
      :placeholder="`添加商品${entityName}`"
      :aria-label="`添加商品${entityName}`"
      :aria-describedby="ariaDescribedby"
      :aria-invalid="ariaInvalid"
      :loading="isLoading"
      :has-more="hasMore"
      :empty-text="`没有可添加的商品${entityName}`"
      @open="openOptions"
      @search="searchOptions"
      @load-more="loadOptions(false)"
      @update:model-value="addOption"
    />

    <div v-if="modelValue.length" class="selected-relations" :aria-label="`已选商品${entityName}`">
      <div
        v-for="(item, index) in modelValue"
        :key="item.id"
        class="selected-relation"
        :class="{ 'is-unavailable': !item.is_active, 'is-system': item.is_system }"
      >
        <span class="relation-order">{{ kind === 'category' ? index + 1 : '•' }}</span>
        <span class="relation-name">
          <strong>{{ item.name }}</strong>
          <small v-if="kind === 'category' && index === 0">{{ item.is_system ? '系统回退分类' : '主分类' }}</small>
          <small v-else-if="!item.is_active">已停用，修改关系前请移除</small>
        </span>
        <div class="relation-actions">
          <template v-if="kind === 'category' && !item.is_system">
            <AppIconButton
              label="上移分类"
              :disabled="disabled || index === 0"
              @click="moveOption(index, -1)"
            >
              <i class="bi bi-arrow-up" aria-hidden="true"></i>
            </AppIconButton>
            <AppIconButton
              label="下移分类"
              :disabled="disabled || index === modelValue.length - 1"
              @click="moveOption(index, 1)"
            >
              <i class="bi bi-arrow-down" aria-hidden="true"></i>
            </AppIconButton>
          </template>
          <AppIconButton
            v-if="!item.is_system"
            :label="`移除${entityName}：${item.name}`"
            :disabled="disabled"
            variant="danger"
            @click="removeOption(item.id)"
          >
            <i class="bi bi-x-lg" aria-hidden="true"></i>
          </AppIconButton>
        </div>
      </div>
    </div>

    <p v-else class="relation-empty">
      {{ kind === 'category' ? '未选择普通分类，保存后将使用系统“未分类”。' : '当前商品不使用标签。' }}
    </p>
  </div>
</template>

<style scoped>
.product-relation-selector,
.selected-relations {
  display: grid;
  gap: var(--space-2);
}

.product-relation-selector.is-disabled {
  opacity: .65;
}

.selected-relation {
  display: grid;
  min-width: 0;
  min-height: var(--control-height-large);
  align-items: center;
  gap: var(--space-2);
  padding: var(--space-2);
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-control);
  background: var(--color-surface);
  grid-template-columns: 30px minmax(0, 1fr) auto;
}

.selected-relation.is-unavailable {
  border-color: var(--color-status-warning);
  background: var(--color-status-warning-background);
}

.selected-relation.is-system {
  background: var(--color-surface-muted);
}

.relation-order {
  display: grid;
  width: 28px;
  height: 28px;
  border-radius: var(--radius-round);
  color: var(--color-primary);
  background: var(--color-primary-soft);
  font-size: var(--font-size-caption);
  font-weight: 700;
  place-items: center;
}

.relation-name {
  display: grid;
  min-width: 0;
  gap: 2px;
}

.relation-name strong,
.relation-name small {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.relation-name strong {
  color: var(--color-heading);
  font-size: var(--font-size-secondary);
}

.relation-name small,
.relation-empty {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

.relation-actions {
  display: flex;
  gap: var(--space-1);
}

.relation-empty {
  margin: 0;
  padding: var(--space-3);
  border: 1px dashed var(--color-border);
  border-radius: var(--radius-control);
  text-align: center;
}

/* 桌面端将已选关系收拢为可换行的紧凑项，避免每个分类或标签独占整行。 */
@media (min-width: 761px) {
  .selected-relations {
    display: flex;
    align-items: flex-start;
    flex-wrap: wrap;
  }

  .selected-relation {
    width: auto;
    max-width: 100%;
    min-height: 40px;
    padding: var(--space-1) var(--space-2);
  }

  .relation-name {
    display: flex;
    align-items: baseline;
    gap: var(--space-2);
  }
}

@media (max-width: 520px) {
  .selected-relation {
    align-items: start;
    grid-template-columns: 28px minmax(0, 1fr);
  }

  .relation-actions {
    grid-column: 2;
  }
}
</style>
