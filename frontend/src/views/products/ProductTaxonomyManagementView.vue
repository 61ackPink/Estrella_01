<script setup lang="ts">
// 这个页面负责：查询、创建、修改和删除商品分类与标签

import { computed, nextTick, onMounted, onUnmounted, reactive, ref, watch } from 'vue'

import { getApiErrorMessage, getApiErrorStatus, getApiFieldErrors } from '@/api/error'
import AppButton from '@/components/actions/AppButton.vue'
import AppRefreshButton from '@/components/actions/AppRefreshButton.vue'
import AppDataState from '@/components/data-display/AppDataState.vue'
import AppDetailFields from '@/components/data-display/AppDetailFields.vue'
import AppPagination from '@/components/data-display/AppPagination.vue'
import AppStatGroup from '@/components/data-display/AppStatGroup.vue'
import AppStatusBadge from '@/components/data-display/AppStatusBadge.vue'
import AppFormField from '@/components/forms/AppFormField.vue'
import AppFilterField from '@/components/forms/AppFilterField.vue'
import AppSearchInput from '@/components/forms/AppSearchInput.vue'
import AppSelect from '@/components/forms/AppSelect.vue'
import AppResponsiveFilterBar from '@/components/layout/AppResponsiveFilterBar.vue'
import AppTabs from '@/components/navigation/AppTabs.vue'
import AppConfirmModal from '@/components/overlays/AppConfirmModal.vue'
import AppModal from '@/components/overlays/AppModal.vue'
import { useFormModalGuard } from '@/composables/useFormModalGuard'
import { useMessage } from '@/composables/useMessage'
import {
  createProductCategory,
  createProductTag,
  deleteProductCategory,
  deleteProductTag,
  getProductCategoryDetail,
  getProductCategoryList,
  getProductTagDetail,
  getProductTagList,
  updateProductCategory,
  updateProductTag,
} from '@/modules/products/api'
import type {
  ProductCategoryListItem,
  ProductCategoryPayload,
  ProductCategoryUpdatePayload,
  ProductTagListItem,
  ProductTagPayload,
} from '@/modules/products/types'
import { usePermissionStore } from '@/stores/permission'
import ObjectAuditLogList from '@/views/audit-log/components/ObjectAuditLogList.vue'

type TaxonomyMode = 'category' | 'tag'
type StatusFilter = 'all' | 'active' | 'disabled'
type TaxonomyItem = ProductCategoryListItem | ProductTagListItem
type FormMode = 'create' | 'edit'
type DetailTab = 'profile' | 'audit'

const items = ref<TaxonomyItem[]>([])
const taxonomyMode = ref<TaxonomyMode>('category')
const statusFilter = ref<StatusFilter>('all')
const keyword = ref('')
const currentPage = ref(1)
const pageSize = ref(20)
const count = ref(0)
const totalPages = ref(1)
const stats = reactive({ total: 0, active: 0, disabled: 0 })
const isLoading = ref(false)
const isUpdating = ref(false)
const hasLoaded = ref(false)
const errorMessage = ref('')
const contentVersion = ref(0)

const message = useMessage()
const permissionStore = usePermissionStore()
const canManage = computed(() => permissionStore.hasPermission('products.manage_taxonomy'))

const taxonomyTabs = [
  { label: '商品分类', value: 'category' },
  { label: '商品标签', value: 'tag' },
]

const statusTabs = [
  { label: '全部', value: 'all' },
  { label: '正常', value: 'active' },
  { label: '已停用', value: 'disabled' },
]

const pageSizeOptions = [12, 20, 40].map((value) => ({
  label: `每页 ${value} 条`,
  value: String(value),
}))

const entityName = computed(() => taxonomyMode.value === 'category' ? '分类' : '标签')
const activeFilterCount = computed(() => statusFilter.value === 'all' ? 0 : 1)
const statItems = computed(() => [
  {
    label: `${entityName.value}总数`,
    value: stats.total,
    icon: taxonomyMode.value === 'category' ? 'bi bi-diagram-3' : 'bi bi-tags',
  },
  { label: `正常${entityName.value}`, value: stats.active, icon: 'bi bi-check-circle', variant: 'success' as const },
  { label: `停用${entityName.value}`, value: stats.disabled, icon: 'bi bi-pause-circle', variant: 'neutral' as const },
])

let latestListRequestId = 0
let latestStatsRequestId = 0
let latestDetailRequestId = 0
let searchTimer: ReturnType<typeof setTimeout> | null = null
let suppressSearchWatch = false

function isCategory(item: TaxonomyItem): item is ProductCategoryListItem {
  return 'sort_order' in item
}

// ============ 查询与筛选 ============
async function loadItems() {
  const requestId = ++latestListRequestId
  const blockingLoad = !hasLoaded.value || !items.value.length

  if (blockingLoad) isLoading.value = true
  else isUpdating.value = true
  errorMessage.value = ''

  const params = {
    keyword: keyword.value.trim() || undefined,
    is_active: statusFilter.value === 'all' ? undefined : statusFilter.value === 'active',
    page: currentPage.value,
    page_size: pageSize.value,
  }

  try {
    const result = taxonomyMode.value === 'category'
      ? await getProductCategoryList(params)
      : await getProductTagList(params)
    if (requestId !== latestListRequestId) return

    items.value = result.data.results
    count.value = result.data.count
    currentPage.value = result.data.page
    totalPages.value = Math.max(result.data.total_pages, 1)
    if (!blockingLoad) contentVersion.value += 1
  } catch (error) {
    if (requestId !== latestListRequestId) return

    if (blockingLoad) {
      items.value = []
      errorMessage.value = getApiErrorMessage(error)
    } else {
      message.error(getApiErrorMessage(error))
    }
  } finally {
    if (requestId === latestListRequestId) {
      isLoading.value = false
      isUpdating.value = false
      hasLoaded.value = true
    }
  }
}

async function loadStats(mode: TaxonomyMode = taxonomyMode.value) {
  const requestId = ++latestStatsRequestId
  const loader = mode === 'category' ? getProductCategoryList : getProductTagList

  try {
    const [all, active, disabled] = await Promise.all([
      loader({ page: 1, page_size: 1 }),
      loader({ is_active: true, page: 1, page_size: 1 }),
      loader({ is_active: false, page: 1, page_size: 1 }),
    ])
    if (requestId !== latestStatsRequestId || mode !== taxonomyMode.value) return

    stats.total = all.data.count
    stats.active = active.data.count
    stats.disabled = disabled.data.count
  } catch {
    // 统计失败不阻塞分类标签列表。
  }
}

async function refreshData() {
  if (isLoading.value || isUpdating.value) return
  await Promise.all([loadItems(), loadStats()])
}

function resetAndLoad() {
  currentPage.value = 1
  void loadItems()
}

function changeTaxonomyMode(value: string) {
  suppressSearchWatch = true
  taxonomyMode.value = value as TaxonomyMode
  statusFilter.value = 'all'
  keyword.value = ''
  currentPage.value = 1
  items.value = []
  hasLoaded.value = false
  if (searchTimer) clearTimeout(searchTimer)
  void Promise.all([loadItems(), loadStats(taxonomyMode.value)])
  void nextTick(() => { suppressSearchWatch = false })
}

function changeStatus(value: string) {
  statusFilter.value = value as StatusFilter
  resetAndLoad()
}

function submitSearch() {
  if (searchTimer) clearTimeout(searchTimer)
  resetAndLoad()
}

function changePage(page: number) {
  if (page < 1 || page > totalPages.value || page === currentPage.value) return
  currentPage.value = page
  void loadItems()
}

function changePageSize(value: string) {
  pageSize.value = Number(value)
  resetAndLoad()
}

watch(keyword, () => {
  if (suppressSearchWatch) return
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(resetAndLoad, 220)
})

// ============ 查看详情与操作日志 ============
const detailTarget = ref<TaxonomyItem | null>(null)
const isDetailOpen = ref(false)
const isDetailLoading = ref(false)
const detailError = ref('')
const detailTab = ref<DetailTab>('profile')
const detailTabOptions = computed(() => [
  { label: `${entityName.value}资料`, value: 'profile' },
  ...(permissionStore.hasPermission('audit_logs.view')
    ? [{ label: '操作记录', value: 'audit' }]
    : []),
])

async function openDetail(item: TaxonomyItem) {
  const requestId = ++latestDetailRequestId
  const mode = taxonomyMode.value
  detailTarget.value = item
  detailTab.value = 'profile'
  detailError.value = ''
  isDetailLoading.value = true
  isDetailOpen.value = true

  try {
    const result = mode === 'category'
      ? await getProductCategoryDetail(item.id)
      : await getProductTagDetail(item.id)
    if (requestId !== latestDetailRequestId) return
    detailTarget.value = result.data
  } catch (error) {
    if (requestId !== latestDetailRequestId) return
    if (getApiErrorStatus(error) === 404) {
      isDetailOpen.value = false
      detailTarget.value = null
      message.error(`商品${entityName.value}不存在或已被删除`)
      void Promise.all([loadItems(), loadStats()])
      return
    }
    detailError.value = getApiErrorMessage(error)
  } finally {
    if (requestId === latestDetailRequestId) isDetailLoading.value = false
  }
}

function retryDetail() {
  if (detailTarget.value) void openDetail(detailTarget.value)
}

function closeDetail() {
  latestDetailRequestId += 1
  isDetailOpen.value = false
  detailTarget.value = null
  detailError.value = ''
}

// ============ 新建和编辑 ============
const isFormOpen = ref(false)
const formMode = ref<FormMode>('create')
const formTarget = ref<TaxonomyItem | null>(null)
const formEntityMode = ref<TaxonomyMode>('category')
const isFormSubmitting = ref(false)
const formErrors = reactive<Record<string, string>>({})
const taxonomyForm = reactive({
  name: '',
  description: '',
  sortOrder: 0,
  isActive: true,
})
const taxonomyFormElement = ref<HTMLFormElement | null>(null)

const {
  isDirty: isFormDirty,
  isDiscardOpen: isFormDiscardOpen,
  captureInitialState: captureFormInitialState,
  requestClose: requestCloseForm,
  handleModelUpdate: handleFormModelUpdate,
  discardChanges: discardFormChanges,
  closeAfterSave: closeFormAfterSave,
  focusFirstInvalidField,
} = useFormModalGuard({
  isOpen: isFormOpen,
  isSubmitting: isFormSubmitting,
  getSnapshot: () => ({ ...taxonomyForm }),
})

const formEntityName = computed(() => formEntityMode.value === 'category' ? '分类' : '标签')
const isSystemCategoryForm = computed(() => (
  formEntityMode.value === 'category'
  && formTarget.value !== null
  && isCategory(formTarget.value)
  && formTarget.value.is_system
))

function resetFormErrors() {
  Object.keys(formErrors).forEach((key) => delete formErrors[key])
}

function clearFormError(field: string) {
  delete formErrors[field]
}

function openCreateForm() {
  formMode.value = 'create'
  formEntityMode.value = taxonomyMode.value
  formTarget.value = null
  Object.assign(taxonomyForm, {
    name: '',
    description: '',
    sortOrder: 0,
    isActive: true,
  })
  resetFormErrors()
  captureFormInitialState()
  isFormOpen.value = true
}

function openEditForm(item: TaxonomyItem) {
  formMode.value = 'edit'
  formEntityMode.value = isCategory(item) ? 'category' : 'tag'
  formTarget.value = item
  Object.assign(taxonomyForm, {
    name: item.name,
    description: item.description,
    sortOrder: isCategory(item) ? item.sort_order : 0,
    isActive: item.is_active,
  })
  resetFormErrors()
  captureFormInitialState()
  isDetailOpen.value = false
  isFormOpen.value = true
}

function validateForm() {
  resetFormErrors()
  const maximumNameLength = formEntityMode.value === 'category' ? 100 : 50

  if (!taxonomyForm.name.trim()) formErrors.name = `请填写${formEntityName.value}名称`
  else if (taxonomyForm.name.trim().length > maximumNameLength) {
    formErrors.name = `${formEntityName.value}名称不能超过 ${maximumNameLength} 个字符`
  }
  if (taxonomyForm.description.trim().length > 500) {
    formErrors.description = '说明不能超过 500 个字符'
  }
  if (
    formEntityMode.value === 'category'
    && (!Number.isInteger(taxonomyForm.sortOrder) || taxonomyForm.sortOrder < 0)
  ) {
    formErrors.sort_order = '排序值必须是非负整数'
  }

  return !Object.keys(formErrors).length
}

async function submitForm() {
  if (isFormSubmitting.value) return
  if (!canManage.value) {
    message.warning(`当前账号没有管理商品${formEntityName.value}的权限`)
    return
  }
  if (!validateForm()) {
    await focusFirstInvalidField(taxonomyFormElement.value)
    return
  }

  isFormSubmitting.value = true
  try {
    let result
    if (formEntityMode.value === 'category') {
      const payload: ProductCategoryPayload = {
        name: taxonomyForm.name.trim(),
        description: taxonomyForm.description.trim(),
        sort_order: taxonomyForm.sortOrder,
        is_active: taxonomyForm.isActive,
      }

      if (formMode.value === 'create') {
        result = await createProductCategory(payload)
      } else {
        const updatePayload: ProductCategoryUpdatePayload = isSystemCategoryForm.value
          ? { description: payload.description, sort_order: payload.sort_order }
          : payload
        result = await updateProductCategory(formTarget.value!.id, updatePayload)
      }
    } else {
      const payload: ProductTagPayload = {
        name: taxonomyForm.name.trim(),
        description: taxonomyForm.description.trim(),
        is_active: taxonomyForm.isActive,
      }
      result = formMode.value === 'create'
        ? await createProductTag(payload)
        : await updateProductTag(formTarget.value!.id, payload)
    }

    closeFormAfterSave()
    message.success(result.message)
    statusFilter.value = 'all'
    currentPage.value = 1
    await Promise.all([loadItems(), loadStats()])
  } catch (error) {
    const fieldErrors = getApiFieldErrors(error)
    Object.assign(formErrors, fieldErrors)
    if (Object.keys(fieldErrors).length) {
      await focusFirstInvalidField(taxonomyFormElement.value)
    } else {
      message.error(getApiErrorMessage(error))
    }
  } finally {
    isFormSubmitting.value = false
  }
}

// ============ 快捷启停和删除 ============
const statusTarget = ref<TaxonomyItem | null>(null)
const isStatusOpen = ref(false)
const isStatusSubmitting = ref(false)
const deleteTarget = ref<TaxonomyItem | null>(null)
const isDeleteOpen = ref(false)
const isDeleteSubmitting = ref(false)

function getActions(item: TaxonomyItem) {
  if (!canManage.value) return []

  const actions = [{ label: `编辑${entityName.value}`, value: 'edit' }]
  if (!isCategory(item) || !item.is_system) {
    actions.push(
      { label: item.is_active ? `停用${entityName.value}` : `启用${entityName.value}`, value: 'toggle' },
      { label: `删除${entityName.value}`, value: 'delete' },
    )
  }
  return actions
}

function handleAction(action: string, item: TaxonomyItem) {
  if (action === 'edit') openEditForm(item)
  if (action === 'toggle') {
    statusTarget.value = item
    isStatusOpen.value = true
  }
  if (action === 'delete') {
    deleteTarget.value = item
    isDeleteOpen.value = true
  }
}

async function submitStatusChange() {
  const item = statusTarget.value
  if (!item || isStatusSubmitting.value) return
  if (!canManage.value) {
    message.warning('当前账号没有管理商品分类与标签的权限')
    return
  }

  isStatusSubmitting.value = true
  try {
    const result = isCategory(item)
      ? await updateProductCategory(item.id, { is_active: !item.is_active })
      : await updateProductTag(item.id, { is_active: !item.is_active })
    isStatusOpen.value = false
    message.success(result.message)
    await Promise.all([loadItems(), loadStats()])
  } catch (error) {
    message.error(getApiErrorMessage(error))
  } finally {
    isStatusSubmitting.value = false
  }
}

async function submitDelete() {
  const item = deleteTarget.value
  if (!item || isDeleteSubmitting.value) return
  if (!canManage.value) {
    message.warning('当前账号没有管理商品分类与标签的权限')
    return
  }

  isDeleteSubmitting.value = true
  try {
    const result = isCategory(item)
      ? await deleteProductCategory(item.id)
      : await deleteProductTag(item.id)
    isDeleteOpen.value = false
    const successMessage = result.message.replace(/。$/, '')
    message.success(`${successMessage}，影响 ${result.data.affected_product_count} 件商品`)
    if (items.value.length === 1 && currentPage.value > 1) currentPage.value -= 1
    await Promise.all([loadItems(), loadStats()])
  } catch (error) {
    message.error(getApiErrorMessage(error))
  } finally {
    isDeleteSubmitting.value = false
  }
}

function formatDateTime(value: string) {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(date)
}

onMounted(() => Promise.all([loadItems(), loadStats()]))
onUnmounted(() => {
  latestListRequestId += 1
  latestStatsRequestId += 1
  latestDetailRequestId += 1
  if (searchTimer) clearTimeout(searchTimer)
})
</script>

<template>
  <section class="taxonomy-page">
    <header class="page-header">
      <AppStatGroup :items="statItems" :aria-label="`商品${entityName}统计`" :mobile-columns="3" />
      <div class="header-actions">
        <AppSearchInput
          v-model="keyword"
          :placeholder="`搜索${entityName}名称或说明`"
          :aria-label="`搜索商品${entityName}`"
          @search="submitSearch"
        />
        <AppButton
          v-if="canManage"
          class="create-button"
          :aria-label="taxonomyMode === 'category' ? '新建商品分类' : '新建商品标签'"
          @click="openCreateForm"
        >
          <template #icon><i class="bi bi-plus-lg" aria-hidden="true"></i></template>
          {{ taxonomyMode === 'category' ? '新建分类' : '新建标签' }}
        </AppButton>
      </div>
    </header>

    <AppResponsiveFilterBar
      :active-filter-count="activeFilterCount"
      :mobile-filter-label="`${entityName}筛选`"
      :can-reset="activeFilterCount > 0"
      @reset="changeStatus('all')"
    >
      <template #primary>
        <AppTabs
          :model-value="taxonomyMode"
          :options="taxonomyTabs"
          aria-label="切换商品分类或标签"
          @update:model-value="changeTaxonomyMode"
        />
      </template>

      <template #filters>
        <AppFilterField :label="`${entityName}状态`">
          <AppTabs
            :model-value="statusFilter"
            :options="statusTabs"
            variant="segmented"
            :aria-label="`筛选${entityName}状态`"
            @update:model-value="changeStatus"
          />
        </AppFilterField>
        <AppSelect
          data-desktop-filter-only
          :model-value="String(pageSize)"
          class="page-size-select"
          :options="pageSizeOptions"
          aria-label="选择每页数量"
          @update:model-value="changePageSize"
        />
      </template>

      <template #tools>
        <AppRefreshButton
          :label="`刷新商品${entityName}`"
          :disabled="isLoading"
          :loading="isUpdating"
          @refresh="refreshData"
        />
      </template>
    </AppResponsiveFilterBar>

    <section class="taxonomy-content" :aria-label="`商品${entityName}列表`" :aria-busy="isLoading || isUpdating">
        <Transition name="app-fade-slide" mode="out-in">
          <AppDataState
            v-if="isLoading"
            key="loading"
            :title="`正在加载商品${entityName}`"
            description="正在获取最新主数据。"
            icon="bi bi-arrow-repeat"
            variant="loading"
          />
          <AppDataState
            v-else-if="errorMessage && !items.length"
            key="error"
            :title="`商品${entityName}加载失败`"
            :description="errorMessage"
            icon="bi bi-exclamation-circle"
            variant="error"
            action-text="重新加载"
            @action="loadItems"
          />
          <AppDataState
            v-else-if="!items.length"
            :key="`empty-${contentVersion}`"
            :title="`没有符合条件的商品${entityName}`"
            description="可以调整搜索词或状态筛选。"
            :icon="taxonomyMode === 'category' ? 'bi bi-diagram-3' : 'bi bi-tags'"
          />
          <div v-else :key="`list-${contentVersion}`" class="taxonomy-list">
            <article
              v-for="item in items"
              :key="`${taxonomyMode}-${item.id}`"
              class="taxonomy-card"
              :class="{ 'is-disabled': !item.is_active, 'has-row-actions': canManage }"
            >
              <button type="button" class="card-main" @click="openDetail(item)">
                <span class="item-mark">
                  <i :class="taxonomyMode === 'category' ? 'bi bi-diagram-3' : 'bi bi-tag'" aria-hidden="true"></i>
                </span>
                <span class="item-identity">
                  <span class="item-heading">
                    <strong>{{ item.name }}</strong>
                    <AppStatusBadge v-if="isCategory(item) && item.is_system" variant="info" compact>
                      系统分类
                    </AppStatusBadge>
                    <AppStatusBadge :variant="item.is_active ? 'success' : 'neutral'" compact>
                      {{ item.is_active ? '正常' : '已停用' }}
                    </AppStatusBadge>
                  </span>
                  <small>{{ item.description || `暂未填写${entityName}说明` }}</small>
                </span>
                <span v-if="isCategory(item)" class="item-fact">
                  <small>排序</small>
                  <strong>{{ item.sort_order }}</strong>
                </span>
                <span class="item-fact product-count-fact">
                  <small>关联商品</small>
                  <strong>{{ item.product_count }} 件</strong>
                </span>
                <span class="item-fact updated-fact">
                  <small>最近更新</small>
                  <strong>{{ formatDateTime(item.updated_at) }}</strong>
                </span>
              </button>

              <AppSelect
                v-if="getActions(item).length"
                model-value=""
                class="card-actions"
                variant="icon"
                :aria-label="`${item.name}快捷操作`"
                :options="getActions(item)"
                @click.stop
                @update:model-value="handleAction($event, item)"
              >
                <template #trigger><i class="bi bi-three-dots" aria-hidden="true"></i></template>
              </AppSelect>
            </article>
          </div>
        </Transition>
    </section>

    <AppPagination
      :current-page="currentPage"
      :total-pages="totalPages"
      :total-items="count"
      :page-size="pageSize"
      :item-label="`个商品${entityName}`"
      :disabled="isLoading || isUpdating"
      :aria-label="`商品${entityName}分页`"
      @change="changePage"
    />

    <!-- ============ 分类或标签详情 ============ -->
    <AppModal :model-value="isDetailOpen" :title="`商品${entityName}详情`" size="medium" @update:model-value="$event ? (isDetailOpen = true) : closeDetail()">
      <AppDataState v-if="isDetailLoading" :title="`正在加载${entityName}详情`" icon="bi bi-arrow-repeat" variant="loading" embedded />
      <AppDataState v-else-if="detailError" :title="`${entityName}详情加载失败`" :description="detailError" icon="bi bi-exclamation-circle" variant="error" action-text="重新加载" embedded @action="retryDetail" />
      <div v-else-if="detailTarget" class="detail-content app-tabbed-detail">
        <header>
          <span><i :class="isCategory(detailTarget) ? 'bi bi-diagram-3' : 'bi bi-tag'" aria-hidden="true"></i></span>
          <div><h3>{{ detailTarget.name }}</h3><small>{{ detailTarget.is_active ? '正常' : '已停用' }}</small></div>
          <AppButton v-if="canManage" variant="secondary" @click="openEditForm(detailTarget)">编辑</AppButton>
        </header>
        <AppTabs v-model="detailTab" :options="detailTabOptions" variant="underline" :aria-label="`${entityName}详情切换`" />
        <Transition name="app-fade-slide" mode="out-in">
          <AppDetailFields v-if="detailTab === 'profile'" key="profile">
            <div><dt>状态</dt><dd>{{ detailTarget.is_active ? '正常' : '已停用' }}</dd></div>
            <div><dt>关联商品</dt><dd>{{ detailTarget.product_count }} 件</dd></div>
            <div v-if="isCategory(detailTarget)"><dt>排序值</dt><dd>{{ detailTarget.sort_order }}</dd></div>
            <div v-if="isCategory(detailTarget)"><dt>分类类型</dt><dd>{{ detailTarget.is_system ? '系统分类' : '普通分类' }}</dd></div>
            <div v-if="isCategory(detailTarget)" class="is-full"><dt>分类编码</dt><dd>{{ detailTarget.code || '未设置' }}</dd></div>
            <div class="is-full"><dt>{{ entityName }}说明</dt><dd>{{ detailTarget.description || '未填写' }}</dd></div>
            <div><dt>创建时间</dt><dd>{{ formatDateTime(detailTarget.created_at) }}</dd></div>
            <div><dt>最近更新</dt><dd>{{ formatDateTime(detailTarget.updated_at) }}</dd></div>
          </AppDetailFields>
          <ObjectAuditLogList
            v-else
            key="audit"
            :target-type="isCategory(detailTarget) ? 'product_category' : 'product_tag'"
            :target-id="detailTarget.id"
            :target-name="detailTarget.name"
          />
        </Transition>
      </div>
    </AppModal>

    <!-- ============ 新建和编辑表单 ============ -->
    <AppModal
      :model-value="isFormOpen"
      :title="`${formMode === 'create' ? '新建' : '编辑'}商品${formEntityName}`"
      size="medium"
      initial-focus="[data-modal-initial-focus]"
      :close-disabled="isFormSubmitting"
      @update:model-value="handleFormModelUpdate"
    >
      <form ref="taxonomyFormElement" class="app-entity-form" @submit.prevent="submitForm">
        <AppFormField v-slot="{ invalid, describedBy }" control-id="taxonomy-name" :label="`${formEntityName}名称`" required :error="formErrors.name" :helper="isSystemCategoryForm ? '系统“未分类”名称由系统维护，不能修改。' : ''">
          <input id="taxonomy-name" v-model="taxonomyForm.name" class="app-field-control" :maxlength="formEntityMode === 'category' ? 100 : 50" :disabled="isSystemCategoryForm" :class="{ 'is-error': invalid }" :aria-invalid="invalid" :aria-describedby="describedBy" :placeholder="`请输入${formEntityName}名称`" :data-modal-initial-focus="isSystemCategoryForm ? undefined : ''" @input="clearFormError('name')" />
        </AppFormField>

        <AppFormField v-slot="{ invalid, describedBy }" control-id="taxonomy-description" :label="`${formEntityName}说明`" optional :error="formErrors.description">
          <textarea id="taxonomy-description" v-model="taxonomyForm.description" class="app-field-control" rows="4" maxlength="500" :class="{ 'is-error': invalid }" :aria-invalid="invalid" :aria-describedby="describedBy" :placeholder="`请输入${formEntityName}说明`" :data-modal-initial-focus="isSystemCategoryForm ? '' : undefined" @input="clearFormError('description')"></textarea>
        </AppFormField>

        <AppFormField v-if="formEntityMode === 'category'" v-slot="{ invalid, describedBy }" control-id="taxonomy-sort-order" label="排序值" required :error="formErrors.sort_order" helper="数值越小越靠前，必须是非负整数。">
          <input id="taxonomy-sort-order" v-model.number="taxonomyForm.sortOrder" class="app-field-control" type="number" min="0" step="1" :class="{ 'is-error': invalid }" :aria-invalid="invalid" :aria-describedby="describedBy" @input="clearFormError('sort_order')" />
        </AppFormField>

        <div class="app-switch-row" :class="{ 'is-disabled': isSystemCategoryForm }">
          <span><strong>立即启用</strong><small class="app-form-caption">{{ isSystemCategoryForm ? '系统“未分类”必须保持启用' : taxonomyForm.isActive ? `当前${formEntityName}可以被商品使用` : `停用后不能新增到商品` }}</small></span>
          <button type="button" role="switch" :aria-label="`立即启用商品${formEntityName}`" :aria-checked="taxonomyForm.isActive" :disabled="isSystemCategoryForm" :class="{ 'is-on': taxonomyForm.isActive }" @click="taxonomyForm.isActive = !taxonomyForm.isActive"><span></span></button>
        </div>
      </form>
      <template #footer>
        <AppButton variant="secondary" :disabled="isFormSubmitting" @click="requestCloseForm">取消</AppButton>
        <AppButton :loading="isFormSubmitting" loading-text="正在保存" :disabled="!isFormDirty" @click="submitForm">保存{{ formEntityName }}</AppButton>
      </template>
    </AppModal>

    <AppConfirmModal v-model="isFormDiscardOpen" :title="`放弃${formEntityName}修改`" :heading="`确定关闭${formEntityName}表单？`" description="尚未保存的修改将会丢失。" confirm-text="放弃修改" variant="warning" @confirm="discardFormChanges" />

    <AppConfirmModal
      v-if="statusTarget"
      v-model="isStatusOpen"
      :title="statusTarget.is_active ? `停用${entityName}` : `启用${entityName}`"
      :heading="statusTarget.is_active ? `确认停用“${statusTarget.name}”？` : `确认启用“${statusTarget.name}”？`"
      :description="statusTarget.is_active ? `停用后不能再把这个${entityName}添加到商品，现有关系保持不变。` : `启用后可以重新把这个${entityName}添加到商品。`"
      :subject="`${statusTarget.product_count} 件商品正在使用`"
      :variant="statusTarget.is_active ? 'warning' : 'success'"
      :confirm-text="statusTarget.is_active ? '确认停用' : '确认启用'"
      :loading="isStatusSubmitting"
      loading-text="正在处理"
      @confirm="submitStatusChange"
    />

    <AppConfirmModal
      v-if="deleteTarget"
      v-model="isDeleteOpen"
      :title="`删除商品${entityName}`"
      :heading="`确认删除“${deleteTarget.name}”？`"
      :subject="`${deleteTarget.product_count} 件商品正在使用`"
      :description="isCategory(deleteTarget) ? '删除后，后端会安全递补其他分类；没有其他分类的商品将回退到系统“未分类”。' : '删除后只解除商品标签关系，不会删除商品。'"
      variant="danger"
      confirm-text="确认删除"
      :loading="isDeleteSubmitting"
      loading-text="正在删除"
      @confirm="submitDelete"
    />
  </section>
</template>

<style scoped>
.taxonomy-page {
  display: flex;
  width: 100%;
  min-height: 100%;
  gap: var(--space-4);
  font-family: var(--font-family-base);
  flex-direction: column;
}

.page-header,
.header-actions,
.item-heading,
.detail-content > header {
  display: flex;
  align-items: center;
}

.page-header {
  justify-content: space-between;
  gap: var(--space-4);
}

.header-actions {
  gap: var(--space-2);
}

.header-actions > .create-button {
  flex: 0 0 auto;
  white-space: nowrap;
}

.header-actions > :deep(.app-search-input) {
  width: min(340px, 100%);
}

.taxonomy-content {
  display: block;
  width: 100%;
  min-width: 0;
  min-height: 260px;
  flex: 1 1 auto;
}

.detail-content > header > span {
  display: grid;
  width: var(--control-height-default);
  height: var(--control-height-default);
  flex: 0 0 auto;
  border-radius: var(--radius-control);
  color: var(--color-primary);
  background: var(--color-primary-soft);
  place-items: center;
}

.page-size-select {
  width: 145px;
}

.taxonomy-list {
  display: grid;
  width: 100%;
  align-content: start;
  gap: var(--space-2);
}

.taxonomy-card {
  position: relative;
  min-width: 0;
  overflow: visible;
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-card);
  background: var(--color-surface);
  transition: var(--transition-hover);
}

.taxonomy-card:hover,
.taxonomy-card:focus-within {
  border-color: var(--color-hover-border);
  box-shadow: inset 3px 0 0 var(--color-primary);
}

.taxonomy-card.is-disabled {
  background: var(--color-surface-muted);
}

.card-main {
  display: grid;
  width: 100%;
  min-width: 0;
  min-height: 82px;
  align-items: center;
  gap: var(--space-3);
  padding: var(--space-3) 64px var(--space-3) var(--space-3);
  border: 0;
  border-radius: inherit;
  color: var(--color-text);
  background: transparent;
  cursor: pointer;
  font: inherit;
  grid-template-columns: 44px minmax(220px, 1fr) 90px 110px minmax(150px, .65fr);
  text-align: left;
}

.card-main:focus-visible {
  outline: 2px solid var(--color-primary);
  outline-offset: -2px;
}

.item-mark {
  display: grid;
  width: 42px;
  height: 42px;
  border-radius: var(--radius-control);
  color: var(--color-primary);
  background: var(--color-primary-soft);
  place-items: center;
}

.item-identity {
  display: grid;
  min-width: 0;
  gap: var(--space-1);
}

.item-heading {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: var(--space-2);
}

.item-heading > strong,
.item-identity > small,
.item-fact > strong {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.item-heading > strong {
  color: var(--color-heading);
  font-size: var(--font-size-body);
}

.item-identity > small,
.item-fact > small {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

.item-fact {
  display: grid;
  min-width: 0;
  gap: var(--space-1);
}

.item-fact > strong {
  font-size: var(--font-size-secondary);
  font-weight: 500;
}

.card-actions {
  position: absolute;
  z-index: 2;
  top: 50%;
  right: var(--space-3);
  transform: translateY(-50%);
}

.taxonomy-card:not(.has-row-actions) .card-main {
  padding-right: var(--space-3);
}

.taxonomy-card:not(.has-row-actions) .item-heading > :last-child {
  margin-left: auto;
}

.detail-content {
  display: grid;
  gap: var(--space-4);
}

.detail-content > header {
  min-width: 0;
  gap: var(--space-3);
}

.detail-content > header > div {
  display: grid;
  min-width: 0;
  gap: 2px;
  flex: 1 1 auto;
}

.detail-content h3 {
  margin: 0;
  overflow: hidden;
  color: var(--color-heading);
  font-size: var(--font-size-section-title);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.detail-content header small {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

.app-switch-row.is-disabled {
  opacity: .72;
}

@media (max-width: 1080px) {
  .page-header {
    align-items: stretch;
    flex-direction: column;
  }

  .header-actions {
    justify-content: flex-start;
  }

  .card-main {
    grid-template-columns: 44px minmax(220px, 1fr) 90px 110px;
  }

  .updated-fact {
    display: none;
  }
}

@media (max-width: 760px) {
  .header-actions {
    align-items: stretch;
    flex-direction: row;
  }

  .header-actions > :deep(.app-search-input) {
    flex: 1 1 auto;
  }

  .header-actions > :deep(.app-button) {
    width: auto;
    flex: 0 0 auto;
  }

  .card-main {
    grid-template-columns: 40px minmax(0, 1fr) 90px;
  }

  .item-mark {
    width: 40px;
    height: 40px;
  }

  .item-fact {
    display: none;
  }

  .product-count-fact {
    display: grid;
  }
}

@media (max-width: 520px) {
  .card-main {
    min-height: 76px;
    padding: var(--space-2) 54px var(--space-2) var(--space-2);
    grid-template-columns: 40px minmax(0, 1fr);
  }

  .item-heading {
    align-items: flex-start;
    flex-wrap: wrap;
  }

  .item-fact {
    display: none !important;
  }

  .card-actions {
    right: var(--space-2);
  }

  .taxonomy-card:not(.has-row-actions) .card-main {
    padding-right: var(--space-2);
  }
}

@media (prefers-reduced-motion: reduce) {
  .taxonomy-card {
    transition-duration: .01ms !important;
  }
}
</style>
