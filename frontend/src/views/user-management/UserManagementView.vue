<script setup lang="ts">
// 用户与权限页面，负责用户列表、搜索、状态筛选、分页和用户详情

import {
  computed,
  onMounted,
  reactive,
  ref,
} from 'vue'

import { getApiErrorMessage } from '@/api/error'
import AppModal from '@/components/common/AppModal.vue'
import AppSelect from '@/components/common/AppSelect.vue'
import { appConfig } from '@/config/app'
import { getUserList } from '@/modules/user-management/api'
import type {
  ManagedUser,
  UserStatus,
} from '@/modules/user-management/types'

// ============ 列表状态 ============
const users = ref<ManagedUser[]>([])
const isLoading = ref(false)
const errorMessage = ref('')
const selectedUser = ref<ManagedUser | null>(null)
const isDetailOpen = ref(false)

const filters = reactive({
  keyword: '',
  status: '' as UserStatus | '',
  page: 1,
  pageSize: 10,
})

const pagination = reactive({
  count: 0,
  totalPages: 1,
})

let latestRequestId = 0

const statusOptions = [
  { label: '全部状态', value: '' },
  { label: '待审核', value: 'pending_review' },
  { label: '待激活', value: 'pending_activation' },
  { label: '正常', value: 'active' },
  { label: '已停用', value: 'disabled' },
]

const pageDescription = computed(() => {
  if (pagination.count === 0) return '共 0 位用户'

  const start = (filters.page - 1) * filters.pageSize + 1
  const end = Math.min(filters.page * filters.pageSize, pagination.count)

  return `显示 ${start}-${end}，共 ${pagination.count} 位用户`
})

// ============ 获取用户列表 ============
async function loadUsers() {
  const requestId = ++latestRequestId
  isLoading.value = true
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
    filters.pageSize = result.data.page_size
    pagination.count = result.data.count
    pagination.totalPages = Math.max(result.data.total_pages, 1)
  } catch (error) {
    if (requestId !== latestRequestId) return

    users.value = []
    errorMessage.value = getApiErrorMessage(error)
  } finally {
    if (requestId === latestRequestId) {
      isLoading.value = false
    }
  }
}

// ============ 搜索和筛选 ============
function handleSearch() {
  filters.page = 1
  loadUsers()
}

function handleStatusChange() {
  filters.page = 1
  loadUsers()
}

function handleStatusSelect(value: string) {
  filters.status = value as UserStatus | ''
  handleStatusChange()
}

function clearFilters() {
  filters.keyword = ''
  filters.status = ''
  filters.page = 1
  loadUsers()
}

// ============ 切换分页 ============
function changePage(page: number) {
  if (
    page < 1 ||
    page > pagination.totalPages ||
    page === filters.page ||
    isLoading.value
  ) {
    return
  }

  filters.page = page
  loadUsers()
}

// ============ 查看用户详情 ============
function openUserDetail(user: ManagedUser) {
  selectedUser.value = user
  isDetailOpen.value = true
}

// ============ 页面显示工具 ============
function getAvatarUrl(avatar: string | null) {
  if (!avatar) return ''

  if (avatar.startsWith('http://') || avatar.startsWith('https://')) {
    return avatar
  }

  return `${appConfig.apiBaseUrl}${avatar.startsWith('/') ? avatar : `/${avatar}`}`
}

function getInitials(user: ManagedUser) {
  return (user.nickname || user.username).trim().slice(0, 2).toUpperCase()
}

function formatDate(value: string | null) {
  if (!value) return '暂无记录'

  return new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  }).format(new Date(value))
}

onMounted(() => {
  loadUsers()
})
</script>

<template>
  <section class="user-page">
    <!-- ============ 页面顶部 ============ -->
    <header class="page-header">
      <div>
        <h1>用户与权限</h1>
        <p>查看系统用户，按账号状态筛选并管理用户信息。</p>
      </div>

      <span class="user-total">
        <i class="bi bi-people" aria-hidden="true"></i>
        {{ pagination.count }} 位用户
      </span>
    </header>

    <div class="user-panel">
      <!-- ============ 搜索和筛选 ============ -->
      <div class="filter-bar">
        <form class="search-box" @submit.prevent="handleSearch">
          <i class="bi bi-search" aria-hidden="true"></i>
          <input v-model="filters.keyword" type="search" placeholder="搜索用户名、昵称或邮箱" aria-label="搜索用户" />
          <button type="submit">搜索</button>
        </form>

        <div class="filter-actions">
          <AppSelect :model-value="filters.status" :options="statusOptions" aria-label="筛选用户状态"
            @update:model-value="handleStatusSelect" />

          <button v-if="filters.keyword || filters.status" class="clear-button" type="button" @click="clearFilters">
            <i class="bi bi-arrow-counterclockwise" aria-hidden="true"></i>
            清空筛选
          </button>
        </div>
      </div>

      <!-- ============ 用户列表 ============ -->
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>用户</th>
              <th>状态</th>
              <th>角色</th>
              <th>最近登录</th>
              <th>注册时间</th>
              <th><span class="sr-only">操作</span></th>
            </tr>
          </thead>

          <tbody v-if="!isLoading && users.length">
            <tr v-for="user in users" :key="user.id">
              <td>
                <div class="user-cell">
                  <img v-if="user.avatar" :src="getAvatarUrl(user.avatar)" alt="" />
                  <span v-else class="user-avatar">{{ getInitials(user) }}</span>
                  <div>
                    <strong>{{ user.nickname || user.username }}</strong>
                    <span>{{ user.username }} · {{ user.email || '未填写邮箱' }}</span>
                  </div>
                </div>
              </td>
              <td>
                <span class="status-badge" :class="`status-${user.status}`">
                  {{ user.status_label }}
                </span>
              </td>
              <td>{{ user.is_root ? '超级管理员' : user.role_name || '未分配' }}</td>
              <td>{{ formatDate(user.last_login) }}</td>
              <td>{{ formatDate(user.created_at) }}</td>
              <td class="action-cell">
                <button type="button" aria-label="查看用户详情" @click="openUserDetail(user)">
                  <i class="bi bi-chevron-right" aria-hidden="true"></i>
                </button>
              </td>
            </tr>
          </tbody>
        </table>

        <div v-if="isLoading" class="list-state">
          <i class="bi bi-arrow-repeat loading-icon" aria-hidden="true"></i>
          <span>正在加载用户...</span>
        </div>

        <div v-else-if="errorMessage" class="list-state error-state">
          <i class="bi bi-exclamation-circle" aria-hidden="true"></i>
          <strong>用户列表加载失败</strong>
          <span>{{ errorMessage }}</span>
          <button type="button" @click="loadUsers">重新加载</button>
        </div>

        <div v-else-if="users.length === 0" class="list-state">
          <i class="bi bi-person-x" aria-hidden="true"></i>
          <strong>没有找到符合条件的用户</strong>
          <span>可以调整搜索内容或清空筛选条件。</span>
        </div>
      </div>

      <!-- ============ 分页 ============ -->
      <footer class="pagination-bar">
        <span>{{ pageDescription }}</span>

        <div class="pagination-buttons">
          <button type="button" :disabled="filters.page <= 1 || isLoading" @click="changePage(filters.page - 1)">
            <i class="bi bi-chevron-left" aria-hidden="true"></i>
            上一页
          </button>

          <span>第 {{ filters.page }} / {{ pagination.totalPages }} 页</span>

          <button type="button" :disabled="filters.page >= pagination.totalPages || isLoading"
            @click="changePage(filters.page + 1)">
            下一页
            <i class="bi bi-chevron-right" aria-hidden="true"></i>
          </button>
        </div>
      </footer>
    </div>

    <!-- ============ 用户详情弹出层 ============ -->
    <AppModal v-model="isDetailOpen" title="用户详情" size="medium">
      <div v-if="selectedUser" class="detail-content">
        <div class="detail-user">
          <img v-if="selectedUser.avatar" :src="getAvatarUrl(selectedUser.avatar)" alt="当前用户头像" />
          <span v-else class="detail-avatar">{{ getInitials(selectedUser) }}</span>
          <div>
            <h3>{{ selectedUser.nickname || selectedUser.username }}</h3>
            <p>{{ selectedUser.email || '未填写邮箱' }}</p>
          </div>
        </div>

        <dl class="detail-list">
          <div><dt>用户名</dt><dd>{{ selectedUser.username }}</dd></div>
          <div><dt>账号状态</dt><dd>{{ selectedUser.status_label }}</dd></div>
          <div><dt>用户角色</dt><dd>{{ selectedUser.is_root ? '超级管理员' : selectedUser.role_name || '未分配' }}</dd></div>
          <div><dt>注册时间</dt><dd>{{ formatDate(selectedUser.created_at) }}</dd></div>
          <div><dt>最近登录</dt><dd>{{ formatDate(selectedUser.last_login) }}</dd></div>
          <div><dt>审核说明</dt><dd>{{ selectedUser.review_reason || '无' }}</dd></div>
        </dl>
      </div>
    </AppModal>
  </section>
</template>

<style scoped>
/* ============ 页面整体 ============ */
.user-page {
  width: min(1380px, 100%);
  margin: 0 auto;
}

.page-header {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 24px;
  margin-bottom: 20px;
  padding: 6px 2px 0;
}

.page-header h1 {
  margin: 0;
  color: var(--color-heading);
  font-size: 25px;
}

.page-header p {
  margin: 6px 0 0;
  color: var(--color-text-muted);
  font-size: 13px;
}

.user-total {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  border-radius: 10px;
  color: var(--color-primary);
  background: rgb(99 102 241 / 9%);
  font-size: 13px;
  font-weight: 600;
}

.user-panel {
  overflow: hidden;
  border: 1px solid rgb(226 232 240 / 90%);
  border-radius: 18px;
  background: var(--color-surface);
  box-shadow: 0 12px 34px rgb(71 85 105 / 7%);
}

/* ============ 搜索筛选 ============ */
.filter-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 18px;
  padding: 20px 22px;
  border-bottom: 1px solid var(--color-border);
}

.search-box {
  display: flex;
  align-items: center;
  width: min(480px, 100%);
  min-height: 44px;
  overflow: hidden;
  border: 1px solid #dfe4ee;
  border-radius: 11px;
  background: #fafbfe;
}

.search-box > i {
  margin-left: 14px;
  color: #8b94a5;
}

.search-box input {
  min-width: 0;
  flex: 1;
  padding: 10px 12px;
  border: 0;
  outline: none;
  background: transparent;
}

.search-box button {
  align-self: stretch;
  padding: 0 18px;
  border: 0;
  color: white;
  background: var(--color-primary);
  cursor: pointer;
  font-weight: 600;
}

.filter-actions {
  display: flex;
  align-items: center;
  gap: 10px;
}

.clear-button {
  min-height: 42px;
  padding: 8px 13px;
  border: 1px solid #dfe4ee;
  border-radius: 10px;
  color: #596274;
  background: white;
}

.clear-button {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  cursor: pointer;
}

/* ============ 用户表格 ============ */
.table-wrap {
  min-height: 430px;
  overflow-x: auto;
}

table {
  width: 100%;
  border-collapse: collapse;
  white-space: nowrap;
}

th,
td {
  padding: 14px 18px;
  border-bottom: 1px solid #edf0f5;
  text-align: left;
}

th {
  color: #7b8495;
  background: #fafbfe;
  font-size: 12px;
  font-weight: 600;
}

td {
  color: #596274;
  font-size: 13px;
}

tbody tr {
  transition: background 160ms ease-in-out;
}

tbody tr:hover {
  background: #fafbff;
}

.user-cell {
  display: flex;
  align-items: center;
  min-width: 250px;
  gap: 11px;
}

.user-cell img,
.user-avatar {
  display: grid;
  flex: 0 0 auto;
  width: 38px;
  height: 38px;
  border-radius: 50%;
  object-fit: cover;
  place-items: center;
}

.user-avatar {
  color: var(--color-primary);
  background: rgb(99 102 241 / 10%);
  font-size: 11px;
  font-weight: 700;
}

.user-cell strong,
.user-cell span {
  display: block;
  max-width: 260px;
  overflow: hidden;
  text-overflow: ellipsis;
}

.user-cell strong {
  color: var(--color-heading);
  font-size: 13px;
}

.user-cell span {
  margin-top: 2px;
  color: #8b94a5;
  font-size: 11px;
}

.status-badge {
  display: inline-flex;
  padding: 4px 9px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 600;
}

.status-active {
  color: #16805b;
  background: #e9f8f1;
}

.status-pending_review,
.status-pending_activation {
  color: #9a6410;
  background: #fff6df;
}

.status-disabled {
  color: #b44759;
  background: #fff0f2;
}

.action-cell {
  width: 54px;
  text-align: right;
}

.action-cell button {
  display: grid;
  width: 34px;
  height: 34px;
  margin-left: auto;
  border: 0;
  border-radius: 9px;
  color: #7b8495;
  background: transparent;
  cursor: pointer;
  place-items: center;
}

.action-cell button:hover {
  color: var(--color-primary);
  background: rgb(99 102 241 / 8%);
}

/* ============ 加载和空数据 ============ */
.list-state {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 330px;
  gap: 9px;
  color: var(--color-text-muted);
  flex-direction: column;
  text-align: center;
}

.list-state > i {
  color: var(--color-primary);
  font-size: 28px;
}

.list-state strong {
  color: var(--color-heading);
}

.list-state span {
  font-size: 12px;
}

.list-state button {
  margin-top: 5px;
  padding: 8px 14px;
  border: 0;
  border-radius: 9px;
  color: white;
  background: var(--color-primary);
  cursor: pointer;
}

.error-state > i {
  color: var(--color-message-error);
}

.loading-icon {
  animation: loading-rotate 800ms linear infinite;
}

@keyframes loading-rotate {
  to { transform: rotate(360deg); }
}

/* ============ 分页 ============ */
.pagination-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  min-height: 68px;
  gap: 18px;
  padding: 12px 20px;
  color: #7b8495;
  font-size: 12px;
}

.pagination-buttons {
  display: flex;
  align-items: center;
  gap: 12px;
}

.pagination-buttons button {
  display: inline-flex;
  align-items: center;
  min-height: 36px;
  gap: 6px;
  padding: 7px 11px;
  border: 1px solid #dfe4ee;
  border-radius: 9px;
  color: #596274;
  background: white;
  cursor: pointer;
}

.pagination-buttons button:disabled {
  cursor: not-allowed;
  opacity: 0.45;
}

/* ============ 用户详情 ============ */
.detail-user {
  display: flex;
  align-items: center;
  gap: 14px;
  padding-bottom: 22px;
  border-bottom: 1px solid var(--color-border);
}

.detail-user img,
.detail-avatar {
  display: grid;
  width: 58px;
  height: 58px;
  border-radius: 50%;
  object-fit: cover;
  place-items: center;
}

.detail-avatar {
  color: var(--color-primary);
  background: rgb(99 102 241 / 10%);
  font-weight: 700;
}

.detail-user h3,
.detail-user p {
  margin: 0;
}

.detail-user h3 {
  color: var(--color-heading);
  font-size: 18px;
}

.detail-user p {
  margin-top: 4px;
  color: var(--color-text-muted);
  font-size: 12px;
}

.detail-list {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 0 26px;
  margin: 10px 0 0;
}

.detail-list div {
  padding: 14px 0;
  border-bottom: 1px solid #edf0f5;
}

.detail-list dt {
  color: #8b94a5;
  font-size: 11px;
}

.detail-list dd {
  margin: 4px 0 0;
  color: var(--color-heading);
  font-size: 13px;
}

.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}

@media (max-width: 760px) {
  .page-header,
  .filter-bar,
  .pagination-bar {
    align-items: stretch;
    flex-direction: column;
  }

  .page-header {
    gap: 12px;
  }

  .user-total {
    align-self: flex-start;
  }

  .filter-actions {
    align-items: stretch;
    flex-direction: column;
  }

  .pagination-buttons {
    justify-content: space-between;
  }

  .detail-list {
    grid-template-columns: 1fr;
  }
}
</style>
