<script setup lang="ts">
// 用户与权限页面，负责用户统计、搜索筛选、分页和详情查看

import {
  computed,
  nextTick,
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
import { useFormModalGuard } from '@/composables/useFormModalGuard'
import { useMessage } from '@/composables/useMessage'
import { useCurrentUser } from '@/composables/useCurrentUser'
import { useStoredViewMode } from '@/composables/useStoredViewMode'
import { appConfig } from '@/config/app'
import { getRoleList } from '@/modules/rbac/api'
import type { RoleItem } from '@/modules/rbac/types'
import { usePermissionStore } from '@/stores/permission'
import {
  deleteManagedUser,
  getUserList,
  reviewUser,
  updateManagedUser,
} from '@/modules/user-management/api'
import type {
  ManagedUser,
  UserReviewResult,
  UserStatus,
} from '@/modules/user-management/types'

type ViewMode = 'grid' | 'list'
type DetailTab = 'profile' | 'review'
type StatusAction = 'disable' | 'restore'

const users = ref<ManagedUser[]>([])
const isLoading = ref(false)
const isUpdating = ref(false)
const hasLoaded = ref(false)
const errorMessage = ref('')
const viewMode = useStoredViewMode('estrella.user-management.view-mode')
const selectedUser = ref<ManagedUser | null>(null)
const isDetailOpen = ref(false)
const detailTab = ref<DetailTab>('profile')
const contentVersion = ref(0)
const isReviewOpen = ref(false)
const reviewTarget = ref<ManagedUser | null>(null)
const reviewResult = ref<UserReviewResult>('approved')
const reviewReason = ref('')
const reviewError = ref('')
const isReviewSubmitting = ref(false)
const isStatusModalOpen = ref(false)
const statusAction = ref<StatusAction>('disable')
const statusTarget = ref<ManagedUser | null>(null)
const isStatusSubmitting = ref(false)
const deleteTarget = ref<ManagedUser | null>(null)
const isDeleteModalOpen = ref(false)
const isDeleteSubmitting = ref(false)
const roles = ref<RoleItem[]>([])
const isRoleModalOpen = ref(false)
const roleTarget = ref<ManagedUser | null>(null)
const selectedRoleId = ref('')
const isRoleLoading = ref(false)
const isRoleSubmitting = ref(false)
const roleError = ref('')

const {
  isDiscardOpen: isRoleDiscardOpen,
  captureInitialState: captureRoleInitialState,
  requestClose: requestCloseRoleModal,
  handleModelUpdate: handleRoleModelUpdate,
  discardChanges: discardRoleChanges,
  closeAfterSave: closeRoleAfterSave,
} = useFormModalGuard({
  isOpen: isRoleModalOpen,
  isSubmitting: isRoleSubmitting,
  getSnapshot: () => selectedRoleId.value,
})

const {
  isDiscardOpen: isReviewDiscardOpen,
  captureInitialState: captureReviewInitialState,
  requestClose: requestCloseReviewModal,
  handleModelUpdate: handleReviewModelUpdate,
  discardChanges: discardReviewChanges,
  closeAfterSave: closeReviewAfterSave,
} = useFormModalGuard({
  isOpen: isReviewOpen,
  isSubmitting: isReviewSubmitting,
  getSnapshot: () => ({ result: reviewResult.value, reason: reviewReason.value }),
})

const message = useMessage()
const { currentUser } = useCurrentUser()
const permissionStore = usePermissionStore()

const filters = reactive({
  keyword: '',
  status: '' as UserStatus | '',
  page: 1,
  pageSize: 12,
})

const pagination = reactive({ count: 0, totalPages: 1 })
const stats = reactive({ total: 0, active: 0, pending: 0 })

const statusTabs: Array<{ label: string; value: UserStatus | '' }> = [
  { label: '全部用户', value: '' },
  { label: '正常', value: 'active' },
  { label: '待审核', value: 'pending_review' },
  { label: '审核拒绝', value: 'rejected' },
  { label: '已停用', value: 'disabled' },
]

const pageSizeOptions = [
  { label: '每页 8 条', value: '8' },
  { label: '每页 12 条', value: '12' },
  { label: '每页 20 条', value: '20' },
]

let latestRequestId = 0
let searchTimer: ReturnType<typeof setTimeout> | null = null

const pageDescription = computed(() => {
  if (pagination.count === 0) return '共 0 位用户'
  const start = (filters.page - 1) * filters.pageSize + 1
  const end = Math.min(filters.page * filters.pageSize, pagination.count)
  return `显示 ${start}-${end}，共 ${pagination.count} 位用户`
})

const roleOptions = computed(() => [
  { label: '暂不分配角色', value: '' },
  ...roles.value.map((role) => ({
    label: `${role.name}（${role.code}）`,
    value: String(role.id),
    disabled: !role.is_active,
  })),
])

const selectedRole = computed(() => {
  return roles.value.find((role) => String(role.id) === selectedRoleId.value) || null
})

// ============ 获取用户统计 ============
async function loadStats() {
  try {
    const [all, active, review] = await Promise.all([
      getUserList({ page: 1, page_size: 1 }),
      getUserList({ status: 'active', page: 1, page_size: 1 }),
      getUserList({ status: 'pending_review', page: 1, page_size: 1 }),
    ])

    stats.total = all.data.count
    stats.active = active.data.count
    stats.pending = review.data.count
  } catch {
    // 统计失败不影响用户列表正常使用。
  }
}

// ============ 获取用户列表 ============
async function loadUsers() {
  const requestId = ++latestRequestId
  const isFirstLoad = !hasLoaded.value

  if (isFirstLoad) {
    isLoading.value = true
  } else {
    isUpdating.value = true
  }

  errorMessage.value = ''

  try {
    const result = await getUserList({
      keyword: filters.keyword.trim() || undefined,
      status: filters.status || undefined,
      page: filters.page,
      page_size: filters.pageSize,
    })

    if (requestId !== latestRequestId) return
    users.value = result.data.results
    filters.page = result.data.page
    pagination.count = result.data.count
    pagination.totalPages = Math.max(result.data.total_pages, 1)
    // 第一次进入页面直接显示数据，避免路由动画结束后再播放一次内容动画。
    if (!isFirstLoad) {
      contentVersion.value += 1
    }
  } catch (error) {
    if (requestId !== latestRequestId) return
    users.value = []
    errorMessage.value = getApiErrorMessage(error)
  } finally {
    if (requestId === latestRequestId) {
      isLoading.value = false
      isUpdating.value = false
      hasLoaded.value = true
    }
  }
}

// ============ 搜索、Tab 和分页 ============
function handleSearch() {
  if (searchTimer) clearTimeout(searchTimer)
  filters.page = 1
  loadUsers()
}

function clearSearch() {
  filters.keyword = ''
}

function selectStatus(status: UserStatus | '') {
  if (filters.status === status) return
  filters.status = status
  filters.page = 1
  loadUsers()
}

function changePageSize(value: string) {
  filters.pageSize = Number(value)
  filters.page = 1
  loadUsers()
}

function changeView(mode: ViewMode) {
  if (viewMode.value === mode) return
  viewMode.value = mode
}

async function refreshData() {
  if (isLoading.value || isUpdating.value) return

  await Promise.all([
    loadUsers(),
    loadStats(),
  ])
}

function changePage(page: number) {
  if (page < 1 || page > pagination.totalPages || page === filters.page || isLoading.value) return
  filters.page = page
  loadUsers()
}

// ============ 用户详情侧边弹出层 ============
function openUserDetail(user: ManagedUser) {
  selectedUser.value = user
  detailTab.value = 'profile'
  isDetailOpen.value = true
}

function handleUserAction(action: string, user: ManagedUser) {
  if (action === 'audit') {
    if (!canReviewUser(user)) return
    openReviewModal(user)
    return
  }

  if (action === 'disable' || action === 'restore') {
    if (!canChangeUserStatus(user)) return
    openStatusModal(user, action)
    return
  }

  if (action === 'assign-role') {
    if (!canAssignUserRole(user)) return
    openRoleModal(user)
    return
  }

  if (action === 'delete') {
    if (!canDeleteUser(user)) return
    openDeleteModal(user)
    return
  }

  selectedUser.value = user
  detailTab.value = action === 'review-info' ? 'review' : 'profile'
  isDetailOpen.value = true
}

function hasReviewInformation(user: ManagedUser) {
  return user.status === 'pending_review' || Boolean(user.reviewed_at || user.reviewed_by_name || user.review_reason)
}

function canReviewUser(user: ManagedUser) {
  return user.status === 'pending_review' && permissionStore.hasPermission('users.review')
}

function canChangeUserStatus(user: ManagedUser) {
  return permissionStore.hasPermission('users.update') && !user.is_root && user.id !== currentUser.value?.id
}

function canAssignUserRole(user: ManagedUser) {
  return permissionStore.hasPermission('users.update') &&
    permissionStore.hasPermission('roles.view') &&
    !user.is_root &&
    user.id !== currentUser.value?.id
}

function canDeleteUser(user: ManagedUser) {
  return permissionStore.hasPermission('users.delete') &&
    !user.is_root &&
    (user.status === 'pending_review' || user.status === 'rejected')
}

async function handleDetailAction(action: string) {
  if (!selectedUser.value) return

  const user = selectedUser.value
  isDetailOpen.value = false
  await nextTick()
  handleUserAction(action, user)
}

function getUserActions(user: ManagedUser) {
  const actions = [{ label: '查看用户资料', value: 'detail' }]

  if (hasReviewInformation(user)) {
    actions.push({ label: '查看审核信息', value: 'review-info' })
  }

  if (
    canReviewUser(user)
  ) {
    actions.unshift({ label: '审核用户', value: 'audit' })
  }

  const canChangeStatus = canChangeUserStatus(user)

  if (canChangeStatus && user.status === 'active') {
    actions.push({ label: '停用账号', value: 'disable' })
  }

  if (canChangeStatus && user.status === 'disabled') {
    actions.push({ label: '恢复账号', value: 'restore' })
  }

  const canAssignRole = canAssignUserRole(user)

  if (canAssignRole) {
    actions.push({ label: '分配角色', value: 'assign-role' })
  }

  if (canDeleteUser(user)) {
    actions.push({ label: '删除用户', value: 'delete' })
  }

  return actions
}

// ============ 分配用户角色 ============
async function loadRoles() {
  if (isRoleLoading.value) return

  isRoleLoading.value = true
  roleError.value = ''

  try {
    const result = await getRoleList({ page: 1, page_size: 100 })
    roles.value = result.data.results
  } catch (error) {
    roleError.value = getApiErrorMessage(error)
  } finally {
    isRoleLoading.value = false
  }
}

function openRoleModal(user: ManagedUser) {
  if (!canAssignUserRole(user)) return

  roleTarget.value = user
  selectedRoleId.value = user.role_id ? String(user.role_id) : ''
  roleError.value = ''
  captureRoleInitialState()
  isRoleModalOpen.value = true

  if (!roles.value.length) {
    loadRoles()
  }
}

async function submitRoleAssignment() {
  if (!roleTarget.value || isRoleSubmitting.value || !canAssignUserRole(roleTarget.value)) return

  const nextRoleId = selectedRoleId.value ? Number(selectedRoleId.value) : null

  if (nextRoleId === roleTarget.value.role_id) {
    message.info('用户权限没有变化')
    return
  }

  isRoleSubmitting.value = true
  roleError.value = ''

  try {
    const result = await updateManagedUser(roleTarget.value.id, {
      role_id: nextRoleId,
    })

    closeRoleAfterSave()
    message.success(result.message)
    await loadUsers()
  } catch (error) {
    roleError.value = getApiErrorMessage(error)
  } finally {
    isRoleSubmitting.value = false
  }
}

// ============ 停用和恢复用户 ============
function openStatusModal(user: ManagedUser, action: StatusAction) {
  if (!canChangeUserStatus(user)) return

  statusTarget.value = user
  statusAction.value = action
  isStatusModalOpen.value = true
}

async function submitStatusAction() {
  if (!statusTarget.value || isStatusSubmitting.value || !canChangeUserStatus(statusTarget.value)) return

  isStatusSubmitting.value = true

  try {
    const nextStatus = statusAction.value === 'disable' ? 'disabled' : 'active'
    const result = await updateManagedUser(statusTarget.value.id, { status: nextStatus })

    isStatusModalOpen.value = false
    message.success(result.message)

    await Promise.all([
      loadUsers(),
      loadStats(),
    ])
  } catch (error) {
    message.error(getApiErrorMessage(error))
  } finally {
    isStatusSubmitting.value = false
  }
}

// ============ 删除待审核或审核拒绝的用户 ============
function openDeleteModal(user: ManagedUser) {
  if (!canDeleteUser(user)) return

  deleteTarget.value = user
  isDeleteModalOpen.value = true
}

async function submitDeleteUser() {
  if (!deleteTarget.value || isDeleteSubmitting.value || !canDeleteUser(deleteTarget.value)) return

  isDeleteSubmitting.value = true

  try {
    const result = await deleteManagedUser(deleteTarget.value.id)

    isDeleteModalOpen.value = false
    message.success(result.message)

    await Promise.all([
      loadUsers(),
      loadStats(),
    ])
  } catch (error) {
    message.error(getApiErrorMessage(error))
  } finally {
    isDeleteSubmitting.value = false
  }
}

// ============ 审核用户 ============
function openReviewModal(user: ManagedUser) {
  if (!canReviewUser(user)) return

  reviewTarget.value = user
  reviewResult.value = 'approved'
  reviewReason.value = ''
  reviewError.value = ''
  captureReviewInitialState()
  isReviewOpen.value = true
}

function selectReviewResult(result: UserReviewResult) {
  reviewResult.value = result
  reviewError.value = ''
}

async function submitReview() {
  if (!reviewTarget.value || isReviewSubmitting.value || !canReviewUser(reviewTarget.value)) return

  const reason = reviewReason.value.trim()

  if (reviewResult.value === 'rejected' && !reason) {
    reviewError.value = '拒绝申请时必须填写原因'
    return
  }

  isReviewSubmitting.value = true
  reviewError.value = ''

  try {
    const result = await reviewUser(reviewTarget.value.id, {
      result: reviewResult.value,
      reason: reviewResult.value === 'rejected' ? reason : '',
    })

    closeReviewAfterSave()
    message.success(result.message)

    await Promise.all([
      loadUsers(),
      loadStats(),
    ])
  } catch (error) {
    const fieldErrors = getApiFieldErrors(error)

    reviewError.value = fieldErrors.reason || getApiErrorMessage(error)
  } finally {
    isReviewSubmitting.value = false
  }
}

// ============ 页面显示工具 ============
function getAvatarUrl(avatar: string | null) {
  if (!avatar) return ''
  if (avatar.startsWith('http://') || avatar.startsWith('https://')) return avatar
  return `${appConfig.apiBaseUrl}${avatar.startsWith('/') ? avatar : `/${avatar}`}`
}

function getInitials(user: ManagedUser) {
  return (user.nickname || user.username).trim().slice(0, 2).toUpperCase()
}

function handleAvatarError(user: ManagedUser) {
  user.avatar = null
}

function getRoleName(user: ManagedUser) {
  if (user.is_root) return '超级管理员'
  return user.role_name || '待分配'
}

function getRoleVariant(user: ManagedUser) {
  if (user.is_root) return 'info' as const
  return user.role_id ? 'success' as const : 'warning' as const
}

function getStatusVariant(user: ManagedUser) {
  if (user.status === 'active') return 'success' as const
  if (user.status === 'pending_review') return 'warning' as const
  if (user.status === 'rejected') return 'danger' as const
  return 'neutral' as const
}

function formatDate(value: string | null) {
  if (!value) return '暂无记录'

  return new Intl.DateTimeFormat('zh-CN',
    { year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' },
  ).format(new Date(value))
}

function formatRelativeTime(value: string | null) {
  if (!value) return '暂无登录'

  const elapsed = Date.now() - new Date(value).getTime()
  if (!Number.isFinite(elapsed) || elapsed < 60_000) return '刚刚'

  const minutes = Math.floor(elapsed / 60_000)
  if (minutes < 60) return `${minutes}分钟前`

  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours}小时前`

  const days = Math.floor(hours / 24)
  if (days < 30) return `${days}天前`

  return new Intl.DateTimeFormat('zh-CN', {
    month: '2-digit',
    day: '2-digit',
  }).format(new Date(value))
}

onMounted(() => {
  loadUsers()
  loadStats()
})

watch(
  () => filters.keyword,
  () => {
    if (searchTimer) clearTimeout(searchTimer)

    searchTimer = setTimeout(() => {
      filters.page = 1
      loadUsers()
    }, 150)
  },
)

onUnmounted(() => {
  if (searchTimer) clearTimeout(searchTimer)
})
</script>

<template>
  <section class="user-page">
    <!-- ============ 统计和搜索 ============ -->
    <header class="page-header">
      <div class="stats">
        <AppStatCard label="总用户数" :value="stats.total" icon="bi bi-people" />
        <AppStatCard label="正常账号" :value="stats.active" icon="bi bi-check-circle" variant="success" />
        <AppStatCard label="待审核" :value="stats.pending" icon="bi bi-clock" variant="warning" />
      </div>

      <form class="search-box" @submit.prevent="handleSearch">
        <i class="bi bi-search" aria-hidden="true"></i>
        <input v-model="filters.keyword" type="search" placeholder="搜索昵称、用户名或邮箱" aria-label="搜索用户" />
        <button v-if="filters.keyword" type="button" aria-label="清空搜索" @click="clearSearch">
          <i class="bi bi-x-lg" aria-hidden="true"></i>
        </button>
      </form>
    </header>

    <!-- ============ 状态 Tab 和视图切换 ============ -->
    <div class="toolbar">
      <AppTabs :model-value="filters.status" :options="statusTabs" aria-label="用户状态"
        @update:model-value="selectStatus($event as UserStatus | '')" />

      <div class="view-actions">
        <span class="update-status" :class="{ 'is-visible': isUpdating }" aria-live="polite">
          <i class="bi bi-arrow-repeat" aria-hidden="true"></i>
          更新中
        </span>

        <AppSelect :model-value="String(filters.pageSize)" :options="pageSizeOptions" aria-label="每页显示数量"
          @update:model-value="changePageSize" />
        <div class="view-controls">
          <AppRefreshButton label="刷新用户数据" :disabled="isLoading" :loading="isUpdating"
            @refresh="refreshData" />
          <div class="view-switch" aria-label="列表显示方式">
            <button type="button" aria-label="卡片视图" :class="{ 'is-active': viewMode === 'grid' }"
              @click="changeView('grid')"><i class="bi bi-grid" aria-hidden="true"></i></button>
            <button type="button" aria-label="列表视图" :class="{ 'is-active': viewMode === 'list' }"
              @click="changeView('list')"><i class="bi bi-list-ul" aria-hidden="true"></i></button>
          </div>
        </div>
      </div>
    </div>

    <!-- ============ 用户卡片和切换过渡 ============ -->
    <Transition name="app-fade-slide" mode="out-in">
      <div :key="contentVersion" class="content-switch">
        <Transition name="app-fade" mode="out-in">
          <div v-if="!isLoading && !errorMessage && users.length" :key="viewMode" class="user-collection"
            :class="`is-${viewMode}`">
            <article v-for="user in users" :key="user.id" class="user-card" tabindex="0" @click="openUserDetail(user)"
              @keydown.enter="openUserDetail(user)">
              <div class="card-top">
                <span class="avatar-wrap">
                  <img v-if="user.avatar" :src="getAvatarUrl(user.avatar)" alt="" @error="handleAvatarError(user)" />
                  <span v-else class="user-avatar">{{ getInitials(user) }}</span>
                  <span class="status-dot" :class="`dot-${user.status}`"></span>
                </span>
                <AppSelect model-value="" variant="icon" aria-label="用户快捷操作" :options="getUserActions(user)" @click.stop
                  @update:model-value="handleUserAction($event, user)">
                  <template #trigger>
                    <i class="bi bi-three-dots" aria-hidden="true"></i>
                  </template>
                </AppSelect>
              </div>

              <div class="user-info">
                <h2>
                  <span>{{ user.nickname || user.username }}</span>
                  <AppStatusBadge class="mobile-list-role" :variant="getRoleVariant(user)" compact>{{ getRoleName(user)
                  }}
                  </AppStatusBadge>
                </h2>
                <p>{{ user.email || '未填写邮箱' }}</p>
              </div>
              <div class="card-facts">
                <span><small>权限状态</small>
                  <AppStatusBadge :variant="getRoleVariant(user)">{{
                    getRoleName(user) }}</AppStatusBadge>
                </span>
                <span><small>账号状态</small>
                  <AppStatusBadge :variant="getStatusVariant(user)">{{
                    user.status_label }}</AppStatusBadge>
                </span>
                <span><small>用户名</small><strong>{{ user.username }}</strong></span>
              </div>

              <footer class="card-footer">
                <span><i class="bi bi-clock" aria-hidden="true"></i>{{ formatRelativeTime(user.last_login) }}</span>
                <strong>查看详情 <i class="bi bi-arrow-right" aria-hidden="true"></i></strong>
              </footer>
            </article>
          </div>

          <!-- ============ 加载、错误和空数据 ============ -->
          <div v-else class="list-state">
            <template v-if="isLoading">
              <i class="bi bi-arrow-repeat loading-icon" aria-hidden="true"></i>
              <strong>正在加载用户</strong><span>正在获取最新用户信息。</span>
            </template>
            <template v-else-if="errorMessage">
              <i class="bi bi-exclamation-circle error-icon" aria-hidden="true"></i>
              <strong>用户列表加载失败</strong><span>{{ errorMessage }}</span>
              <button type="button" @click="loadUsers">重新加载</button>
            </template>
            <template v-else>
              <i class="bi bi-person-x" aria-hidden="true"></i>
              <strong>没有符合条件的用户</strong><span>可以切换状态或调整搜索内容。</span>
            </template>
          </div>
        </Transition>
      </div>
    </Transition>

    <!-- ============ 分页 ============ -->
    <footer class="pagination-bar">
      <span>{{ pageDescription }}</span>
      <div>
        <button type="button" :disabled="filters.page <= 1 || isLoading" @click="changePage(filters.page - 1)">
          <i class="bi bi-chevron-left" aria-hidden="true"></i>
        </button>
        <strong>{{ filters.page }} / {{ pagination.totalPages }}</strong>
        <button type="button" :disabled="filters.page >= pagination.totalPages || isLoading"
          @click="changePage(filters.page + 1)">
          <i class="bi bi-chevron-right" aria-hidden="true"></i>
        </button>
      </div>
    </footer>

    <!-- ============ 用户详情侧边弹出层 ============ -->
    <AppModal v-model="isDetailOpen" title="用户详情" size="medium">
      <div v-if="selectedUser" class="detail-content">
        <div class="detail-profile">
          <img v-if="selectedUser.avatar" :src="getAvatarUrl(selectedUser.avatar)" alt="当前用户头像"
            @error="handleAvatarError(selectedUser)" />
          <span v-else>{{ getInitials(selectedUser) }}</span>
          <div>
            <h3>{{ selectedUser.nickname || selectedUser.username }}</h3>
            <p>{{ selectedUser.email || '未填写邮箱' }}</p>
          </div>
        </div>

        <div class="detail-tabs">
          <button type="button" :class="{ 'is-active': detailTab === 'profile' }"
            @click="detailTab = 'profile'">用户资料</button>
          <button v-if="hasReviewInformation(selectedUser)" type="button"
            :class="{ 'is-active': detailTab === 'review' }" @click="detailTab = 'review'">审核信息</button>
        </div>

        <Transition name="app-fade-slide" mode="out-in">
          <dl v-if="detailTab === 'profile'" key="profile" class="detail-list">
            <div>
              <dt>用户名</dt>
              <dd>{{ selectedUser.username }}</dd>
            </div>
            <div>
              <dt>昵称</dt>
              <dd>{{ selectedUser.nickname || '未填写' }}</dd>
            </div>
            <div>
              <dt>邮箱</dt>
              <dd>{{ selectedUser.email || '未填写' }}</dd>
            </div>
            <div>
              <dt>账号状态</dt>
              <dd>
                <AppStatusBadge :variant="getStatusVariant(selectedUser)">{{
                  selectedUser.status_label }}</AppStatusBadge>
              </dd>
            </div>
            <div>
              <dt>权限状态</dt>
              <dd>
                <AppStatusBadge :variant="getRoleVariant(selectedUser)">{{
                  getRoleName(selectedUser) }}</AppStatusBadge>
              </dd>
            </div>
            <div>
              <dt>最近登录</dt>
              <dd>{{ formatDate(selectedUser.last_login) }}</dd>
            </div>
            <div>
              <dt>注册时间</dt>
              <dd>{{ formatDate(selectedUser.created_at) }}</dd>
            </div>
          </dl>
          <dl v-else key="review" class="detail-list">
            <div>
              <dt>审核时间</dt>
              <dd>{{ formatDate(selectedUser.reviewed_at) }}</dd>
            </div>
            <div>
              <dt>审核人</dt>
              <dd>{{ selectedUser.reviewed_by_name || '暂无记录' }}</dd>
            </div>
            <div class="detail-full">
              <dt>审核说明</dt>
              <dd>{{ selectedUser.review_reason || '暂无说明' }}</dd>
            </div>
          </dl>
        </Transition>
      </div>

      <template v-if="selectedUser" #footer>
        <button v-if="canReviewUser(selectedUser)" class="detail-action-button" type="button"
          @click="handleDetailAction('audit')">审核用户</button>
        <button v-if="canAssignUserRole(selectedUser)" class="detail-action-button" type="button"
          @click="handleDetailAction('assign-role')">分配角色</button>
        <button v-if="canChangeUserStatus(selectedUser) && selectedUser.status === 'active'"
          class="detail-action-button is-danger" type="button" @click="handleDetailAction('disable')">停用账号</button>
        <button v-if="canChangeUserStatus(selectedUser) && selectedUser.status === 'disabled'"
          class="detail-action-button" type="button" @click="handleDetailAction('restore')">恢复账号</button>
        <button v-if="canDeleteUser(selectedUser)" class="detail-action-button is-danger" type="button"
          @click="handleDetailAction('delete')">删除用户</button>
      </template>
    </AppModal>

    <!-- ============ 分配用户角色弹出层 ============ -->
    <AppModal :model-value="isRoleModalOpen" title="分配角色" size="small"
      :close-disabled="isRoleSubmitting" @update:model-value="handleRoleModelUpdate">
      <div v-if="roleTarget" class="role-assignment">
        <div class="role-user">
          <img v-if="roleTarget.avatar" :src="getAvatarUrl(roleTarget.avatar)" alt="用户头像"
            @error="handleAvatarError(roleTarget)" />
          <span v-else>{{ getInitials(roleTarget) }}</span>
          <div>
            <h3>{{ roleTarget.nickname || roleTarget.username }}</h3>
            <p>{{ roleTarget.username }} · {{ roleTarget.email || '未填写邮箱' }}</p>
          </div>
        </div>

        <div class="role-field">
          <label>用户角色</label>
          <AppSelect v-model="selectedRoleId" :options="roleOptions" placeholder="请选择用户角色" aria-label="选择用户角色"
            :disabled="isRoleLoading || isRoleSubmitting" />
          <small v-if="isRoleLoading">正在加载角色...</small>
          <small v-else-if="selectedRole">{{ selectedRole.description || '这个角色暂时没有说明' }}</small>
          <small v-else>清除角色后，该用户将处于待分配状态。</small>
        </div>

        <p v-if="roleError" class="role-error">
          {{ roleError }}
          <button v-if="!roles.length" type="button" @click="loadRoles">重新加载</button>
        </p>
      </div>

      <template #footer>
        <button class="modal-secondary-button" type="button" :disabled="isRoleSubmitting"
          @click="requestCloseRoleModal">取消</button>
        <button class="modal-primary-button" type="button"
          :disabled="isRoleLoading || isRoleSubmitting || Boolean(roleError && !roles.length)"
          @click="submitRoleAssignment">
          <i v-if="isRoleSubmitting" class="bi bi-arrow-repeat loading-icon" aria-hidden="true"></i>
          {{ isRoleSubmitting ? '正在保存' : '保存角色' }}
        </button>
      </template>
    </AppModal>

    <AppConfirmModal v-model="isRoleDiscardOpen" title="放弃角色修改" heading="确定关闭角色分配？"
      description="当前选择的角色还没有保存，关闭后本次修改将会丢失。" variant="danger"
      icon="bi bi-exclamation-circle" confirm-text="放弃修改" cancel-text="继续编辑"
      @confirm="discardRoleChanges" />

    <!-- ============ 停用和恢复确认弹出层 ============ -->
    <AppConfirmModal v-if="statusTarget" v-model="isStatusModalOpen"
      :title="statusAction === 'disable' ? '停用账号' : '恢复账号'"
      :heading="statusAction === 'disable' ? '确认停用这个账号？' : '确认恢复这个账号？'"
      :subject="statusTarget.nickname || statusTarget.username"
      :description="statusAction === 'disable' ? '停用后将无法继续登录和使用系统。' : '恢复后可以重新登录和使用系统。'"
      :variant="statusAction === 'disable' ? 'danger' : 'success'"
      :icon="statusAction === 'disable' ? 'bi bi-person-x' : 'bi bi-person-check'"
      :confirm-text="statusAction === 'disable' ? '确认停用' : '确认恢复'" :loading="isStatusSubmitting"
      @confirm="submitStatusAction" />

    <!-- ============ 删除用户确认弹出层 ============ -->
    <AppConfirmModal v-if="deleteTarget" v-model="isDeleteModalOpen" title="删除用户" heading="确认删除这个用户？"
      :subject="deleteTarget.nickname || deleteTarget.username" description="删除后用户资料和申请记录将被移除，此操作不可撤销。" variant="danger"
      confirm-text="确认删除" loading-text="正在删除" :loading="isDeleteSubmitting" @confirm="submitDeleteUser" />

    <!-- ============ 用户审核弹出层 ============ -->
    <AppModal :model-value="isReviewOpen" title="审核用户" size="small"
      :close-disabled="isReviewSubmitting" @update:model-value="handleReviewModelUpdate">
      <div v-if="reviewTarget" class="review-content">
        <div class="review-user">
          <img v-if="reviewTarget.avatar" :src="getAvatarUrl(reviewTarget.avatar)" alt="待审核用户头像"
            @error="handleAvatarError(reviewTarget)" />
          <span v-else>{{ getInitials(reviewTarget) }}</span>
          <div>
            <h3>{{ reviewTarget.nickname || reviewTarget.username }}</h3>
            <p>{{ reviewTarget.username }} · {{ reviewTarget.email || '未填写邮箱' }}</p>
          </div>
        </div>

        <div class="review-choice" role="radiogroup" aria-label="审核结果">
          <button type="button" role="radio" :aria-checked="reviewResult === 'approved'"
            :class="{ 'is-active is-approved': reviewResult === 'approved' }" @click="selectReviewResult('approved')">
            <i class="bi bi-check-circle" aria-hidden="true"></i>
            <span><strong>审核通过</strong><small>用户可以正常登录和使用系统</small></span>
          </button>

          <button type="button" role="radio" :aria-checked="reviewResult === 'rejected'"
            :class="{ 'is-active is-rejected': reviewResult === 'rejected' }" @click="selectReviewResult('rejected')">
            <i class="bi bi-x-circle" aria-hidden="true"></i>
            <span><strong>审核拒绝</strong><small>保留申请记录并禁止登录</small></span>
          </button>
        </div>

        <Transition name="app-fade">
          <div v-if="reviewResult === 'rejected'" class="reason-field">
            <label for="review-reason">拒绝原因</label>
            <textarea id="review-reason" v-model="reviewReason" maxlength="500" rows="4" placeholder="请填写拒绝申请的原因"
              @input="reviewError = ''"></textarea>
            <span>{{ reviewReason.length }} / 500</span>
          </div>
        </Transition>

        <p v-if="reviewError" class="review-error">{{ reviewError }}</p>
      </div>

      <template #footer>
        <button class="modal-secondary-button" type="button" :disabled="isReviewSubmitting"
          @click="requestCloseReviewModal">取消</button>
        <button class="modal-primary-button" type="button" :disabled="isReviewSubmitting" @click="submitReview">
          <i v-if="isReviewSubmitting" class="bi bi-arrow-repeat loading-icon" aria-hidden="true"></i>
          {{ isReviewSubmitting ? '正在提交' : '确认审核' }}
        </button>
      </template>
    </AppModal>

    <AppConfirmModal v-model="isReviewDiscardOpen" title="放弃审核修改" heading="确定关闭用户审核？"
      description="当前审核选择还没有提交，关闭后本次修改将会丢失。" variant="danger"
      icon="bi bi-exclamation-circle" confirm-text="放弃修改" cancel-text="继续审核"
      @confirm="discardReviewChanges" />
  </section>
</template>

<style scoped>
/* ============ 页面、统计和搜索 ============ */
.user-page {
  display: flex;
  width: 100%;
  min-height: var(--admin-page-min-height);
  margin: 0 auto;
  flex-direction: column;
}

.page-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-6);
  margin-bottom: var(--space-5);
}

.stats {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
}

.stat-card {
  display: flex;
  align-items: center;
  min-width: 150px;
  min-height: 64px;
  gap: var(--space-3);
  padding: var(--space-2) var(--space-4) var(--space-2) var(--space-2);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-card);
  background: var(--color-surface);
  box-shadow: var(--shadow-card);
}

.stat-icon {
  display: grid;
  width: 42px;
  height: 42px;
  border-radius: 50%;
  font-size: 18px;
  place-items: center;
}

.stat-all {
  color: var(--color-primary);
  background: #eeeeff;
}

.stat-active {
  color: #168667;
  background: #eaf8f3;
}

.stat-pending {
  color: #a66c13;
  background: #fff4df;
}

.stat-card small {
  display: block;
  color: var(--color-text-muted);
  font-size: var(--font-size-secondary);
}

.stat-card strong {
  display: block;
  margin-top: 2px;
  color: var(--color-heading);
  font-size: var(--font-size-metric);
  line-height: 1.2;
}

.search-box {
  display: flex;
  align-items: center;
  width: min(330px, 100%);
  min-height: var(--control-height-default);
  padding: 0 var(--space-3);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  background: var(--color-surface);
  box-shadow: var(--shadow-card);
}

.search-box>i {
  color: #8a94a6;
}

.search-box input {
  min-width: 0;
  flex: 1;
  padding: var(--space-2) var(--space-3);
  border: 0;
  outline: 0;
  background: transparent;
}

.search-box button {
  display: grid;
  width: 30px;
  height: 30px;
  border: 0;
  border-radius: 50%;
  color: #8a94a6;
  background: transparent;
  cursor: pointer;
  place-items: center;
}

/* ============ Tab 和视图切换 ============ */
.toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-4);
  margin-bottom: var(--space-5);
}

.status-tabs {
  position: relative;
  display: grid;
  grid-template-columns: repeat(5, minmax(88px, 1fr));
  gap: var(--space-1);
  padding: var(--space-1);
  overflow: hidden;
  border: 1px solid rgb(226 232 240 / 65%);
  border-radius: var(--radius-control);
  background: var(--color-surface);
  box-shadow: var(--shadow-card);
}

.tab-indicator {
  position: absolute;
  z-index: 0;
  top: var(--space-1);
  left: var(--space-1);
  width: calc((100% - 30px) / 5);
  height: 36px;
  border-radius: var(--radius-small);
  background: var(--color-primary-soft);
  box-shadow: var(--shadow-navigation-active);
  transform: translateX(calc(var(--tab-index) * (100% + 5px)));
  transition: transform 300ms ease-in-out;
}

.status-tabs button {
  position: relative;
  z-index: 1;
  min-height: 36px;
  padding: 0 14px;
  border: 0;
  border-radius: var(--radius-small);
  color: #7a8597;
  background: transparent;
  cursor: pointer;
  font-size: 13px;
  font-weight: 600;
  transition: color 220ms ease-in-out;
}

.status-tabs button:hover,
.status-tabs button.is-active {
  color: var(--color-primary);
}

.view-actions,
.view-controls,
.view-switch {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.update-status {
  display: inline-flex;
  width: 54px;
  align-items: center;
  justify-content: flex-end;
  gap: 6px;
  color: #7b8495;
  font-size: 12px;
  opacity: 0;
  visibility: hidden;
  transition: opacity 160ms ease-in-out, visibility 160ms ease-in-out;
}

.update-status.is-visible {
  opacity: 1;
  visibility: visible;
}

.update-status i {
  color: var(--color-primary);
  animation: loading-rotate 800ms linear infinite;
}

.view-switch button {
  display: grid;
  width: 40px;
  height: 40px;
  border: 0;
  border-radius: var(--radius-control);
  color: #8a94a6;
  background: transparent;
  cursor: pointer;
  place-items: center;
}

.view-switch button:hover,
.view-switch button.is-active {
  color: var(--color-primary);
  background: white;
  box-shadow: var(--shadow-card);
}

/* ============ 用户卡片 ============ */
.user-collection.is-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--space-4);
}

.content-switch {
  min-height: 0;
}

.user-card {
  min-width: 0;
  padding: var(--space-5);
  border: 1px solid transparent;
  border-radius: var(--radius-card);
  outline: 0;
  background: var(--color-surface);
  box-shadow: var(--shadow-card);
  cursor: pointer;
  transition: border-color 240ms ease-in-out, box-shadow 240ms ease-in-out, transform 240ms ease-in-out;
}

.user-card:hover,
.user-card:focus-visible {
  border-color: rgb(99 102 241 / 30%);
  box-shadow: 0 12px 34px rgb(99 102 241 / 11%), inset 0 0 0 1px rgb(99 102 241 / 5%);
  transform: none;
}

.card-top {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.avatar-wrap {
  position: relative;
  display: block;
  width: 54px;
  height: 54px;
}

.avatar-wrap img,
.user-avatar {
  display: grid;
  width: 54px;
  height: 54px;
  border-radius: 50%;
  object-fit: cover;
  place-items: center;
}

.user-avatar {
  color: #5d63b6;
  background: #eeeeff;
  font-size: 16px;
  font-weight: 700;
}

.status-dot {
  position: absolute;
  right: -1px;
  bottom: -1px;
  width: 15px;
  height: 15px;
  border: 3px solid white;
  border-radius: 50%;
}

.dot-active {
  background: #16a37b;
  box-shadow: 0 0 0 2px rgb(22 163 123 / 13%), 0 0 8px rgb(22 163 123 / 24%);
}

.dot-pending_review {
  background: #d39831;
  box-shadow: 0 0 0 2px rgb(211 152 49 / 14%), 0 0 8px rgb(211 152 49 / 20%);
}

.dot-disabled {
  background: #9b7a84;
  box-shadow: 0 0 0 2px rgb(155 122 132 / 12%);
}

.dot-rejected {
  background: #c44f66;
  box-shadow: 0 0 0 2px rgb(196 79 102 / 13%), 0 0 8px rgb(196 79 102 / 20%);
}

.card-top>button {
  display: grid;
  width: 34px;
  height: 34px;
  border: 0;
  border-radius: var(--radius-small);
  color: #8490a3;
  background: #f7f8fa;
  cursor: pointer;
  place-items: center;
}

.user-info {
  margin-top: 14px;
}

.user-info h2 {
  margin: 0;
  overflow: hidden;
  color: var(--color-heading);
  font-size: var(--font-size-body);
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.mobile-list-role {
  display: none;
}

.user-info p {
  margin: 4px 0 0;
  overflow: hidden;
  color: #6f7b8f;
  font-size: 13px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.role-badge {
  display: inline-flex;
  min-height: 26px;
  align-items: center;
  margin-top: var(--space-3);
  padding: 0 var(--space-2);
  border-radius: var(--radius-round);
  font-size: var(--font-size-caption);
  font-weight: 700;
}

.role-root {
  color: #555bb2;
  background: #eeeeff;
}

.role-assigned {
  color: #157b62;
  background: #eaf8f3;
}

.role-unassigned {
  color: #9b6715;
  background: #fff5df;
}

.card-facts {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
  margin-top: 16px;
  padding-top: 14px;
  border-top: 1px solid #edf0f5;
}

.card-facts small {
  display: block;
  color: #7f8a9d;
  font-size: 12px;
}

.card-facts strong {
  display: block;
  margin-top: 3px;
  overflow: hidden;
  color: #465368;
  font-size: 13px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.card-facts .role-badge,
.card-facts .status-text {
  display: inline-flex;
  min-height: 23px;
  align-items: center;
  margin-top: 3px;
  padding: 0 8px;
  border-radius: var(--radius-round);
  font-size: 12px;
  font-weight: 700;
}

.card-facts .role-root {
  color: #555bb2;
  background: #eeeeff;
}

.card-facts .role-assigned {
  color: #157b62;
  background: #eaf8f3;
}

.card-facts .role-unassigned {
  color: #9b6715;
  background: #fff5df;
}

.card-facts .text-active {
  color: #16805b;
  background: #eaf8f3;
}

.card-facts .text-pending_review {
  color: #a66c13;
  background: #fff5df;
}

.card-facts .text-disabled {
  color: #a14d5e;
  background: #fbeef1;
}

.card-facts .text-rejected {
  color: #c44f66;
  background: #fff0f3;
}

.card-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-top: 15px;
  padding-top: 13px;
  border-top: 1px solid #edf0f5;
}

.card-footer span {
  display: flex;
  align-items: center;
  gap: var(--space-1);
  color: #7f899b;
  font-size: 12px;
}

.card-footer strong {
  display: flex;
  align-items: center;
  gap: var(--space-1);
  color: var(--color-primary);
  font-size: 12px;
  opacity: 0;
  transform: translateX(-4px);
  transition: opacity 180ms ease-in-out, transform 180ms ease-in-out;
}

.user-card:hover .card-footer strong,
.user-card:focus-visible .card-footer strong {
  opacity: 1;
  transform: none;
}

/* ============ 卡片式身份信息放在头像右侧 ============ */
.user-collection.is-grid .user-card {
  display: grid;
  grid-template-columns: 54px minmax(0, 1fr) 34px;
  align-items: center;
  gap: 0 12px;
}

.user-collection.is-grid .card-top {
  display: contents;
}

.user-collection.is-grid .avatar-wrap {
  grid-column: 1;
  grid-row: 1;
}

.user-collection.is-grid .card-top>.app-select {
  grid-column: 3;
  grid-row: 1;
  align-self: center;
}

.user-collection.is-grid .user-info {
  grid-column: 2;
  grid-row: 1;
  min-width: 0;
  margin: 0;
}

.user-collection.is-grid .card-facts,
.user-collection.is-grid .card-footer {
  grid-column: 1 / -1;
}

/* ============ 列表视图 ============ */
.user-collection.is-list {
  display: grid;
  gap: var(--space-3);
}

.is-list .user-card {
  display: grid;
  grid-template-columns: 60px minmax(190px, 1fr) minmax(0, 1.4fr) 34px;
  align-items: center;
  gap: var(--space-4);
  padding: var(--space-3) var(--space-4);
}

.is-list .card-top {
  display: contents;
}

.is-list .avatar-wrap {
  grid-column: 1;
  width: 46px;
  height: 46px;
}

.is-list .avatar-wrap img,
.is-list .user-avatar {
  width: 46px;
  height: 46px;
}

.is-list .card-top>.app-select {
  grid-column: 4;
  grid-row: 1;
}

.is-list .user-info {
  grid-column: 2;
  grid-row: 1;
  margin: 0;
}

.is-list .card-facts {
  grid-column: 3;
  grid-row: 1;
  margin: 0;
  padding: 0;
  border: 0;
}

.is-list .card-footer {
  display: none;
}

/* ============ 状态和分页 ============ */
.loading-icon {
  animation: loading-rotate 800ms linear infinite;
}

@keyframes loading-rotate {
  to {
    transform: rotate(360deg);
  }
}

.pagination-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-4);
  margin-top: auto;
  padding: 20px 2px 0;
  color: #7b8495;
  font-size: 13px;
}

.pagination-bar>div {
  display: flex;
  align-items: center;
  gap: 10px;
}

.pagination-bar button {
  display: grid;
  width: 36px;
  height: 36px;
  border: 1px solid #dfe4ee;
  border-radius: var(--radius-control);
  color: #596274;
  background: white;
  cursor: pointer;
  place-items: center;
}

.pagination-bar button:disabled {
  cursor: not-allowed;
  opacity: .4;
}

.pagination-bar strong {
  min-width: 58px;
  color: #596274;
  text-align: center;
}

/* ============ 用户详情弹出层 ============ */
.detail-content {
  min-height: min(400px, calc(100dvh - 190px));
}

.detail-action-button {
  display: inline-flex;
  min-height: var(--control-height-default);
  align-items: center;
  justify-content: center;
  padding: 0 14px;
  border: 0;
  border-radius: var(--radius-control);
  color: #555bb2;
  background: #eeeeff;
  font-size: var(--font-size-body);
  font-weight: 600;
  transition: background-color 180ms ease, color 180ms ease
}

.detail-action-button:hover {
  color: var(--color-primary);
  background: #e5e5ff
}

.detail-action-button.is-danger {
  color: var(--color-status-danger);
  background: var(--color-status-danger-background)
}

.detail-action-button.is-danger:hover {
  background: #ffe4e9
}

.detail-profile {
  display: flex;
  align-items: center;
  gap: 14px;
  padding-bottom: 22px;
}

.detail-profile>img,
.detail-profile>span {
  display: grid;
  flex: 0 0 auto;
  width: 66px;
  height: 66px;
  border-radius: 50%;
  object-fit: cover;
  color: var(--color-primary);
  background: #eeeeff;
  font-weight: 700;
  place-items: center;
}

.detail-profile h3,
.detail-profile p {
  margin: 0;
}

.detail-profile h3 {
  color: var(--color-heading);
  font-size: var(--font-size-card-title);
  font-weight: 600;
}

.detail-profile p {
  margin-top: 3px;
  color: #6f7b8f;
  font-size: 13px;
}

.detail-profile em {
  display: inline-flex;
  margin-top: 7px;
  padding: 3px 8px;
  border-radius: var(--radius-round);
  color: #555bb2;
  background: #eeeeff;
  font-size: 12px;
  font-style: normal;
  font-weight: 700;
}

.detail-profile em.role-root {
  color: #555bb2;
  background: #eeeeff;
}

.detail-profile em.role-assigned {
  color: #157b62;
  background: #eaf8f3;
}

.detail-profile em.role-unassigned {
  color: #9b6715;
  background: #fff5df;
}

.detail-tabs {
  display: flex;
  gap: 24px;
  border-bottom: 1px solid var(--color-border);
}

.detail-tabs button {
  position: relative;
  min-height: 48px;
  padding: 0;
  border: 0;
  color: #7b8698;
  background: transparent;
  cursor: pointer;
  font-size: var(--font-size-body);
  font-weight: 600;
}

.detail-tabs button::after {
  position: absolute;
  right: 0;
  bottom: -1px;
  left: 0;
  height: 2px;
  background: var(--color-primary);
  content: '';
  opacity: 0;
  transform: scaleX(.4);
  transition: opacity 200ms ease-in-out, transform 200ms ease-in-out;
}

.detail-tabs button.is-active {
  color: var(--color-primary);
}

.detail-tabs button.is-active::after {
  opacity: 1;
  transform: scaleX(1);
}

.detail-list {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 0 24px;
  margin: 12px 0 0;
}

.detail-list div {
  padding: var(--space-4) 0;
  border-bottom: 1px solid #edf0f5;
}

.detail-list .detail-full {
  grid-column: 1 / -1;
}

.detail-list dt {
  color: #8b94a5;
  font-size: 12px;
}

.detail-list dd {
  margin: 4px 0 0;
  color: var(--color-heading);
  font-size: 14px;
  overflow-wrap: anywhere;
}

.detail-status {
  display: inline-flex;
  min-height: 24px;
  align-items: center;
  padding: 0 8px;
  border-radius: var(--radius-round);
  font-size: 12px;
  font-weight: 700;
}

.detail-status.role-root {
  color: #555bb2;
  background: #eeeeff;
}

.detail-status.role-assigned,
.detail-status.text-active {
  color: #157b62;
  background: #eaf8f3;
}

.detail-status.role-unassigned,
.detail-status.text-pending_review {
  color: #9b6715;
  background: #fff5df;
}

.detail-status.text-disabled {
  color: #a14d5e;
  background: #fbeef1;
}

.detail-status.text-rejected {
  color: #c44f66;
  background: #fff0f3;
}

/* ============ 分配用户角色弹出层 ============ */
.role-assignment {
  display: grid;
  gap: 20px;
}

.role-user {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  padding-bottom: 18px;
  border-bottom: 1px solid var(--color-border);
}

.role-user>img,
.role-user>span {
  display: grid;
  flex: 0 0 auto;
  width: 52px;
  height: 52px;
  border-radius: 50%;
  object-fit: cover;
  color: var(--color-primary);
  background: #eeeeff;
  font-size: 13px;
  font-weight: 700;
  place-items: center;
}

.role-user h3,
.role-user p {
  margin: 0;
}

.role-user h3 {
  color: var(--color-heading);
  font-size: var(--font-size-card-title);
  font-weight: 600;
}

.role-user p {
  margin-top: 3px;
  color: var(--color-text-muted);
  font-size: 12px;
}

.role-field label {
  display: block;
  margin-bottom: 8px;
  color: var(--color-heading);
  font-size: 13px;
  font-weight: 600;
}

.role-field>.app-select {
  width: 100%;
}

.role-field>small {
  display: block;
  margin-top: 8px;
  color: #7f899b;
  font-size: 12px;
  line-height: 1.5;
}

.role-error {
  margin: 0;
  padding: 10px 12px;
  border-radius: var(--radius-small);
  color: var(--color-message-error);
  background: #fff0f3;
  font-size: 12px;
}

.role-error button {
  margin-left: 6px;
  padding: 0;
  border: 0;
  color: inherit;
  background: transparent;
  cursor: pointer;
  font-weight: 700;
  text-decoration: underline;
}

/* ============ 停用和恢复确认弹出层 ============ */
.status-confirm {
  padding: 8px 4px 4px;
  text-align: center;
}

.status-confirm-icon {
  display: grid;
  width: 58px;
  height: 58px;
  margin: 0 auto var(--space-4);
  border-radius: var(--radius-card);
  font-size: var(--font-size-page-title);
  place-items: center;
}

.status-confirm-icon.is-disable {
  color: #c44f66;
  background: #fff0f3;
}

.status-confirm-icon.is-restore {
  color: #168667;
  background: #eaf8f3;
}

.delete-user-confirm {
  text-align: center
}

.delete-user-confirm>span {
  display: grid;
  width: 58px;
  height: 58px;
  margin: 0 auto 14px;
  border-radius: var(--radius-card);
  color: var(--color-status-danger);
  background: var(--color-status-danger-background);
  font-size: var(--font-size-page-title);
  place-items: center
}

.delete-user-confirm h3,
.delete-user-confirm p,
.delete-user-confirm small {
  margin: 0
}

.delete-user-confirm h3 {
  color: var(--color-heading);
  font-size: 18px
}

.delete-user-confirm p {
  margin-top: 9px;
  color: var(--color-heading);
  font-size: 14px
}

.delete-user-confirm small {
  display: block;
  margin-top: 6px;
  color: var(--color-text-muted);
  font-size: 12px;
  line-height: 1.65
}

.status-confirm h3,
.status-confirm p {
  margin: 0;
}

.status-confirm h3 {
  color: var(--color-heading);
  font-size: 18px;
}

.status-confirm p {
  max-width: 330px;
  margin: 8px auto 0;
  color: #778399;
  font-size: 13px;
  line-height: 1.7;
}

.status-confirm p strong {
  color: var(--color-heading);
}

.modal-primary-button.is-danger {
  background: #c44f66;
  box-shadow: 0 7px 17px rgb(196 79 102 / 20%);
}

/* ============ 用户审核弹出层 ============ */
.review-content {
  min-height: min(400px, calc(100dvh - 190px));
}

.review-user {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  padding-bottom: 20px;
  border-bottom: 1px solid var(--color-border);
}

.review-user>img,
.review-user>span {
  display: grid;
  flex: 0 0 auto;
  width: 52px;
  height: 52px;
  border-radius: 50%;
  object-fit: cover;
  color: var(--color-primary);
  background: #eeeeff;
  font-size: 13px;
  font-weight: 700;
  place-items: center;
}

.review-user h3,
.review-user p {
  margin: 0;
}

.review-user h3 {
  color: var(--color-heading);
  font-size: var(--font-size-card-title);
  font-weight: 600;
}

.review-user p {
  margin-top: 3px;
  color: var(--color-text-muted);
  font-size: 12px;
}

.review-choice {
  display: grid;
  gap: 10px;
  margin-top: 20px;
}

.review-choice button {
  display: grid;
  grid-template-columns: 24px 1fr;
  align-items: center;
  min-height: 64px;
  gap: 10px;
  padding: var(--space-3);
  border: 1px solid #e1e5ed;
  border-radius: var(--radius-control);
  color: #697487;
  background: white;
  cursor: pointer;
  text-align: left;
  transition: border-color 180ms ease-in-out, background 180ms ease-in-out, box-shadow 180ms ease-in-out;
}

.review-choice button>i {
  font-size: var(--font-size-section-title);
}

.review-choice strong,
.review-choice small {
  display: block;
}

.review-choice strong {
  color: var(--color-heading);
  font-size: 14px;
}

.review-choice small {
  margin-top: 2px;
  font-size: 12px;
}

.review-choice button.is-approved {
  border-color: rgb(22 134 103 / 32%);
  color: #168667;
  background: #f2fbf7;
  box-shadow: 0 0 0 3px rgb(22 134 103 / 7%);
}

.review-choice button.is-rejected {
  border-color: rgb(196 79 102 / 30%);
  color: #c44f66;
  background: #fff5f7;
  box-shadow: 0 0 0 3px rgb(196 79 102 / 7%);
}

.reason-field {
  position: relative;
  margin-top: 18px;
}

.reason-field label {
  display: block;
  margin-bottom: var(--space-2);
  color: var(--color-heading);
  font-size: 13px;
  font-weight: 600;
}

.reason-field textarea {
  width: 100%;
  min-height: 104px;
  padding: var(--space-3) var(--space-3) var(--space-6);
  resize: vertical;
  border: 1px solid #dfe4ee;
  border-radius: var(--radius-control);
  outline: 0;
  color: var(--color-heading);
  background: #fafbfe;
  font-size: var(--font-size-body);
  line-height: 1.6;
}

.reason-field textarea::placeholder {
  color: #929cad;
  font-size: var(--font-size-body);
}

.reason-field textarea:focus {
  border-color: rgb(99 102 241 / 45%);
  background: white;
  box-shadow: 0 0 0 4px rgb(99 102 241 / 10%);
}

.reason-field>span {
  position: absolute;
  right: 10px;
  bottom: 8px;
  color: #9aa2b1;
  font-size: var(--font-size-caption);
}

.review-error {
  margin: 10px 0 0;
  color: var(--color-message-error);
  font-size: 12px;
  font-weight: 600;
}

.modal-secondary-button,
.modal-primary-button {
  min-width: 88px;
  min-height: 40px;
  padding: 0 var(--space-4);
  border: 0;
  border-radius: var(--radius-control);
  font-size: var(--font-size-body);
  cursor: pointer;
  font-weight: 600;
}

.modal-secondary-button {
  color: #596274;
  background: #edf0f5;
}

.modal-primary-button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: var(--space-2);
  color: white;
  background: var(--color-primary);
  box-shadow: 0 7px 17px rgb(99 102 241 / 20%);
}

.modal-secondary-button:disabled,
.modal-primary-button:disabled {
  cursor: wait;
  opacity: .65;
}

@media (max-width:1180px) {
  .user-collection.is-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}

@media (max-width:900px) {
  .page-header {
    align-items: stretch;
    flex-direction: column;
  }

  .search-box {
    width: 100%;
  }

  .user-collection.is-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .toolbar {
    align-items: stretch;
    flex-direction: column;
  }

  .status-tabs {
    overflow-x: auto;
  }

  .view-actions {
    justify-content: space-between;
  }
}

@media (max-width:620px) {
  .search-box {
    min-height: var(--control-height-large);
  }

  .view-switch button {
    width: var(--control-height-large);
    height: var(--control-height-large);
  }

  .stats {
    display: grid;
    grid-template-columns: 1fr 1fr;
  }

  .stat-card {
    min-width: 0;
  }

  .stat-card:first-child {
    grid-column: 1 / -1;
  }

  .status-tabs {
    grid-template-columns: repeat(5, 100px);
  }

  .tab-indicator {
    display: none;
  }

  .status-tabs button.is-active {
    background: #eeeeff;
  }

  .user-collection.is-grid {
    grid-template-columns: 1fr;
  }

  .is-list .user-card {
    display: block;
  }

  .is-list .card-top {
    display: flex;
  }

  .is-list .avatar-wrap {
    width: 54px;
    height: 54px;
  }

  .is-list .avatar-wrap img,
  .is-list .user-avatar {
    width: 54px;
    height: 54px;
  }

  .is-list .user-info {
    margin-top: 14px;
  }

  .is-list .role-badge {
    margin-top: 11px;
  }

  .is-list .card-facts {
    display: grid;
    margin-top: 16px;
    padding-top: 14px;
    border-top: 1px solid #edf0f5;
  }

  .is-list .card-footer {
    display: flex;
  }

  .pagination-bar {
    align-items: flex-start;
    flex-direction: column;
  }

  .detail-list {
    grid-template-columns: 1fr;
  }

  .detail-list .detail-full {
    grid-column: auto;
  }
}

/* ============ 手机端状态 Tab ============ */
@media (max-width:620px) {
  .status-tabs {
    grid-template-columns: repeat(3, minmax(0, 1fr));
    width: 100%;
    overflow: visible;
  }

  .status-tabs button {
    min-width: 0;
    padding-inline: 8px;
    white-space: nowrap;
  }

  /* ============ 手机端紧凑列表视图 ============ */
  .user-collection.is-list {
    gap: 8px;
  }

  .is-list .user-card {
    display: grid;
    grid-template-columns: 48px minmax(0, 1fr) 34px;
    grid-template-rows: auto auto;
    align-items: center;
    gap: var(--space-1) var(--space-3);
    padding: var(--space-3);
    border-radius: var(--radius-card);
  }

  .is-list .card-top {
    display: contents;
  }

  .is-list .avatar-wrap {
    grid-column: 1;
    grid-row: 1 / span 2;
    width: 44px;
    height: 44px;
  }

  .is-list .avatar-wrap img,
  .is-list .user-avatar {
    width: 44px;
    height: 44px;
  }

  .is-list .card-top>.app-select {
    grid-column: 3;
    grid-row: 1 / span 2;
    align-self: center;
  }

  .is-list .user-info {
    grid-column: 2;
    grid-row: 1;
    margin: 0;
  }

  .is-list .user-info h2 {
    display: flex;
    min-width: 0;
    align-items: center;
    gap: var(--space-2);
    font-size: var(--font-size-body);
  }

  .is-list .user-info h2>span {
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .is-list .mobile-list-role {
    display: inline-flex;
    flex: 0 0 auto;
    min-height: 24px;
    align-items: center;
    padding: 0 var(--space-2);
    border-radius: var(--radius-round);
    font-size: var(--font-size-caption);
    font-weight: 700;
  }

  .is-list .user-info p {
    margin-top: 1px;
    font-size: 12px;
  }

  .is-list .role-badge {
    grid-column: 2;
    grid-row: 2;
    justify-self: start;
    min-height: 24px;
    margin: 2px 0 0;
    font-size: var(--font-size-caption);
  }

  .is-list .card-facts,
  .is-list .card-footer {
    display: none;
  }

  /* ============ 手机端分页 ============ */
  .pagination-bar {
    width: 100%;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    flex-direction: row;
  }

  .pagination-bar>span {
    min-width: 0;
    white-space: nowrap;
  }

  .pagination-bar>div {
    flex: 0 0 auto;
    gap: 6px;
  }

  .pagination-bar button {
    width: var(--control-height-large);
    height: var(--control-height-large);
  }

  .pagination-bar strong {
    min-width: 44px;
  }

  /* ============ 手机端更新提示不占位置 ============ */
  .view-actions {
    position: relative;
  }

  .update-status {
    position: absolute;
    top: -22px;
    right: 2px;
    width: auto;
  }
}

/* ============ 用户状态使用全站状态色 ============ */
.card-facts .text-active,
.detail-status.text-active {
  color: var(--color-status-success);
  background: var(--color-status-success-background)
}

.card-facts .text-pending_review,
.detail-status.text-pending_review {
  color: var(--color-status-warning);
  background: var(--color-status-warning-background)
}

.card-facts .text-disabled,
.detail-status.text-disabled {
  color: var(--color-status-disabled);
  background: var(--color-status-disabled-background)
}

.card-facts .text-rejected,
.detail-status.text-rejected {
  color: var(--color-status-danger);
  background: var(--color-status-danger-background)
}

/* ============ 全站统一 Tab、状态和列表字段 ============ */
.status-tabs button {
  color: var(--color-tab-text);
  font-family: inherit;
  font-size: var(--font-size-tab);
  font-weight: var(--font-weight-tab);
  transition: color 180ms ease-in-out, background-color 180ms ease-in-out
}

.status-tabs button:hover:not(.is-active) {
  color: var(--color-tab-hover);
  background: var(--color-tab-hover-background)
}

.status-tabs button.is-active {
  color: var(--color-primary)
}

.is-list .user-card {
  gap: var(--list-field-gap)
}

.is-list .card-facts {
  gap: var(--list-field-gap)
}

.card-facts small {
  color: var(--list-label-color);
  font-size: var(--list-label-size)
}

.card-facts strong {
  font-size: var(--list-value-size)
}

.role-assigned,
.card-facts .role-assigned,
.detail-profile em.role-assigned,
.detail-status.role-assigned {
  color: var(--color-status-success);
  background: var(--color-status-success-background)
}

.role-unassigned,
.card-facts .role-unassigned,
.detail-profile em.role-unassigned,
.detail-status.role-unassigned {
  color: var(--color-status-warning);
  background: var(--color-status-warning-background)
}

.dot-active {
  background: var(--color-status-success);
  box-shadow: 0 0 0 2px rgb(22 163 74 / 12%), 0 0 8px rgb(22 163 74 / 18%)
}

.dot-pending_review {
  background: var(--color-status-warning);
  box-shadow: 0 0 0 2px rgb(217 119 6 / 12%), 0 0 8px rgb(217 119 6 / 16%)
}

.dot-disabled {
  background: var(--color-status-disabled);
  box-shadow: 0 0 0 2px rgb(100 116 139 / 12%)
}

.dot-rejected {
  background: var(--color-status-danger);
  box-shadow: 0 0 0 2px rgb(220 76 100 / 12%), 0 0 8px rgb(220 76 100 / 16%)
}

/* ============ 用户列表统一等分字段 ============ */
.user-card {
  border-color: rgb(226 232 240 / 75%);
  box-shadow: var(--shadow-card);
  transform: none;
  transition: var(--transition-hover);
}

.user-card:hover,
.user-card:focus-visible {
  border-color: var(--color-hover-border);
  box-shadow: var(--shadow-card-hover);
  transform: none;
}

@media (min-width:1001px) {
  .is-list .user-card {
    grid-template-columns: 60px minmax(0, 1fr) minmax(0, 3fr) 34px
  }

  .is-list .card-facts {
    grid-template-columns: repeat(3, minmax(0, 1fr))
  }
}

@media (max-width:620px) {
  .stats>:first-child {
    grid-column: 1/-1
  }
}

/* ============ 手机端卡片身份信息放在头像右侧 ============ */
@media (max-width:620px) {
  .user-collection.is-grid .user-card {
    padding: 16px;
  }

  .user-collection.is-grid .user-info h2 {
    font-size: 14px;
  }

  .user-collection.is-grid .user-info p {
    margin-top: 3px;
  }

  .user-collection.is-grid .card-facts {
    margin-top: 14px;
    padding-top: 13px;
  }

  .user-collection.is-grid .card-footer {
    margin-top: 12px;
    padding-top: 11px;
  }
}

/* ============ 本阶段统一用户管理视觉规范 ============ */
.search-box {
  min-height: var(--control-height-default);
  border-color: var(--color-border);
  border-radius: var(--radius-control);
  background: var(--color-surface);
  box-shadow: var(--shadow-card);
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

.list-state>i.error-icon {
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
  font-size: var(--font-size-secondary);
  line-height: 1.6;
}

.list-state>button {
  min-height: var(--control-height-default);
  margin-top: var(--space-2);
  padding: 0 var(--space-4);
  border: 1px solid var(--color-primary);
  border-radius: var(--radius-control);
  color: var(--color-primary);
  background: var(--color-surface);
  font-size: var(--font-size-body);
  font-weight: 600;
  cursor: pointer;
  transition: var(--transition-hover);
}

.list-state>button:hover {
  border-color: var(--color-hover-border);
  background: var(--color-hover-background);
  box-shadow: var(--shadow-card-hover);
}

.pagination-bar {
  color: var(--color-text-muted);
  font-size: var(--font-size-secondary);
}

.pagination-bar button {
  border-color: var(--color-border);
  border-radius: var(--radius-control);
  color: var(--color-text-secondary);
  background: var(--color-surface);
  transition: var(--transition-hover);
}

.pagination-bar button:hover:not(:disabled) {
  border-color: var(--color-hover-border);
  color: var(--color-primary);
  background: var(--color-hover-background);
  box-shadow: var(--shadow-card-hover);
}

.pagination-bar strong {
  color: var(--color-text-secondary);
}

.user-info h2,
.is-list .user-info h2 {
  font-size: var(--font-size-body);
  font-weight: 600;
  line-height: 1.4;
}

.user-info p,
.is-list .user-info p {
  margin-top: var(--space-1);
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
  line-height: 1.4;
}

.detail-content,
.review-modal-content,
.role-modal-content {
  font-family: var(--font-family-base);
}

.detail-grid dt,
.review-information dt {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

.detail-grid dd,
.review-information dd {
  color: var(--color-text);
  font-size: var(--font-size-body);
}

.modal-secondary-button,
.modal-primary-button,
.detail-action-button {
  min-height: var(--control-height-default);
  border-radius: var(--radius-control);
  font-family: inherit;
  font-size: var(--font-size-body);
  transition: var(--transition-hover);
}

.modal-secondary-button:hover:not(:disabled),
.detail-action-button:hover:not(:disabled) {
  border-color: var(--color-hover-border);
  background: var(--color-hover-background);
  box-shadow: var(--shadow-card-hover);
}

@media (max-width:620px) {
  .search-box {
    min-height: var(--control-height-large);
  }

  .user-collection.is-grid .user-card {
    padding: var(--space-4);
  }

  .user-collection.is-grid .card-facts {
    margin-top: var(--space-3);
    padding-top: var(--space-3);
  }

  .user-collection.is-grid .card-footer {
    margin-top: var(--space-3);
    padding-top: var(--space-3);
  }
}
</style>
