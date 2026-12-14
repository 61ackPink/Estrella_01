<script setup lang="ts">
// 操作权限管理页面，负责权限查询、创建、修改、启停、删除和详情查看

import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue'

import { getApiErrorMessage, getApiFieldErrors } from '@/api/error'
import { readAllOptions } from '@/api/pagination'
import { useMessage } from '@/composables/useMessage'
import { useFormModalGuard } from '@/composables/useFormModalGuard'
import { useCardPagination } from '@/composables/useCardPagination'
import { useStoredViewMode } from '@/composables/useStoredViewMode'
import { resolveBootstrapIcon } from '@/config/icons'
import {
  createPermission,
  deletePermission,
  getPageList,
  getPermissionList,
  updatePermission,
} from '@/modules/rbac/api'
import type { PageItem, PermissionItem, PermissionPayload } from '@/modules/rbac/types'
import { usePermissionStore } from '@/stores/permission'
import ObjectAuditLogList from '@/views/audit-log/components/ObjectAuditLogList.vue'

type StatusFilter = 'all' | 'active' | 'disabled'
type FormMode = 'create' | 'edit'
type DetailTab = 'profile' | 'audit'

const permissions = ref<PermissionItem[]>([])
const availablePages = ref<PageItem[]>([])
const isLoading = ref(false)
const isUpdating = ref(false)
const hasLoaded = ref(false)
const errorMessage = ref('')
const searchKeyword = ref('')
const statusFilter = ref<StatusFilter>('all')
const pageFilter = ref('')
const activeSecondaryFilterCount = computed(() => pageFilter.value ? 1 : 0)
const currentPage = ref(1)
const count = ref(0)
const totalPages = ref(1)
const contentVersion = ref(0)
const viewMode = useStoredViewMode('estrella.permission-management.view-mode')
const { cardGridStyle, pageSize, pageSizeOptions, changePageSize } = useCardPagination(
  viewMode,
  [[1351, 4], [951, 3], [621, 2], [0, 1]],
  [8, 12, 20],
  12,
)
const loadedPageSize = ref(pageSize.value)
const stats = reactive<{ total: number | null; active: number | null; disabled: number | null }>({ total: null, active: null, disabled: null })
const statItems = computed(() => [
  { label: '权限总数', value: stats.total, icon: 'bi bi-shield-check' },
  { label: '正常权限', value: stats.active, icon: 'bi bi-check-circle', variant: 'success' as const },
  { label: '已停用', value: stats.disabled, icon: 'bi bi-pause-circle', variant: 'neutral' as const },
])

const message = useMessage()
const permissionStore = usePermissionStore()
const canCreate = computed(() => permissionStore.hasPermission('permissions.create'))
const canUpdate = computed(() => permissionStore.hasPermission('permissions.update'))
const canDelete = computed(() => permissionStore.hasPermission('permissions.delete'))
const canViewPages = computed(() => permissionStore.hasPermission('pages.view'))
const loadingPages = ref(false)
const pageOptionsError = ref('')
const pageOptionsHint = computed(() => {
  if (!canViewPages.value) return '缺少页面查看权限，无法选择所属页面。'
  if (loadingPages.value) return '正在加载所属页面…'
  if (pageOptionsError.value) return pageOptionsError.value
  return availablePages.value.length ? '' : '暂无可选的普通页面。'
})
const hasRowActions = computed(() => canUpdate.value || canDelete.value)

let latestRequestId = 0
let latestStatsRequestId = 0
let latestOptionsRequestId = 0
let searchTimer: ReturnType<typeof setTimeout> | null = null

const statusTabs = [
  { label: '全部权限', value: 'all' },
  { label: '正常', value: 'active' },
  { label: '已停用', value: 'disabled' },
]
const pageOptions = computed(() => [
  { label: '全部所属页面', value: '' },
  ...availablePages.value.map((item) => ({
    label: item.is_active ? item.name : `${item.name}（已停用）`,
    value: String(item.id),
  })),
])
const formPageOptions = computed(() => availablePages.value.map((item) => ({
    label: item.is_active ? item.name : `${item.name}（已停用）`,
    value: String(item.id),
  })))
const pageIconMap = computed(() => new Map(availablePages.value.map((item) => [item.id, item.icon])))

function getPermissionIcon(permission: PermissionItem) {
  const pageIcon = permission.page_id === null ? null : pageIconMap.value.get(permission.page_id)
  return resolveBootstrapIcon(pageIcon, 'bi-shield-check')
}
// ============ 获取权限列表、统计和页面选项 ============
/** 筛选或刷新已经带上最新关键词时，取消等待中的搜索，避免重复请求。 */
async function loadPermissions() {
  if (searchTimer !== null) {
    clearTimeout(searchTimer)
    searchTimer = null
    currentPage.value = 1
  }
  const requestId = ++latestRequestId
  const firstLoad = !hasLoaded.value
  if (firstLoad) isLoading.value = true
  else isUpdating.value = true
  errorMessage.value = ''

  try {
    const result = await getPermissionList({
      keyword: searchKeyword.value.trim() || undefined,
      page_id: pageFilter.value ? Number(pageFilter.value) : undefined,
      is_active: statusFilter.value === 'all' ? undefined : statusFilter.value === 'active',
      page: currentPage.value,
      page_size: pageSize.value,
    })
    if (requestId !== latestRequestId) return
    permissions.value = result.data.results
    count.value = result.data.count
    currentPage.value = result.data.page
    totalPages.value = Math.max(result.data.total_pages, 1)
    loadedPageSize.value = result.data.page_size
    if (!firstLoad) contentVersion.value += 1
  } catch (error) {
    if (requestId !== latestRequestId) return
    const failureMessage = getApiErrorMessage(error)
    if (firstLoad || !permissions.value.length) {
      permissions.value = []
      errorMessage.value = failureMessage
    } else {
      message.error(failureMessage)
    }
  } finally {
    if (requestId === latestRequestId) {
      isLoading.value = false
      isUpdating.value = false
      hasLoaded.value = true
    }
  }
}

/** 只采用最后一次统计，避免刷新前的数字覆盖修改后的结果。 */
async function loadStats() {
  const requestId = ++latestStatsRequestId
  try {
    const [all, active, disabled] = await Promise.all([
      getPermissionList({ page: 1, page_size: 1 }),
      getPermissionList({ is_active: true, page: 1, page_size: 1 }),
      getPermissionList({ is_active: false, page: 1, page_size: 1 }),
    ])
    if (requestId !== latestStatsRequestId) return
    stats.total = all.data.count
    stats.active = active.data.count
    stats.disabled = disabled.data.count
  } catch {
    // 统计失败不影响权限列表继续使用。
  }
}

/** 只读取有权查看的普通页面，翻页期间如果权限变了就停止读取。 */
async function loadPageOptions() {
  const requestId = ++latestOptionsRequestId
  pageOptionsError.value = ''
  loadingPages.value = canViewPages.value
  if (!canViewPages.value) {
    availablePages.value = []
    return
  }
  try {
    const rows = await readAllOptions((page) => {
      if (requestId !== latestOptionsRequestId) throw new Error('页面选项请求已失效')
      return getPageList({ page_type: 'page', page, page_size: 100 })
    })
    if (requestId !== latestOptionsRequestId) return
    availablePages.value = rows
  } catch (error) {
    if (requestId !== latestOptionsRequestId) return
    pageOptionsError.value = getApiErrorMessage(error)
  } finally {
    if (requestId === latestOptionsRequestId) loadingPages.value = false
  }
}

watch(canViewPages, (allowed) => {
  void loadPageOptions()
  // 不保留已经无法看到的筛选条件。
  if (!allowed && pageFilter.value) clearSecondaryFilters()
})

async function refreshData() {
  if (isLoading.value || isUpdating.value) return
  await Promise.all([loadPermissions(), loadStats(), loadPageOptions()])
}

function resetAndLoad() {
  currentPage.value = 1
  loadPermissions()
}

watch(pageSize, resetAndLoad)

function clearSecondaryFilters() {
  pageFilter.value = ''
  resetAndLoad()
}

function changePage(nextPage: number) {
  if (nextPage < 1 || nextPage > totalPages.value || nextPage === currentPage.value) return
  currentPage.value = nextPage
  loadPermissions()
}

watch(searchKeyword, () => {
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(loadPermissions, 150)
})

// ============ 查看权限详情 ============
const detailTarget = ref<PermissionItem | null>(null)
const isDetailOpen = ref(false)
const detailTab = ref<DetailTab>('profile')
const detailTabOptions = computed(() => [
  { label: '权限资料', value: 'profile' },
  ...(permissionStore.hasPermission('audit_logs.view') ? [{ label: '操作记录', value: 'audit' }] : []),
])

function openDetail(permission: PermissionItem) {
  detailTarget.value = permission
  detailTab.value = 'profile'
  isDetailOpen.value = true
}

// ============ 新建和编辑权限 ============
const isFormOpen = ref(false)
const formMode = ref<FormMode>('create')
const formTarget = ref<PermissionItem | null>(null)
const isFormSubmitting = ref(false)
const formErrors = reactive<Record<string, string>>({})
const permissionForm = reactive({ name: '', code: '', pageId: '', description: '', isActive: true })
const permissionFormElement = ref<HTMLFormElement | null>(null)
const {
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
  getSnapshot: () => ({ ...permissionForm }),
})

function resetFormErrors() {
  Object.keys(formErrors).forEach((key) => delete formErrors[key])
}

function clearPermissionFieldError(field: string) {
  delete formErrors[field]
}

function updatePermissionPage(value: string | number) {
  permissionForm.pageId = String(value)
  clearPermissionFieldError('page_id')
}

/** 新建权限必须能选择所属页面。 */
function openCreateModal() {
  if (pageOptionsHint.value) return
  formMode.value = 'create'
  formTarget.value = null
  Object.assign(permissionForm, { name: '', code: '', pageId: '', description: '', isActive: true })
  resetFormErrors()
  captureFormInitialState()
  isFormOpen.value = true
}

function openEditModal(permission: PermissionItem) {
  formMode.value = 'edit'
  formTarget.value = permission
  Object.assign(permissionForm, {
    name: permission.name,
    code: permission.code,
    pageId: permission.page_id === null ? '' : String(permission.page_id),
    description: permission.description,
    isActive: permission.is_active,
  })
  resetFormErrors()
  captureFormInitialState()
  isFormOpen.value = true
}

/** 编辑时若无法选择页面，保留已有归属，仍然允许修改其他字段。 */
function validateForm() {
  resetFormErrors()
  if (permissionForm.name.trim().length < 2) formErrors.name = '权限名称至少需要 2 个字符'
  // 后端允许多段编码，例如 inventory.stock.view，编辑时也要能保留它。
  if (!/^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$/.test(permissionForm.code.trim())) {
    formErrors.code = '权限编码必须使用“模块.操作”格式'
  }
  if (!pageOptionsHint.value && !availablePages.value.some((item) => String(item.id) === permissionForm.pageId)) {
    formErrors.page_id = '请选择权限所属页面'
  }
  return !Object.keys(formErrors).length
}

/** 选项不可用时不提交页面编号，避免把原来的归属改成空值。 */
async function submitForm() {
  if (isFormSubmitting.value || (formMode.value === 'create' && pageOptionsHint.value)) return

  const canSubmit = formMode.value === 'create' ? canCreate.value : canUpdate.value
  if (!canSubmit) {
    message.warning(formMode.value === 'create' ? '当前账号没有创建操作权限的权限' : '当前账号没有修改操作权限的权限')
    return
  }

  if (!validateForm()) {
    await focusFirstInvalidField(permissionFormElement.value)
    return
  }
  isFormSubmitting.value = true
  const payload: Omit<PermissionPayload, 'page_id'> = {
    name: permissionForm.name.trim(),
    code: permissionForm.code.trim(),
    description: permissionForm.description.trim(),
    is_active: permissionForm.isActive,
  }

  try {
    const withPage = { ...payload, page_id: Number(permissionForm.pageId) }
    const result = formMode.value === 'create'
      ? await createPermission(withPage)
      : await updatePermission(formTarget.value!.id, pageOptionsHint.value ? payload : withPage)
    closeFormAfterSave()
    message.success(result.message)
    await Promise.all([loadPermissions(), loadStats()])
  } catch (error) {
    const fieldErrors = getApiFieldErrors(error)
    Object.assign(formErrors, fieldErrors)

    if (!Object.keys(fieldErrors).length) {
      message.error(getApiErrorMessage(error))
    } else {
      await focusFirstInvalidField(permissionFormElement.value)
    }
  } finally {
    isFormSubmitting.value = false
  }
}

// ============ 启停和删除权限 ============
const statusTarget = ref<PermissionItem | null>(null)
const isStatusOpen = ref(false)
const isStatusSubmitting = ref(false)
const deleteTarget = ref<PermissionItem | null>(null)
const isDeleteOpen = ref(false)
const isDeleteSubmitting = ref(false)

function getActions(permission: PermissionItem) {
  const actions: Array<{ label: string; value: string; unavailable?: boolean }> = []
  if (canUpdate.value) {
    actions.push(
      { label: '编辑权限', value: 'edit' },
      { label: permission.is_active ? '停用权限' : '启用权限', value: 'toggle' },
    )
  }
  if (canDelete.value) {
    actions.push({
      label: '删除权限',
      value: permission.is_system ? 'delete-blocked' : 'delete',
      unavailable: permission.is_system,
    })
  }
  return actions
}

function handleAction(action: string, permission: PermissionItem) {
  if (action === 'edit') openEditModal(permission)
  if (action === 'toggle') {
    statusTarget.value = permission
    isStatusOpen.value = true
  }
  if (action === 'delete') {
    deleteTarget.value = permission
    isDeleteOpen.value = true
  }
  if (action === 'delete-blocked') {
    message.warning('系统权限由系统维护，不能删除')
  }
}

async function submitStatusChange() {
  if (!statusTarget.value || isStatusSubmitting.value) return
  if (!canUpdate.value) {
    message.warning('当前账号没有修改操作权限的权限')
    return
  }
  isStatusSubmitting.value = true
  try {
    const result = await updatePermission(statusTarget.value.id, { is_active: !statusTarget.value.is_active })
    isStatusOpen.value = false
    message.success(result.message)
    await Promise.all([loadPermissions(), loadStats()])
  } catch (error) {
    message.error(getApiErrorMessage(error))
  } finally {
    isStatusSubmitting.value = false
  }
}

async function submitDelete() {
  if (!deleteTarget.value || deleteTarget.value.is_system || deleteTarget.value.role_count > 0 || isDeleteSubmitting.value) return
  if (!canDelete.value) {
    message.warning('当前账号没有删除操作权限的权限')
    return
  }
  isDeleteSubmitting.value = true
  try {
    const result = await deletePermission(deleteTarget.value.id)
    isDeleteOpen.value = false
    message.success(result.message)
    await Promise.all([loadPermissions(), loadStats()])
  } catch (error) {
    message.error(getApiErrorMessage(error))
  } finally {
    isDeleteSubmitting.value = false
  }
}

function formatDate(value: string) {
  return new Intl.DateTimeFormat('zh-CN', { year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date(value))
}

onMounted(() => Promise.all([loadPermissions(), loadStats(), loadPageOptions()]))
onUnmounted(() => {
  if (searchTimer) clearTimeout(searchTimer)
  latestRequestId += 1
  latestStatsRequestId += 1
  latestOptionsRequestId += 1
})
</script>

<template>
  <section class="permission-page">
    <!-- ============ 顶部统计和搜索 ============ -->
    <header class="page-header">
      <AppStatGroup :items="statItems" aria-label="权限统计" :mobile-columns="3" />
      <div class="header-actions">
        <AppSearchInput v-model="searchKeyword" placeholder="搜索权限名称或编码" aria-label="搜索操作权限" />
        <AppButton v-if="canCreate" class="create-button" :disabled="!!pageOptionsHint" @click="openCreateModal">
          <template #icon><i class="bi bi-plus-lg" aria-hidden="true"></i></template>
          新建权限
        </AppButton>
      </div>
    </header>

    <!-- ============ 筛选和显示方式 ============ -->
    <AppResponsiveFilterBar class="management-toolbar" :active-filter-count="activeSecondaryFilterCount"
      mobile-filter-label="权限筛选" :can-reset="activeSecondaryFilterCount > 0" @reset="clearSecondaryFilters">
      <template #primary>
        <AppTabs :model-value="statusFilter" :options="statusTabs" aria-label="权限状态"
          @update:model-value="statusFilter = $event as StatusFilter; resetAndLoad()" />
      </template>
      <template #filters>
        <AppFilterField v-if="canViewPages" label="所属页面">
          <AppSelect class="page-filter-select" :model-value="pageFilter" :options="pageOptions" aria-label="所属页面"
            :disabled="!!pageOptionsHint && !pageFilter"
            @update:model-value="pageFilter = String($event); resetAndLoad()" />
        </AppFilterField>
        <AppSelect class="page-size-select" :model-value="String(pageSize)" :options="pageSizeOptions" aria-label="每页数量"
          data-desktop-filter-only @update:model-value="changePageSize" />
      </template>
      <template #tools>
        <div class="toolbar-actions">
          <AppRefreshButton label="刷新权限数据" :disabled="isLoading" :loading="isUpdating"
            @refresh="refreshData" />
          <AppViewSwitch v-model="viewMode" aria-label="权限显示方式" />
        </div>
      </template>
    </AppResponsiveFilterBar>

    <div v-if="pageOptionsHint && !loadingPages" class="app-form-caption" role="status">
      {{ pageOptionsHint }}
      <AppButton v-if="pageOptionsError" variant="secondary" @click="loadPageOptions">重新加载所属页面</AppButton>
    </div>

    <!-- ============ 稳定权限数据区 ============ -->
    <AppDataRegion class="permission-content" :loading="isLoading" :updating="isUpdating"
      :error="permissions.length ? '' : errorMessage" :empty="!permissions.length"
      :content-key="`${contentVersion}-${viewMode}`" loading-title="正在加载操作权限"
      loading-description="正在获取最新权限信息。" error-title="权限列表加载失败"
      empty-title="没有符合条件的操作权限" empty-description="可以调整搜索或筛选条件。"
      empty-icon="bi bi-shield-x" aria-label="权限列表数据区" @retry="loadPermissions">
        <div class="permission-collection"
          :class="[`is-${viewMode}`, { 'has-row-actions': hasRowActions }]" :style="cardGridStyle">
          <article v-for="permission in permissions" :key="permission.id" class="permission-card"
            :class="{ [`app-data-${viewMode}`]: true, 'is-disabled': !permission.is_active }" role="button" tabindex="0" @click="openDetail(permission)"
            @keydown.enter.self="openDetail(permission)">
            <header class="card-top"><span class="permission-mark"><i class="bi"
                  :class="getPermissionIcon(permission)"></i></span>
              <div>
                <h2>{{ permission.name }}</h2><code>{{ permission.code }}</code>
              </div>
            </header>
            <p class="description"><small class="list-label">权限说明</small><span>{{ permission.description || '暂未填写权限说明'
                }}</span></p>
            <div class="page-field"><small class="list-label">所属页面</small><span><i
                  :class="permission.page_id === null ? 'bi bi-hdd-network' : 'bi bi-file-earmark'"></i>{{
                    permission.page_name || '纯后端权限' }}</span></div>
            <div class="badges">
              <div><small class="list-label">权限类型</small>
                <AppStatusBadge :variant="permission.is_system ? 'info' : 'neutral'">{{ permission.is_system ? '系统权限' :
                  '普通权限' }}</AppStatusBadge>
              </div>
              <div><small class="list-label">权限状态</small>
                <AppStatusBadge :variant="permission.is_active ? 'success' : 'neutral'">{{ permission.is_active ? '正常' :
                  '已停用' }}</AppStatusBadge>
              </div>
            </div>
            <footer><span><small class="list-label">关联角色</small><span><i class="bi bi-people"></i>{{
              permission.role_count }} 个角色</span></span><span><small class="list-label">最近更新</small><span><i
                    class="bi bi-clock"></i>{{ formatDate(permission.updated_at) }}</span></span></footer>
            <AppSelect v-if="getActions(permission).length" class="card-actions" model-value="" variant="icon"
              aria-label="权限快捷操作" :options="getActions(permission)" @click.stop
              @update:model-value="handleAction($event, permission)"><template #trigger><i
                  class="bi bi-three-dots"></i></template>
            </AppSelect>
          </article>
        </div>
      <template #footer>
        <AppPagination :current-page="currentPage" :total-pages="totalPages" :total-items="count" :page-size="loadedPageSize"
          item-label="个操作权限" :disabled="isLoading || isUpdating" :loading="isLoading"
          aria-label="操作权限列表分页" @change="changePage" />
      </template>
    </AppDataRegion>

    <!-- ============ 权限详情 ============ -->
    <AppModal v-model="isDetailOpen" title="权限详情" size="medium" stable-body="compact">
      <div v-if="detailTarget" class="detail-content app-tabbed-detail">
        <header><span><i class="bi" :class="getPermissionIcon(detailTarget)"></i></span>
          <div>
            <h3>{{ detailTarget.name }}</h3><code>{{ detailTarget.code }}</code>
          </div>
        </header>
        <AppTabs v-model="detailTab" :options="detailTabOptions" variant="underline" aria-label="权限详情切换" />
        <Transition name="app-fade-slide" mode="out-in">
        <AppDetailFields v-if="detailTab === 'profile'" key="profile">
          <div>
            <dt>所属页面</dt>
            <dd>{{ detailTarget.page_name || '纯后端权限' }}</dd>
          </div>
          <div>
            <dt>权限类型</dt>
            <dd>{{ detailTarget.is_system ? '系统权限' : '普通权限' }}</dd>
          </div>
          <div>
            <dt>关联角色</dt>
            <dd>{{ detailTarget.role_count }} 个角色</dd>
          </div>
          <div>
            <dt>创建时间</dt>
            <dd>{{ formatDate(detailTarget.created_at) }}</dd>
          </div>
          <div class="is-full">
            <dt>权限说明</dt>
            <dd>{{ detailTarget.description || '暂未填写权限说明' }}</dd>
          </div>
        </AppDetailFields>
        <ObjectAuditLogList v-else key="audit" target-type="permission" :target-id="detailTarget.id"
          :target-name="detailTarget.name" />
        </Transition>
      </div>
    </AppModal>

    <!-- ============ 新建和编辑权限 ============ -->
    <AppModal :model-value="isFormOpen" :title="formMode === 'create' ? '新建权限' : '编辑权限'" size="medium"
      initial-focus="[data-modal-initial-focus]" :close-disabled="isFormSubmitting"
      @update:model-value="handleFormModelUpdate">
      <form ref="permissionFormElement" class="app-entity-form" @submit.prevent="submitForm">
        <AppFormField
          v-slot="{ invalid, describedBy }"
          control-id="permission-name"
          label="权限名称"
          required
          :error="formErrors.name"
        >
          <input id="permission-name" v-model="permissionForm.name" class="app-field-control" maxlength="50" placeholder="例如：查看用户"
            :class="{ 'is-error': invalid }" :aria-invalid="invalid" :aria-describedby="describedBy"
            data-modal-initial-focus @input="clearPermissionFieldError('name')" />
        </AppFormField>

        <AppFormField
          v-slot="{ invalid, describedBy }"
          control-id="permission-code"
          label="权限编码"
          required
          :error="formErrors.code"
          :helper="formTarget?.is_system ? '系统权限不能修改编码。' : '用点分隔模块和操作，例如 users.view 或 inventory.stock.view。'"
        >
          <input id="permission-code" v-model="permissionForm.code" class="app-field-control" maxlength="100" placeholder="例如：users.view"
            :disabled="formTarget?.is_system" :class="{ 'is-error': invalid }" :aria-invalid="invalid"
            :aria-describedby="describedBy" @input="clearPermissionFieldError('code')" />
        </AppFormField>

        <AppFormField
          v-slot="{ invalid, describedBy }"
          control-id="permission-page"
          label="所属页面"
          :required="!pageOptionsHint"
          :helper="pageOptionsHint"
          :error="formErrors.page_id"
        >
          <input v-if="pageOptionsHint" id="permission-page" class="app-field-control" readonly
            :value="formTarget?.page_name || '未关联页面'" :aria-describedby="describedBy" />
          <AppSelect v-else control-id="permission-page" class="app-field-control" :class="{ 'is-error': invalid }"
            :model-value="permissionForm.pageId" :options="formPageOptions" :aria-invalid="invalid"
            :aria-describedby="describedBy" @update:model-value="updatePermissionPage" />
        </AppFormField>

        <label><span>权限说明</span><textarea v-model="permissionForm.description" rows="3" maxlength="255"
            placeholder="说明这项权限允许执行什么操作"></textarea></label>
        <div class="app-switch-row"><span><strong>立即启用</strong><small class="app-form-caption">{{ permissionForm.isActive ?
          '当前权限可以参与角色授权' : '停用后不再向角色提供该权限' }}</small></span><button type="button" role="switch" aria-label="立即启用"
            :aria-checked="permissionForm.isActive" :class="{ 'is-on': permissionForm.isActive }"
            @click="permissionForm.isActive = !permissionForm.isActive"><span></span></button></div>
      </form>
      <template #footer>
        <AppButton variant="secondary" :disabled="isFormSubmitting" @click="requestCloseForm">取消</AppButton>
        <AppButton :loading="isFormSubmitting" :disabled="formMode === 'create' && !!pageOptionsHint"
          loading-text="正在保存" @click="submitForm">保存权限</AppButton>
      </template>
    </AppModal>

    <AppConfirmModal v-model="isFormDiscardOpen" title="放弃权限修改" heading="确定关闭权限表单？"
      description="当前填写的内容还没有保存，关闭后本次修改将会丢失。" variant="danger"
      icon="bi bi-exclamation-circle" confirm-text="放弃修改" cancel-text="继续编辑"
      @confirm="discardFormChanges" />

    <!-- ============ 启停和删除确认 ============ -->
    <AppConfirmModal v-if="statusTarget" v-model="isStatusOpen" :title="statusTarget.is_active ? '停用权限' : '启用权限'"
      :heading="statusTarget.is_active ? '确认停用这个权限？' : '确认启用这个权限？'" :subject="statusTarget.name"
      :description="statusTarget.is_active ? '停用后，该权限不再参与新的角色授权。' : '启用后，该权限可以重新参与角色授权。'"
      :variant="statusTarget.is_active ? 'danger' : 'success'"
      :icon="statusTarget.is_active ? 'bi bi-pause-circle' : 'bi bi-check-circle'"
      :confirm-text="statusTarget.is_active ? '确认停用' : '确认启用'" :loading="isStatusSubmitting"
      @confirm="submitStatusChange" />
    <AppConfirmModal v-if="deleteTarget" v-model="isDeleteOpen" title="删除权限" heading="确认删除这个权限？"
      :subject="deleteTarget.name"
      :description="deleteTarget.role_count ? `当前已分配给 ${deleteTarget.role_count} 个角色，需要先移除角色授权。` : '删除后权限资料将被移除，此操作不可撤销。'"
      variant="danger" confirm-text="确认删除" loading-text="正在删除" :loading="isDeleteSubmitting"
      :confirm-disabled="deleteTarget.is_system || deleteTarget.role_count > 0" @confirm="submitDelete" />
  </section>
</template>

<style scoped>
.permission-page {
  display: flex;
  min-height: var(--admin-page-min-height);
  font-family: var(--font-family-base);
  font-size: var(--font-size-body);
  flex-direction: column
}

.page-header,
.header-actions,
.toolbar-actions {
  display: flex;
  align-items: center
}

.page-header {
  justify-content: space-between;
  gap: 24px;
  margin-bottom: 22px;
  padding-top: 6px
}

.header-actions {
  justify-content: flex-end;
  gap: 10px
}

.header-actions .create-button {
  flex: 0 0 auto;
  white-space: nowrap;
}

.management-toolbar {
  margin-bottom: 18px;
}

.toolbar-actions {
  gap: 7px
}

.permission-content {
  min-height: 0;
  flex: 1 1 auto
}

.permission-collection.is-grid {
  display: grid;
  grid-template-columns: repeat(var(--card-columns), minmax(0, 1fr));
  gap: 18px
}

.permission-card {
  position: relative;
  min-width: 0;
  padding: var(--space-5);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-card);
  background: var(--color-surface);
  box-shadow: var(--shadow-card);
  cursor: pointer;
  transition: border-color 180ms ease-in-out, box-shadow 180ms ease-in-out
}

.permission-card.is-disabled {
  opacity: .76
}

.card-top {
  display: grid;
  grid-template-columns: 48px minmax(0, 1fr);
  align-items: center;
  gap: var(--space-3);
  padding-right: calc(var(--control-height-default) + var(--space-2))
}

.permission-mark {
  display: grid;
  width: 48px;
  height: 48px;
  border-radius: var(--radius-control);
  color: var(--color-primary);
  background: var(--color-primary-soft);
  font-size: var(--font-size-section-title);
  place-items: center
}

.card-top h2,
.card-top code {
  margin: 0
}

.card-top h2 {
  overflow: hidden;
  color: var(--color-heading);
  font-size: var(--font-size-body);
  text-overflow: ellipsis;
  white-space: nowrap
}

.card-top code {
  display: block;
  margin-top: 2px;
  overflow: hidden;
  color: var(--color-text-muted);
  font: var(--font-size-caption) var(--font-family-base);
  text-overflow: ellipsis;
  white-space: nowrap
}

.description {
  display: -webkit-box;
  min-height: 42px;
  margin: 15px 0 0;
  overflow: hidden;
  color: #707c90;
  font-size: 13px;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2
}

.list-label {
  display: none
}

.page-field {
  margin-top: 13px;
  padding: 11px 12px;
  border-radius: 11px;
  color: #59677b;
  background: #f7f8fa;
  font-size: 12px
}

.page-field>span {
  display: flex;
  align-items: center;
  gap: 7px
}

.page-field i {
  color: #7d86bd
}

.badges {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
  margin-top: 13px
}

.badges>div {
  display: flex
}

.permission-card>footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-top: 15px;
  padding-top: 13px;
  border-top: 1px solid #edf0f5
}

.permission-card>footer>span>span {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: #7f899b;
  font-size: 12px;
  font-weight: 500;
  white-space: nowrap
}

.permission-card>footer i {
  color: #8b96a8
}

.card-actions {
  position: absolute;
  top: var(--space-5);
  right: var(--space-5)
}

.permission-collection.is-list {
  display: grid;
  gap: 10px
}

.is-list .permission-card {
  display: grid;
  grid-template-columns: minmax(230px, 1fr) minmax(230px, 1.1fr) minmax(180px, .8fr) minmax(210px, .9fr) minmax(210px, .8fr) var(--control-height-default);
  align-items: center;
  gap: var(--list-field-gap);
  padding: 13px 16px
}

.is-list .card-top {
  grid-column: 1;
  padding: 0
}

.is-list .permission-mark {
  width: 46px;
  height: 46px
}

.is-list .description {
  display: block;
  grid-column: 2;
  min-height: 0;
  margin: 0
}

.is-list .page-field {
  grid-column: 3;
  margin: 0;
  padding: 0;
  background: transparent
}

.is-list .badges {
  display: grid;
  grid-column: 4;
  grid-template-columns: 1fr 1fr;
  margin: 0
}

.is-list .permission-card>footer {
  display: grid;
  grid-column: 5;
  grid-template-columns: 1fr 1fr;
  margin: 0;
  padding: 0;
  border: 0
}

.is-list .card-actions {
  position: static;
  grid-column: 6;
  align-self: center;
  justify-self: center
}

.is-list .list-label {
  display: block;
  margin-bottom: 5px;
  color: var(--list-label-color);
  font-size: var(--list-label-size);
  font-weight: 400
}

.is-list .description>span,
.is-list .page-field>span,
.is-list .permission-card>footer>span>span {
  color: #4d596c;
  font-size: var(--list-value-size)
}

.detail-content {
  font-family: var(--font-family-base)
}

.detail-content>header {
  display: grid;
  grid-template-columns: 52px minmax(0, 1fr) auto;
  align-items: center;
  gap: 13px;
  padding-bottom: 16px;
  border-bottom: 1px solid var(--color-border)
}

.detail-content>header>span {
  display: grid;
  width: 52px;
  height: 52px;
  border-radius: 15px;
  color: var(--color-primary);
  background: #eeeeff;
  place-items: center
}

.detail-content h3,
.detail-content code {
  margin: 0
}

.detail-content h3 {
  color: var(--color-heading);
  font-size: 18px
}

.detail-content code {
  display: block;
  margin-top: 2px;
  color: #7b8798;
  font: 12px var(--font-family-base)
}

@media(max-width:1350px) {
  .is-list .permission-card {
    grid-template-columns: minmax(220px, 1fr) minmax(200px, 1fr) minmax(180px, .8fr) minmax(210px, .9fr) var(--control-height-default)
  }

  .is-list .permission-card>footer {
    display: none
  }

  .is-list .card-actions {
    grid-column: 5
  }
}

@media(max-width:950px) {
  .page-header {
    align-items: stretch;
    flex-direction: column
  }

  .header-actions {
    justify-content: space-between
  }

  .permission-collection.is-list {
    display: grid
  }

  .is-list .permission-card {
    grid-template-columns: 48px minmax(0, 1fr) var(--control-height-default);
    grid-template-rows: auto auto
  }

  .is-list .card-top {
    display: contents
  }

  .is-list .permission-mark {
    grid-column: 1;
    grid-row: 1/span 2
  }

  .is-list .card-top>div {
    grid-column: 2;
    grid-row: 1
  }

  .is-list .badges {
    display: flex;
    grid-column: 2;
    grid-row: 2;
    gap: 6px
  }

  .is-list .description,
  .is-list .page-field,
  .is-list .permission-card>footer {
    display: none
  }

  .is-list .card-actions {
    grid-column: 3;
    grid-row: 1/span 2;
    align-self: center;
    justify-self: center
  }

  .is-list .list-label {
    display: none
  }
}

@media(max-width:620px) {
  .header-actions {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto
  }

  /* 手机端筛选和操作各占一行，避免按钮跟随可用宽度随机换位。 */
  .toolbar-actions {
    grid-column: 1/-1;
    justify-self: end
  }

}

/* ============ 权限页面使用全站字体层级 ============ */
.description {
  color: var(--color-text-muted);
  font-size: var(--font-size-body);
  line-height: 1.65
}

.page-field {
  color: var(--color-text);
  font-size: var(--font-size-body);
  font-weight: 500
}

.permission-card>footer>span>span {
  color: var(--list-label-color);
  font-size: var(--font-size-sm);
  font-weight: 500
}

.is-list .list-label {
  color: var(--list-label-color);
  font-size: var(--list-label-size)
}

.is-list .description>span,
.is-list .page-field>span,
.is-list .permission-card>footer>span>span {
  color: var(--color-text);
  font-size: var(--list-value-size);
  font-weight: 500
}

.detail-content h3 {
  font-size: 18px;
  font-weight: 700
}

.detail-content code {
  font-size: var(--font-size-sm)
}

/* ============ 列表模式字段独立等分 ============ */
@media(min-width:951px) {
  .permission-collection.is-list .permission-card {
    grid-template-columns: minmax(230px, 1.15fr) minmax(250px, 1.25fr) minmax(175px, .85fr) minmax(125px, .58fr) minmax(115px, .52fr) minmax(125px, .58fr) minmax(135px, .62fr) var(--control-height-default);
  }

  .permission-collection.is-list .badges,
  .permission-collection.is-list .permission-card>footer {
    display: contents
  }

  .permission-collection.is-list .badges>div {
    display: block
  }

  .permission-collection.is-list .badges>div:first-child {
    grid-column: 4
  }

  .permission-collection.is-list .badges>div:last-child {
    grid-column: 5
  }

  .permission-collection.is-list .permission-card>footer>span:first-child {
    grid-column: 6
  }

  .permission-collection.is-list .permission-card>footer>span:last-child {
    grid-column: 7
  }

  .permission-collection.is-list .card-actions {
    grid-column: 8
  }
}

@media(min-width:951px) and (max-width:1350px) {
  .permission-collection.is-list .permission-card {
    grid-template-columns: minmax(220px, 1.15fr) minmax(180px, .9fr) minmax(125px, .62fr) minmax(115px, .58fr) var(--control-height-default);
  }

  .permission-collection.is-list .description,
  .permission-collection.is-list .permission-card>footer {
    display: none
  }

  .permission-collection.is-list .page-field {
    grid-column: 2
  }

  .permission-collection.is-list .badges {
    display: contents
  }

  .permission-collection.is-list .badges>div:first-child {
    grid-column: 3
  }

  .permission-collection.is-list .badges>div:last-child {
    grid-column: 4
  }

  .permission-collection.is-list .card-actions {
    grid-column: 5
  }
}

/* ============ 权限详情头部网格 ============ */
.detail-content>header {
  grid-template-columns: 52px minmax(0, 1fr)
}

/* ============ 本阶段统一操作权限管理视觉规范 ============ */
.permission-page {
  font-size: var(--font-size-body);
}

.page-header {
  gap: var(--space-6);
  margin-bottom: var(--space-5);
  padding-top: 0;
}

.header-actions {
  gap: var(--space-3);
}

.permission-collection.is-grid {
  gap: var(--space-4);
}

.card-top h2,
.is-list .card-top h2 {
  font-size: var(--font-size-body);
  font-weight: 600;
}

.card-top code,
.is-list .card-top code {
  font-size: var(--font-size-caption);
}

.description {
  margin-top: var(--space-4);
  font-size: var(--font-size-secondary);
  line-height: 1.6;
}

.page-field {
  margin-top: var(--space-3);
  padding: var(--space-3);
  border-radius: var(--radius-control);
  font-size: var(--font-size-secondary);
}

.page-field>span,
.badges {
  gap: var(--space-2);
}

.badges {
  margin-top: var(--space-3);
}

.permission-card>footer {
  gap: var(--space-3);
  margin-top: var(--space-4);
  padding-top: var(--space-3);
}

.permission-card>footer>span>span {
  font-size: var(--font-size-caption);
}

.permission-collection.is-list {
  gap: var(--space-3);
}

.is-list .permission-card {
  gap: var(--space-4);
  padding: var(--space-3) var(--space-4);
}

.is-list .list-label {
  margin-bottom: var(--space-1);
  font-size: var(--font-size-caption);
}

.is-list .description>span,
.is-list .page-field>span,
.is-list .permission-card>footer>span>span {
  font-size: var(--font-size-body);
}

.detail-content>header {
  gap: var(--space-3);
  padding-bottom: var(--space-4);
}

.detail-content>header>span {
  border-radius: var(--radius-control);
}

.detail-content h3 {
  font-size: var(--font-size-card-title);
  font-weight: 600;
}

.detail-content code {
  font-size: var(--font-size-caption);
}

@media (max-width: 620px) {
  .permission-card {
    padding: var(--space-3);
  }

  .card-top {
    gap: var(--space-2);
    padding-right: calc(var(--control-height-default) + var(--space-1));
  }

  .permission-mark,
  .is-list .permission-mark {
    width: var(--control-height-default);
    height: var(--control-height-default);
    font-size: var(--font-size-card-title);
  }

  .description {
    min-height: 0;
    margin-top: var(--space-2);
    line-height: 1.5;
    -webkit-line-clamp: 1;
  }

  .page-field {
    margin-top: var(--space-2);
    padding: var(--space-2) var(--space-3);
  }

  .badges {
    margin-top: var(--space-2);
  }

  .permission-card>footer {
    margin-top: var(--space-2);
    padding-top: var(--space-2);
  }

  .card-actions {
    top: var(--space-3);
    right: var(--space-3);
  }

  .is-list .permission-card {
    gap: var(--space-1) var(--space-3);
    padding: var(--space-3);
  }

  .is-list .badges {
    gap: var(--space-2);
  }
}

/* ============ 无行操作权限时移除空操作位 ============ */
.permission-collection.is-grid:not(.has-row-actions) .card-top {
  padding-right: 0;
}

.permission-collection.is-grid:not(.has-row-actions) .badges > div:last-child {
  margin-left: auto;
}

@media (min-width: 1351px) {
  .permission-collection.is-list:not(.has-row-actions) .permission-card {
    grid-template-columns: repeat(7, minmax(0, 1fr));
  }
}

@media (min-width: 951px) and (max-width: 1350px) {
  .permission-collection.is-list:not(.has-row-actions) .permission-card {
    grid-template-columns: repeat(4, minmax(0, 1fr));
  }
}

@media (max-width: 950px) {
  .permission-collection.is-list:not(.has-row-actions) .permission-card {
    grid-template-columns: 48px minmax(0, 1fr);
  }

  .permission-collection.is-list:not(.has-row-actions) .badges {
    justify-self: end;
    justify-content: flex-end;
  }
}
</style>
