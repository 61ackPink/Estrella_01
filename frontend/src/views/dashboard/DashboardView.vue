<script setup lang="ts">
// 这个页面负责：展示当前用户有权限查看的系统概况

import { computed, onMounted, ref } from 'vue'

import { getApiErrorMessage } from '@/api/error'
import { useCurrentUser } from '@/composables/useCurrentUser'
import { getDashboardSummary } from '@/modules/dashboard/api'
import type { DashboardSummary } from '@/modules/dashboard/types'

const { currentUser } = useCurrentUser()

const isLoading = ref(true)
const errorMessage = ref('')
const summary = ref<DashboardSummary | null>(null)

const displayName = computed(() => (
  currentUser.value?.nickname || currentUser.value?.username || '你好'
))

const hasVisibleData = computed(() => {
  if (!summary.value) return false

  return Object.values(summary.value).some((item) => item !== null)
})

async function loadDashboard() {
  isLoading.value = true
  errorMessage.value = ''

  try {
    const result = await getDashboardSummary()
    summary.value = result.data
  } catch (error) {
    errorMessage.value = getApiErrorMessage(error)
  } finally {
    isLoading.value = false
  }
}

onMounted(loadDashboard)
</script>

<template>
  <section class="dashboard-page">
    <!-- ============ 仪表盘欢迎区域 ============ -->
    <header class="dashboard-heading">
      <div>
        <p>系统概况</p>
        <h1>{{ displayName }}，欢迎回来</h1>
        <span>这里展示你有权限查看的系统数据。</span>
      </div>
      <button type="button" :disabled="isLoading" @click="loadDashboard">
        <i class="bi bi-arrow-clockwise" :class="{ 'is-spinning': isLoading }" aria-hidden="true"></i>
        刷新数据
      </button>
    </header>

    <!-- ============ 数据加载状态 ============ -->
    <div v-if="isLoading" class="dashboard-skeleton" aria-label="正在加载仪表盘">
      <span></span><span></span><span></span><span></span>
    </div>

    <div v-else-if="errorMessage" class="dashboard-state is-error">
      <i class="bi bi-exclamation-circle" aria-hidden="true"></i>
      <strong>仪表盘加载失败</strong>
      <span>{{ errorMessage }}</span>
      <button type="button" @click="loadDashboard">重新加载</button>
    </div>

    <!-- ============ 便当盒数据布局 ============ -->
    <div v-else-if="summary && hasVisibleData" class="bento-grid">
      <article v-if="summary.users" class="bento-card is-users">
        <header>
          <span class="card-icon"><i class="bi bi-people" aria-hidden="true"></i></span>
          <div><small>用户管理</small><strong>{{ summary.users.total }}</strong></div>
          <span class="card-unit">位用户</span>
        </header>
        <div class="metric-grid">
          <div><span class="metric-dot is-success"></span><small>正常</small><strong>{{ summary.users.active }}</strong>
          </div>
          <div><span class="metric-dot is-warning"></span><small>待审核</small><strong>{{ summary.users.pending }}</strong>
          </div>
          <div><span class="metric-dot is-danger"></span><small>审核拒绝</small><strong>{{ summary.users.rejected
          }}</strong></div>
          <div><span class="metric-dot is-neutral"></span><small>已停用</small><strong>{{ summary.users.disabled
          }}</strong></div>
        </div>
      </article>

      <article v-if="summary.roles" class="bento-card is-roles">
        <header>
          <span class="card-icon"><i class="bi bi-person-badge" aria-hidden="true"></i></span>
          <small>角色</small>
        </header>
        <strong class="main-value">{{ summary.roles.total }}</strong>
        <footer><span>正常 {{ summary.roles.active }}</span><span>停用 {{ summary.roles.disabled }}</span></footer>
      </article>

      <article v-if="summary.pages" class="bento-card is-pages">
        <header>
          <span class="card-icon"><i class="bi bi-files" aria-hidden="true"></i></span>
          <small>页面</small>
        </header>
        <strong class="main-value">{{ summary.pages.total }}</strong>
        <footer><span>目录 {{ summary.pages.directories }}</span><span>页面 {{ summary.pages.pages }}</span></footer>
      </article>

      <article v-if="summary.permissions" class="bento-card is-permissions">
        <header>
          <span class="card-icon"><i class="bi bi-shield-check" aria-hidden="true"></i></span>
          <div><small>操作权限</small><strong>{{ summary.permissions.total }}</strong></div>
        </header>
        <div class="permission-status">
          <span><i class="bi bi-check-circle" aria-hidden="true"></i>正常权限 <strong>{{ summary.permissions.active
          }}</strong></span>
          <span><i class="bi bi-pause-circle" aria-hidden="true"></i>已停用 <strong>{{ summary.permissions.disabled
          }}</strong></span>
        </div>
      </article>
    </div>

    <div v-else class="dashboard-state">
      <i class="bi bi-grid" aria-hidden="true"></i>
      <strong>仪表盘已准备好</strong>
      <span>当前账号暂时没有可展示的系统统计数据。</span>
    </div>
  </section>
</template>

<style scoped>
.dashboard-page {
  width: min(1120px, 100%);
  font-family: var(--font-family-base)
}

.dashboard-heading {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 24px;
  margin-bottom: 22px;
  padding-top: 5px
}

.dashboard-heading p,
.dashboard-heading h1,
.dashboard-heading span {
  margin: 0
}

.dashboard-heading p {
  margin-bottom: 5px;
  color: var(--color-primary);
  font-size: 13px;
  font-weight: 700
}

.dashboard-heading h1 {
  color: var(--color-heading);
  font-size: 25px;
  line-height: 1.3
}

.dashboard-heading>div>span {
  display: block;
  margin-top: 5px;
  color: var(--color-text-muted);
  font-size: 13px
}

.dashboard-heading button,
.dashboard-state button {
  display: inline-flex;
  min-height: 40px;
  align-items: center;
  justify-content: center;
  gap: 7px;
  padding: 0 14px;
  border: 1px solid var(--color-border);
  border-radius: 11px;
  color: var(--color-text);
  background: #fff;
  font: 600 13px var(--font-family-base);
  cursor: pointer;
  transition: var(--transition-hover)
}

.dashboard-heading button:hover,
.dashboard-state button:hover {
  border-color: var(--color-hover-border);
  box-shadow: var(--shadow-card-hover)
}

.dashboard-heading button:disabled {
  cursor: default;
  opacity: .6
}

.is-spinning {
  animation: dashboard-spin .8s linear infinite
}

@keyframes dashboard-spin {
  to {
    transform: rotate(360deg)
  }
}

.bento-grid {
  display: grid;
  grid-template-columns: repeat(12, minmax(0, 1fr));
  gap: 16px
}

.bento-card {
  min-width: 0;
  border: 1px solid rgb(226 232 240 / 78%);
  border-radius: 20px;
  background: #fff;
  box-shadow: var(--shadow-card)
}

.bento-card>header {
  display: flex;
  align-items: center;
  gap: 11px
}

.bento-card small {
  color: var(--color-text-muted);
  font-size: 12px
}

.card-icon {
  display: grid;
  width: 43px;
  height: 43px;
  flex: 0 0 auto;
  border-radius: 13px;
  font-size: 17px;
  place-items: center
}

.is-users {
  grid-column: span 7;
  padding: 20px
}

.is-users .card-icon {
  color: var(--color-primary);
  background: #eeeeff
}

.is-users header>div {
  min-width: 0
}

.is-users header strong {
  display: block;
  margin-top: 1px;
  color: var(--color-heading);
  font-size: 27px;
  line-height: 1
}

.card-unit {
  margin-left: auto;
  color: var(--color-text-muted);
  font-size: 12px
}

.metric-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 9px;
  margin-top: 20px
}

.metric-grid>div {
  position: relative;
  padding: 12px;
  border-radius: 13px;
  background: #f7f8fb
}

.metric-grid small,
.metric-grid strong {
  display: block
}

.metric-grid strong {
  margin-top: 4px;
  color: var(--color-heading);
  font-size: 17px
}

.metric-dot {
  position: absolute;
  top: 12px;
  right: 12px;
  width: 7px;
  height: 7px;
  border-radius: 50%
}

.metric-dot.is-success {
  background: var(--color-status-success)
}

.metric-dot.is-warning {
  background: var(--color-status-warning)
}

.metric-dot.is-danger {
  background: var(--color-status-danger)
}

.metric-dot.is-neutral {
  background: var(--color-text-muted)
}

.is-roles,
.is-pages {
  grid-column: span 2;
  padding: 18px
}

.is-roles .card-icon {
  color: #168667;
  background: #eaf8f3
}

.is-pages .card-icon {
  color: #a66c13;
  background: #fff4df
}

.is-roles header,
.is-pages header {
  justify-content: space-between
}

.main-value {
  display: block;
  margin: 18px 0 15px;
  color: var(--color-heading);
  font-size: 30px;
  line-height: 1
}

.bento-card footer {
  display: flex;
  flex-wrap: wrap;
  gap: 6px
}

.bento-card footer span {
  padding: 5px 7px;
  border-radius: 7px;
  color: var(--color-text-muted);
  background: #f4f6f9;
  font-size: 11px;
  font-weight: 600
}

.is-permissions {
  grid-column: span 5;
  padding: 19px
}

.is-permissions .card-icon {
  color: #5962c9;
  background: #eeeeff
}

.is-permissions header strong {
  display: block;
  margin-top: 1px;
  color: var(--color-heading);
  font-size: 25px;
  line-height: 1.1
}

.permission-status {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 9px;
  margin-top: 18px
}

.permission-status span {
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 11px;
  border-radius: 12px;
  color: var(--color-text-muted);
  background: #f7f8fb;
  font-size: 12px
}

.permission-status span:first-child i {
  color: var(--color-status-success)
}

.permission-status span:last-child i {
  color: var(--color-text-muted)
}

.permission-status strong {
  margin-left: auto;
  color: var(--color-heading);
  font-size: 14px
}

.dashboard-skeleton {
  display: grid;
  grid-template-columns: repeat(12, 1fr);
  gap: 16px
}

.dashboard-skeleton span {
  height: 160px;
  border-radius: 20px;
  background: linear-gradient(100deg, #f3f5f8 30%, #fafbfc 50%, #f3f5f8 70%);
  background-size: 220% 100%;
  animation: skeleton 1.4s ease infinite
}

.dashboard-skeleton span:first-child {
  grid-column: span 7
}

.dashboard-skeleton span:nth-child(2),
.dashboard-skeleton span:nth-child(3) {
  grid-column: span 2
}

.dashboard-skeleton span:last-child {
  grid-column: span 5
}

@keyframes skeleton {
  to {
    background-position: -220% 0
  }
}

.dashboard-state {
  display: flex;
  min-height: 220px;
  align-items: center;
  justify-content: center;
  gap: 7px;
  border: 1px dashed var(--color-border);
  border-radius: 20px;
  color: var(--color-text-muted);
  background: rgb(255 255 255 / 58%);
  flex-direction: column;
  text-align: center
}

.dashboard-state>i {
  color: var(--color-primary);
  font-size: 27px
}

.dashboard-state strong {
  color: var(--color-heading);
  font-size: 15px
}

.dashboard-state span {
  font-size: 13px
}

.dashboard-state.is-error>i {
  color: var(--color-status-danger)
}

.dashboard-state button {
  margin-top: 6px
}

@media(max-width:900px) {
  .is-users {
    grid-column: span 12
  }

  .is-roles,
  .is-pages {
    grid-column: span 6
  }

  .is-permissions {
    grid-column: span 12
  }

  .dashboard-skeleton span:first-child,
  .dashboard-skeleton span:last-child {
    grid-column: span 12
  }

  .dashboard-skeleton span:nth-child(2),
  .dashboard-skeleton span:nth-child(3) {
    grid-column: span 6
  }
}

@media(max-width:620px) {
  .dashboard-heading {
    align-items: flex-start;
    flex-direction: column
  }

  .dashboard-heading h1 {
    font-size: 21px
  }

  .dashboard-heading button {
    align-self: flex-end
  }

  .bento-grid {
    gap: 11px
  }

  .bento-card {
    border-radius: 17px
  }

  .is-users {
    padding: 17px
  }

  .metric-grid {
    grid-template-columns: 1fr 1fr
  }

  .is-roles,
  .is-pages {
    padding: 15px
  }

  .is-permissions {
    padding: 16px
  }

  .permission-status {
    grid-template-columns: 1fr
  }

  .dashboard-skeleton {
    gap: 11px
  }
}
</style>
