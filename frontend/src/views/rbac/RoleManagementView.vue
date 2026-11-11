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
import AppModal from '@/components/common/AppModal.vue'
import AppConfirmModal from '@/components/common/AppConfirmModal.vue'
import AppRefreshButton from '@/components/common/AppRefreshButton.vue'
import AppSelect from '@/components/common/AppSelect.vue'
import AppStatCard from '@/components/common/AppStatCard.vue'
import AppStatusBadge from '@/components/common/AppStatusBadge.vue'
import AppTabs from '@/components/common/AppTabs.vue'
import { useMessage } from '@/composables/useMessage'
import { useFormModalGuard } from '@/composables/useFormModalGuard'
import { useStoredViewMode } from '@/composables/useStoredViewMode'
import {
  createRole,
  deleteRole,
  getRoleAuthorization,
  getRoleList,
  updateRole,
  updateRoleAuthorization,
} from '@/modules/rbac/api'
import type {
  PageNode,
  PermissionItem,
  RoleItem,
} from '@/modules/rbac/types'
import { usePermissionStore } from '@/stores/permission'

type RoleStatusFilter = 'all' | 'active' | 'disabled'
type RoleFormMode = 'create' | 'edit'

interface FlatPage extends PageNode {
  depth: number
}

const roles = ref<RoleItem[]>([])
const isLoading = ref(false)
const isUpdating = ref(false)
const hasLoaded = ref(false)
const errorMessage = ref('')
const searchKeyword = ref('')
const statusFilter = ref<RoleStatusFilter>('all')
const page = ref(1)
const pageSize = ref(12)
const count = ref(0)
const totalPages = ref(1)
const contentVersion = ref(0)
const viewMode = useStoredViewMode('estrella.role-management.view-mode')
const stats = reactive({ total: 0, active: 0, disabled: 0 })

const message = useMessage()
const permissionStore = usePermissionStore()

let searchTimer: ReturnType<typeof setTimeout> | null = null
let latestRequestId = 0

const pageDescription = computed(() => {
  if (!count.value) return '共 0 个角色'
  const start = (page.value - 1) * pageSize.value + 1
  const end = Math.min(page.value * pageSize.value, count.value)
  return `显示 ${start}-${end}，共 ${count.value} 个角色`
})

const pageSizeOptions = [
  { label: '每页 8 条', value: '8' },
  { label: '每页 12 条', value: '12' },
  { label: '每页 20 条', value: '20' },
]

const statusTabs: Array<{ label: string; value: RoleStatusFilter }> = [
  { label: '全部角色', value: 'all' },
  { label: '正常', value: 'active' },
  { label: '已停用', value: 'disabled' },
]

const canCreate = computed(() => permissionStore.hasPermission('roles.create'))
const canUpdate = computed(() => permissionStore.hasPermission('roles.update'))
const canAuthorize = computed(() => permissionStore.hasPermission('roles.authorize'))
const canDelete = computed(() => permissionStore.hasPermission('roles.delete'))

function canAuthorizeRole(role: RoleItem) {
  return canAuthorize.value && (
    permissionStore.isRoot || permissionStore.roleId !== role.id
  )
}

// ============ 获取角色列表和统计 ============
async function loadStats() {
  try {
    const [all, active, disabled] = await Promise.all([
      getRoleList({ page: 1, page_size: 1 }),
      getRoleList({ is_active: true, page: 1, page_size: 1 }),
      getRoleList({ is_active: false, page: 1, page_size: 1 }),
    ])
    stats.total = all.data.count
    stats.active = active.data.count
    stats.disabled = disabled.data.count
  } catch {
    // 统计失败不影响角色列表继续使用。
  }
}

async function loadRoles() {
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
    if (!firstLoad) contentVersion.value += 1
  } catch (error) {
    if (requestId !== latestRequestId) return
    roles.value = []
    errorMessage.value = getApiErrorMessage(error)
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

function changePageSize(value: string) {
  pageSize.value = Number(value)
  page.value = 1
  loadRoles()
}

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
  searchTimer = setTimeout(() => {
    page.value = 1
    loadRoles()
  }, 150)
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
  if (!validateRoleForm() || isFormSubmitting.value) {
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
const detailTarget = ref<RoleItem | null>(null)
const isDetailOpen = ref(false)
const statusTarget = ref<RoleItem | null>(null)
const isStatusOpen = ref(false)
const isStatusSubmitting = ref(false)
const deleteTarget = ref<RoleItem | null>(null)
const isDeleteOpen = ref(false)
const isDeleteSubmitting = ref(false)

function openDetailModal(role: RoleItem) {
  detailTarget.value = role
  isDetailOpen.value = true
}

function openStatusModal(role: RoleItem) {
  statusTarget.value = role
  isStatusOpen.value = true
}

async function submitStatusChange() {
  if (!statusTarget.value || isStatusSubmitting.value) return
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
  const actions: Array<{ label: string; value: string; disabled?: boolean }> = []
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
    actions.push({
      label: role.is_system ? '系统角色不可删除' : '删除角色',
      value: 'delete',
      disabled: role.is_system,
    })
  }
  return actions
}

function handleRoleAction(action: string, role: RoleItem) {
  if (action === 'edit' && canUpdate.value) openEditModal(role)
  if (action === 'authorize' && canAuthorizeRole(role)) openAuthorizationModal(role)
  if (action === 'toggle' && canUpdate.value) openStatusModal(role)
  if (action === 'delete' && canDelete.value && !role.is_system) openDeleteModal(role)
}

// ============ 角色授权 ============
const isAuthorizationOpen = ref(false)
const isAuthorizationDiscardOpen = ref(false)
const authorizationTarget = ref<RoleItem | null>(null)
const authorizationPages = ref<PageNode[]>([])
const authorizationPermissions = ref<PermissionItem[]>([])
const selectedPageIds = ref(new Set<number>())
const selectedPermissionIds = ref(new Set<number>())
const initialPageIds = ref<number[]>([])
const initialPermissionIds = ref<number[]>([])
const activePageId = ref<number | null>(null)
const isAuthorizationLoading = ref(false)
const isAuthorizationSaving = ref(false)
const authorizationError = ref('')
const pageSearchKeyword = ref('')
const collapsedAuthorizationDirectoryIds = ref(new Set<number>())

function flattenPages(nodes: PageNode[], depth = 0): FlatPage[] {
  return nodes.flatMap((node) => [
    { ...node, depth },
    ...flattenPages(node.children, depth + 1),
  ])
}

const flatPages = computed(() => flattenPages(authorizationPages.value))
const filteredFlatPages = computed(() => {
  const keyword = pageSearchKeyword.value.trim().toLowerCase()
  if (keyword) {
    return flatPages.value.filter((pageItem) => (
      pageItem.name.toLowerCase().includes(keyword) || pageItem.code.toLowerCase().includes(keyword)
    ))
  }

  return flatPages.value.filter((pageItem) => {
    let parentId = pageItem.parent_id

    while (parentId) {
      if (collapsedAuthorizationDirectoryIds.value.has(parentId)) return false
      parentId = flatPages.value.find((item) => item.id === parentId)?.parent_id ?? null
    }

    return true
  })
})
const hasBackendPermissions = computed(() => (
  authorizationPermissions.value.some((permission) => permission.page_id === null)
))
const currentPage = computed(() => (
  flatPages.value.find((item) => item.id === activePageId.value) || null
))
const currentPermissions = computed(() => (
  authorizationPermissions.value.filter((permission) => (
    permission.page_id === activePageId.value && permission.is_active
  ))
))
const areAllCurrentPermissionsSelected = computed(() => (
  currentPermissions.value.length > 0 && currentPermissions.value.every((permission) => (
    selectedPermissionIds.value.has(permission.id)
  ))
))
const permissionGroupNames: Record<string, string> = {
  pages: '页面管理',
  permissions: '操作权限',
  roles: '角色管理',
  users: '用户管理',
}
const permissionGroups = computed(() => {
  const groups = new Map<string, PermissionItem[]>()
  currentPermissions.value.forEach((permission) => {
    const groupCode = permission.code.split('.')[0] || 'other'
    const permissions = groups.get(groupCode) || []
    permissions.push(permission)
    groups.set(groupCode, permissions)
  })
  return [...groups.entries()].map(([code, permissions]) => ({
    code,
    name: permissionGroupNames[code] || currentPage.value?.name || '其他权限',
    permissions,
  }))
})
const isCurrentPageSelected = computed(() => (
  activePageId.value !== null && selectedPageIds.value.has(activePageId.value)
))
const selectedPermissionCountByPage = (pageId: number) => (
  authorizationPermissions.value.filter((permission) => (
    permission.page_id === pageId && selectedPermissionIds.value.has(permission.id)
  )).length
)
const permissionCountByPage = (pageId: number) => (
  authorizationPermissions.value.filter((permission) => (
    permission.page_id === pageId && permission.is_active
  )).length
)
const isAuthorizationDirty = computed(() => {
  const pages = [...selectedPageIds.value].sort((a, b) => a - b)
  const permissions = [...selectedPermissionIds.value].sort((a, b) => a - b)
  return pages.join(',') !== [...initialPageIds.value].sort((a, b) => a - b).join(',') ||
    permissions.join(',') !== [...initialPermissionIds.value].sort((a, b) => a - b).join(',')
})

// ============ 关闭授权弹窗前先检查有没有未保存的修改 ============
function requestCloseAuthorization() {
  if (isAuthorizationSaving.value) return

  if (isAuthorizationDirty.value) {
    isAuthorizationDiscardOpen.value = true
    return
  }

  isAuthorizationOpen.value = false
}

function handleAuthorizationModelUpdate(value: boolean) {
  if (value) {
    isAuthorizationOpen.value = true
    return
  }

  requestCloseAuthorization()
}

function discardAuthorizationChanges() {
  isAuthorizationDiscardOpen.value = false
  isAuthorizationOpen.value = false
}

function getAncestorIds(pageId: number) {
  const ids: number[] = []
  let pageItem = flatPages.value.find((item) => item.id === pageId)
  while (pageItem?.parent_id) {
    ids.push(pageItem.parent_id)
    pageItem = flatPages.value.find((item) => item.id === pageItem?.parent_id)
  }
  return ids
}

function getDescendantIds(pageId: number) {
  const ids: number[] = []
  const walk = (parentId: number) => {
    flatPages.value.filter((item) => item.parent_id === parentId).forEach((item) => {
      ids.push(item.id)
      walk(item.id)
    })
  }
  walk(pageId)
  return ids
}

// ============ 普通页面必须带有查看权限 ============
function isViewPermission(permission: PermissionItem) {
  return permission.page_id !== null && permission.code.endsWith('.view')
}

function getPageViewPermission(pageId: number) {
  return authorizationPermissions.value.find((permission) => (
    permission.page_id === pageId && permission.is_active && isViewPermission(permission)
  ))
}

function isRequiredViewPermission(permission: PermissionItem) {
  return isViewPermission(permission)
    && permission.page_id !== null
    && selectedPageIds.value.has(permission.page_id)
    && selectedPermissionIds.value.has(permission.id)
}

function selectPageWithViewPermission(
  pageId: number,
  pages: Set<number>,
  permissions: Set<number>,
  showWarning = true,
) {
  const pageItem = flatPages.value.find((item) => item.id === pageId)
  if (!pageItem || pageItem.page_type !== 'page' || !pageItem.is_active) return false

  const viewPermission = getPageViewPermission(pageId)
  if (!viewPermission) {
    if (showWarning) message.warning(`当前没有“${pageItem.name}”的查看权限，不能开放该页面。`)
    return false
  }

  pages.add(pageId)
  getAncestorIds(pageId).forEach((id) => pages.add(id))
  permissions.add(viewPermission.id)
  return true
}

// ============ 目录权限跟随子页面自动整理 ============
function normalizeSelectedPages(pageIds: Set<number>) {
  const normalized = new Set(pageIds)

  // 普通页面被选中时，补齐它上面的目录。
  flatPages.value.forEach((pageItem) => {
    if (pageItem.page_type === 'page' && normalized.has(pageItem.id)) {
      getAncestorIds(pageItem.id).forEach((id) => normalized.add(id))
    }
  })

  // 目录下面没有任何已选普通页面时，自动取消这个目录。
  flatPages.value
    .filter((pageItem) => pageItem.page_type === 'directory')
    .sort((a, b) => b.depth - a.depth)
    .forEach((directory) => {
      const hasSelectedChildPage = getDescendantIds(directory.id).some((id) => {
        const child = flatPages.value.find((item) => item.id === id)
        return child?.page_type === 'page' && normalized.has(id)
      })

      if (!hasSelectedChildPage) normalized.delete(directory.id)
    })

  return normalized
}

function toggleAuthorizationDirectory(pageId: number) {
  const next = new Set(collapsedAuthorizationDirectoryIds.value)
  if (next.has(pageId)) next.delete(pageId)
  else next.add(pageId)
  collapsedAuthorizationDirectoryIds.value = next
}

function togglePage(pageId: number) {
  const next = new Set(selectedPageIds.value)
  const permissions = new Set(selectedPermissionIds.value)
  const targetPage = flatPages.value.find((item) => item.id === pageId)
  if (next.has(pageId)) {
    const removedIds = [pageId, ...getDescendantIds(pageId)]
    removedIds.forEach((id) => next.delete(id))
    authorizationPermissions.value.forEach((permission) => {
      if (permission.page_id !== null && removedIds.includes(permission.page_id)) {
        permissions.delete(permission.id)
      }
    })
  } else {
    if (targetPage?.page_type === 'directory') {
      let hasUnavailablePage = false
      getDescendantIds(pageId).forEach((id) => {
        const child = flatPages.value.find((item) => item.id === id)
        if (child?.page_type === 'page' && child.is_active) {
          if (!selectPageWithViewPermission(id, next, permissions, false)) hasUnavailablePage = true
        }
      })
      if (hasUnavailablePage) message.warning('部分页面缺少可分配的查看权限，已自动跳过。')
    } else {
      if (!selectPageWithViewPermission(pageId, next, permissions)) return
    }
  }
  selectedPageIds.value = normalizeSelectedPages(next)
  selectedPermissionIds.value = permissions
}

function togglePermission(permission: PermissionItem) {
  const next = new Set(selectedPermissionIds.value)
  if (next.has(permission.id)) {
    if (isRequiredViewPermission(permission)) {
      message.warning('页面保持允许访问时，不能取消它的查看权限。')
      return
    }
    next.delete(permission.id)
  }
  else {
    if (permission.page_id !== null) {
      const pages = new Set(selectedPageIds.value)
      if (!selectPageWithViewPermission(permission.page_id, pages, next)) return
      selectedPageIds.value = pages
    }
    next.add(permission.id)
  }
  selectedPermissionIds.value = next
}

function selectAllCurrentPermissions() {
  const next = new Set(selectedPermissionIds.value)
  if (activePageId.value !== null) {
    const pages = new Set(selectedPageIds.value)
    if (!selectPageWithViewPermission(activePageId.value, pages, next)) return
    selectedPageIds.value = pages
  }
  currentPermissions.value.forEach((permission) => next.add(permission.id))
  selectedPermissionIds.value = next
}

function clearCurrentPermissions() {
  const next = new Set(selectedPermissionIds.value)
  currentPermissions.value.forEach((permission) => {
    if (!isRequiredViewPermission(permission)) next.delete(permission.id)
  })
  selectedPermissionIds.value = next
}

function toggleAllCurrentPermissions() {
  if (areAllCurrentPermissionsSelected.value) {
    clearCurrentPermissions()
    return
  }

  selectAllCurrentPermissions()
}

function selectPermissionGroup(permissions: PermissionItem[]) {
  const next = new Set(selectedPermissionIds.value)
  if (activePageId.value !== null) {
    const pages = new Set(selectedPageIds.value)
    if (!selectPageWithViewPermission(activePageId.value, pages, next)) return
    selectedPageIds.value = pages
  }
  permissions.forEach((permission) => next.add(permission.id))
  selectedPermissionIds.value = next
}

function clearPermissionGroup(permissions: PermissionItem[]) {
  const next = new Set(selectedPermissionIds.value)
  permissions.forEach((permission) => {
    if (!isRequiredViewPermission(permission)) next.delete(permission.id)
  })
  selectedPermissionIds.value = next
}

async function openAuthorizationModal(role: RoleItem) {
  if (!canAuthorizeRole(role)) {
    message.warning('不能修改自己当前角色的权限。')
    return
  }

  authorizationTarget.value = role
  authorizationError.value = ''
  pageSearchKeyword.value = ''
  collapsedAuthorizationDirectoryIds.value = new Set()
  isAuthorizationOpen.value = true
  isAuthorizationLoading.value = true

  try {
    const result = await getRoleAuthorization(role.id)
    authorizationPages.value = result.data.available_pages
    authorizationPermissions.value = result.data.available_permissions
    const normalizedPageIds = normalizeSelectedPages(new Set(result.data.page_ids))
    initialPageIds.value = [...normalizedPageIds]
    initialPermissionIds.value = result.data.permission_ids
    const nextPages = new Set(initialPageIds.value)
    const nextPermissions = new Set(initialPermissionIds.value)
    flatPages.value.forEach((pageItem) => {
      if (pageItem.page_type !== 'page' || !nextPages.has(pageItem.id)) return
      const viewPermission = getPageViewPermission(pageItem.id)
      if (viewPermission) nextPermissions.add(viewPermission.id)
      else nextPages.delete(pageItem.id)
    })
    selectedPageIds.value = normalizeSelectedPages(nextPages)
    selectedPermissionIds.value = nextPermissions
    const firstPageWithPermissions = flattenPages(result.data.available_pages).find((pageItem) => (
      result.data.available_permissions.some((permission) => permission.page_id === pageItem.id)
    ))
    activePageId.value = firstPageWithPermissions?.id ?? null
  } catch (error) {
    authorizationError.value = getApiErrorMessage(error)
    message.error(authorizationError.value)
  } finally {
    isAuthorizationLoading.value = false
  }
}

async function saveAuthorization() {
  if (!authorizationTarget.value || isAuthorizationSaving.value) return
  isAuthorizationSaving.value = true

  try {
    const result = await updateRoleAuthorization(authorizationTarget.value.id, {
      page_ids: [...selectedPageIds.value],
      permission_ids: [...selectedPermissionIds.value],
    })
    initialPageIds.value = result.data.page_ids
    initialPermissionIds.value = result.data.permission_ids
    if (authorizationTarget.value.id === permissionStore.roleId) {
      await permissionStore.loadAccess({ force: true })
    }
    isAuthorizationOpen.value = false
    message.success(result.message)
  } catch (error) {
    authorizationError.value = getApiErrorMessage(error)
    message.error(authorizationError.value)
  } finally {
    isAuthorizationSaving.value = false
  }
}

function formatDate(value: string) {
  return new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(new Date(value))
}

function formatDateTime(value: string) {
  return new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(new Date(value))
}

function getRoleCardStyle(role: RoleItem) {
  if (!role.is_active) {
    return {
      '--role-accent': '#b46a79',
      '--role-soft': '#fbeef1',
    }
  }

  if (role.is_system) {
    return {
      '--role-accent': '#6366f1',
      '--role-soft': '#eeeeff',
    }
  }

  return {
    '--role-accent': '#168667',
    '--role-soft': '#eaf8f3',
  }
}

onMounted(() => {
  loadRoles()
  loadStats()
})

onUnmounted(() => {
  if (searchTimer) clearTimeout(searchTimer)
})
</script>

<template>
  <section class="role-page">
    <!-- ============ 统计、搜索和新建角色 ============ -->
    <header class="role-page-header">
      <div class="role-stats">
        <AppStatCard label="角色总数" :value="stats.total" icon="bi bi-person-badge" />
        <AppStatCard label="正常角色" :value="stats.active" icon="bi bi-check-circle" variant="success" />
        <AppStatCard label="已停用" :value="stats.disabled" icon="bi bi-pause-circle" variant="neutral" />
      </div>
      <div class="role-header-actions">
        <label class="role-search">
          <i class="bi bi-search" aria-hidden="true"></i>
          <input v-model="searchKeyword" type="search" placeholder="搜索角色名称或编码" />
          <button v-if="searchKeyword" type="button" aria-label="清空搜索" @click="searchKeyword = ''"><i
              class="bi bi-x-lg"></i></button>
        </label>
        <button v-if="canCreate" class="primary-button" type="button" @click="openCreateModal">
          <i class="bi bi-plus-lg" aria-hidden="true"></i>新建角色
        </button>
      </div>
    </header>

    <!-- ============ 状态和视图切换 ============ -->
    <div class="role-toolbar">
      <AppTabs :model-value="statusFilter" :options="statusTabs" aria-label="角色状态"
        @update:model-value="selectStatus($event as RoleStatusFilter)" />
      <div class="toolbar-right">
        <AppSelect :model-value="String(pageSize)" :options="pageSizeOptions" aria-label="每页显示数量"
          @update:model-value="changePageSize" />
        <AppRefreshButton label="刷新角色数据" :disabled="isLoading" :loading="isUpdating"
          @refresh="refreshData" />
        <div class="view-switch" aria-label="角色显示方式">
          <button type="button" aria-label="卡片视图" :class="{ 'is-active': viewMode === 'grid' }"
            @click="viewMode = 'grid'"><i class="bi bi-grid"></i></button>
          <button type="button" aria-label="列表视图" :class="{ 'is-active': viewMode === 'list' }"
            @click="viewMode = 'list'"><i class="bi bi-list-ul"></i></button>
        </div>
      </div>
    </div>

    <!-- ============ 角色卡片 ============ -->
    <Transition name="app-fade-slide" mode="out-in">
      <div :key="`${contentVersion}-${viewMode}`" class="role-content">
        <div v-if="!isLoading && !errorMessage && roles.length" class="role-collection" :class="`is-${viewMode}`">
          <article v-for="role in roles" :key="role.id" class="role-card"
            :class="{ 'is-disabled': !role.is_active, 'is-system-role': role.is_system }"
            :style="getRoleCardStyle(role)" role="button" tabindex="0" :aria-label="`查看角色 ${role.name}`"
            @click="openDetailModal(role)" @keydown.enter.self="openDetailModal(role)">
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

        <div v-else class="role-state">
          <template v-if="isLoading"><i
              class="bi bi-arrow-repeat loading-icon"></i><strong>正在加载角色</strong><span>正在获取最新角色信息。</span></template>
          <template v-else-if="errorMessage"><i
              class="bi bi-exclamation-circle is-error"></i><strong>角色列表加载失败</strong><span>{{ errorMessage
              }}</span><button type="button" @click="loadRoles">重新加载</button></template>
          <template v-else><i
              class="bi bi-person-badge"></i><strong>没有符合条件的角色</strong><span>可以调整搜索内容或状态筛选。</span></template>
        </div>
      </div>
    </Transition>

    <!-- ============ 分页 ============ -->
    <footer class="pagination-bar">
      <span>{{ pageDescription }}</span>
      <div><button type="button" :disabled="page <= 1" @click="changePage(page - 1)"><i
            class="bi bi-chevron-left"></i></button><strong>{{ page }} / {{ totalPages }}</strong><button type="button"
          :disabled="page >= totalPages" @click="changePage(page + 1)"><i class="bi bi-chevron-right"></i></button>
      </div>
    </footer>

    <!-- ============ 查看角色详情 ============ -->
    <AppModal v-model="isDetailOpen" title="角色详情" size="medium">
      <div v-if="detailTarget" class="role-detail">
        <header>
          <span>{{ detailTarget.name.trim().slice(0, 1).toUpperCase() }}</span>
          <div>
            <h3>{{ detailTarget.name }}</h3>
            <code>{{ detailTarget.code }}</code>
          </div>
        </header>

        <section class="role-detail-description">
          <small>角色说明</small>
          <p>{{ detailTarget.description || '暂未填写角色说明' }}</p>
        </section>

        <section class="role-detail-fields">
          <div><small>角色类型</small><strong>{{ detailTarget.is_system ? '系统角色' : '普通角色' }}</strong></div>
          <div><small>关联用户</small><strong>{{ detailTarget.user_count }} 名用户</strong></div>
          <div><small>创建时间</small><strong>{{ formatDateTime(detailTarget.created_at) }}</strong></div>
          <div><small>最近更新</small><strong>{{ formatDateTime(detailTarget.updated_at) }}</strong></div>
        </section>
      </div>
      <template #footer>
        <button class="secondary-button" type="button" @click="isDetailOpen = false">关闭</button>
      </template>
    </AppModal>

    <!-- ============ 新建和编辑角色弹窗 ============ -->
    <AppModal :model-value="isFormOpen" :title="formMode === 'create' ? '新建角色' : '编辑角色'" size="medium"
      initial-focus="[data-modal-initial-focus]" :close-disabled="isFormSubmitting"
      @update:model-value="handleFormModelUpdate">
      <form ref="roleFormElement" class="app-entity-form" @submit.prevent="submitRoleForm">
        <label class="app-form-field"><span>角色名称 <em>*</em></span><small v-if="formErrors.name"
            class="app-field-error-inline"><i class="bi bi-exclamation-circle" aria-hidden="true"></i>{{ formErrors.name
            }}</small><input v-model="roleForm.name" class="app-field-control" type="text" maxlength="50"
            placeholder="例如：订单专员" :class="{ 'is-error': formErrors.name }" :aria-invalid="Boolean(formErrors.name)"
            data-modal-initial-focus @input="clearRoleFieldError('name')" /></label>
        <label class="app-form-field"><span>角色编码 <em v-if="formMode === 'create'">*</em></span><small
            v-if="formErrors.code" class="app-field-error-inline"><i class="bi bi-exclamation-circle"
              aria-hidden="true"></i>{{ formErrors.code
            }}</small><input v-model="roleForm.code" class="app-field-control" type="text" maxlength="50"
            placeholder="例如：order_specialist" :disabled="formMode === 'edit'" :class="{ 'is-error': formErrors.code }"
            :aria-invalid="Boolean(formErrors.code)" @input="clearRoleFieldError('code')" /><small
            class="app-field-helper">{{ formMode === 'create' ? '只支持小写字母、数字和下划线，创建后不可修改。' : '角色编码参与权限识别，创建后不可修改。'
            }}</small></label>
        <label><span>角色说明</span><textarea v-model="roleForm.description" rows="4"
            placeholder="说明职责范围及适用人员"></textarea></label>
        <div class="app-switch-row"><span><strong>{{ formMode === 'create' ? '立即启用' : '角色状态' }}</strong><small
              class="app-form-caption">{{ roleForm.isActive ? '当前角色可以正常分配和使用' : '停用后不能分配给新用户' }}</small></span><button
            type="button" role="switch" :aria-checked="roleForm.isActive" :class="{ 'is-on': roleForm.isActive }"
            @click="roleForm.isActive = !roleForm.isActive"><span></span></button></div>
      </form>
      <template #footer><button class="secondary-button" type="button" :disabled="isFormSubmitting"
          @click="requestCloseForm">取消</button><button class="primary-button" type="button"
          :disabled="isFormSubmitting" @click="submitRoleForm"><i v-if="isFormSubmitting"
            class="bi bi-arrow-repeat loading-icon"></i>{{ isFormSubmitting ? '正在保存' : formMode === 'create' ? '创建角色' :
          '保存修改' }}</button></template>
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

    <!-- ============ 角色授权弹窗 ============ -->
    <AppModal :model-value="isAuthorizationOpen" title="角色授权" size="wide" :body-scroll="false"
      @update:model-value="handleAuthorizationModelUpdate">
      <template #header>
        <div v-if="authorizationTarget" class="authorization-title"><span>{{ authorizationTarget.name.trim().slice(0,
          1).toUpperCase() }}</span>
          <div>
            <h2>角色授权</h2>
            <p>{{ authorizationTarget.name }} · {{ authorizationTarget.code }}</p>
          </div>
        </div>
      </template>
      <div v-if="authorizationTarget" class="authorization">
        <header class="authorization-summary"><span><strong>为“{{ authorizationTarget.name }}”配置权限</strong></span>
          <div><span>已选页面 <b>{{ selectedPageIds.size }}</b></span><span>操作权限 <b>{{ selectedPermissionIds.size
                }}</b></span>
          </div>
        </header>
        <div v-if="isAuthorizationLoading" class="authorization-state"><i
            class="bi bi-arrow-repeat loading-icon"></i><span>正在加载授权信息...</span></div>
        <div v-else-if="authorizationError" class="authorization-state is-error"><i
            class="bi bi-exclamation-circle"></i><span>{{ authorizationError }}</span></div>
        <div v-else class="authorization-layout">
          <nav class="page-tree" aria-label="页面权限">
            <div class="page-search"><i class="bi bi-search"></i><input v-model="pageSearchKeyword" type="search"
                placeholder="查找页面" /></div>
            <div class="page-tree-heading"><strong>页面访问权限</strong><span>{{ selectedPageIds.size }} / {{ flatPages.length
                }}</span></div>
            <TransitionGroup name="auth-tree" tag="div" class="page-tree-list">
              <button v-for="pageItem in filteredFlatPages" :key="pageItem.id" type="button" class="app-navigation-item"
                :class="{ 'is-active': activePageId === pageItem.id, 'is-directory': pageItem.page_type === 'directory', 'is-granted': selectedPageIds.has(pageItem.id) }"
                :style="{ '--depth': pageItem.depth }" @click="activePageId = pageItem.id">
                <span class="page-type-icon"><i
                    :class="pageItem.page_type === 'directory' ? 'bi bi-folder' : 'bi bi-file-earmark'"></i></span>
                <span><strong>{{ pageItem.name }}</strong>
                  <Transition name="status-text" mode="out-in"><small
                      :key="selectedPageIds.has(pageItem.id) ? 'granted' : 'closed'">{{ selectedPageIds.has(pageItem.id)
                      ?
                      '已允许访问' : '未开放' }}</small></Transition>
                </span>
                <span v-if="pageItem.page_type === 'directory'" class="directory-collapse"
                  :class="{ 'is-collapsed': collapsedAuthorizationDirectoryIds.has(pageItem.id) }" role="button"
                  tabindex="0" :aria-label="collapsedAuthorizationDirectoryIds.has(pageItem.id) ? '展开目录' : '折叠目录'"
                  @click.stop="toggleAuthorizationDirectory(pageItem.id)"
                  @keydown.enter.stop.prevent="toggleAuthorizationDirectory(pageItem.id)">
                  <i class="bi bi-chevron-down" aria-hidden="true"></i>
                </span>
                <span v-else class="page-count"
                  :class="{ 'has-selected': selectedPermissionCountByPage(pageItem.id) > 0 }">
                  {{ selectedPermissionCountByPage(pageItem.id) }}/{{ permissionCountByPage(pageItem.id) }}
                </span>
              </button>
            </TransitionGroup>
            <div v-if="hasBackendPermissions" class="tree-divider"><span>系统级权限</span></div>
            <button v-if="hasBackendPermissions" type="button" :class="{ 'is-active': activePageId === null }"
              @click="activePageId = null"><span class="page-type-icon"><i
                  class="bi bi-shield-check"></i></span><span><strong>通用操作权限</strong><small>不属于具体页面</small></span><span
                class="page-granted is-backend">独立配置</span></button>
          </nav>
          <section class="permission-panel">
            <Transition name="app-fade-slide" mode="out-in">
              <div :key="activePageId ?? 'general'" class="permission-panel-content">
                <div class="permission-pane-head"><span class="permission-title-row">
                    <h3>{{ currentPage?.name || '通用操作权限' }}</h3>
                    <div v-if="currentPage" class="access-note is-inline"
                      :class="{ 'is-allowed': isCurrentPageSelected }">
                      <i :class="isCurrentPageSelected ? 'bi bi-check-lg' : 'bi bi-info-lg'"></i>
                      <Transition name="status-text" mode="out-in"><span
                          :key="isCurrentPageSelected ? 'allowed' : 'closed'">{{ isCurrentPageSelected ? '当前页面已允许访问。' :
                          '开启页面访问后才能配置操作权限。' }}</span></Transition>
                    </div>
                  </span>
                  <div v-if="currentPage" class="compact-page-switch"><strong>允许访问</strong><button type="button"
                      role="switch" :aria-checked="isCurrentPageSelected" :class="{ 'is-on': isCurrentPageSelected }"
                      @click="togglePage(currentPage.id)"><span></span></button></div>
                </div>
                <div class="permission-heading"><span><strong>操作权限</strong></span>
                  <div class="permission-quick"><button type="button"
                      :class="{ 'is-clear': areAllCurrentPermissionsSelected }" :disabled="!currentPermissions.length"
                      @click="toggleAllCurrentPermissions"><i
                        :class="areAllCurrentPermissionsSelected ? 'bi bi-x-lg' : 'bi bi-check2-all'"
                        aria-hidden="true"></i>{{ areAllCurrentPermissionsSelected ? '全部清空' : '全部选择' }}</button></div>
                </div>
                <div v-if="currentPermissions.length" class="permission-groups">
                  <section v-for="group in permissionGroups" :key="group.code" class="permission-group">
                    <header><span><strong>{{ group.name }}</strong><small>{{group.permissions.filter((item) =>
                          selectedPermissionIds.has(item.id)).length }} / {{ group.permissions.length }}</small></span>
                      <div><button type="button" @click="selectPermissionGroup(group.permissions)">全选本组</button><button
                          type="button" @click="clearPermissionGroup(group.permissions)">清空</button></div>
                    </header>
                    <div class="permission-grid">
                      <button v-for="permission in group.permissions" :key="permission.id" type="button"
                        :class="{ 'is-selected': selectedPermissionIds.has(permission.id), 'is-required': isRequiredViewPermission(permission) }"
                        :disabled="isRequiredViewPermission(permission)" @click="togglePermission(permission)"><span><i
                            class="bi"
                            :class="isRequiredViewPermission(permission) ? 'bi-lock-fill' : 'bi-check-lg'"></i></span><span><strong>{{
                            permission.name }}</strong><code>{{ permission.code }}</code><small>{{
                              permission.description ||
                            '允许执行此项操作' }}</small></span></button>
                    </div>
                  </section>
                </div>
                <div v-else class="permission-empty">当前分组还没有可配置的操作权限。</div>
              </div>
            </Transition>
          </section>
        </div>
      </div>
      <template #footer><span class="authorization-footer-summary">当前已勾选 <strong>{{ selectedPermissionIds.size
            }}</strong> 个操作权限</span><span v-if="isAuthorizationDirty" class="unsaved-hint">有尚未保存的修改</span><button
          class="secondary-button" type="button" :disabled="isAuthorizationSaving"
          @click="requestCloseAuthorization">取消</button><button class="primary-button" type="button"
          :disabled="isAuthorizationLoading || isAuthorizationSaving || Boolean(authorizationError)"
          @click="saveAuthorization"><i v-if="isAuthorizationSaving" class="bi bi-arrow-repeat loading-icon"></i>{{
            isAuthorizationSaving ? '正在保存' : '保存授权' }}</button></template>
    </AppModal>

    <!-- ============ 放弃未保存的授权修改 ============ -->
    <AppConfirmModal v-model="isAuthorizationDiscardOpen" title="放弃授权修改" heading="确定关闭角色授权？"
      description="当前权限配置还没有保存，关闭后本次修改将会丢失。" variant="danger" icon="bi bi-exclamation-circle" confirm-text="放弃修改"
      cancel-text="继续编辑" @confirm="discardAuthorizationChanges" />
  </section>
</template>

<style scoped>
.role-page {
  display: flex;
  min-height: calc(100dvh - 112px);
  font-family: inherit;
  font-size: 15px;
  flex-direction: column
}

.role-page code {
  font-family: inherit
}

.primary-button,
.secondary-button {
  display: inline-flex;
  min-height: 42px;
  align-items: center;
  justify-content: center;
  gap: 7px;
  padding: 0 16px;
  border: 0;
  border-radius: 11px;
  cursor: pointer;
  font-weight: 600
}

.primary-button {
  color: #fff;
  background: var(--color-primary);
  box-shadow: 0 8px 20px rgb(99 102 241 / 20%)
}

.secondary-button {
  color: #596274;
  background: #edf0f5
}

.primary-button:disabled,
.secondary-button:disabled {
  cursor: not-allowed;
  opacity: .55
}

.danger-button {
  background: #c44f66;
  box-shadow: 0 8px 20px rgb(196 79 102 / 18%)
}

.role-page-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 26px;
  margin-bottom: 22px;
  padding-top: 6px
}

.role-stats {
  display: flex;
  flex-wrap: wrap;
  gap: 12px
}

.role-stats article {
  display: flex;
  min-width: 150px;
  min-height: 64px;
  align-items: center;
  gap: 12px;
  padding: 10px 18px 10px 10px;
  border: 1px solid rgb(226 232 240 / 65%);
  border-radius: 17px;
  background: #fff;
  box-shadow: 0 9px 25px rgb(71 85 105 / 6%)
}

.stat-icon {
  display: grid;
  width: 42px;
  height: 42px;
  flex: 0 0 auto;
  border-radius: 50%;
  font-size: 18px;
  place-items: center
}

.stat-icon.is-total {
  color: var(--color-primary);
  background: #eeeeff
}

.stat-icon.is-active {
  color: #168667;
  background: #eaf8f3
}

.stat-icon.is-disabled {
  color: #a14d5e;
  background: #fbeef1
}

.role-stats small,
.role-stats strong {
  display: block
}

.role-stats small {
  color: #778399;
  font-size: 13px
}

.role-stats strong {
  margin-top: 2px;
  color: var(--color-heading);
  font-size: 20px;
  line-height: 1.2
}

.role-header-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 10px
}

.role-search {
  display: flex;
  width: min(330px, 32vw);
  align-items: center;
  gap: 8px;
  padding: 0 12px;
  border-radius: 999px;
  background: #fff;
  box-shadow: 0 8px 22px rgb(71 85 105 / 5%)
}

.role-search>i {
  color: #8a94a6
}

.role-search input {
  min-width: 0;
  flex: 1;
  min-height: 44px;
  border: 0;
  outline: 0;
  background: transparent
}

.role-search button {
  display: grid;
  width: 28px;
  height: 28px;
  border: 0;
  border-radius: 50%;
  color: #8a94a6;
  background: transparent;
  place-items: center
}

.role-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 18px;
  margin-bottom: 18px
}

.status-tabs {
  position: relative;
  display: grid;
  grid-template-columns: repeat(3, minmax(88px, 1fr));
  gap: 5px;
  padding: 5px;
  overflow: hidden;
  border: 1px solid rgb(226 232 240 / 65%);
  border-radius: 15px;
  background: #fff;
  box-shadow: 0 8px 22px rgb(71 85 105 / 5%)
}

.tab-indicator {
  position: absolute;
  z-index: 0;
  top: 5px;
  left: 5px;
  width: calc((100% - 20px) / 3);
  height: 36px;
  border-radius: 11px;
  background: #eeeeff;
  box-shadow: 0 6px 15px rgb(99 102 241 / 10%);
  transform: translateX(calc(var(--tab-index) * (100% + 5px)));
  transition: transform 300ms ease-in-out
}

.status-tabs button {
  position: relative;
  z-index: 1;
  min-height: 36px;
  padding: 0 14px;
  border: 0;
  border-radius: 11px;
  color: #7a8597;
  background: transparent;
  font-size: 13px;
  font-weight: 600;
  transition: color 220ms ease-in-out
}

.status-tabs button.is-active {
  color: var(--color-primary)
}

.toolbar-right,
.view-switch {
  display: flex;
  align-items: center;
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
  place-items: center
}

.view-switch button:hover,
.view-switch button.is-active {
  color: var(--color-primary);
  background: #fff;
  box-shadow: 0 7px 18px rgb(71 85 105 / 7%)
}

.loading-icon {
  animation: loading-rotate .8s linear infinite
}

@keyframes loading-rotate {
  to {
    transform: rotate(360deg)
  }
}

.role-content {
  min-height: 0
}

.role-collection.is-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 18px
}

.role-card {
  position: relative;
  min-width: 0;
  padding: 21px 20px 20px;
  overflow: hidden;
  border: 1px solid transparent;
  border-radius: 20px;
  background: #fff;
  box-shadow: inset 0 3px 0 var(--role-accent), 0 12px 32px rgb(71 85 105 / 7%);
  transition: border-color .2s, box-shadow .2s
}

.role-card:hover {
  border-color: color-mix(in srgb, var(--role-accent) 25%, transparent);
  box-shadow: inset 0 3px 0 var(--role-accent), 0 15px 36px color-mix(in srgb, var(--role-accent) 14%, transparent)
}

.role-card.is-disabled {
  opacity: .76
}

.card-top {
  display: grid;
  grid-template-columns: 48px minmax(0, 1fr) 34px;
  align-items: center;
  gap: 11px
}

.role-mark {
  position: relative;
  display: grid;
  width: 48px;
  height: 48px;
  border-radius: 15px;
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
  width: 11px;
  height: 11px;
  border: 3px solid #fff;
  border-radius: 50%;
  background: var(--role-accent);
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

.role-badges span {
  display: inline-flex;
  min-height: 24px;
  align-items: center;
  padding: 0 8px;
  border-radius: 8px;
  font-size: 11px;
  font-weight: 700
}

.role-badges .is-system {
  color: #555bb2;
  background: #eeeeff
}

.role-badges .is-custom {
  color: #68758a;
  background: #edf0f5
}

.role-badges .is-on {
  color: #157b62;
  background: #eaf8f3
}

.role-badges .is-off {
  color: #a14d5e;
  background: #fbeef1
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
  padding: 13px 16px;
  box-shadow: inset 3px 0 0 var(--role-accent), 0 9px 24px rgb(71 85 105 / 6%)
}

.is-list .role-card:hover {
  box-shadow: inset 3px 0 0 var(--role-accent), 0 11px 28px color-mix(in srgb, var(--role-accent) 12%, transparent)
}

.is-list .card-top {
  display: grid;
  grid-template-columns: 46px minmax(0, 1fr) 34px;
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

.role-badges>div>span {
  display: inline-flex;
  min-height: 24px;
  align-items: center;
  padding: 0 8px;
  border-radius: 8px;
  font-size: 11px;
  font-weight: 700
}

.user-count {
  display: flex;
  align-items: center;
  gap: 5px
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

.is-list .user-count {
  min-height: 24px
}

.role-state {
  display: flex;
  min-height: 280px;
  align-items: center;
  justify-content: center;
  gap: 7px;
  color: var(--color-text-muted);
  flex-direction: column;
  text-align: center
}

.role-state>i {
  color: var(--color-primary);
  font-size: 28px
}

.role-state .is-error {
  color: var(--color-message-error)
}

.role-state button {
  margin-top: 5px;
  padding: 8px 14px;
  border: 0;
  border-radius: 9px;
  color: #fff;
  background: var(--color-primary)
}

.pagination-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 18px;
  margin-top: auto;
  padding: 20px 2px 0;
  color: #7b8495;
  font-size: 13px
}

.pagination-bar>div {
  display: flex;
  align-items: center;
  gap: 8px
}

.pagination-bar button {
  display: grid;
  width: 36px;
  height: 36px;
  border: 1px solid #dfe4ee;
  border-radius: 10px;
  color: #596274;
  background: #fff;
  place-items: center
}

.pagination-bar button:disabled {
  opacity: .4
}

.pagination-bar strong {
  min-width: 54px;
  text-align: center
}

.role-form {
  display: grid;
  gap: 17px
}

.role-form label>span {
  display: block;
  margin-bottom: 7px;
  color: var(--color-heading);
  font-size: 13px;
  font-weight: 600
}

.role-form em {
  color: #c44f66;
  font-style: normal
}

.role-form input,
.role-form textarea {
  width: 100%;
  padding: 11px 12px;
  border: 1px solid #dfe4ee;
  border-radius: 11px;
  outline: 0;
  color: var(--color-heading);
  background: #fafbfe;
  font-size: 13px
}

.role-form input {
  min-height: 44px
}

.role-form textarea {
  resize: vertical;
  line-height: 1.6
}

.role-form input:focus,
.role-form textarea:focus {
  border-color: rgb(99 102 241 / 45%);
  background: #fff;
  box-shadow: 0 0 0 4px rgb(99 102 241 / 10%)
}

.role-form input:disabled {
  color: #8992a2;
  background: #edf0f4
}

.role-form label>small {
  display: block;
  margin-top: 5px;
  color: #8992a2;
  font-size: 11px
}

.role-form .field-error {
  color: var(--color-message-error)
}

.switch-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 15px;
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
  color: #8490a3;
  font-size: 11px
}

.switch-row button {
  position: relative;
  width: 46px;
  height: 27px;
  flex: 0 0 auto;
  border: 0;
  border-radius: 999px;
  background: #c9d0dc
}

.switch-row button span {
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

.switch-row button.is-on span {
  transform: translateX(19px)
}

.modal-error {
  margin: 0;
  padding: 9px 11px;
  border-radius: 9px;
  color: var(--color-message-error);
  background: #fff0f3;
  font-size: 12px
}

/* ============ 角色详情 ============ */
.role-card {
  cursor: pointer
}

.role-card:focus-visible {
  outline: none;
  border-color: rgb(99 102 241 / 34%);
  box-shadow: 0 15px 36px rgb(99 102 241 / 13%), 0 0 0 3px rgb(99 102 241 / 8%)
}

.role-detail {
  display: grid;
  gap: 16px;
  font-family: var(--font-family-base)
}

.role-detail>header {
  display: grid;
  grid-template-columns: 52px minmax(0, 1fr) auto;
  align-items: center;
  gap: 13px;
  padding-bottom: 16px;
  border-bottom: 1px solid var(--color-border)
}

.role-detail>header>span {
  display: grid;
  width: 52px;
  height: 52px;
  border-radius: 15px;
  color: var(--color-primary);
  background: #eeeeff;
  font-size: 17px;
  font-weight: 800;
  place-items: center
}

.role-detail h3,
.role-detail code,
.role-detail p {
  margin: 0
}

.role-detail h3 {
  color: var(--color-heading);
  font-size: 18px;
  line-height: 1.4
}

.role-detail code {
  display: block;
  margin-top: 2px;
  color: #7b8798;
  font-family: inherit;
  font-size: 12px
}

.role-detail-description {
  padding: 13px 14px;
  border-radius: 12px;
  background: #f7f8fa
}

.role-detail small {
  display: block;
  color: #8490a3;
  font-size: 12px
}

.role-detail-description p {
  margin-top: 5px;
  color: #526178;
  font-size: 13px;
  line-height: 1.7
}

.role-detail-fields {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px
}

.role-detail-fields>div {
  padding: 12px 13px;
  border: 1px solid #edf0f5;
  border-radius: 11px;
  background: #fff
}

.role-detail-fields strong {
  display: block;
  margin-top: 4px;
  color: #465368;
  font-size: 13px;
  font-weight: 600
}

@media(max-width:520px) {
  .role-detail-fields {
    grid-template-columns: 1fr
  }

  .role-detail>header {
    grid-template-columns: 46px minmax(0, 1fr) auto
  }

  .role-detail>header>span {
    width: 46px;
    height: 46px;
    border-radius: 14px
  }
}

.confirm-content {
  text-align: center
}

.confirm-content>span {
  display: grid;
  width: 58px;
  height: 58px;
  margin: 0 auto 14px;
  border-radius: 18px;
  font-size: 24px;
  place-items: center
}

.confirm-content>span.is-danger {
  color: #c44f66;
  background: #fff0f3
}

.confirm-content>span.is-success {
  color: #168667;
  background: #eaf8f3
}

.confirm-content h3,
.confirm-content p {
  margin: 0
}

.confirm-content h3 {
  color: var(--color-heading);
  font-size: 18px
}

.confirm-content p {
  margin-top: 8px;
  color: #778399;
  font-size: 13px;
  line-height: 1.7
}

.delete-content>div {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 13px;
  border-radius: 12px;
  background: #f7f8fa
}

.delete-content>div>span {
  display: grid;
  width: 44px;
  height: 44px;
  border-radius: 50%;
  color: #c44f66;
  background: #fff0f3;
  place-items: center
}

.delete-content p,
.delete-content strong,
.delete-content small {
  margin: 0
}

.delete-content strong,
.delete-content small {
  display: block
}

.delete-content strong {
  color: var(--color-heading)
}

.delete-content small {
  color: #7c8799;
  font-size: 12px
}

.delete-content>p {
  margin-top: 12px;
  padding: 12px;
  border-radius: 11px;
  color: #7c8799;
  background: #f7f8fa;
  font-size: 12px
}

.delete-content>p.is-blocked {
  color: #a13f54;
  background: #fff0f3
}

.authorization>header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 15px;
  padding: 0 0 17px
}

.authorization>header strong,
.authorization>header code {
  display: block
}

.authorization>header strong {
  color: var(--color-heading);
  font-size: 16px
}

.authorization>header code {
  color: #7d8799;
  font-size: 12px
}

.authorization>header>div {
  display: flex;
  gap: 8px
}

.authorization>header>div span {
  padding: 7px 10px;
  border-radius: 9px;
  color: #555db0;
  background: #eeeeff;
  font-size: 11px;
  font-weight: 700
}

.authorization-state {
  display: flex;
  min-height: 360px;
  align-items: center;
  justify-content: center;
  gap: 8px;
  color: #7f899b
}

.authorization-state.is-error {
  color: var(--color-message-error)
}

.authorization-layout {
  display: grid;
  grid-template-columns: 270px minmax(0, 1fr);
  min-height: 430px;
  margin: 0 -24px -24px;
  border-top: 1px solid var(--color-border)
}

.page-tree {
  padding: 16px 12px;
  background: #fafbfc
}

.page-tree>p {
  margin: 0 10px 10px;
  color: #8a94a5;
  font-size: 12px
}

.page-tree>button {
  display: grid;
  width: 100%;
  grid-template-columns: 28px minmax(0, 1fr) auto;
  align-items: center;
  gap: 9px;
  min-height: 54px;
  padding: 6px 10px 6px calc(10px + var(--depth, 0) * 14px);
  border: 0;
  border-radius: 12px;
  color: #536077;
  background: transparent;
  text-align: left
}

.page-tree>button.is-active {
  color: var(--color-primary);
  background: #eeeeff;
  box-shadow: inset 3px 0 0 var(--color-primary)
}

.page-tree>button>span:nth-child(2) {
  min-width: 0
}

.page-tree strong,
.page-tree small {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap
}

.page-tree strong {
  font-size: 13px
}

.page-tree small {
  color: #8993a4;
  font-size: 11px
}

.page-type-icon {
  display: grid;
  width: 28px;
  height: 28px;
  border-radius: 8px;
  color: #68758a;
  background: #edf0f5;
  place-items: center
}

.page-tree>button.is-active .page-type-icon {
  color: var(--color-primary);
  background: #fff
}

.page-granted {
  padding: 3px 6px;
  border-radius: 6px;
  color: #8b94a5;
  background: #edf0f5;
  font-size: 10px;
  white-space: nowrap
}

.page-granted.is-selected {
  color: #157b62;
  background: #eaf8f3
}

.page-granted.is-backend {
  color: #555bb2;
  background: #eeeeff
}

.permission-panel {
  padding: 22px 24px
}

.permission-panel h3,
.permission-panel>p {
  margin: 0
}

.permission-panel h3 {
  color: var(--color-heading);
  font-size: 19px
}

.permission-panel>p {
  margin-top: 3px;
  color: #7f899b;
  font-size: 12px
}

.page-access {
  display: grid;
  grid-template-columns: 40px minmax(0, 1fr) 46px;
  align-items: center;
  gap: 12px;
  margin-top: 17px;
  padding: 14px;
  border: 1px solid #e3e7ef;
  border-radius: 14px;
  background: #f7f8fa
}

.page-access.is-selected {
  border-color: rgb(22 134 103 / 22%);
  background: #f1faf7
}

.page-access>span {
  display: grid;
  width: 40px;
  height: 40px;
  border-radius: 11px;
  color: #8a94a6;
  background: #fff;
  place-items: center
}

.page-access.is-selected>span {
  color: #168667;
  background: #e5f6f0
}

.page-access strong,
.page-access small {
  display: block
}

.page-access strong {
  color: var(--color-heading);
  font-size: 13px
}

.page-access small {
  margin-top: 2px;
  color: #7f899b;
  font-size: 11px
}

.page-access>button {
  position: relative;
  width: 46px;
  height: 27px;
  border: 0;
  border-radius: 999px;
  background: #c9d0dc
}

.page-access>button span {
  position: absolute;
  top: 4px;
  left: 4px;
  width: 19px;
  height: 19px;
  border-radius: 50%;
  background: #fff;
  transition: transform .2s
}

.page-access>button.is-on {
  background: #168667
}

.page-access>button.is-on span {
  transform: translateX(19px)
}

.permission-heading {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 15px;
  margin: 19px 0 11px
}

.permission-heading strong,
.permission-heading small {
  display: block
}

.permission-heading strong {
  color: var(--color-heading);
  font-size: 13px
}

.permission-heading small {
  margin-top: 2px;
  color: #8993a4;
  font-size: 11px
}

.permission-quick {
  display: flex;
  gap: 7px
}

.permission-quick button {
  min-height: 32px;
  padding: 0 10px;
  border: 0;
  border-radius: 9px;
  color: #555db0;
  background: #eeeeff;
  font-size: 11px;
  font-weight: 700
}

.permission-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 9px
}

.permission-grid>button {
  display: grid;
  grid-template-columns: 23px minmax(0, 1fr);
  align-items: center;
  gap: 10px;
  min-height: 78px;
  padding: 12px;
  border: 1px solid transparent;
  border-radius: 12px;
  color: #596274;
  background: #f7f8fa;
  text-align: left
}

.permission-grid>button.is-selected {
  border-color: rgb(99 102 241 / 16%);
  background: #f0f0ff
}

.permission-grid>button>span:first-child {
  display: grid;
  width: 23px;
  height: 23px;
  border-radius: 7px;
  color: transparent;
  background: #e1e5ec;
  place-items: center
}

.permission-grid>button.is-selected>span:first-child {
  color: #fff;
  background: var(--color-primary)
}

.permission-grid strong,
.permission-grid code,
.permission-grid small {
  display: block
}

.permission-grid strong {
  color: #465368;
  font-size: 13px
}

.permission-grid code {
  margin-top: 1px;
  color: #777fb1;
  font-size: 11px
}

.permission-grid small {
  margin-top: 3px;
  color: #8993a4;
  font-size: 11px
}

.permission-empty {
  padding: 32px 12px;
  color: #8993a4;
  text-align: center
}

.unsaved-hint {
  margin-right: auto;
  color: #a66c13;
  font-size: 12px
}

@media(max-width:1300px) {
  .role-collection.is-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr))
  }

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

  .role-search {
    width: 100%
  }

  .role-collection.is-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr))
  }

  .role-toolbar {
    align-items: stretch;
    flex-direction: column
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

  .role-stats {
    display: grid;
    grid-template-columns: 1fr 1fr
  }

  .role-stats article {
    min-width: 0
  }

  .role-stats article:first-child {
    grid-column: 1/-1
  }

  .role-header-actions {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto
  }

  .role-header-actions .primary-button {
    padding-inline: 13px
  }

  .role-toolbar {
    gap: 12px
  }

  .status-tabs {
    width: 100%;
    grid-template-columns: repeat(3, minmax(0, 1fr))
  }

  .status-tabs button {
    min-width: 0;
    padding-inline: 7px
  }

  .toolbar-right {
    width: 100%
  }

  .role-collection.is-grid {
    grid-template-columns: 1fr;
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
    grid-template-columns: 48px minmax(0, 1fr) 34px;
    grid-template-rows: auto auto;
    gap: 3px 10px;
    padding: 12px 13px;
    box-shadow: inset 3px 0 0 var(--role-accent), 0 8px 20px rgb(71 85 105 / 6%)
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

  .is-list .role-badges span {
    min-height: 21px;
    padding-inline: 7px;
    font-size: 10px
  }

  .pagination-bar {
    align-items: center;
    flex-direction: row
  }

  .authorization>header {
    align-items: flex-start;
    flex-direction: column
  }

  .authorization-layout {
    display: flex;
    min-height: 0;
    flex-direction: column
  }

  .page-tree {
    display: flex;
    gap: 7px;
    padding: 10px 19px;
    overflow-x: auto
  }

  .page-tree>p {
    display: none
  }

  .page-tree>button {
    width: auto;
    min-width: max-content;
    padding: 5px 10px;
    box-shadow: none
  }

  .page-granted {
    display: none
  }

  .permission-panel {
    padding: 17px 19px
  }

  .page-access {
    grid-template-columns: 38px minmax(0, 1fr) 46px;
    padding: 12px
  }

  .permission-heading {
    align-items: flex-start;
    flex-direction: column
  }

  .permission-grid {
    grid-template-columns: 1fr
  }

  .unsaved-hint {
    display: none
  }
}

/* ============ 角色列表和用户列表保持一样的排版 ============ */
.card-top {
  grid-template-columns: 54px minmax(0, 1fr);
  padding-right: 38px
}

.role-mark {
  width: 54px;
  height: 54px;
  border-radius: 50%
}

.role-mark::after {
  right: -1px;
  bottom: -1px;
  width: 15px;
  height: 15px;
  border: 3px solid #fff;
  background: #16a37b;
  box-shadow: 0 0 0 2px rgb(22 163 123 / 13%), 0 0 8px rgb(22 163 123 / 24%)
}

.role-card.is-disabled .role-mark::after {
  background: #9b7a84;
  box-shadow: 0 0 0 2px rgb(155 122 132 / 12%)
}

.role-actions {
  position: absolute;
  top: 21px;
  right: 20px
}

.is-list .role-card {
  grid-template-columns: 60px minmax(160px, 1fr) minmax(180px, 1.15fr) 105px 100px 105px 125px 34px;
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
  grid-row: 1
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

.is-list .user-count {
  min-height: 23px
}

.is-list .role-badges>div>span {
  min-height: 23px;
  font-size: 12px
}

@media(max-width:1300px) {
  .is-list .role-card {
    grid-template-columns: 60px minmax(150px, 1fr) 105px 100px 105px 125px 34px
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
    display: grid;
    grid-template-columns: minmax(0, 1fr) 40px auto;
    gap: 7px
  }

  .toolbar-right>.app-select {
    justify-self: start
  }

  .toolbar-right :deep(.app-refresh-button) {
    grid-column: 2
  }

  .view-switch {
    grid-column: 3
  }

  .is-list .role-card {
    grid-template-columns: 48px minmax(0, 1fr) 34px;
    grid-template-rows: auto auto;
    gap: 3px 11px;
    padding: 12px 13px;
    border-radius: 14px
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

  .is-list .role-badges>div>span {
    min-height: 20px;
    padding-inline: 7px;
    font-size: 10px
  }

  .is-list .role-description,
  .is-list .card-footer {
    display: none
  }

  .is-list .role-actions {
    position: static;
    grid-column: 3;
    grid-row: 1/span 2;
    align-self: center
  }

  .is-list .list-field-label {
    display: none
  }
}

/* ============ 授权弹窗重新整理 ============ */
.authorization>header {
  min-height: 58px;
  padding: 0 2px 14px
}

.authorization>header>span {
  display: flex;
  align-items: baseline;
  gap: 10px
}

.authorization>header strong {
  font-size: 16px
}

.authorization>header code {
  font-size: 12px
}

.authorization>header>div span {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 7px 11px
}

.authorization>header>div b {
  font-size: 14px
}

.authorization-layout {
  grid-template-columns: 280px minmax(0, 1fr)
}

.page-tree {
  overflow-y: auto;
  padding: 14px 11px
}

.page-tree>p {
  margin: 0 11px 9px;
  font-size: 12px;
  font-weight: 600
}

.page-tree>button {
  position: relative;
  min-height: 58px
}

.page-tree>button[style*="--depth: 1"]::before {
  position: absolute;
  top: -8px;
  bottom: 50%;
  left: 17px;
  width: 1px;
  background: #dde3ec;
  content: ''
}

.page-tree>button[style*="--depth: 1"]::after {
  position: absolute;
  top: 50%;
  left: 17px;
  width: 10px;
  height: 1px;
  background: #dde3ec;
  content: ''
}

.page-tree>button.is-directory {
  margin-top: 3px
}

.page-tree>button.is-directory .page-type-icon {
  color: #5962c4;
  background: #ededff
}

.tree-divider {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 15px 10px 7px;
  color: #9aa3b2;
  font-size: 10px
}

.tree-divider::after {
  height: 1px;
  flex: 1;
  background: #e4e8ef;
  content: ''
}

.permission-panel {
  overflow-y: auto;
  padding: 22px 25px 28px
}

.permission-panel h3 {
  font-size: 20px
}

.page-access {
  margin-top: 16px;
  border-width: 1px;
  transition: border-color .18s, background .18s, box-shadow .18s
}

.page-access.is-selected {
  border-color: rgb(22 134 103 / 28%);
  box-shadow: 0 8px 20px rgb(22 134 103 / 6%)
}

.permission-heading {
  margin: 20px 0 12px;
  padding-bottom: 11px;
  border-bottom: 1px solid #edf0f5
}

.permission-quick button {
  padding-inline: 12px
}

.permission-groups {
  display: grid;
  gap: 18px
}

.permission-group {
  min-width: 0
}

.permission-group>header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 9px
}

.permission-group>header>span {
  display: flex;
  align-items: center;
  gap: 8px
}

.permission-group>header strong {
  color: #4b576a;
  font-size: 13px
}

.permission-group>header small {
  padding: 2px 7px;
  border-radius: 999px;
  color: #68758a;
  background: #edf0f5;
  font-size: 10px
}

.permission-group>header>div {
  display: flex;
  gap: 6px
}

.permission-group>header button {
  padding: 4px 8px;
  border: 0;
  border-radius: 7px;
  color: #6c739f;
  background: #f1f1ff;
  font-size: 10px
}

.permission-grid>button {
  border-color: #edf0f5;
  background: #fafbfc;
  transition: border-color .18s, background .18s, box-shadow .18s
}

.permission-grid>button:hover {
  border-color: rgb(99 102 241 / 20%);
  background: #f7f7ff
}

.permission-grid>button.is-selected {
  border-color: rgb(99 102 241 / 35%);
  background: #f0f0ff;
  box-shadow: 0 6px 16px rgb(99 102 241 / 7%)
}

.permission-grid>button>span:first-child {
  border: 1px solid #dce1e9;
  background: #fff
}

.permission-grid>button.is-selected>span:first-child {
  border-color: var(--color-primary)
}

@media(max-width:700px) {
  .authorization>header {
    min-height: 0;
    gap: 10px
  }

  .authorization>header>span {
    align-items: flex-start;
    gap: 2px;
    flex-direction: column
  }

  .authorization>header>div {
    width: 100%
  }

  .authorization>header>div span {
    flex: 1;
    justify-content: center
  }

  .authorization-layout {
    display: flex;
    flex-direction: column
  }

  .page-tree {
    display: flex;
    max-width: 100%;
    gap: 7px;
    padding: 10px 17px;
    overflow-x: auto;
    overflow-y: hidden;
    border-bottom: 1px solid var(--color-border)
  }

  .page-tree>button {
    min-height: 48px
  }

  .page-tree>button::before,
  .page-tree>button::after {
    display: none
  }

  .tree-divider {
    display: none
  }

  .permission-panel {
    padding: 17px
  }

  .permission-panel h3 {
    font-size: 18px
  }

  .permission-heading {
    align-items: stretch;
    gap: 10px
  }

  .permission-heading>span small {
    line-height: 1.5
  }

  .permission-quick {
    align-self: flex-end
  }

  .permission-group>header {
    align-items: flex-start
  }

  .permission-group>header>div button:first-child {
    display: none
  }

  .permission-grid {
    grid-template-columns: 1fr
  }

  .permission-grid>button {
    min-height: 72px
  }
}

/* ============ 授权弹窗固定导航和局部滚动 ============ */
.authorization {
  display: flex;
  height: min(650px, calc(100dvh - 238px));
  min-height: 430px;
  font-family: var(--font-family-base);
  flex-direction: column
}

.authorization button,
.authorization code {
  font-family: inherit
}

.authorization>header {
  flex: 0 0 auto
}

.authorization-layout {
  min-height: 0;
  flex: 1;
  margin-bottom: -24px;
  overflow: hidden
}

.page-tree,
.permission-panel {
  min-height: 0;
  overscroll-behavior: contain;
  scrollbar-gutter: stable
}

.page-tree {
  overflow-x: hidden;
  overflow-y: auto
}

.permission-panel {
  overflow-x: hidden;
  overflow-y: auto
}

.page-tree-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin: 0 10px 10px
}

.page-tree-heading>strong {
  color: #818c9e;
  font-size: 12px
}

.page-tree-heading>span {
  display: flex;
  gap: 4px
}

.page-tree-heading button {
  padding: 3px 6px;
  border: 0;
  border-radius: 6px;
  color: #5d64b2;
  background: #eeeeff;
  font-size: 10px
}

.page-granted {
  cursor: pointer;
  transition: color .18s, background .18s
}

.page-granted:hover {
  color: #555bb2;
  background: #e7e7ff
}

.page-granted.is-selected:hover {
  color: #a14d5e;
  background: #fbeef1
}

@media(max-width:700px) {
  .authorization {
    height: min(680px, calc(100dvh - 190px));
    min-height: 420px
  }

  .authorization-layout {
    overflow: hidden
  }

  .page-tree {
    flex: 0 0 auto;
    overflow-x: auto;
    overflow-y: hidden;
    scrollbar-gutter: auto
  }

  .page-tree-heading {
    position: sticky;
    left: 0;
    display: flex;
    min-width: max-content;
    align-items: center;
    margin: 0 5px 0 0;
    padding-right: 5px;
    background: #fafbfc
  }

  .page-tree-heading>strong {
    display: none
  }

  .page-tree>button {
    flex: 0 0 auto
  }

  .permission-panel {
    min-height: 0;
    flex: 1;
    overflow-y: auto
  }

  .page-granted {
    display: inline-flex
  }
}

/* ============ 按角色授权静态稿重新整理信息层级 ============ */
.authorization-title {
  display: flex;
  align-items: center;
  gap: 12px
}

.authorization-title>span {
  display: grid;
  width: 44px;
  height: 44px;
  border-radius: var(--radius-round);
  color: var(--color-primary);
  background: var(--color-primary-soft);
  font-size: var(--font-size-card-title);
  font-weight: 600;
  box-shadow: var(--shadow-navigation-active);
  place-items: center
}

.authorization-title h2,
.authorization-title p {
  margin: 0
}

.authorization-title h2 {
  color: var(--color-heading);
  font-size: var(--font-size-section-title);
  font-weight: 600;
  line-height: 1.25
}

.authorization-title p {
  margin-top: 2px;
  color: var(--color-text-muted);
  font-size: var(--font-size-caption)
}

.authorization {
  height: min(680px, calc(100dvh - 220px));
  color: var(--color-text);
  font-size: var(--font-size-body);
  line-height: 1.6
}

.authorization-summary {
  display: grid !important;
  min-height: 74px !important;
  grid-template-columns: 1fr auto;
  align-items: center !important;
  padding: 12px 2px 14px !important
}

.authorization-summary>span strong,
.authorization-summary>span small {
  display: block
}

.authorization-summary>span strong {
  color: var(--color-heading);
  font-size: var(--font-size-body);
  font-weight: 600
}

.authorization-summary>span small {
  margin-top: 1px;
  color: var(--color-text-muted);
  font-size: var(--font-size-caption)
}

.authorization-summary>div {
  align-items: center
}

.authorization-summary>div span {
  border-radius: 10px !important;
  font-size: 12px !important
}

.authorization-layout {
  grid-template-columns: 300px minmax(0, 1fr)
}

.page-tree {
  padding: 16px;
  background: var(--color-surface-muted);
  border-right: 1px solid var(--color-divider)
}

.page-search {
  display: flex;
  gap: 8px;
  margin-bottom: 16px
}

.page-search {
  position: relative
}

.page-search>i {
  position: absolute;
  top: 11px;
  left: 12px;
  color: var(--color-text-muted)
}

.page-search input {
  min-width: 0;
  height: 40px;
  flex: 1;
  padding: 0 10px 0 35px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  outline: 0;
  color: var(--color-text);
  background: var(--color-surface);
  font: inherit
}

.page-search input:focus {
  border-color: var(--color-primary);
  background: var(--color-surface);
  box-shadow: var(--shadow-focus)
}

.page-search button {
  height: 40px;
  flex: 0 0 auto;
  padding: 0 10px;
  border: 0;
  border-radius: 13px;
  color: #6269b0;
  background: #eeeeff;
  font-size: 10px;
  font-weight: 700
}

.page-tree-heading {
  margin: 0 7px 9px
}

.page-tree-heading>strong {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
  font-weight: 500
}

.page-tree-heading>span {
  color: var(--color-text-secondary);
  font-size: var(--font-size-caption);
  font-weight: 700
}

.page-tree>button {
  min-height: 61px;
  margin-bottom: 7px;
  padding: 9px 11px 9px calc(11px + var(--depth, 0) * 14px);
  border-radius: 16px
}

.page-tree>button:hover {
  background: #fff
}

.page-tree>button.is-active {
  color: var(--color-primary);
  background: #fff;
  box-shadow: 0 10px 26px rgb(99 102 241 / 12%)
}

.page-tree>button.is-active::before {
  display: none
}

.page-tree>button.is-active::after {
  display: none
}

.page-tree>button>span:nth-child(2) strong {
  color: #273449;
  font-size: 13px
}

.page-tree>button.is-active>span:nth-child(2) strong {
  color: var(--color-primary)
}

.page-tree>button>span:nth-child(2) small {
  font-size: 10px
}

.page-type-icon {
  width: 39px;
  height: 39px;
  border-radius: 12px
}

.page-count {
  display: grid;
  min-width: 27px;
  height: 25px;
  padding: 0 6px;
  border-radius: 8px;
  color: #7b8698;
  background: #edf0f4;
  font-size: 10px;
  font-weight: 700;
  place-items: center
}

.page-tree>button.is-active .page-count {
  color: #5a61b1;
  background: #eeeeff
}

.tree-divider {
  margin-top: 16px
}

.permission-panel {
  padding: 22px 26px 28px
}

.permission-pane-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 18px
}

.permission-pane-head h3,
.permission-pane-head p {
  margin: 0
}

.permission-pane-head h3 {
  color: #273449;
  font-size: 21px
}

.permission-pane-head p {
  max-width: 520px;
  margin-top: 3px;
  color: #7b8799;
  font-size: 12px
}

.compact-page-switch {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 9px;
  padding: 9px 11px;
  border-radius: var(--radius-control);
  background: var(--color-surface-muted)
}

.compact-page-switch>strong {
  color: var(--color-text);
  font-size: var(--font-size-secondary)
}

.compact-page-switch>button {
  position: relative;
  width: 46px;
  height: 26px;
  border: 0;
  border-radius: 999px;
  background: #cbd1dc
}

.compact-page-switch>button span {
  position: absolute;
  top: 4px;
  left: 4px;
  width: 18px;
  height: 18px;
  border-radius: 50%;
  background: #fff;
  box-shadow: 0 3px 8px rgb(71 85 105 / 18%);
  transition: transform .22s
}

.compact-page-switch>button.is-on {
  background: var(--color-primary)
}

.compact-page-switch>button.is-on span {
  transform: translateX(20px)
}

.access-note {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 17px;
  padding: 13px 14px;
  border-radius: var(--radius-control);
  color: var(--color-text);
  background: var(--color-surface-muted);
  font-size: var(--font-size-caption)
}

.access-note i {
  display: grid;
  width: 28px;
  height: 28px;
  flex: 0 0 auto;
  border-radius: var(--radius-round);
  color: var(--color-info);
  background: var(--color-info-soft);
  font-size: var(--font-size-caption);
  place-items: center
}

.permission-heading {
  margin-top: 19px
}

.permission-group>header strong {
  color: #273449;
  font-size: 15px
}

.permission-grid>button {
  min-height: 72px;
  border-radius: 16px
}

.permission-grid>button>span:first-child {
  width: 25px;
  height: 25px;
  border-radius: 8px
}

.permission-grid strong {
  font-size: 13px
}

.permission-grid code {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption)
}

@media(max-width:700px) {
  .authorization-title>span {
    width: 40px;
    height: 40px
  }

  .authorization-title h2 {
    font-size: 18px
  }

  .authorization {
    height: min(700px, calc(100dvh - 174px))
  }

  .authorization-summary {
    min-height: 60px !important;
    grid-template-columns: 1fr !important
  }

  .authorization-summary>span {
    display: none
  }

  .authorization-summary>div {
    width: 100%
  }

  .authorization-layout {
    display: flex
  }

  .page-tree {
    display: block;
    flex: 0 0 auto;
    padding: 11px 12px;
    overflow-x: auto;
    overflow-y: hidden;
    border-right: 0;
    border-bottom: 1px solid #e8ecf3
  }

  .page-search {
    display: none
  }

  .page-tree-heading {
    position: static;
    margin: 0 3px 8px;
    padding: 0
  }

  .page-tree-heading>strong {
    display: block
  }

  .page-tree {
    white-space: nowrap
  }

  .page-tree>button {
    display: inline-grid;
    width: auto;
    min-width: max-content;
    min-height: 43px;
    margin: 0 7px 0 0;
    padding: 5px 10px
  }

  .page-tree>button>span:nth-child(2) small,
  .page-count {
    display: none
  }

  .page-type-icon {
    width: 31px;
    height: 31px
  }

  .tree-divider {
    display: none
  }

  .permission-panel {
    padding: 17px 15px 22px
  }

  .permission-pane-head {
    align-items: stretch;
    gap: 12px;
    flex-direction: column
  }

  .permission-pane-head h3 {
    font-size: 19px
  }

  .compact-page-switch {
    justify-content: space-between
  }

  .access-note {
    margin-top: 12px
  }

  .permission-group>header strong {
    font-size: 14px
  }
}

/* ============ Tab 鼠标悬浮状态 ============ */
.status-tabs button {
  cursor: pointer;
  transition: color 180ms ease-in-out, background-color 180ms ease-in-out
}

.status-tabs button:hover:not(.is-active) {
  color: #555bb2;
  background: rgb(99 102 241 / 6%)
}

/* ============ 角色状态使用全站状态色 ============ */
.role-badges .is-on {
  color: var(--color-status-success);
  background: var(--color-status-success-background)
}

.role-badges .is-off {
  color: var(--color-status-disabled);
  background: var(--color-status-disabled-background)
}

/* ============ 全站统一 Tab 和列表字段 ============ */
.status-tabs button {
  color: var(--color-tab-text);
  font-family: inherit;
  font-size: var(--font-size-tab);
  font-weight: var(--font-weight-tab)
}

.status-tabs button:hover:not(.is-active) {
  color: var(--color-tab-hover);
  background: var(--color-tab-hover-background)
}

.is-list .role-card {
  gap: var(--list-field-gap)
}

.is-list .list-field-label,
.is-list .card-footer small {
  color: var(--list-label-color);
  font-size: var(--list-label-size)
}

.is-list .role-description>span,
.is-list .card-footer strong,
.is-list .user-count {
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
.role-card:hover,
.is-list .role-card,
.is-list .role-card:hover {
  border-color: rgb(226 232 240 / 75%);
  box-shadow: var(--shadow-card);
  transform: none;
  transition: var(--transition-hover)
}

.role-card:hover,
.is-list .role-card:hover {
  border-color: var(--color-hover-border);
  box-shadow: var(--shadow-card-hover);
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
    grid-template-columns: 60px repeat(6, minmax(0, 1fr)) 34px
  }
}

@media (min-width:701px) and (max-width:1300px) {
  .is-list .role-card {
    grid-template-columns: 60px repeat(5, minmax(0, 1fr)) 34px
  }
}

@media (max-width:700px) {
  .role-stats>:first-child {
    grid-column: 1/-1
  }

  .is-list .role-card,
  .is-list .role-card:hover {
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

/* ============ 授权页面可以直接勾选访问权限 ============ */
.page-search .is-clear {
  color: #7b8799;
  background: #f0f2f6
}

.page-item-actions {
  display: flex;
  align-items: center;
  gap: 7px
}

.page-access-check {
  display: grid;
  width: 25px;
  height: 25px;
  flex: 0 0 auto;
  border: 1px solid #dce1e9;
  border-radius: 8px;
  color: transparent;
  background: #fff;
  cursor: pointer;
  transition: color 180ms ease, border-color 180ms ease, background-color 180ms ease, box-shadow 180ms ease;
  place-items: center
}

.page-access-check:hover {
  border-color: var(--color-hover-border);
  background: #f7f7ff
}

.page-access-check:focus-visible {
  outline: 3px solid rgb(99 102 241 / 16%);
  outline-offset: 2px
}

.page-access-check.is-selected {
  border-color: var(--color-primary);
  color: #fff;
  background: var(--color-primary);
  box-shadow: 0 5px 12px rgb(99 102 241 / 18%)
}

.page-access-check i {
  font-size: 12px
}

@media(max-width:700px) {
  .page-item-actions {
    gap: 0
  }

  .page-count {
    display: none
  }

  .page-access-check {
    width: 23px;
    height: 23px
  }
}

/* ============ 角色授权清晰版布局 ============ */
.authorization {
  height: min(650px, calc(100dvh - 220px));
  min-height: 520px;
  color: #526178;
  font-family: var(--font-family-base);
  font-size: 14px;
  line-height: 1.5;
}

.authorization-summary {
  min-height: 58px !important;
  margin: -24px -24px 0;
  padding: 10px 24px !important;
  border-bottom: 1px solid var(--color-border);
  background: #f8fafc;
}

.authorization-summary>span strong {
  font-size: 14px
}

.authorization-summary>span small {
  font-size: 12px
}

.authorization-summary>div span {
  padding: 5px 9px !important;
  border: 1px solid var(--color-border);
  border-radius: 999px !important;
  background: #fff !important;
  font-size: 11px !important;
}

.authorization-layout {
  grid-template-columns: 280px minmax(0, 1fr);
  margin: 0 -24px -24px;
  border-top: 0;
}

.page-tree {
  padding: 0;
  border-right: 1px solid var(--color-border);
  background: #fff;
}

.page-search {
  gap: 6px;
  margin: 0;
  padding: 14px;
  border-bottom: 1px solid var(--color-border);
}

.page-search input {
  height: 38px;
  border: 1px solid var(--color-border);
  border-radius: 7px;
  background: #f9fafb;
}

.page-search button {
  height: 38px;
  padding-inline: 8px;
  border-radius: 7px;
  font-size: 10px;
}

.page-tree-heading {
  margin: 0;
  padding: 12px 16px 6px;
}

.page-tree>button {
  min-height: 47px;
  margin: 2px 8px;
  padding: 7px 9px 7px calc(9px + var(--depth, 0) * 20px);
  border-radius: 7px;
}

.page-tree>button:hover {
  background: #f9fafb;
  box-shadow: none
}

.page-tree>button.is-active {
  color: var(--color-primary);
  background: #eef2ff;
  box-shadow: none;
}

.page-tree>button.is-directory {
  min-height: 38px;
  margin-top: 7px;
  color: #6b7280;
  background: transparent;
}

.page-tree>button.is-directory .page-type-icon {
  color: #d97706;
  background: #fff7ed;
}

.page-type-icon {
  width: 31px;
  height: 31px;
  border-radius: 8px;
  font-size: 14px;
}

.page-tree>button>span:nth-child(2) strong {
  font-size: 13px;
  font-weight: 600
}

.page-tree>button>span:nth-child(2) small {
  font-size: 10px
}

.page-item-actions {
  gap: 5px
}

.page-count {
  height: 22px;
  border-radius: 999px
}

.page-access-check {
  width: 22px;
  height: 22px;
  border-radius: 6px
}

.permission-panel {
  padding: 20px 24px 24px;
  background: #fff
}

.permission-pane-head {
  align-items: center;
  padding-bottom: 15px;
  border-bottom: 1px solid var(--color-border);
}

.permission-pane-head h3 {
  font-size: 17px
}

.permission-pane-head p {
  margin-top: 2px;
  font-size: 12px
}

.compact-page-switch {
  padding: 7px 9px;
  border-radius: 8px;
  background: #f8fafc;
}

.access-note {
  margin-top: 14px;
  padding: 10px 12px;
  border-radius: 8px;
  background: #f8fafc;
}

.permission-heading {
  margin: 17px 0 12px;
  padding: 0;
  border-bottom: 0;
}

.permission-heading strong {
  font-size: 14px
}

.permission-quick button,
.permission-group>header button {
  min-height: 28px;
  padding: 0 8px;
  border-radius: 6px;
  font-size: 11px;
}

.permission-groups {
  gap: 16px
}

.permission-group>header {
  margin-bottom: 8px
}

.permission-group>header strong {
  font-size: 13px
}

.permission-grid {
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 9px;
  padding: 12px;
  border: 1px solid var(--color-border);
  border-radius: 9px;
  background: #f9fafb;
}

.permission-grid>button {
  min-height: 58px;
  padding: 9px 10px;
  border: 1px solid transparent;
  border-radius: 7px;
  background: #fff;
}

.permission-grid>button:hover {
  border-color: #dfe3ea;
  background: #fff;
  box-shadow: none;
}

.permission-grid>button.is-selected {
  border-color: #cfd2ff;
  background: #f5f5ff;
  box-shadow: none;
}

.permission-grid>button>span:first-child {
  width: 20px;
  height: 20px;
  border-radius: 5px;
}

.permission-grid strong {
  font-size: 13px;
  font-weight: 600
}

.permission-grid code {
  margin-top: 2px;
  font-size: 9px
}

.permission-grid small {
  display: none
}

.authorization-footer-summary {
  margin-right: auto;
  color: var(--color-text-muted);
  font-size: 12px;
}

.authorization-footer-summary strong {
  color: var(--color-primary);
  font-size: 14px
}

.unsaved-hint {
  margin-right: 0
}

@media(max-width:700px) {
  .authorization {
    height: min(700px, calc(100dvh - 174px));
    min-height: 430px
  }

  .authorization-summary {
    margin: -17px -19px 0;
    padding: 10px 14px !important
  }

  .authorization-layout {
    margin: 0 -19px -17px
  }

  .page-tree {
    padding: 9px 10px;
    border-right: 0;
    border-bottom: 1px solid var(--color-border)
  }

  .page-tree-heading {
    padding: 0 4px 7px
  }

  .page-tree>button {
    min-height: 42px;
    margin: 0 5px 0 0;
    padding: 5px 8px
  }

  .page-tree>button.is-directory {
    display: none
  }

  .page-type-icon {
    width: 29px;
    height: 29px
  }

  .permission-panel {
    padding: 15px
  }

  .permission-pane-head {
    align-items: stretch;
    padding-bottom: 13px
  }

  .permission-grid {
    grid-template-columns: 1fr;
    padding: 9px
  }

  .permission-grid>button {
    min-height: 54px
  }

  .authorization-footer-summary {
    display: none
  }
}

/* ============ 授权弹窗按参考稿降低信息密度 ============ */
.authorization {
  font-size: 14px;
  -webkit-font-smoothing: auto
}

.authorization-summary {
  min-height: 64px !important;
  padding-block: 12px !important
}

.authorization-summary>span strong {
  font-size: 15px;
  font-weight: 600
}

.authorization-summary>span small {
  margin-top: 3px;
  font-size: 13px
}

.authorization-summary>div span {
  padding: 6px 10px !important;
  font-size: 12px !important;
  font-weight: 500
}

.page-search {
  padding: 16px
}

.page-search input {
  height: 40px;
  padding-left: 36px;
  font-size: 13px
}

.page-tree-heading {
  padding: 14px 18px 7px;
  font-size: 12px
}

.page-tree>button {
  min-height: 50px;
  padding-block: 8px
}

.page-tree>button.is-directory {
  min-height: 42px;
  margin-top: 8px
}

.page-tree>button>span:nth-child(2) strong {
  font-size: 14px;
  font-weight: 600
}

.page-tree>button>span:nth-child(2) small {
  margin-top: 2px;
  font-size: 12px
}

.page-count {
  min-width: 42px;
  height: 24px;
  padding: 0 8px;
  border: 1px solid var(--color-border);
  color: #8a94a6;
  background: #fff;
  font-size: 11px
}

.page-count.has-selected {
  border-color: #cfd2ff;
  color: var(--color-primary);
  background: #eef2ff
}

.permission-panel {
  padding: 24px
}

.permission-pane-head {
  padding-bottom: 18px
}

.permission-pane-head h3 {
  font-size: 18px;
  font-weight: 600
}

.permission-pane-head p {
  margin-top: 4px;
  font-size: 13px
}

.compact-page-switch>strong {
  font-size: 13px
}

.access-note {
  padding: 12px 14px;
  font-size: 13px
}

.permission-heading {
  margin: 20px 0 14px
}

.permission-heading strong {
  font-size: 15px
}

.permission-heading small {
  margin-top: 3px;
  font-size: 12px
}

.permission-quick button {
  min-height: 32px;
  padding-inline: 11px;
  font-size: 12px
}

.permission-group>header strong {
  font-size: 14px
}

.permission-group>header small {
  font-size: 11px
}

.permission-group>header>div {
  display: none
}

.permission-grid {
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
  padding: 16px
}

.permission-grid>button {
  min-height: 52px;
  padding: 10px 12px;
  gap: 9px
}

.permission-grid strong {
  font-size: 14px;
  font-weight: 500
}

.permission-grid code,
.permission-grid small {
  display: none
}

.authorization-footer-summary {
  font-size: 13px
}

.unsaved-hint {
  font-size: 12px
}

@media(max-width:700px) {
  .authorization-summary>span {
    display: none
  }

  .authorization-summary>div span {
    font-size: 12px !important
  }

  .page-tree>button>span:nth-child(2) strong {
    font-size: 13px
  }

  .page-tree>button>span:nth-child(2) small {
    display: none
  }

  .permission-panel {
    padding: 17px
  }

  .permission-pane-head h3 {
    font-size: 17px
  }

  .permission-grid {
    grid-template-columns: 1fr;
    padding: 12px
  }
}

/* ============ 授权目录折叠和内容切换 ============ */
.page-search {
  position: relative
}

.page-search>i {
  top: 50%;
  left: 28px;
  z-index: 1;
  transform: translateY(-50%);
  pointer-events: none;
}

.page-tree-list {
  display: grid;
  gap: 2px;
  padding: 0 8px
}

.page-tree-list>button {
  position: relative;
  display: grid;
  width: 100%;
  max-height: 64px;
  min-height: 50px;
  grid-template-columns: 31px minmax(0, 1fr) auto;
  align-items: center;
  gap: 9px;
  padding: 8px 9px 8px calc(9px + var(--depth, 0) * 20px);
  border: 0;
  border-radius: 7px;
  color: #536077;
  background: transparent;
  text-align: left;
  overflow: hidden;
  transform-origin: top center;
  transition: color 180ms ease, background-color 180ms ease;
}

.page-tree-list>button:hover {
  background: #f9fafb
}

.page-tree-list>button.is-active {
  color: var(--color-primary);
  background: #eef2ff
}

.page-tree-list>button.is-directory {
  min-height: 42px;
  margin-top: 6px;
  color: #6b7280
}

.page-tree-list>button>span:nth-child(2) {
  min-width: 0
}

.page-tree-list>button strong,
.page-tree-list>button small {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap
}

.page-tree-list>button strong {
  color: #273449;
  font-size: 14px;
  font-weight: 600
}

.page-tree-list>button small {
  margin-top: 2px;
  color: #7b8799;
  font-size: 12px
}

.page-tree-list>button small {
  font-weight: 600;
  transition: color 180ms ease
}

.page-tree-list>button.is-granted small {
  color: var(--color-status-success)
}

.page-tree-list>button:not(.is-granted) small {
  color: #8a94a6
}

.page-tree-list>button.is-active strong {
  color: var(--color-primary)
}

.page-tree-list>button.is-directory .page-type-icon {
  color: #f59e0b;
  background: #fff8e8;
}

.directory-collapse {
  display: grid;
  width: 28px;
  height: 28px;
  border: 0;
  border-radius: 7px;
  color: #7b8799;
  background: transparent;
  cursor: pointer;
  place-items: center;
}

.directory-collapse:hover {
  color: var(--color-primary);
  background: #fff
}

.directory-collapse:focus-visible {
  outline: 3px solid rgb(99 102 241 / 14%);
  outline-offset: 1px
}

.directory-collapse i {
  font-size: 11px;
  transition: transform 260ms ease-in-out
}

.directory-collapse.is-collapsed i {
  transform: rotate(-90deg)
}

.auth-tree-enter-active,
.auth-tree-leave-active {
  overflow: hidden;
  transition: max-height 260ms ease-in-out, min-height 260ms ease-in-out, margin 260ms ease-in-out, padding 260ms ease-in-out, opacity 190ms ease-in-out, transform 260ms ease-in-out !important;
}

.auth-tree-move {
  transition: transform 260ms ease-in-out !important
}

.auth-tree-enter-from,
.auth-tree-leave-to {
  max-height: 0 !important;
  min-height: 0 !important;
  margin-block: 0 !important;
  padding-block: 0 !important;
  opacity: 0;
  transform: translateY(-8px) scale(.985);
}

.auth-tree-leave-active {
  pointer-events: none
}

.permission-panel-content {
  min-height: 100%
}

/* ============ 操作权限批量选择按钮 ============ */
.authorization-summary {
  min-height: 58px !important
}

.permission-pane-head {
  padding-bottom: 12px
}

.permission-title-row {
  display: flex;
  min-width: 0;
  flex: 1;
  align-items: center;
  gap: 10px;
  flex-wrap: nowrap
}

.permission-title-row h3 {
  flex: 0 0 auto;
  white-space: nowrap
}

.access-note.is-inline {
  display: inline-flex;
  width: 238px;
  flex: 0 0 238px;
  margin: 0;
  padding: 8px 11px;
  border-radius: 8px;
  font-size: 12px;
  line-height: 1.5;
  white-space: nowrap;
  transition: color 180ms ease, background-color 180ms ease
}

.access-note.is-inline i {
  width: 24px;
  height: 24px;
  font-size: 11px
}

.access-note.is-inline.is-allowed {
  color: var(--color-status-success);
  background: var(--color-status-success-background)
}

.access-note.is-inline.is-allowed i {
  color: var(--color-status-success);
  background: #fff
}

.status-text-enter-active,
.status-text-leave-active {
  transition: opacity 100ms ease-in-out
}

.status-text-enter-from,
.status-text-leave-to {
  opacity: 0
}

.permission-quick button {
  display: inline-flex;
  min-height: 34px;
  align-items: center;
  justify-content: center;
  gap: 6px;
  padding: 0 12px;
  border: 1px solid #dedffd;
  border-radius: 9px;
  color: #555db0;
  background: #f3f3ff;
  cursor: pointer;
  font-size: 12px;
  font-weight: 600;
  transition: border-color 180ms ease, background-color 180ms ease, box-shadow 180ms ease, color 180ms ease;
}

.permission-quick button:hover:not(:disabled) {
  border-color: #c9cbf8;
  color: var(--color-primary);
  background: #fff;
  box-shadow: 0 8px 20px rgb(99 102 241 / 12%), 0 0 0 3px rgb(99 102 241 / 6%);
}

.permission-quick button.is-clear {
  color: var(--color-status-danger);
  background: var(--color-status-danger-background);
  border-color: rgb(196 79 102 / 16%)
}

.permission-quick button.is-clear:hover:not(:disabled) {
  border-color: rgb(196 79 102 / 28%);
  color: var(--color-status-danger);
  box-shadow: 0 8px 20px rgb(196 79 102 / 12%), 0 0 0 3px rgb(196 79 102 / 5%)
}

.permission-quick button:disabled {
  cursor: not-allowed;
  opacity: .48
}

@media(max-width:700px) {
  .page-search>i {
    left: 24px
  }

  .page-tree-list {
    display: flex;
    gap: 7px;
    padding: 0;
    overflow-x: auto
  }

  .page-tree-list>button {
    width: auto;
    min-width: max-content;
    min-height: 42px;
    padding: 5px 8px
  }

  .page-tree-list>button.is-directory {
    display: none
  }

  .page-tree-list>button small {
    display: none
  }

  .directory-collapse {
    display: none
  }
}

@media(prefers-reduced-motion:reduce) {

  .directory-collapse i,
  .auth-tree-enter-active,
  .auth-tree-leave-active,
  .auth-tree-move,
  .status-text-enter-active,
  .status-text-leave-active {
    transition-duration: .01ms !important
  }
}

/* ============ 页面开启后锁定基础查看权限 ============ */
.permission-grid>button.is-required:disabled {
  cursor: default;
  opacity: 1;
}

.permission-grid>button.is-required:disabled>span:first-child {
  color: var(--color-primary);
  border-color: rgb(99 102 241 / 20%);
  background: var(--color-tab-active-background);
}

/* ============ 角色详情头部网格 ============ */
.role-detail>header {
  grid-template-columns: 52px minmax(0, 1fr)
}

@media(max-width:520px) {
  .role-detail>header {
    grid-template-columns: 46px minmax(0, 1fr)
  }
}

/* ============ 本阶段统一角色管理视觉规范 ============ */
.role-page {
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

.role-page-header {
  gap: var(--space-6);
  margin-bottom: var(--space-5);
  padding-top: 0;
}

.role-stats {
  gap: var(--space-3);
}

.role-stats article {
  gap: var(--space-3);
  padding: var(--space-2) var(--space-4) var(--space-2) var(--space-2);
  border-color: var(--color-border);
  border-radius: var(--radius-card);
  background: var(--color-surface);
  box-shadow: var(--shadow-card);
}

.role-stats small {
  color: var(--color-text-muted);
  font-size: var(--font-size-secondary);
}

.role-stats strong {
  font-size: var(--font-size-metric);
}

.role-header-actions {
  gap: var(--space-3);
}

.role-search {
  min-height: var(--control-height-default);
  gap: var(--space-2);
  padding: 0 var(--space-3);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  background: var(--color-surface);
  box-shadow: var(--shadow-card);
}

.role-search input {
  min-height: calc(var(--control-height-default) - 2px);
  font-size: var(--font-size-body);
}

.role-toolbar {
  gap: var(--space-4);
  margin-bottom: var(--space-5);
}

.status-tabs {
  gap: var(--space-1);
  padding: var(--space-1);
  border-color: var(--color-border);
  border-radius: var(--radius-control);
  background: var(--color-surface);
  box-shadow: var(--shadow-card);
}

.tab-indicator {
  top: var(--space-1);
  left: var(--space-1);
  border-radius: var(--radius-small);
  background: var(--color-primary-soft);
  box-shadow: var(--shadow-navigation-active);
}

.status-tabs button {
  border-radius: var(--radius-small);
  font-size: var(--font-size-secondary);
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

.role-collection.is-grid {
  gap: var(--space-4);
}

.role-card,
.is-list .role-card {
  border-color: var(--color-border);
  border-radius: var(--radius-card);
  background: var(--color-surface);
  box-shadow: var(--shadow-card);
  transition: border-color 180ms ease-in-out, box-shadow 180ms ease-in-out;
}

.role-card {
  padding: var(--space-5);
}

.role-card:hover,
.is-list .role-card:hover {
  border-color: var(--color-hover-border);
  box-shadow: var(--shadow-card-hover);
}

.card-top {
  gap: var(--space-3);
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

.role-badges span,
.is-list .role-badges>div>span {
  min-height: 24px;
  padding: 0 var(--space-2);
  border-radius: var(--radius-round);
  font-size: var(--font-size-caption) !important;
  line-height: 24px;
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

.role-state {
  min-height: 280px;
  gap: var(--space-2);
  padding: var(--space-6);
  border: 1px dashed var(--color-border);
  border-radius: var(--radius-card);
  color: var(--color-text-muted);
  background: color-mix(in srgb, var(--color-surface) 72%, transparent);
}

.role-state>i {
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

.role-state>i.is-error {
  color: var(--color-danger);
  background: var(--color-danger-soft);
}

.role-state>strong {
  color: var(--color-heading);
  font-size: var(--font-size-card-title);
  font-weight: 600;
}

.role-state>span {
  max-width: 420px;
  font-size: var(--font-size-secondary);
  line-height: 1.6;
}

.role-state>button {
  min-height: var(--control-height-default);
  margin-top: var(--space-2);
  padding: 0 var(--space-4);
  border: 1px solid var(--color-primary);
  border-radius: var(--radius-control);
  color: var(--color-primary);
  background: var(--color-surface);
  font-size: var(--font-size-body);
  font-weight: 600;
  transition: var(--transition-hover);
}

.role-state>button:hover {
  border-color: var(--color-primary-hover);
  background: var(--color-primary-soft);
  box-shadow: var(--shadow-card);
}

.pagination-bar button {
  border-radius: var(--radius-control);
}

.pagination-bar {
  gap: var(--space-4);
  font-size: var(--font-size-secondary);
}

/* 授权弹窗左侧相当于页面内导航，使用统一导航反馈但不做位移。 */
.authorization {
  font-size: var(--font-size-body);
}

.authorization-summary>div span {
  border-radius: var(--radius-round) !important;
  font-size: var(--font-size-caption) !important;
}

.page-search input,
.page-search button {
  height: var(--control-height-default);
  border-radius: var(--radius-control);
  font-size: var(--font-size-body);
}

.page-tree-list {
  gap: var(--space-1);
}

.page-tree-list>button {
  gap: var(--space-2);
  padding-block: var(--space-2);
  border-radius: var(--radius-control);
  transition: color 180ms ease-in-out, background-color 180ms ease-in-out, box-shadow 180ms ease-in-out;
}

.page-tree-list>button:hover,
.page-tree-list>button.is-active {
  background: var(--color-navigation-active-background);
  transform: none;
}

.page-tree-list>button:hover:not(.is-active) {
  border-color: rgb(99 102 241 / 8%);
  background: var(--color-navigation-hover-background);
  box-shadow: none;
}

.page-tree-list>button.is-active {
  border-color: var(--color-navigation-active-border);
  color: var(--color-primary);
  box-shadow: inset 3px 0 0 var(--color-navigation-active-marker), var(--shadow-navigation-active);
}

.page-tree-list>button.is-active strong {
  color: var(--color-primary);
}

.page-tree-list>button.is-active .page-type-icon {
  color: var(--color-primary);
  background: var(--color-primary-soft);
}

.page-tree-list>button strong {
  font-size: var(--font-size-body);
}

.page-tree-list>button small,
.page-count,
.tree-divider {
  font-size: var(--font-size-caption);
}

.page-type-icon,
.directory-collapse,
.page-access-check {
  border-radius: var(--radius-small);
}

.permission-panel {
  padding: var(--space-6);
}

.permission-pane-head h3 {
  font-size: var(--font-size-section-title);
}

.permission-pane-head p,
.access-note,
.permission-heading small,
.permission-group>header small,
.authorization-footer-summary,
.unsaved-hint {
  font-size: var(--font-size-caption);
}

.permission-heading strong,
.permission-group>header strong,
.permission-grid strong {
  font-size: var(--font-size-body);
}

.permission-quick button,
.permission-group>header button {
  min-height: var(--control-height-small);
  padding: 0 var(--space-3);
  border-radius: var(--radius-small);
  font-size: var(--font-size-caption);
}

.permission-grid {
  gap: var(--space-3);
  padding: var(--space-4);
  border-radius: var(--radius-control);
}

.permission-grid>button {
  gap: var(--space-2);
  padding: var(--space-3);
  border-radius: var(--radius-small);
}

/* ============ 角色详情和编辑表单统一规范 ============ */
.role-detail {
  gap: var(--space-5);
  font-size: var(--font-size-body);
}

.role-detail>header {
  gap: var(--space-3);
  padding-bottom: var(--space-4);
  border-bottom-color: var(--color-divider);
}

.role-detail>header>span {
  border-radius: var(--radius-round);
  font-size: var(--font-size-card-title);
}

.role-detail h3 {
  font-size: var(--font-size-card-title);
  font-weight: 600;
}

.role-detail code,
.role-detail small {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

.role-detail-description {
  padding: var(--space-4);
  border-radius: var(--radius-control);
  background: var(--color-surface-muted);
}

.role-detail-description p,
.role-detail-fields strong {
  color: var(--color-text);
  font-size: var(--font-size-body);
  font-weight: 500;
}

.role-detail-fields {
  gap: var(--space-4);
}

.role-detail-fields>div {
  gap: var(--space-2);
  padding-bottom: var(--space-3);
  border-bottom-color: var(--color-divider);
}

.role-form {
  gap: var(--space-4);
  font-size: var(--font-size-body);
}

.role-form label>span,
.switch-row strong {
  color: var(--color-heading);
  font-size: var(--font-size-secondary);
  font-weight: 600;
}

.role-form input,
.role-form textarea {
  border-color: var(--color-border);
  border-radius: var(--radius-control);
  color: var(--color-text);
  font-size: var(--font-size-body);
}

.role-form input {
  min-height: var(--control-height-large);
}

.role-form textarea {
  min-height: 108px;
  padding: var(--space-3);
  line-height: 1.6;
}

.role-form input:focus,
.role-form textarea:focus {
  border-color: var(--color-primary);
  box-shadow: var(--shadow-focus);
}

.role-form label>small,
.app-form-caption {
  font-size: var(--font-size-caption);
}

.switch-row {
  gap: var(--space-4);
  padding: var(--space-3) var(--space-4);
  border-radius: var(--radius-control);
  background: var(--color-surface-muted);
}

.authorization-state {
  gap: var(--space-3);
  padding: var(--space-6);
  border-radius: var(--radius-control);
  color: var(--color-text-secondary);
  font-size: var(--font-size-body);
}

.authorization-state.is-error {
  color: var(--color-danger);
  background: var(--color-danger-soft);
}

@media (max-width: 700px) {
  .role-search {
    min-height: var(--control-height-large);
  }

  .view-switch button,
  .pagination-bar button {
    width: var(--control-height-large);
    height: var(--control-height-large);
  }

  .is-list .role-card {
    gap: var(--space-1) var(--space-3);
    padding: var(--space-3);
    border-radius: var(--radius-card);
  }

  .is-list .role-badges {
    gap: var(--space-2);
  }

  .is-list .role-badges>div>span {
    min-height: 24px;
    padding-inline: var(--space-2);
    font-size: var(--font-size-caption) !important;
  }

  .authorization-summary>div span {
    font-size: var(--font-size-caption) !important;
  }

  .authorization {
    height: min(720px, calc(100dvh - 150px));
  }

  .authorization-layout {
    min-height: 0;
  }

  .page-tree {
    padding: var(--space-3) var(--space-4);
  }

  .page-tree-heading {
    margin-bottom: var(--space-2);
  }

  .page-tree-list>button {
    min-height: var(--control-height-large);
    gap: var(--space-2);
    margin-right: var(--space-2);
    padding: 0 var(--space-3);
  }

  .page-tree-list>button.is-active {
    border-color: var(--color-navigation-active-border);
    box-shadow: var(--shadow-navigation-active);
  }

  .permission-panel {
    padding: var(--space-4) var(--space-4) calc(var(--space-8) + var(--space-6));
  }

  .permission-pane-head h3 {
    font-size: var(--font-size-card-title);
  }

  .permission-pane-head {
    gap: var(--space-3);
  }

  .access-note {
    min-height: var(--control-height-default);
    margin-top: 0;
    padding: var(--space-2) var(--space-3);
  }

  .compact-page-switch {
    min-height: var(--control-height-large);
    padding: var(--space-2) var(--space-3);
    border-radius: var(--radius-control);
  }

  .permission-heading {
    margin-top: var(--space-4);
  }

  .permission-grid {
    gap: var(--space-2);
    padding: var(--space-3);
  }

  .permission-grid>button {
    min-height: 52px;
    padding: var(--space-3);
  }

  .role-detail {
    gap: var(--space-4);
  }

  .role-detail-fields {
    gap: var(--space-3);
  }

  .role-form {
    gap: var(--space-3);
  }

  .role-state {
    min-height: 220px;
    padding: var(--space-5) var(--space-4);
  }
}
</style>
