<script setup lang="ts">
// 这个弹窗负责：为当前页所选商品批量选择并添加分类、标签关系

import { computed, onUnmounted, ref, watch } from 'vue'

import { getApiErrorMessage } from '@/api/error'
import AppButton from '@/components/actions/AppButton.vue'
import AppIconButton from '@/components/actions/AppIconButton.vue'
import AppSearchInput from '@/components/forms/AppSearchInput.vue'
import AppTabs from '@/components/navigation/AppTabs.vue'
import AppModal from '@/components/overlays/AppModal.vue'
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
  modelValue: boolean
  selectedCount: number
  submitting: boolean
  errorMessage?: string
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  submit: [payload: {
    categoryIds: number[]
    tagIds: number[]
  }]
}>()

const message = useMessage()
const permissionStore = usePermissionStore()
const relationKind = ref<RelationKind>('category')
const selectedCategories = ref<ProductRelationOption[]>([])
const selectedTags = ref<ProductRelationOption[]>([])
const searchValue = ref('')
const optionMap = ref(new Map<number, ProductRelationOption>())
const currentPage = ref(0)
const totalPages = ref(1)
const isLoading = ref(false)
const isCreating = ref(false)
const hasLoaded = ref(false)
let latestRequestId = 0
let searchTimer: ReturnType<typeof setTimeout> | null = null

const kindTabs: Array<{ label: string; value: RelationKind }> = [
  { label: '商品分类', value: 'category' },
  { label: '商品标签', value: 'tag' },
]

const entityName = computed(() => relationKind.value === 'category' ? '分类' : '标签')
const selectedRelations = computed(() => (
  relationKind.value === 'category' ? selectedCategories.value : selectedTags.value
))
const selectedIds = computed(() => new Set(selectedRelations.value.map((item) => item.id)))
const selectedTotal = computed(() => selectedCategories.value.length + selectedTags.value.length)
const hasMore = computed(() => currentPage.value < totalPages.value)
const canCreateTaxonomy = computed(() => permissionStore.hasPermission('products.manage_taxonomy'))
const isInteractionDisabled = computed(() => props.submitting || isCreating.value)
const availableRelations = computed(() => Array.from(optionMap.value.values())
  .filter((item) => !item.is_system))
const normalizedSearchValue = computed(() => searchValue.value.trim())
const exactSearchOption = computed(() => availableRelations.value.find(
  (item) => item.name.trim().toLocaleLowerCase() === normalizedSearchValue.value.toLocaleLowerCase(),
))
const canCreateSearchValue = computed(() => (
  Boolean(normalizedSearchValue.value)
  && !exactSearchOption.value
  && canCreateTaxonomy.value
))

function resetOptions() {
  latestRequestId += 1
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = null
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
      is_active: true,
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

function searchOptions(value: string) {
  searchValue.value = value
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(() => void loadOptions(true), 180)
}

function getSelectedList(kind: RelationKind) {
  return kind === 'category' ? selectedCategories.value : selectedTags.value
}

function setSelectedList(kind: RelationKind, relations: ProductRelationOption[]) {
  if (kind === 'category') selectedCategories.value = relations
  else selectedTags.value = relations
}

function toggleRelation(relation: ProductRelationOption) {
  if (isInteractionDisabled.value || relation.is_system) return

  if (selectedIds.value.has(relation.id)) {
    if (relationKind.value === 'tag') return
    removeRelation(relationKind.value, relation.id)
    return
  }

  setSelectedList(relationKind.value, [...selectedRelations.value, relation])
}

function removeRelation(kind: RelationKind, relationId: number) {
  setSelectedList(kind, getSelectedList(kind).filter((item) => item.id !== relationId))
}

function clearAllSelectedRelations() {
  if (isInteractionDisabled.value) return
  selectedCategories.value = []
  selectedTags.value = []
}

async function createRelationFromSearch() {
  const name = normalizedSearchValue.value
  if (!name || isInteractionDisabled.value) return

  if (exactSearchOption.value) {
    toggleRelation(exactSearchOption.value)
    return
  }

  if (!canCreateTaxonomy.value) {
    message.warning(`当前账号没有新建商品${entityName.value}的权限`)
    return
  }

  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = null
  isCreating.value = true

  try {
    const response = relationKind.value === 'category'
      ? await createProductCategory({
          name,
          description: '',
          sort_order: 0,
          is_active: true,
        })
      : await createProductTag({
          name,
          description: '',
          is_active: true,
        })
    const createdRelation: ProductRelationOption = {
      id: response.data.id,
      name: response.data.name,
      is_active: response.data.is_active,
      is_system: 'is_system' in response.data ? Boolean(response.data.is_system) : false,
    }

    setSelectedList(relationKind.value, [...selectedRelations.value, createdRelation])
    searchValue.value = ''
    message.success(`已创建并选择商品${entityName.value}`)
    await loadOptions(true)
  } catch (error) {
    message.error(getApiErrorMessage(error))
  } finally {
    isCreating.value = false
  }
}

function submit() {
  if (!selectedTotal.value || props.submitting) return
  emit('submit', {
    categoryIds: selectedCategories.value.map((item) => item.id),
    tagIds: selectedTags.value.map((item) => item.id),
  })
}

watch(relationKind, () => {
  resetOptions()
  if (props.modelValue) void loadOptions(true)
})

watch(() => props.modelValue, (isOpen) => {
  resetOptions()
  selectedCategories.value = []
  selectedTags.value = []
  if (isOpen) {
    void loadOptions(true)
  }
})

onUnmounted(resetOptions)
</script>

<template>
  <AppModal :model-value="modelValue" title="批量编辑分类与标签" size="large" :body-scroll="false"
    :close-disabled="submitting" @update:model-value="emit('update:modelValue', $event)">
    <template #header>
      <div class="dialog-heading">
        <h2>批量编辑分类与标签</h2>
        <span class="selection-count">已选 {{ selectedCount }} 件商品</span>
      </div>
    </template>

    <div class="batch-relation-content">
      <section class="relation-browser" aria-label="可选分类与标签">
        <div class="relation-toolbar" :class="{ 'is-disabled': isInteractionDisabled }">
          <AppTabs :model-value="relationKind" :options="kindTabs" aria-label="切换商品分类或标签"
            @update:model-value="relationKind = $event as RelationKind" />
        </div>

        <Transition name="app-fade-slide" mode="out-in">
          <div :key="relationKind" class="relation-workspace">
            <div class="relation-search">
              <AppSearchInput :model-value="searchValue"
                :placeholder="canCreateTaxonomy ? `搜索或输入新${entityName}，回车创建` : `搜索商品${entityName}`"
                :aria-label="`搜索商品${entityName}`" :disabled="isInteractionDisabled"
                @update:model-value="searchOptions" @search="createRelationFromSearch" @clear="searchOptions('')" />
            </div>

            <div class="relation-options" :class="{ 'is-tag-cloud': relationKind === 'tag' }"
              :aria-busy="isLoading || isCreating">
              <div v-if="isLoading && !hasLoaded" class="option-state">
                <i class="bi bi-arrow-repeat is-spinning" aria-hidden="true"></i>
                <span>正在加载商品{{ entityName }}</span>
              </div>

              <template v-else-if="availableRelations.length">
                <button v-for="item in availableRelations" :key="item.id" type="button" class="relation-option"
                  :class="{ 'is-selected': selectedIds.has(item.id), 'is-tag-option': relationKind === 'tag' }"
                  :disabled="isInteractionDisabled"
                  :aria-pressed="relationKind === 'category' ? selectedIds.has(item.id) : undefined"
                  :aria-disabled="relationKind === 'tag' && selectedIds.has(item.id) || undefined"
                  @click="toggleRelation(item)">
                  <span class="option-mark">
                    <i class="bi" :class="relationKind === 'category' ? 'bi-folder2' : 'bi-tag'" aria-hidden="true"></i>
                  </span>
                  <span class="option-name">{{ item.name }}</span>
                  <span v-if="!item.is_active" class="inactive-label">已停用</span>
                  <span v-if="relationKind === 'category'" class="option-check" aria-hidden="true">
                    <i v-if="selectedIds.has(item.id)" class="bi bi-check-lg"></i>
                  </span>
                </button>

                <AppButton v-if="hasMore" class="load-more-button" variant="secondary" :loading="isLoading"
                  loading-text="正在加载" :disabled="isInteractionDisabled" @click="loadOptions(false)">
                  加载更多
                </AppButton>
              </template>

              <button v-if="canCreateSearchValue" type="button" class="create-option" :disabled="isInteractionDisabled"
                @click="createRelationFromSearch">
                <i class="bi bi-plus-circle" aria-hidden="true"></i>
                创建新{{ entityName }}“{{ normalizedSearchValue }}”
              </button>

              <div v-if="hasLoaded && !availableRelations.length && !canCreateSearchValue" class="option-state">
                <i class="bi bi-search" aria-hidden="true"></i>
                <strong>没有找到商品{{ entityName }}</strong>
                <span>请调整搜索关键词后重试。</span>
              </div>
            </div>
          </div>
        </Transition>
      </section>

      <section class="selected-panel" aria-label="已选关系">
        <div class="selected-heading">
          <span>已选清单（{{ selectedTotal }}）</span>
          <AppButton v-if="selectedTotal" variant="danger" :disabled="isInteractionDisabled"
            @click="clearAllSelectedRelations">
            <template #icon><i class="bi bi-trash3" aria-hidden="true"></i></template>
            全部清空
          </AppButton>
        </div>

        <div class="selected-area">
          <div class="selected-groups">
            <section class="selected-group">
              <h3 v-if="selectedCategories.length">商品分类</h3>
              <TransitionGroup name="relation-choice" tag="div" class="selected-list">
                <div v-for="item in selectedCategories" :key="item.id" class="selected-relation">
                  <span class="selected-mark"><i class="bi bi-folder2" aria-hidden="true"></i></span>
                  <span class="selected-name">{{ item.name }}</span>
                  <AppIconButton :label="`移出待添加分类：${item.name}`" size="small" :disabled="submitting"
                    @click="removeRelation('category', item.id)">
                    <i class="bi bi-x-lg" aria-hidden="true"></i>
                  </AppIconButton>
                </div>
              </TransitionGroup>
            </section>

            <section class="selected-group">
              <h3 v-if="selectedTags.length">商品标签</h3>
              <TransitionGroup name="relation-choice" tag="div" class="selected-list is-tag-cloud">
                <div v-for="item in selectedTags" :key="item.id" class="selected-relation is-tag-chip">
                  <span class="selected-mark"><i class="bi bi-tag" aria-hidden="true"></i></span>
                  <span class="selected-name">{{ item.name }}</span>
                  <AppIconButton :label="`移出待添加标签：${item.name}`" size="small" :disabled="submitting"
                    @click="removeRelation('tag', item.id)">
                    <i class="bi bi-x-lg" aria-hidden="true"></i>
                  </AppIconButton>
                </div>
              </TransitionGroup>
            </section>
          </div>

          <Transition name="relation-empty">
            <div v-if="!selectedTotal" class="selected-empty">
              <span class="empty-mark"><i class="bi bi-inbox" aria-hidden="true"></i></span>
              <strong>尚未选择分类或标签</strong>
              <span>请从左侧勾选需要添加的内容。</span>
            </div>
          </Transition>
        </div>

        <div v-if="errorMessage" class="batch-relation-error" role="alert">{{ errorMessage }}</div>
      </section>
    </div>

    <template #footer>
      <div class="batch-footer">
        <p>
          将为 <strong>{{ selectedCount }}</strong> 件商品添加
          <strong>{{ selectedCategories.length }}</strong> 个分类、
          <strong>{{ selectedTags.length }}</strong> 个标签
        </p>
        <div class="footer-actions">
          <AppButton variant="secondary" :disabled="submitting"
            @click="emit('update:modelValue', false)">取消</AppButton>
          <AppButton :loading="submitting" loading-text="正在逐项处理" :disabled="!selectedTotal"
            @click="submit">
            保存修改
          </AppButton>
        </div>
      </div>
    </template>
  </AppModal>
</template>

<style scoped>
.dialog-heading,
.batch-footer,
.relation-toolbar,
.selected-heading,
.footer-actions {
  display: flex;
  align-items: center;
}

.dialog-heading {
  min-width: 0;
  gap: var(--space-3);
}

.dialog-heading h2 {
  margin: 0;
}

.selection-count {
  padding: 3px var(--space-2);
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-round);
  color: var(--color-text-secondary);
  background: var(--color-surface-muted);
  font-size: var(--font-size-secondary);
  white-space: nowrap;
}

.batch-relation-content {
  display: grid;
  height: min(430px, calc(100dvh - 220px));
  min-height: 360px;
  overflow: hidden;
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-panel);
  background: var(--color-surface);
  grid-template-columns: minmax(0, 55fr) minmax(280px, 45fr);
}

.relation-browser,
.selected-panel {
  display: flex;
  min-width: 0;
  min-height: 0;
  flex-direction: column;
}

.relation-browser {
  border-right: 1px solid var(--color-divider);
  background: var(--color-surface-muted);
}

.relation-toolbar {
  min-height: 56px;
  padding: var(--space-2) var(--space-3);
  border-bottom: 1px solid var(--color-divider);
  background: var(--color-surface);
}

.relation-option,
.create-option {
  border: 0;
  cursor: pointer;
  font: inherit;
}

.relation-toolbar :deep(.app-tabs) {
  width: 100%;
  box-shadow: none;
}

.relation-toolbar.is-disabled {
  pointer-events: none;
  opacity: .6;
}

.relation-workspace {
  display: flex;
  min-height: 0;
  flex: 1 1 0;
  flex-direction: column;
}

.relation-search {
  padding: var(--space-3);
}

.relation-search :deep(.app-search-input) {
  width: 100%;
  box-shadow: none;
}

.relation-options {
  display: flex;
  height: 0;
  min-height: 0;
  padding: 0 var(--space-3) var(--space-3);
  overflow-y: auto;
  flex: 1 1 0;
  flex-direction: column;
  gap: var(--space-2);
}

.relation-option {
  position: relative;
  display: grid;
  min-height: 46px;
  flex: 0 0 auto;
  align-items: center;
  gap: var(--space-2);
  padding: var(--space-2) 48px var(--space-2) var(--space-3);
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-control);
  color: var(--color-text);
  background: var(--color-surface);
  grid-template-columns: 30px minmax(0, 1fr) auto;
  text-align: left;
  transition: var(--transition-hover);
}

.relation-option:hover,
.relation-option.is-selected {
  border-color: var(--color-hover-border);
  background: var(--color-primary-soft);
}

.relation-option.is-selected {
  border-color: var(--color-primary);
}

.option-mark,
.selected-mark,
.empty-mark {
  display: inline-grid;
  border-radius: var(--radius-control);
  color: var(--color-primary);
  background: var(--color-primary-soft);
  place-items: center;
}

.option-mark {
  width: 30px;
  height: 30px;
}

.option-name,
.selected-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.inactive-label,
.selected-relation small {
  color: var(--color-text-muted);
  font-size: var(--font-size-secondary);
}

.option-check {
  position: absolute;
  top: 50%;
  right: var(--space-3);
  display: inline-grid;
  width: 22px;
  height: 22px;
  border: 1px solid var(--color-border);
  border-radius: 6px;
  color: var(--color-surface);
  background: var(--color-surface);
  place-items: center;
  transform: translateY(-50%);
}

.is-selected .option-check {
  border-color: var(--color-primary);
  background: var(--color-primary);
}

.load-more-button {
  width: 100%;
  flex: 0 0 auto;
}

.relation-options.is-tag-cloud {
  align-content: flex-start;
  align-items: flex-start;
  flex-direction: row;
  flex-wrap: wrap;
}

.relation-options.is-tag-cloud .relation-option {
  display: inline-flex;
  width: auto;
  min-height: 36px;
  gap: var(--space-2);
  padding: var(--space-1) var(--space-2);
  border-radius: var(--radius-control);
}

.relation-options.is-tag-cloud .relation-option.is-selected {
  cursor: default;
}

.relation-options.is-tag-cloud .option-mark {
  display: none;
}

.relation-options.is-tag-cloud .option-check {
  position: static;
  width: 20px;
  height: 20px;
  flex: 0 0 20px;
  transform: none;
}

.relation-options.is-tag-cloud .create-option,
.relation-options.is-tag-cloud .load-more-button,
.relation-options.is-tag-cloud .option-state {
  width: 100%;
}

.create-option {
  display: flex;
  min-height: 44px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  gap: var(--space-2);
  padding: var(--space-2) var(--space-3);
  border: 1px dashed var(--color-primary);
  border-radius: var(--radius-control);
  color: var(--color-primary);
  background: var(--color-surface);
  font-weight: 600;
}

.create-option:hover {
  background: var(--color-primary-soft);
}

.option-state,
.selected-empty {
  display: grid;
  min-height: 180px;
  align-content: center;
  justify-items: center;
  gap: var(--space-2);
  color: var(--color-text-muted);
  text-align: center;
}

.relation-options > .option-state {
  height: 100%;
  min-height: 0;
  flex: 1 1 100%;
}

.option-state > i {
  font-size: var(--font-size-page-title);
}

.option-state strong,
.selected-empty strong {
  color: var(--color-heading);
}

.is-spinning {
  animation: batch-option-spin .8s linear infinite;
}

@keyframes batch-option-spin {
  to {
    transform: rotate(360deg);
  }
}

.selected-panel {
  gap: var(--space-3);
  padding: var(--space-4);
}

.selected-heading {
  min-height: var(--control-height-default);
  justify-content: space-between;
  gap: var(--space-3);
  color: var(--color-heading);
  font-weight: 600;
}

.selected-area {
  position: relative;
  min-height: 0;
  padding: var(--space-3);
  overflow-y: auto;
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-control);
  background: var(--color-surface-muted);
  flex: 1 1 auto;
}

.selected-list {
  position: relative;
  display: grid;
  gap: var(--space-2);
}

.selected-groups,
.selected-group {
  display: grid;
  gap: var(--space-3);
}

.selected-list.is-tag-cloud {
  display: flex;
  align-items: flex-start;
  flex-wrap: wrap;
}

.selected-group h3 {
  margin: 0;
  color: var(--color-text-muted);
  font-size: var(--font-size-secondary);
}

.selected-relation {
  display: grid;
  min-height: 42px;
  align-items: center;
  gap: var(--space-2);
  padding: var(--space-1) var(--space-1) var(--space-1) var(--space-2);
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-control);
  background: var(--color-surface);
  grid-template-columns: 28px minmax(0, 1fr) var(--control-height-small);
}

.selected-relation :deep(.app-icon-button) {
  justify-self: end;
}

.selected-relation.is-tag-chip {
  display: inline-flex;
  width: auto;
  min-height: 36px;
  gap: var(--space-1);
  padding: 1px 1px 1px var(--space-3);
  border-color: color-mix(in srgb, var(--color-primary) 22%, var(--color-divider));
  border-radius: var(--radius-control);
  color: var(--color-primary);
  background: var(--color-primary-soft);
}

.selected-relation.is-tag-chip .selected-mark {
  display: none;
}

.selected-mark {
  width: 28px;
  height: 28px;
}

.selected-empty {
  position: absolute;
  inset: var(--space-3);
  min-height: 160px;
}

.relation-choice-enter-active {
  transition:
    opacity 200ms ease-out,
    transform 200ms cubic-bezier(.16, 1, .3, 1);
}

.relation-choice-leave-active {
  position: absolute;
  transition:
    opacity 140ms ease-in,
    transform 140ms ease-in;
}

.relation-choice-move {
  transition: transform 180ms cubic-bezier(.16, 1, .3, 1);
}

.relation-choice-enter-from {
  opacity: 0;
  transform: scale(.86);
}

.relation-choice-leave-to {
  opacity: 0;
  transform: scale(.92);
}

.selected-list:not(.is-tag-cloud) .relation-choice-leave-active {
  width: 100%;
}

.relation-empty-enter-active {
  transition: opacity 140ms ease-out 60ms;
}

.relation-empty-leave-active {
  transition: opacity 100ms ease-in;
}

.relation-empty-enter-from,
.relation-empty-leave-to {
  opacity: 0;
}

.empty-mark {
  width: 46px;
  height: 46px;
  border-radius: 50%;
  font-size: var(--font-size-page-title);
}

.batch-relation-error {
  padding: var(--space-3);
  border: 1px solid var(--color-danger);
  border-radius: var(--radius-control);
  color: var(--color-danger);
  background: var(--color-danger-soft);
  font-size: var(--font-size-secondary);
}

.batch-footer {
  width: 100%;
  justify-content: space-between;
  gap: var(--space-4);
}

.batch-footer p {
  margin: 0;
  color: var(--color-text-muted);
  font-size: var(--font-size-secondary);
}

.batch-footer strong {
  color: var(--color-primary);
}

.footer-actions {
  flex: 0 0 auto;
  gap: var(--space-2);
}

button:disabled {
  cursor: not-allowed;
}

@media (max-width: 720px) {
  .dialog-heading {
    align-items: flex-start;
    flex-direction: column;
    gap: var(--space-1);
  }

  .batch-relation-content {
    height: min(620px, calc(100dvh - 210px));
    min-height: 0;
    gap: var(--space-2);
    border: 0;
    border-radius: 0;
    background: transparent;
    grid-template-columns: 1fr;
    grid-template-rows: minmax(230px, .9fr) minmax(190px, 1.1fr);
  }

  .relation-browser {
    overflow: hidden;
    border: 1px solid var(--color-divider);
    border-radius: var(--radius-control);
  }

  .relation-toolbar {
    min-height: 50px;
    padding-inline: var(--space-2);
  }

  .relation-search {
    padding: var(--space-2);
  }

  .relation-options {
    padding: 0 var(--space-2) var(--space-2);
  }

  .selected-panel {
    gap: var(--space-2);
    padding: var(--space-2);
    overflow: hidden;
    border: 1px solid var(--color-divider);
    border-radius: var(--radius-control);
    background: var(--color-surface);
  }

  .selected-heading {
    min-height: var(--control-height-default);
  }

  .selected-area {
    padding: var(--space-2);
    border: 0;
  }

  .selected-empty {
    inset: var(--space-2);
    min-height: 120px;
  }

  .batch-footer {
    align-items: stretch;
    flex-direction: column;
    gap: var(--space-2);
  }

  .footer-actions,
  .footer-actions :deep(.app-button) {
    width: 100%;
  }

  .footer-actions :deep(.app-button) {
    flex: 1 1 0;
  }
}

@media (prefers-reduced-motion: reduce) {
  .is-spinning,
  .relation-choice-enter-active,
  .relation-choice-leave-active,
  .relation-choice-move,
  .relation-empty-enter-active,
  .relation-empty-leave-active {
    animation-duration: 0.01ms;
    transition-duration: 0.01ms !important;
    transition-delay: 0ms !important;
  }
}
</style>
