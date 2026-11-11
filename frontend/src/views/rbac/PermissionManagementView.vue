<script setup lang="ts">
// 操作权限管理页面，负责权限查询、创建、修改、启停、删除和详情查看

import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue'

import { getApiErrorMessage, getApiFieldErrors } from '@/api/error'
import AppConfirmModal from '@/components/common/AppConfirmModal.vue'
import AppModal from '@/components/common/AppModal.vue'
import AppRefreshButton from '@/components/common/AppRefreshButton.vue'
import AppSelect from '@/components/common/AppSelect.vue'
import AppStatCard from '@/components/common/AppStatCard.vue'
import AppStatusBadge from '@/components/common/AppStatusBadge.vue'
import AppTabs from '@/components/common/AppTabs.vue'
import { useMessage } from '@/composables/useMessage'
import { useFormModalGuard } from '@/composables/useFormModalGuard'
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

type StatusFilter = 'all' | 'active' | 'disabled'
type FormMode = 'create' | 'edit'

const permissions = ref<PermissionItem[]>([])
const availablePages = ref<PageItem[]>([])
const isLoading = ref(false)
const isUpdating = ref(false)
const hasLoaded = ref(false)
const errorMessage = ref('')
const searchKeyword = ref('')
const statusFilter = ref<StatusFilter>('all')
const pageFilter = ref('')
const currentPage = ref(1)
const pageSize = ref(12)
const count = ref(0)
const totalPages = ref(1)
const contentVersion = ref(0)
const viewMode = useStoredViewMode('estrella.permission-management.view-mode')
const stats = reactive({ total: 0, active: 0, disabled: 0 })

const message = useMessage()
const permissionStore = usePermissionStore()
const canCreate = computed(() => permissionStore.hasPermission('permissions.create'))
const canUpdate = computed(() => permissionStore.hasPermission('permissions.update'))
const canDelete = computed(() => permissionStore.hasPermission('permissions.delete'))

let latestRequestId = 0
let searchTimer: ReturnType<typeof setTimeout> | null = null

const statusTabs = [
  { label: '全部权限', value: 'all' },
  { label: '正常', value: 'active' },
  { label: '已停用', value: 'disabled' },
]
const pageSizeOptions = [8, 12, 20].map((value) => ({ label: `每页 ${value} 条`, value: String(value) }))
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
const pageDescription = computed(() => {
  if (!count.value) return '共 0 个操作权限'
  const start = (currentPage.value - 1) * pageSize.value + 1
  const end = Math.min(currentPage.value * pageSize.value, count.value)
  return `显示 ${start}-${end}，共 ${count.value} 个操作权限`
})

// ============ 获取权限列表、统计和页面选项 ============
async function loadPermissions() {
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
    if (!firstLoad) contentVersion.value += 1
  } catch (error) {
    if (requestId !== latestRequestId) return
    permissions.value = []
    errorMessage.value = getApiErrorMessage(error)
  } finally {
    if (requestId === latestRequestId) {
      isLoading.value = false
      isUpdating.value = false
      hasLoaded.value = true
    }
  }
}

async function loadStats() {
  try {
    const [all, active, disabled] = await Promise.all([
      getPermissionList({ page: 1, page_size: 1 }),
      getPermissionList({ is_active: true, page: 1, page_size: 1 }),
      getPermissionList({ is_active: false, page: 1, page_size: 1 }),
    ])
    stats.total = all.data.count
    stats.active = active.data.count
    stats.disabled = disabled.data.count
  } catch {
    // 统计失败不影响权限列表继续使用。
  }
}

async function loadPageOptions() {
  try {
    const result = await getPageList({ page_type: 'page', page: 1, page_size: 100 })
    availablePages.value = result.data.results
  } catch {
    availablePages.value = []
  }
}

async function refreshData() {
  if (isLoading.value || isUpdating.value) return
  await Promise.all([loadPermissions(), loadStats(), loadPageOptions()])
}

function resetAndLoad() {
  currentPage.value = 1
  loadPermissions()
}

function changePage(nextPage: number) {
  if (nextPage < 1 || nextPage > totalPages.value || nextPage === currentPage.value) return
  currentPage.value = nextPage
  loadPermissions()
}

watch(searchKeyword, () => {
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(resetAndLoad, 150)
})

// ============ 查看权限详情 ============
const detailTarget = ref<PermissionItem | null>(null)
const isDetailOpen = ref(false)

function openDetail(permission: PermissionItem) {
  detailTarget.value = permission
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

function openCreateModal() {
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

function validateForm() {
  resetFormErrors()
  if (permissionForm.name.trim().length < 2) formErrors.name = '权限名称至少需要 2 个字符'
  if (!/^[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*$/.test(permissionForm.code.trim())) {
    formErrors.code = '权限编码必须使用“模块.操作”格式'
  }
  if (!permissionForm.pageId) formErrors.page_id = '请选择权限所属页面'
  return !Object.keys(formErrors).length
}

async function submitForm() {
  if (!validateForm() || isFormSubmitting.value) {
    await focusFirstInvalidField(permissionFormElement.value)
    return
  }
  isFormSubmitting.value = true
  const payload: PermissionPayload = {
    name: permissionForm.name.trim(),
    code: permissionForm.code.trim(),
    page_id: Number(permissionForm.pageId),
    description: permissionForm.description.trim(),
    is_active: permissionForm.isActive,
  }

  try {
    const result = formMode.value === 'create'
      ? await createPermission(payload)
      : await updatePermission(formTarget.value!.id, payload)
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
  const actions: Array<{ label: string; value: string; disabled?: boolean }> = []
  if (canUpdate.value) {
    actions.push(
      { label: '编辑权限', value: 'edit' },
      { label: permission.is_active ? '停用权限' : '启用权限', value: 'toggle' },
    )
  }
  if (canDelete.value) {
    actions.push({ label: '删除权限', value: 'delete', disabled: permission.is_system })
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
}

async function submitStatusChange() {
  if (!statusTarget.value || isStatusSubmitting.value) return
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
onUnmounted(() => { if (searchTimer) clearTimeout(searchTimer) })
</script>

<template>
  <section class="permission-page">
    <!-- ============ 顶部统计和搜索 ============ -->
    <header class="page-header">
      <div class="stats">
        <AppStatCard label="权限总数" :value="stats.total" icon="bi bi-shield-check" />
        <AppStatCard label="正常权限" :value="stats.active" icon="bi bi-check-circle" variant="success" />
        <AppStatCard label="已停用" :value="stats.disabled" icon="bi bi-pause-circle" variant="neutral" />
      </div>
      <div class="header-actions">
        <label class="search-box"><i class="bi bi-search"></i><input v-model="searchKeyword" type="search"
            placeholder="搜索权限名称或编码" /><button v-if="searchKeyword" type="button" @click="searchKeyword = ''"><i
              class="bi bi-x-lg"></i></button></label>
        <button v-if="canCreate" class="primary-button" type="button" @click="openCreateModal"><i
            class="bi bi-plus-lg"></i>新建权限</button>
      </div>
    </header>

    <!-- ============ 筛选和显示方式 ============ -->
    <div class="toolbar">
      <AppTabs :model-value="statusFilter" :options="statusTabs" aria-label="权限状态"
        @update:model-value="statusFilter = $event as StatusFilter; resetAndLoad()" />
      <div class="toolbar-right">
        <AppSelect class="page-filter-select" :model-value="pageFilter" :options="pageOptions" aria-label="所属页面"
          @update:model-value="pageFilter = String($event); resetAndLoad()" />
        <AppSelect class="page-size-select" :model-value="String(pageSize)" :options="pageSizeOptions" aria-label="每页数量"
          @update:model-value="pageSize = Number($event); resetAndLoad()" />
        <AppRefreshButton label="刷新权限数据" :disabled="isLoading" :loading="isUpdating"
          @refresh="refreshData" />
        <div class="view-switch"><button type="button" :class="{ 'is-active': viewMode === 'grid' }" aria-label="卡片视图"
            @click="viewMode = 'grid'"><i class="bi bi-grid"></i></button><button type="button"
            :class="{ 'is-active': viewMode === 'list' }" aria-label="列表视图" @click="viewMode = 'list'"><i
              class="bi bi-list-ul"></i></button></div>
      </div>
    </div>

    <!-- ============ 权限卡片和列表 ============ -->
    <Transition name="app-fade-slide" mode="out-in">
      <div :key="`${contentVersion}-${viewMode}`" class="permission-content">
        <div v-if="!isLoading && !errorMessage && permissions.length" class="permission-collection"
          :class="`is-${viewMode}`">
          <article v-for="permission in permissions" :key="permission.id" class="permission-card"
            :class="{ 'is-disabled': !permission.is_active }" role="button" tabindex="0" @click="openDetail(permission)"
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
        <div v-else class="list-state"><template v-if="isLoading"><i
              class="bi bi-arrow-repeat is-spinning"></i><strong>正在加载操作权限</strong><span>正在获取最新权限信息。</span></template><template
            v-else-if="errorMessage"><i class="bi bi-exclamation-circle is-error"></i><strong>权限列表加载失败</strong><span>{{
              errorMessage }}</span><button type="button" @click="loadPermissions">重新加载</button></template><template
            v-else><i class="bi bi-shield-x"></i><strong>没有符合条件的操作权限</strong><span>可以调整搜索或筛选条件。</span></template></div>
      </div>
    </Transition>

    <footer class="pagination"><span>{{ pageDescription }}</span>
      <div><button type="button" :disabled="currentPage <= 1" @click="changePage(currentPage - 1)"><i
            class="bi bi-chevron-left"></i></button><strong>{{ currentPage }} / {{ totalPages }}</strong><button
          type="button" :disabled="currentPage >= totalPages" @click="changePage(currentPage + 1)"><i
            class="bi bi-chevron-right"></i></button></div>
    </footer>

    <!-- ============ 权限详情 ============ -->
    <AppModal v-model="isDetailOpen" title="权限详情" size="medium">
      <div v-if="detailTarget" class="detail-content">
        <header><span><i class="bi" :class="getPermissionIcon(detailTarget)"></i></span>
          <div>
            <h3>{{ detailTarget.name }}</h3><code>{{ detailTarget.code }}</code>
          </div>
        </header>
        <dl>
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
          <div class="full">
            <dt>权限说明</dt>
            <dd>{{ detailTarget.description || '暂未填写权限说明' }}</dd>
          </div>
        </dl>
      </div>
      <template #footer><button class="secondary-button" type="button"
          @click="isDetailOpen = false">关闭</button></template>
    </AppModal>

    <!-- ============ 新建和编辑权限 ============ -->
    <AppModal :model-value="isFormOpen" :title="formMode === 'create' ? '新建权限' : '编辑权限'" size="medium"
      initial-focus="[data-modal-initial-focus]" :close-disabled="isFormSubmitting"
      @update:model-value="handleFormModelUpdate">
      <form ref="permissionFormElement" class="app-entity-form" @submit.prevent="submitForm"><label class="app-form-field"><span>权限名称
            <em>*</em></span><small v-if="formErrors.name" class="app-field-error-inline"><i
              class="bi bi-exclamation-circle" aria-hidden="true"></i>{{ formErrors.name }}</small><input
            v-model="permissionForm.name" class="app-field-control" maxlength="50" placeholder="例如：查看用户"
            :class="{ 'is-error': formErrors.name }" :aria-invalid="Boolean(formErrors.name)"
            data-modal-initial-focus @input="clearPermissionFieldError('name')" /></label><label class="app-form-field"><span>权限编码
            <em>*</em></span><small v-if="formErrors.code" class="app-field-error-inline"><i
              class="bi bi-exclamation-circle" aria-hidden="true"></i>{{ formErrors.code }}</small><input
            v-model="permissionForm.code" class="app-field-control" maxlength="100" placeholder="例如：users.view"
            :disabled="formTarget?.is_system" :class="{ 'is-error': formErrors.code }"
            :aria-invalid="Boolean(formErrors.code)" @input="clearPermissionFieldError('code')" /><small
            class="app-field-helper">{{ formTarget?.is_system ? '系统权限不能修改编码。' : '使用“模块.操作”格式，例如 users.view。'
            }}</small></label><label class="app-form-field"><span>所属页面 <em>*</em></span><small v-if="formErrors.page_id"
            class="app-field-error-inline"><i class="bi bi-exclamation-circle" aria-hidden="true"></i>{{
              formErrors.page_id
            }}</small>
          <AppSelect class="app-field-control" :class="{ 'is-error': formErrors.page_id }"
            :model-value="permissionForm.pageId" :options="formPageOptions" :aria-invalid="Boolean(formErrors.page_id)"
            @update:model-value="updatePermissionPage" />
        </label><label><span>权限说明</span><textarea v-model="permissionForm.description" rows="3" maxlength="255"
            placeholder="说明这项权限允许执行什么操作"></textarea></label>
        <div class="app-switch-row"><span><strong>立即启用</strong><small class="app-form-caption">{{ permissionForm.isActive ?
          '当前权限可以参与角色授权' : '停用后不再向角色提供该权限' }}</small></span><button type="button" role="switch"
            :aria-checked="permissionForm.isActive" :class="{ 'is-on': permissionForm.isActive }"
            @click="permissionForm.isActive = !permissionForm.isActive"><span></span></button></div>
      </form>
      <template #footer><button class="secondary-button" type="button" :disabled="isFormSubmitting"
          @click="requestCloseForm">取消</button><button class="primary-button" type="button"
          :disabled="isFormSubmitting" @click="submitForm">{{ isFormSubmitting ? '正在保存' : '保存权限' }}</button></template>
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
  min-height: calc(100dvh - 112px);
  font-family: var(--font-family-base);
  font-size: var(--font-size-body);
  flex-direction: column
}

.page-header,
.toolbar,
.header-actions,
.toolbar-right,
.view-switch,
.stats {
  display: flex;
  align-items: center
}

.page-header {
  justify-content: space-between;
  gap: 24px;
  margin-bottom: 22px;
  padding-top: 6px
}

.stats {
  flex-wrap: wrap;
  gap: 12px
}

.header-actions {
  justify-content: flex-end;
  gap: 10px
}

.search-box {
  display: flex;
  width: min(330px, 32vw);
  min-height: 44px;
  align-items: center;
  gap: 8px;
  padding: 0 13px;
  border: 1px solid rgb(226 232 240 / 80%);
  border-radius: 22px;
  background: #fff;
  box-shadow: 0 9px 24px rgb(71 85 105 / 6%)
}

.search-box i {
  color: #8a94a6
}

.search-box input {
  min-width: 0;
  flex: 1;
  border: 0;
  outline: 0;
  color: var(--color-heading);
  background: transparent;
  font: inherit
}

.search-box button {
  border: 0;
  background: transparent
}

.primary-button,
.secondary-button {
  display: inline-flex;
  min-height: 42px;
  align-items: center;
  justify-content: center;
  gap: 7px;
  padding: 0 16px;
  border: 1px solid transparent;
  border-radius: 11px;
  cursor: pointer;
  font: 600 14px var(--font-family-base)
}

.primary-button {
  color: #fff;
  background: var(--color-primary);
  box-shadow: 0 8px 20px rgb(99 102 241 / 20%)
}

.secondary-button {
  color: #59677b;
  background: #edf0f5
}

.toolbar {
  justify-content: space-between;
  gap: 18px;
  margin-bottom: 18px
}

.toolbar-right,
.view-switch {
  gap: 7px
}

.view-switch button {
  display: grid;
  width: 40px;
  height: 40px;
  border: 0;
  border-radius: 11px;
  color: #8a94a6;
  background: transparent;
  cursor: pointer;
  place-items: center
}

.view-switch button:hover,
.view-switch button.is-active {
  color: var(--color-primary);
  background: #fff;
  box-shadow: 0 7px 18px rgb(71 85 105 / 7%)
}

.is-spinning {
  animation: spin .8s linear infinite
}

@keyframes spin {
  to {
    transform: rotate(360deg)
  }
}

.permission-content {
  min-height: 0
}

.permission-collection.is-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 18px
}

.permission-card {
  position: relative;
  min-width: 0;
  padding: 20px;
  border: 1px solid rgb(226 232 240 / 75%);
  border-radius: 20px;
  background: #fff;
  box-shadow: var(--shadow-card);
  cursor: pointer;
  transition: var(--transition-hover)
}

.permission-card:hover,
.permission-card:focus-visible {
  border-color: var(--color-hover-border);
  outline: 0;
  box-shadow: var(--shadow-card-hover)
}

.permission-card.is-disabled {
  opacity: .76
}

.card-top {
  display: grid;
  grid-template-columns: 48px minmax(0, 1fr);
  align-items: center;
  gap: 11px;
  padding-right: 38px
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
  top: 20px;
  right: 20px
}

.permission-collection.is-list {
  display: grid;
  gap: 10px
}

.is-list .permission-card {
  display: grid;
  grid-template-columns: minmax(230px, 1fr) minmax(230px, 1.1fr) minmax(180px, .8fr) minmax(210px, .9fr) minmax(210px, .8fr) 34px;
  align-items: center;
  gap: var(--list-field-gap);
  padding: 13px 16px;
  border-radius: 16px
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
  grid-column: 6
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

.pagination {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: auto;
  padding-top: 20px;
  color: #7b8495;
  font-size: 13px
}

.pagination>div {
  display: flex;
  align-items: center;
  gap: 8px
}

.pagination button {
  display: grid;
  width: 36px;
  height: 36px;
  border: 1px solid #dfe4ee;
  border-radius: 10px;
  color: #596274;
  background: #fff;
  place-items: center
}

.pagination button:disabled {
  opacity: .4
}

.pagination strong {
  min-width: 54px;
  text-align: center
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

.detail-content dl {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 0 22px;
  margin: 12px 0 0
}

.detail-content dl>div {
  padding: 14px 0;
  border-bottom: 1px solid #edf0f5
}

.detail-content dl .full {
  grid-column: 1/-1
}

.detail-content dt {
  color: #8b94a5;
  font-size: 12px
}

.detail-content dd {
  margin: 4px 0 0;
  color: var(--color-heading);
  font-size: 14px
}

.permission-form {
  display: grid;
  gap: 16px
}

.permission-form label>span {
  display: block;
  margin-bottom: 7px;
  color: var(--color-heading);
  font-size: 13px;
  font-weight: 600
}

.permission-form em {
  color: var(--color-status-danger);
  font-style: normal
}

.permission-form input,
.permission-form textarea {
  width: 100%;
  padding: 11px 12px;
  border: 1px solid #dfe4ee;
  border-radius: 11px;
  outline: 0;
  color: var(--color-heading);
  background: #fafbfe;
  font: 13px var(--font-family-base)
}

.permission-form input:focus,
.permission-form textarea:focus {
  border-color: rgb(99 102 241 / 45%);
  background: #fff;
  box-shadow: 0 0 0 4px rgb(99 102 241 / 10%)
}

.permission-form input:disabled {
  color: #8992a2;
  background: #edf0f4
}

.permission-form textarea {
  resize: vertical;
  line-height: 1.6
}

.permission-form label>small {
  display: block;
  margin-top: 5px;
  color: #8992a2;
  font-size: 11px
}

.permission-form .field-error {
  color: var(--color-status-danger)
}

.switch-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  padding: 13px 14px;
  border-radius: 12px;
  background: #f7f8fa
}

.switch-row strong,
.switch-row small {
  display: block
}

.switch-row strong {
  color: var(--color-heading);
  font-size: 13px
}

.switch-row small {
  margin-top: 2px;
  color: #8490a3;
  font-size: 11px
}

.switch-row button {
  position: relative;
  width: 46px;
  height: 27px;
  border: 0;
  border-radius: 999px;
  background: #c9d0dc
}

.switch-row button>span {
  position: absolute;
  top: 4px;
  left: 4px;
  width: 19px;
  height: 19px;
  border-radius: 50%;
  background: #fff;
  transition: transform .2s
}

.switch-row button.is-on {
  background: var(--color-primary)
}

.switch-row button.is-on>span {
  transform: translateX(19px)
}

.form-error {
  margin: 0;
  padding: 10px;
  border-radius: 9px;
  color: var(--color-status-danger);
  background: var(--color-status-danger-background);
  font-size: 12px
}

@media(max-width:1350px) {
  .permission-collection.is-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr))
  }

  .is-list .permission-card {
    grid-template-columns: minmax(220px, 1fr) minmax(200px, 1fr) minmax(180px, .8fr) minmax(210px, .9fr) 34px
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

  .search-box {
    width: 100%
  }

  .toolbar {
    align-items: stretch;
    flex-direction: column
  }

  .toolbar-right {
    justify-content: space-between
  }

  .permission-collection.is-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr))
  }

  .permission-collection.is-list {
    display: grid
  }

  .is-list .permission-card {
    grid-template-columns: 48px minmax(0, 1fr) 34px;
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
    grid-row: 1/span 2
  }

  .is-list .list-label {
    display: none
  }
}

@media(max-width:620px) {
  .stats {
    display: grid;
    grid-template-columns: 1fr 1fr
  }

  .stats>*:first-child {
    grid-column: 1/-1
  }

  .header-actions {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto
  }

  .toolbar-right {
    display: flex;
    flex-wrap: wrap
  }

  .toolbar-right .page-filter-select,
  .toolbar-right .page-size-select {
    width: calc(50% - 4px);
    min-width: 0;
    flex: 0 0 calc(50% - 4px)
  }

  .toolbar-right > :deep(.app-refresh-button) {
    margin-left: auto
  }

  .permission-collection.is-grid {
    grid-template-columns: 1fr
  }

  .permission-card {
    padding: 17px
  }

  .detail-content dl {
    grid-template-columns: 1fr
  }

  .detail-content dl .full {
    grid-column: auto
  }

  .pagination {
    gap: 12px
  }

  .pagination>span {
    font-size: 12px
  }
}

/* ============ 权限页面使用全站字体层级 ============ */
.search-box input {
  font-size: var(--font-size-base)
}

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

.detail-content code,
.detail-content dt {
  font-size: var(--font-size-sm)
}

.detail-content dd {
  font-size: var(--font-size-base)
}

.permission-form label>span,
.switch-row strong {
  font-size: var(--font-size-body)
}

.permission-form input,
.permission-form textarea {
  font-size: var(--font-size-base)
}

.permission-form label>small,
.switch-row small {
  font-size: var(--font-size-sm);
  line-height: 1.55
}

.form-error {
  font-size: var(--font-size-sm)
}

/* ============ 列表模式字段独立等分 ============ */
@media(min-width:951px) {
  .permission-collection.is-list .permission-card {
    grid-template-columns: minmax(230px, 1.15fr) minmax(250px, 1.25fr) minmax(175px, .85fr) minmax(125px, .58fr) minmax(115px, .52fr) minmax(125px, .58fr) minmax(135px, .62fr) 34px;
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
    grid-template-columns: minmax(220px, 1.15fr) minmax(180px, .9fr) minmax(125px, .62fr) minmax(115px, .58fr) 34px;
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

.stats {
  gap: var(--space-3);
}

.header-actions {
  gap: var(--space-3);
}

.search-box {
  min-height: var(--control-height-default);
  gap: var(--space-2);
  padding: 0 var(--space-3);
  border-color: var(--color-border);
  border-radius: var(--radius-control);
  background: var(--color-surface);
  box-shadow: var(--shadow-card);
}

.search-box input {
  min-height: calc(var(--control-height-default) - 2px);
  font-size: var(--font-size-body);
}

.primary-button,
.secondary-button {
  min-height: var(--control-height-default);
  gap: var(--space-2);
  padding: 0 var(--space-4);
  border-radius: var(--radius-control);
  font-size: var(--font-size-body);
}

.toolbar {
  gap: var(--space-4);
  margin-bottom: var(--space-5);
}

.toolbar-right,
.view-switch {
  gap: var(--space-2);
}

.view-switch button {
  border-radius: var(--radius-control);
}

.view-switch button:hover,
.view-switch button.is-active {
  box-shadow: var(--shadow-card);
}

.permission-collection.is-grid {
  gap: var(--space-4);
}

.permission-card,
.is-list .permission-card {
  border-color: var(--color-border);
  border-radius: var(--radius-card);
  background: var(--color-surface);
  box-shadow: var(--shadow-card);
  transition: border-color 180ms ease-in-out, box-shadow 180ms ease-in-out;
}

.permission-card {
  padding: var(--space-5);
}

.permission-card:hover,
.permission-card:focus-visible {
  border-color: var(--color-hover-border);
  box-shadow: var(--shadow-card-hover);
}

.card-top {
  gap: var(--space-3);
}

.permission-mark {
  border-radius: var(--radius-control);
  font-size: var(--font-size-section-title);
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

.list-state {
  display: flex;
  min-height: 280px;
  align-items: center;
  justify-content: center;
  gap: var(--space-2);
  padding: var(--space-6);
  border: 1px dashed var(--color-border);
  border-radius: var(--radius-card);
  color: var(--color-text-muted);
  background: color-mix(in srgb, var(--color-surface) 72%, transparent);
  flex-direction: column;
  text-align: center;
}

.list-state span,
.pagination {
  font-size: var(--font-size-secondary);
}

.list-state>i {
  display: grid;
  width: 48px;
  height: 48px;
  margin-bottom: var(--space-1);
  border-radius: var(--radius-round);
  color: var(--color-primary);
  background: var(--color-primary-soft);
  font-size: var(--font-size-section-title);
  place-items: center;
}

.list-state>i.is-error {
  color: var(--color-danger);
  background: var(--color-danger-soft);
}

.list-state>strong {
  color: var(--color-heading);
  font-size: var(--font-size-card-title);
  font-weight: 600;
  line-height: 1.4;
}

.list-state>span {
  max-width: 420px;
  line-height: 1.6;
}

.list-state button,
.pagination button {
  border-radius: var(--radius-control);
}

.list-state>button {
  min-height: var(--control-height-default);
  margin-top: var(--space-2);
  padding: 0 var(--space-4);
  border: 1px solid var(--color-primary);
  color: var(--color-primary);
  background: var(--color-surface);
  font-size: var(--font-size-body);
  font-weight: 600;
  transition: var(--transition-hover);
}

.list-state>button:hover {
  border-color: var(--color-hover-border);
  background: var(--color-hover-background);
  box-shadow: var(--shadow-card-hover);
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

.detail-content code,
.detail-content dt {
  font-size: var(--font-size-caption);
}

.detail-content dd {
  font-size: var(--font-size-body);
}

.detail-content dl>div {
  padding: var(--space-3) 0;
}

.permission-form {
  gap: var(--space-4);
}

.permission-form label>span {
  margin-bottom: var(--space-2);
  font-size: var(--font-size-secondary);
}

.permission-form input,
.permission-form textarea {
  padding: var(--space-3);
  border-radius: var(--radius-control);
  font-size: var(--font-size-body);
}

.permission-form label>small,
.switch-row small,
.form-error {
  font-size: var(--font-size-caption);
}

.switch-row {
  gap: var(--space-4);
  padding: var(--space-3) var(--space-4);
  border-radius: var(--radius-control);
}

.switch-row strong {
  font-size: var(--font-size-body);
}

.form-error {
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius-small);
}

@media (max-width: 620px) {
  .search-box {
    min-height: var(--control-height-large);
  }

  .view-switch button,
  .pagination button {
    width: var(--control-height-large);
    height: var(--control-height-large);
  }

  .permission-card {
    padding: var(--space-4);
  }

  .is-list .permission-card {
    gap: var(--space-1) var(--space-3);
    padding: var(--space-3);
  }

  .is-list .badges {
    gap: var(--space-2);
  }
}
</style>
