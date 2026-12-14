<script setup lang="ts">
// 角色管理页面，负责角色查询、创建、修改、状态、删除和授权

import {
  computed,
  onMounted,
  onUnmounted,
  reactive,
  ref,
  watch,
} from 'vue'

import {
  getApiErrorMessage,
  getApiFieldErrors,
} from '@/api/error'
import { useMessage } from '@/composables/useMessage'
import { useFormModalGuard } from '@/composables/useFormModalGuard'
import { useCardPagination } from '@/composables/useCardPagination'
import { useStoredViewMode } from '@/composables/useStoredViewMode'
import {
  createRole,
  deleteRole,
  getRoleList,
  updateRole,
} from '@/modules/rbac/api'
import type {
  RoleItem,
} from '@/modules/rbac/types'
import { usePermissionStore } from '@/stores/permission'
import RoleAuthorizationDialog from './components/RoleAuthorizationDialog.vue'
import RoleDetailDialog from './components/RoleDetailDialog.vue'

type RoleStatusFilter = 'all' | 'active' | 'disabled'
type RoleFormMode = 'create' | 'edit'

const detailDialog = ref<InstanceType<typeof RoleDetailDialog> | null>(null)
const authorizationDialog = ref<InstanceType<typeof RoleAuthorizationDialog> | null>(null)

const roles = ref<RoleItem[]>([])
const isLoading = ref(false)
const isUpdating = ref(false)
const hasLoaded = ref(false)
const errorMessage = ref('')
const searchKeyword = ref('')
const statusFilter = ref<RoleStatusFilter>('all')
const page = ref(1)
const count = ref(0)
const totalPages = ref(1)
const contentVersion = ref(0)
const viewMode = useStoredViewMode('estrella.role-management.view-mode')
const { cardGridStyle, pageSize, pageSizeOptions, changePageSize } = useCardPagination(
  viewMode,
  [[1301, 4], [1001, 3], [701, 2], [0, 1]],
  [8, 12, 20],
  12,
)
const loadedPageSize = ref(pageSize.value)
const stats = reactive<{ total: number | null; active: number | null; disabled: number | null }>({ total: null, active: null, disabled: null })
const statItems = computed(() => [
  { label: '角色总数', value: stats.total, icon: 'bi bi-person-badge' },
  { label: '正常角色', value: stats.active, icon: 'bi bi-check-circle', variant: 'success' as const },
  { label: '已停用', value: stats.disabled, icon: 'bi bi-pause-circle', variant: 'neutral' as const },
])

const message = useMessage()
const permissionStore = usePermissionStore()

let searchTimer: ReturnType<typeof setTimeout> | null = null
let latestRequestId = 0
let latestStatsRequestId = 0

const statusTabs: Array<{ label: string; value: RoleStatusFilter }> = [
  { label: '全部角色', value: 'all' },
  { label: '正常', value: 'active' },
  { label: '已停用', value: 'disabled' },
]

const canCreate = computed(() => permissionStore.hasPermission('roles.create'))
const canUpdate = computed(() => permissionStore.hasPermission('roles.update'))
const canAuthorize = computed(() => permissionStore.hasPermission('roles.authorize'))
const canDelete = computed(() => permissionStore.hasPermission('roles.delete'))
const hasRowActions = computed(() => canUpdate.value || canAuthorize.value || canDelete.value)

function canAuthorizeRole(role: RoleItem) {
  return canAuthorize.value && (
    permissionStore.isRoot || permissionStore.roleId !== role.id
  )
}

// ============ 获取角色列表和统计 ============
/** 只采用最后一次统计，避免刷新前的数字覆盖修改后的结果。 */
async function loadStats() {
  const requestId = ++latestStatsRequestId
  try {
    const [all, active, disabled] = await Promise.all([
      getRoleList({ page: 1, page_size: 1 }),
      getRoleList({ is_active: true, page: 1, page_size: 1 }),
      getRoleList({ is_active: false, page: 1, page_size: 1 }),
    ])
    if (requestId !== latestStatsRequestId) return
    stats.total = all.data.count
    stats.active = active.data.count
    stats.disabled = disabled.data.count
  } catch {
    // 统计失败不影响角色列表继续使用。
  }
}

/** 筛选或刷新已经带上最新关键词时，取消等待中的搜索，避免重复请求。 */
async function loadRoles() {
  if (searchTimer !== null) {
    clearTimeout(searchTimer)
    searchTimer = null
    page.value = 1
  }
  const requestId = ++latestRequestId
  const firstLoad = !hasLoaded.value

  if (firstLoad) isLoading.value = true
  else isUpdating.value = true

  errorMessage.value = ''

  try {
    const result = await getRoleList({
      keyword: searchKeyword.value.trim() || undefined,
      is_active: statusFilter.value === 'all'
        ? undefined
        : statusFilter.value === 'active',
      page: page.value,
      page_size: pageSize.value,
    })

    if (requestId !== latestRequestId) return
    roles.value = result.data.results
    count.value = result.data.count
    page.value = result.data.page
    totalPages.value = Math.max(result.data.total_pages, 1)
    loadedPageSize.value = result.data.page_size
    if (!firstLoad) contentVersion.value += 1
  } catch (error) {
    if (requestId !== latestRequestId) return
    const failureMessage = getApiErrorMessage(error)
    if (firstLoad || !roles.value.length) {
      roles.value = []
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

function selectStatus(value: RoleStatusFilter) {
  if (statusFilter.value === value) return
  statusFilter.value = value
  page.value = 1
  loadRoles()
}

watch(pageSize, () => {
  page.value = 1
  loadRoles()
})

function changePage(nextPage: number) {
  if (nextPage < 1 || nextPage > totalPages.value || nextPage === page.value) return
  page.value = nextPage
  loadRoles()
}

async function refreshData() {
  if (isLoading.value || isUpdating.value) return
  await Promise.all([loadRoles(), loadStats()])
}

watch(searchKeyword, () => {
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(loadRoles, 150)
})

// ============ 新建和编辑角色 ============
const isFormOpen = ref(false)
const formMode = ref<RoleFormMode>('create')
const formTarget = ref<RoleItem | null>(null)
const isFormSubmitting = ref(false)
const formErrors = reactive<Record<string, string>>({})
const roleForm = reactive({
  name: '',
  code: '',
  description: '',
  isActive: true,
})
const roleFormElement = ref<HTMLFormElement | null>(null)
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
  getSnapshot: () => ({ ...roleForm }),
})

function resetFormErrors() {
  Object.keys(formErrors).forEach((key) => delete formErrors[key])
}

function clearRoleFieldError(field: string) {
  delete formErrors[field]
}

function openCreateModal() {
  formMode.value = 'create'
  formTarget.value = null
  roleForm.name = ''
  roleForm.code = ''
  roleForm.description = ''
  roleForm.isActive = true
  resetFormErrors()
  captureFormInitialState()
  isFormOpen.value = true
}

function openEditModal(role: RoleItem) {
  formMode.value = 'edit'
  formTarget.value = role
  roleForm.name = role.name
  roleForm.code = role.code
  roleForm.description = role.description
  roleForm.isActive = role.is_active
  resetFormErrors()
  captureFormInitialState()
  isFormOpen.value = true
}

function validateRoleForm() {
  resetFormErrors()
  const name = roleForm.name.trim()
  const code = roleForm.code.trim()

  if (name.length < 2) formErrors.name = '角色名称至少需要 2 个字符'
  if (formMode.value === 'create' && !/^[a-z][a-z0-9_]*$/.test(code)) {
    formErrors.code = '编码必须以小写字母开头，只能包含小写字母、数字和下划线'
  }

  return !Object.keys(formErrors).length
}

async function submitRoleForm() {
  if (isFormSubmitting.value) return

  const canSubmit = formMode.value === 'create' ? canCreate.value : canUpdate.value
  if (!canSubmit) {
    message.warning(formMode.value === 'create' ? '当前账号没有创建角色权限' : '当前账号没有修改角色权限')
    return
  }

  if (!validateRoleForm()) {
    await focusFirstInvalidField(roleFormElement.value)
    return
  }
  isFormSubmitting.value = true

  try {
    const params = {
      name: roleForm.name.trim(),
      description: roleForm.description.trim(),
      is_active: roleForm.isActive,
    }
    const result = formMode.value === 'create'
      ? await createRole({ ...params, code: roleForm.code.trim() })
      : await updateRole(formTarget.value!.id, params)

    closeFormAfterSave()
    message.success(result.message)
    await Promise.all([loadRoles(), loadStats()])
  } catch (error) {
    const fieldErrors = getApiFieldErrors(error)
    Object.assign(formErrors, fieldErrors)

    if (!Object.keys(fieldErrors).length) {
      message.error(getApiErrorMessage(error))
    } else {
      await focusFirstInvalidField(roleFormElement.value)
    }
  } finally {
    isFormSubmitting.value = false
  }
}

// ============ 状态修改和删除确认 ============
const statusTarget = ref<RoleItem | null>(null)
const isStatusOpen = ref(false)
const isStatusSubmitting = ref(false)
const deleteTarget = ref<RoleItem | null>(null)
const isDeleteOpen = ref(false)
const isDeleteSubmitting = ref(false)

function openStatusModal(role: RoleItem) {
  statusTarget.value = role
  isStatusOpen.value = true
}

async function submitStatusChange() {
  if (!statusTarget.value || isStatusSubmitting.value) return
  if (!canUpdate.value) {
    message.warning('当前账号没有修改角色权限')
    return
  }
  isStatusSubmitting.value = true

  try {
    const role = statusTarget.value
    const result = await updateRole(role.id, {
      name: role.name,
      description: role.description,
      is_active: !role.is_active,
    })
    isStatusOpen.value = false
    message.success(result.message)
    await Promise.all([loadRoles(), loadStats()])
  } catch (error) {
    message.error(getApiErrorMessage(error))
  } finally {
    isStatusSubmitting.value = false
  }
}

function openDeleteModal(role: RoleItem) {
  deleteTarget.value = role
  isDeleteOpen.value = true
}

async function submitDeleteRole() {
  if (!deleteTarget.value || deleteTarget.value.is_system || isDeleteSubmitting.value) return
  if (!canDelete.value) {
    message.warning('当前账号没有删除角色权限')
    return
  }
  isDeleteSubmitting.value = true

  try {
    const result = await deleteRole(deleteTarget.value.id)
    isDeleteOpen.value = false
    message.success(result.message)
    await Promise.all([loadRoles(), loadStats()])
  } catch (error) {
    message.error(getApiErrorMessage(error))
  } finally {
    isDeleteSubmitting.value = false
  }
}

function getRoleActions(role: RoleItem) {
  const actions: Array<{ label: string; value: string; unavailable?: boolean }> = []
  if (canUpdate.value) {
    actions.push({ label: '编辑角色', value: 'edit' })
  }
  if (canAuthorizeRole(role)) {
    actions.push({ label: '配置权限', value: 'authorize' })
  }
  if (canUpdate.value) {
    actions.push({ label: role.is_active ? '停用角色' : '启用角色', value: 'toggle' })
  }
  if (canDelete.value) {
    const deleteBlocked = role.is_system || role.user_count > 0
    actions.push({
      label: '删除角色',
      value: deleteBlocked ? 'delete-blocked' : 'delete',
      unavailable: deleteBlocked,
    })
  }
  return actions
}

function handleRoleAction(action: string, role: RoleItem) {
  if (action === 'edit' && canUpdate.value) openEditModal(role)
  if (action === 'authorize' && canAuthorizeRole(role)) void authorizationDialog.value?.open(role)
  if (action === 'toggle' && canUpdate.value) openStatusModal(role)
  if (action === 'delete' && canDelete.value && !role.is_system && role.user_count === 0) openDeleteModal(role)
  if (action === 'delete-blocked' && canDelete.value) {
    message.warning(role.is_system ? '系统角色由系统维护，不能删除' : `当前角色已关联 ${role.user_count} 名用户，不能删除`)
  }
}

function formatDate(value: string) {
  return new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(new Date(value))
}

function getRoleCardStyle(role: RoleItem) {
  if (!role.is_active) {
    return {
      '--role-accent': 'var(--color-status-disabled)',
      '--role-soft': 'var(--color-status-disabled-background)',
    }
  }

  if (role.is_system) {
    return {
      '--role-accent': 'var(--color-info)',
      '--role-soft': 'var(--color-info-soft)',
    }
  }

  return {
    '--role-accent': 'var(--color-success)',
    '--role-soft': 'var(--color-success-soft)',
  }
}

onMounted(() => {
  loadRoles()
  loadStats()
})

onUnmounted(() => {
  if (searchTimer) clearTimeout(searchTimer)
  latestRequestId += 1
  latestStatsRequestId += 1
})
</script>

<template>
  <section class="role-page">
    <!-- ============ 统计、搜索和新建角色 ============ -->
    <header class="role-page-header">
      <AppStatGroup :items="statItems" aria-label="角色统计" :mobile-columns="3" />
      <div class="role-header-actions">
        <AppSearchInput v-model="searchKeyword" placeholder="搜索角色名称或编码" aria-label="搜索角色" />
        <AppButton v-if="canCreate" class="create-button" @click="openCreateModal">
          <template #icon><i class="bi bi-plus-lg" aria-hidden="true"></i></template>
          新建角色
        </AppButton>
      </div>
    </header>

    <!-- ============ 状态和视图切换 ============ -->
    <AppResponsiveFilterBar class="management-toolbar" :mobile-filters="false">
      <template #primary>
        <AppTabs :model-value="statusFilter" :options="statusTabs" aria-label="角色状态"
          @update:model-value="selectStatus($event as RoleStatusFilter)" />
      </template>
      <template #filters>
        <AppSelect :model-value="String(pageSize)" :options="pageSizeOptions" aria-label="每页显示数量"
          data-desktop-filter-only @update:model-value="changePageSize" />
      </template>
      <template #tools>
        <div class="toolbar-right">
          <AppRefreshButton label="刷新角色数据" :disabled="isLoading" :loading="isUpdating"
            @refresh="refreshData" />
          <AppViewSwitch v-model="viewMode" aria-label="角色显示方式" />
        </div>
      </template>
    </AppResponsiveFilterBar>

    <!-- ============ 稳定角色数据区 ============ -->
    <AppDataRegion class="role-content" :loading="isLoading" :updating="isUpdating"
      :error="roles.length ? '' : errorMessage" :empty="!roles.length" :content-key="`${contentVersion}-${viewMode}`"
      loading-title="正在加载角色" loading-description="正在获取最新角色信息。" error-title="角色列表加载失败"
      empty-title="没有符合条件的角色" empty-description="可以调整搜索内容或状态筛选。"
      empty-icon="bi bi-person-badge" aria-label="角色列表数据区" @retry="loadRoles">
        <div class="role-collection"
          :class="[`is-${viewMode}`, { 'has-row-actions': hasRowActions }]" :style="cardGridStyle">
          <article v-for="role in roles" :key="role.id" class="role-card"
            :class="{ [`app-data-${viewMode}`]: true, 'is-disabled': !role.is_active, 'is-system-role': role.is_system }"
            :style="getRoleCardStyle(role)" role="button" tabindex="0" :aria-label="`查看角色 ${role.name}`"
            @click="detailDialog?.open(role)" @keydown.enter.self="detailDialog?.open(role)">
            <div class="card-top">
              <span class="role-mark">{{ role.name.trim().slice(0, 1).toUpperCase() }}</span>
              <div class="role-identity">
                <h2>{{ role.name }}</h2><code>{{ role.code }}</code>
              </div>
            </div>
            <p class="role-description"><small class="list-field-label">角色说明</small><span>{{ role.description ||
                '暂未填写角色说明' }}</span></p>
            <div class="role-badges">
              <div><small class="list-field-label">角色类型</small>
                <AppStatusBadge :variant="role.is_system ? 'info' : 'neutral'">{{ role.is_system ? '系统角色' : '普通角色' }}
                </AppStatusBadge>
              </div>
              <div><small class="list-field-label">角色状态</small>
                <AppStatusBadge :variant="role.is_active ? 'success' : 'neutral'">{{ role.is_active ? '正常' : '已停用' }}
                </AppStatusBadge>
              </div>
            </div>
            <footer class="card-footer">
              <span class="role-footer-item"><small class="list-field-label">关联用户</small><span
                  class="role-footer-value"><i class="bi bi-people" aria-hidden="true"></i>{{ role.user_count }}
                  名用户</span></span>
              <span class="role-footer-item"><small class="list-field-label">最近更新</small><span
                  class="role-footer-value"><i class="bi bi-clock" aria-hidden="true"></i>{{ formatDate(role.updated_at)
                  }}</span></span>
            </footer>
            <AppSelect v-if="getRoleActions(role).length" class="role-actions" model-value="" variant="icon"
              aria-label="角色快捷操作" @click.stop :options="getRoleActions(role)"
              @update:model-value="handleRoleAction($event, role)">
              <template #trigger><i class="bi bi-three-dots" aria-hidden="true"></i></template>
            </AppSelect>
          </article>
        </div>
      <template #footer>
        <AppPagination :current-page="page" :total-pages="totalPages" :total-items="count" :page-size="loadedPageSize"
          item-label="个角色" :disabled="isLoading || isUpdating" :loading="isLoading" aria-label="角色列表分页"
          @change="changePage" />
      </template>
    </AppDataRegion>

    <RoleDetailDialog ref="detailDialog" />

    <!-- ============ 新建和编辑角色弹窗 ============ -->
    <AppModal :model-value="isFormOpen" :title="formMode === 'create' ? '新建角色' : '编辑角色'" size="medium"
      initial-focus="[data-modal-initial-focus]" :close-disabled="isFormSubmitting"
      @update:model-value="handleFormModelUpdate">
      <form ref="roleFormElement" class="app-entity-form" @submit.prevent="submitRoleForm">
        <AppFormField
          v-slot="{ invalid, describedBy }"
          control-id="role-name"
          label="角色名称"
          required
          :error="formErrors.name"
        >
          <input id="role-name" v-model="roleForm.name" class="app-field-control" type="text" maxlength="50"
            placeholder="例如：订单专员" :class="{ 'is-error': invalid }" :aria-invalid="invalid"
            :aria-describedby="describedBy" data-modal-initial-focus @input="clearRoleFieldError('name')" />
        </AppFormField>

        <AppFormField
          v-slot="{ invalid, describedBy }"
          control-id="role-code"
          label="角色编码"
          :required="formMode === 'create'"
          :error="formErrors.code"
          :helper="formMode === 'create' ? '只支持小写字母、数字和下划线，创建后不可修改。' : '角色编码参与权限识别，创建后不可修改。'"
        >
          <input id="role-code" v-model="roleForm.code" class="app-field-control" type="text" maxlength="50"
            placeholder="例如：order_specialist" :disabled="formMode === 'edit'" :class="{ 'is-error': invalid }"
            :aria-invalid="invalid" :aria-describedby="describedBy" @input="clearRoleFieldError('code')" />
        </AppFormField>

        <label><span>角色说明</span><textarea v-model="roleForm.description" rows="4"
            placeholder="说明职责范围及适用人员"></textarea></label>
        <div class="app-switch-row"><span><strong>{{ formMode === 'create' ? '立即启用' : '角色状态' }}</strong><small
              class="app-form-caption">{{ roleForm.isActive ? '当前角色可以正常分配和使用' : '停用后不能分配给新用户' }}</small></span><button
            type="button" role="switch" aria-label="立即启用" :aria-checked="roleForm.isActive" :class="{ 'is-on': roleForm.isActive }"
            @click="roleForm.isActive = !roleForm.isActive"><span></span></button></div>
      </form>
      <template #footer>
        <AppButton variant="secondary" :disabled="isFormSubmitting" @click="requestCloseForm">取消</AppButton>
        <AppButton :loading="isFormSubmitting" loading-text="正在保存" @click="submitRoleForm">
          {{ formMode === 'create' ? '创建角色' : '保存修改' }}
        </AppButton>
      </template>
    </AppModal>

    <AppConfirmModal v-model="isFormDiscardOpen" title="放弃角色修改" heading="确定关闭角色表单？"
      description="当前填写的内容还没有保存，关闭后本次修改将会丢失。" variant="danger"
      icon="bi bi-exclamation-circle" confirm-text="放弃修改" cancel-text="继续编辑"
      @confirm="discardFormChanges" />

    <!-- ============ 状态确认弹窗 ============ -->
    <AppConfirmModal v-if="statusTarget" v-model="isStatusOpen" :title="statusTarget.is_active ? '停用角色' : '启用角色'"
      :heading="statusTarget.is_active ? '确认停用这个角色？' : '确认启用这个角色？'" :subject="statusTarget.name"
      :description="`当前关联 ${statusTarget.user_count} 名用户。${statusTarget.is_active ? '停用后该角色不能继续分配给新用户。' : '启用后可以重新分配给用户。'}`"
      :variant="statusTarget.is_active ? 'danger' : 'success'"
      :icon="statusTarget.is_active ? 'bi bi-pause-circle' : 'bi bi-check-circle'"
      :confirm-text="statusTarget.is_active ? '确认停用' : '确认启用'" :loading="isStatusSubmitting"
      @confirm="submitStatusChange" />

    <!-- ============ 删除角色弹窗 ============ -->
    <AppConfirmModal v-if="deleteTarget" v-model="isDeleteOpen" title="删除角色" heading="确认删除这个角色？"
      :subject="deleteTarget.name"
      :description="deleteTarget.user_count > 0 ? `当前关联 ${deleteTarget.user_count} 名用户，请先为相关用户更换角色。` : '删除后角色资料和授权配置将被移除，此操作不可撤销。'"
      variant="danger" confirm-text="确认删除" loading-text="正在删除" :loading="isDeleteSubmitting"
      @confirm="submitDeleteRole" />

    <RoleAuthorizationDialog ref="authorizationDialog" :can-authorize-role="canAuthorizeRole" />
  </section>
</template>

<style scoped>
.role-page {
  display: flex;
  min-height: var(--admin-page-min-height);
  font-family: inherit;
  font-size: 15px;
  flex-direction: column
}

.role-page code {
  font-family: inherit
}

.role-page-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 26px;
  margin-bottom: 22px;
  padding-top: 6px
}

.management-toolbar {
  margin-bottom: var(--space-5);
}

.role-header-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 10px
}

.role-header-actions .create-button {
  flex: 0 0 auto;
  white-space: nowrap;
}

.toolbar-right {
  display: flex;
  align-items: center;
  gap: 7px
}

.role-content {
  min-height: 0;
  flex: 1 1 auto
}

.role-collection.is-grid {
  display: grid;
  grid-template-columns: repeat(var(--card-columns), minmax(0, 1fr));
  gap: 18px
}

.role-card {
  position: relative;
  min-width: 0;
  padding: var(--space-5);
  overflow: hidden;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-card);
  background: var(--color-surface);
  box-shadow: var(--shadow-card);
  transition: border-color 180ms ease-in-out, box-shadow 180ms ease-in-out
}

.role-card.is-disabled {
  opacity: .76
}

.card-top {
  display: grid;
  grid-template-columns: 54px minmax(0, 1fr);
  align-items: center;
  gap: var(--space-3);
  padding-right: calc(var(--control-height-default) + var(--space-2))
}

.role-mark {
  position: relative;
  display: grid;
  width: 54px;
  height: 54px;
  border-radius: 50%;
  color: var(--role-accent);
  background: var(--role-soft);
  font-size: 17px;
  font-weight: 800;
  place-items: center
}

.role-mark::after {
  position: absolute;
  right: -1px;
  bottom: -1px;
  width: 15px;
  height: 15px;
  border: 3px solid #fff;
  border-radius: 50%;
  background: #16a37b;
  box-shadow: 0 0 0 2px rgb(22 163 123 / 13%), 0 0 8px rgb(22 163 123 / 24%);
  content: ''
}

.role-identity {
  min-width: 0
}

.role-identity h2 {
  margin: 0;
  overflow: hidden;
  color: var(--color-heading);
  font-size: 17px;
  text-overflow: ellipsis;
  white-space: nowrap
}

.role-identity code {
  display: block;
  margin-top: 2px;
  overflow: hidden;
  color: #7b8798;
  font-size: 12px;
  text-overflow: ellipsis;
  white-space: nowrap
}

.role-description {
  display: -webkit-box;
  min-height: 42px;
  margin: 15px 0 0;
  overflow: hidden;
  color: #707c90;
  font-size: 13px;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2
}

.role-badges {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
  margin-top: 12px
}

.card-footer {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 12px;
  margin-top: 16px;
  padding-top: 14px;
  border-top: 1px solid #edf0f5;
  color: #7f899b;
  font-size: 12px
}

.card-footer>span:first-child {
  display: flex;
  align-items: center;
  gap: 5px;
  font-size: 12px
}

.card-footer>span:last-child {
  text-align: right
}

.card-footer small,
.card-footer strong {
  display: block
}

.card-footer>span:last-child small {
  color: #7b8698;
  font-size: 12px;
  line-height: 1.35
}

.card-footer>span:last-child strong {
  margin-top: 2px;
  color: #4d596c;
  font-size: 13px;
  line-height: 1.35
}

.card-footer strong {
  color: #59677b
}

.role-collection.is-list {
  display: grid;
  gap: 10px
}

.is-list .role-card {
  display: grid;
  grid-template-columns: minmax(230px, 1fr) minmax(240px, 1.4fr) auto minmax(150px, .6fr);
  align-items: center;
  gap: 20px;
  padding: 13px 16px
}

.is-list .card-top {
  display: grid;
  grid-template-columns: 46px minmax(0, 1fr) var(--control-height-default);
  grid-column: 1;
  grid-row: 1
}

.is-list .role-mark {
  width: 46px;
  height: 46px;
  border-radius: 14px
}

.is-list .card-top>.app-select {
  grid-column: 3;
  grid-row: 1
}

.is-list .role-description {
  grid-column: 2;
  grid-row: 1;
  min-height: 0;
  margin: 0;
  -webkit-line-clamp: 2
}

.is-list .role-badges {
  grid-column: 3;
  grid-row: 1;
  min-width: 150px;
  margin: 0
}

.is-list .card-footer {
  grid-column: 4;
  grid-row: 1;
  min-width: 150px;
  margin: 0;
  padding: 0;
  border: 0
}

.is-list .card-footer>span:last-child {
  min-width: 86px
}

.list-field-label {
  display: none
}

.role-badges>div {
  display: flex
}

.is-list .role-card {
  grid-template-columns: minmax(230px, 1fr) minmax(220px, 1.2fr) minmax(210px, .8fr) minmax(210px, .75fr)
}

.is-list .list-field-label {
  display: block;
  margin-bottom: 5px;
  color: #8b95a6;
  font-size: 11px;
  font-weight: 400
}

.is-list .role-description {
  display: block
}

.is-list .role-description>span {
  display: block;
  overflow: hidden;
  color: #4d596c;
  text-overflow: ellipsis;
  white-space: nowrap
}

.is-list .role-badges {
  display: grid;
  grid-template-columns: 1fr 1fr;
  min-width: 210px
}

.is-list .role-badges>div {
  display: block
}

.is-list .card-footer {
  min-width: 210px
}

.is-list .card-footer>span {
  display: block
}

.is-list .card-footer>span:last-child {
  text-align: left
}
.role-card {
  cursor: pointer
}

.role-card:focus-visible {
  outline: none;
  border-color: rgb(99 102 241 / 34%);
  box-shadow: 0 15px 36px rgb(99 102 241 / 13%), 0 0 0 3px rgb(99 102 241 / 8%)
}

@media(max-width:1300px) {
  .is-list .role-card {
    grid-template-columns: minmax(220px, 1fr) minmax(180px, 1fr) auto minmax(145px, .6fr)
  }
}

@media(max-width:1000px) {
  .role-page-header {
    align-items: stretch;
    flex-direction: column
  }

  .role-header-actions {
    justify-content: space-between
  }

  .toolbar-right {
    justify-content: space-between
  }

  .is-list .role-card {
    grid-template-columns: minmax(220px, 1fr) auto minmax(150px, .7fr)
  }

  .is-list .role-description {
    display: none
  }

  .is-list .role-badges {
    grid-column: 2
  }

  .is-list .card-footer {
    grid-column: 3
  }
}

@media(max-width:700px) {
  .role-page-header {
    gap: 14px;
    margin-bottom: 18px
  }

  .role-header-actions {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto
  }

  .toolbar-right {
    width: 100%
  }

  .role-collection.is-grid {
    gap: 11px
  }

  .role-card {
    padding: 17px
  }

  .role-description {
    min-height: 0
  }

  .role-collection.is-list {
    gap: 8px
  }

  .is-list .role-card {
    display: grid;
    grid-template-columns: 48px minmax(0, 1fr) var(--control-height-default);
    grid-template-rows: auto auto;
    gap: 3px 10px;
    padding: 12px 13px
  }

  .is-list .card-top {
    display: contents
  }

  .is-list .role-mark {
    grid-column: 1;
    grid-row: 1/span 2;
    width: 44px;
    height: 44px;
    border-radius: 13px
  }

  .is-list .role-identity {
    grid-column: 2;
    grid-row: 1
  }

  .is-list .role-identity h2 {
    font-size: 15px
  }

  .is-list .card-top>.app-select {
    grid-column: 3;
    grid-row: 1/span 2;
    align-self: center
  }

  .is-list .list-field-label {
    display: none
  }

  .is-list .role-description,
  .is-list .card-footer {
    display: none
  }

  .is-list .role-badges {
    grid-column: 2;
    grid-row: 2;
    min-width: 0;
    margin: 2px 0 0
  }
}

.role-card.is-disabled .role-mark::after {
  background: #9b7a84;
  box-shadow: 0 0 0 2px rgb(155 122 132 / 12%)
}

.role-actions {
  position: absolute;
  top: var(--space-5);
  right: var(--space-5)
}

.is-list .role-card {
  grid-template-columns: 60px minmax(160px, 1fr) minmax(180px, 1.15fr) 105px 100px 105px 125px var(--control-height-default);
  gap: 14px;
  padding: 13px 16px
}

.is-list .card-top {
  display: contents
}

.is-list .role-mark {
  grid-column: 1;
  grid-row: 1;
  width: 46px;
  height: 46px;
  border-radius: 50%
}

.is-list .role-identity {
  grid-column: 2;
  grid-row: 1
}

.is-list .role-description {
  grid-column: 3;
  grid-row: 1
}

.is-list .role-badges {
  display: contents
}

.is-list .role-badges>div {
  display: block
}

.is-list .role-badges>div:first-child {
  grid-column: 4;
  grid-row: 1
}

.is-list .role-badges>div:last-child {
  grid-column: 5;
  grid-row: 1
}

.is-list .card-footer {
  display: contents
}

.is-list .card-footer>span:first-child {
  display: block;
  grid-column: 6;
  grid-row: 1;
  min-width: 0
}

.is-list .card-footer>span:last-child {
  display: block;
  grid-column: 7;
  grid-row: 1;
  min-width: 0;
  text-align: left
}

.is-list .role-actions {
  position: static;
  grid-column: 8;
  grid-row: 1;
  align-self: center;
  justify-self: center
}

.is-list .list-field-label,
.is-list .card-footer small {
  display: block;
  margin: 0 0 4px;
  color: #7f8a9d;
  font-size: 12px;
  font-weight: 400;
  line-height: 1.25
}

.is-list .card-footer>span:last-child strong {
  margin-top: 0;
  font-size: 13px
}

@media(max-width:1300px) {
  .is-list .role-card {
    grid-template-columns: 60px minmax(150px, 1fr) 105px 100px 105px 125px var(--control-height-default)
  }

  .is-list .role-description {
    display: none
  }

  .is-list .role-badges>div:first-child {
    grid-column: 3
  }

  .is-list .role-badges>div:last-child {
    grid-column: 4
  }

  .is-list .card-footer>span:first-child {
    grid-column: 5
  }

  .is-list .card-footer>span:last-child {
    grid-column: 6
  }

  .is-list .role-actions {
    grid-column: 7
  }
}

@media(max-width:700px) {
  .toolbar-right {
    display: flex;
    justify-content: flex-end;
    gap: 7px
  }

  .toolbar-right :deep(.app-refresh-button) {
    flex: 0 0 auto
  }

  .is-list .role-card {
    grid-template-columns: 48px minmax(0, 1fr) var(--control-height-default);
    grid-template-rows: auto auto;
    gap: 3px 11px;
    padding: 12px 13px
  }

  .is-list .role-mark {
    grid-column: 1;
    grid-row: 1/span 2;
    width: 44px;
    height: 44px
  }

  .is-list .role-identity {
    grid-column: 2;
    grid-row: 1
  }

  .is-list .role-identity h2 {
    font-size: 15px
  }

  .is-list .role-identity code {
    margin-top: 1px;
    font-size: 12px
  }

  .is-list .role-badges {
    display: flex;
    grid-column: 2;
    grid-row: 2;
    gap: 6px;
    margin: 2px 0 0
  }

  .is-list .role-badges>div {
    display: block
  }

  .is-list .role-description,
  .is-list .card-footer {
    display: none
  }

  .is-list .role-actions {
    position: static;
    grid-column: 3;
    grid-row: 1/span 2;
    align-self: center;
    justify-self: center
  }

  .is-list .list-field-label {
    display: none
  }
}

/* ============ 全站统一列表字段 ============ */
.is-list .role-card {
  gap: var(--list-field-gap)
}

.is-list .list-field-label,
.is-list .card-footer small {
  color: var(--list-label-color);
  font-size: var(--list-label-size)
}

.is-list .role-description>span,
.is-list .card-footer strong {
  font-size: var(--list-value-size)
}

.role-mark::after {
  background: var(--color-status-success);
  box-shadow: 0 0 0 2px rgb(22 163 74 / 12%), 0 0 8px rgb(22 163 74 / 18%)
}

.role-card.is-disabled .role-mark::after {
  background: var(--color-status-disabled);
  box-shadow: 0 0 0 2px rgb(100 116 139 / 12%)
}

/* ============ 角色卡片和列表统一规范 ============ */
.role-card,
.is-list .role-card {
  transform: none
}

.card-footer {
  align-items: center;
  color: #7f899b;
  font-family: var(--font-family-base);
  font-size: 12px;
  font-weight: 500
}

.role-collection.is-grid .card-footer .list-field-label {
  display: none
}

.card-footer .role-footer-item {
  display: block;
  min-width: 0
}

.card-footer .role-footer-item:last-child {
  text-align: right
}

.role-footer-value {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: #7f899b;
  font-size: 12px;
  font-weight: 500;
  line-height: 1.5;
  white-space: nowrap
}

.role-footer-value i {
  color: #8b96a8;
  font-size: 12px
}

.is-list .card-footer .role-footer-item:last-child {
  text-align: left
}

.role-collection.is-list .card-footer .list-field-label {
  display: block
}

.is-list .role-footer-value {
  color: #4d596c;
  font-size: var(--list-value-size);
  font-weight: 500
}

@media (min-width:1301px) {
  .is-list .role-card {
    grid-template-columns: 60px repeat(6, minmax(0, 1fr)) var(--control-height-default)
  }
}

@media (min-width:701px) and (max-width:1300px) {
  .is-list .role-card {
    grid-template-columns: 60px repeat(5, minmax(0, 1fr)) var(--control-height-default)
  }
}

@media (max-width:700px) {
  .is-list .role-card {
    box-shadow: var(--shadow-card)
  }
}

/* ============ 手机端角色信息收紧 ============ */
@media (max-width:700px) {
  .is-list .role-card {
    grid-template-rows: min-content min-content;
    row-gap: 2px;
    align-items: start;
  }

  .is-list .role-mark {
    align-self: center;
  }

  .is-list .role-identity {
    align-self: end;
    line-height: 1.2;
  }

  .is-list .role-identity h2 {
    line-height: 1.25;
  }

  .is-list .role-identity code {
    margin-top: 2px;
    line-height: 1.25;
  }

  .is-list .role-badges {
    align-self: start;
    gap: 5px;
    margin-top: 1px;
  }

  .is-list .role-actions {
    align-self: center;
  }
}

/* ============ 本阶段统一角色管理视觉规范 ============ */
.role-page {
  font-size: var(--font-size-body);
}

.role-page-header {
  gap: var(--space-6);
  margin-bottom: var(--space-5);
  padding-top: 0;
}

.role-header-actions {
  gap: var(--space-3);
}

.toolbar-right {
  gap: var(--space-2);
}

.role-collection.is-grid {
  gap: var(--space-4);
}

.role-identity h2,
.is-list .role-identity h2 {
  font-size: var(--font-size-body);
  font-weight: 600;
}

.role-identity code,
.is-list .role-identity code {
  font-size: var(--font-size-caption);
}

.role-description {
  margin-top: var(--space-4);
  font-size: var(--font-size-secondary);
}

.role-badges {
  gap: var(--space-2);
  margin-top: var(--space-3);
}

.role-collection.is-list {
  gap: var(--space-3);
}

.is-list .role-card {
  gap: var(--space-4);
  padding: var(--space-3) var(--space-4);
}

.is-list .list-field-label,
.is-list .card-footer small {
  font-size: var(--font-size-caption);
}

@media (max-width: 700px) {
  .role-actions {
    top: var(--space-4);
    right: var(--space-4);
  }

  .is-list .role-card {
    gap: var(--space-1) var(--space-3);
    padding: var(--space-3);
    border-radius: var(--radius-card);
  }

  .is-list .role-badges {
    gap: var(--space-2);
  }

}
.role-collection.is-grid:not(.has-row-actions) .card-top {
  padding-right: 0;
}

.role-collection.is-grid:not(.has-row-actions) .role-badges > div:last-child {
  margin-left: auto;
}

@media (min-width: 1301px) {
  .role-collection.is-list:not(.has-row-actions) .role-card {
    grid-template-columns: 60px repeat(6, minmax(0, 1fr));
  }
}

@media (min-width: 701px) and (max-width: 1300px) {
  .role-collection.is-list:not(.has-row-actions) .role-card {
    grid-template-columns: 60px repeat(5, minmax(0, 1fr));
  }
}

@media (max-width: 700px) {
  .role-collection.is-list:not(.has-row-actions) .role-card {
    grid-template-columns: 48px minmax(0, 1fr);
  }

  .role-collection.is-list:not(.has-row-actions) .role-badges {
    justify-self: end;
    justify-content: flex-end;
  }
}
</style>
