<script setup lang="ts">
// 这个面板负责：汇总当前账号能看到的各模块核心数据和待办事项

import { computed, onMounted, ref } from 'vue'

import { getApiErrorMessage } from '@/api/error'
import { useCurrentUser } from '@/composables/useCurrentUser'
import { getOverviewDashboard } from '@/modules/dashboard/api'
import type { OverviewDashboardSummary } from '@/modules/dashboard/types'

const { currentUser } = useCurrentUser()

const isLoading = ref(true)
const errorMessage = ref('')
const summary = ref<OverviewDashboardSummary | null>(null)

const displayName = computed(() => (
  currentUser.value?.nickname || currentUser.value?.username || '你好'
))

const pendingCount = computed(() => summary.value?.system?.pending_user_count ?? 0)

const systemStats = computed(() => [
  { label: '用户', value: summary.value?.system?.user_total, unit: '位', icon: 'bi-people', tone: 'purple' },
  { label: '角色', value: summary.value?.system?.role_total, unit: '个', icon: 'bi-person-badge', tone: 'green' },
  { label: '页面', value: summary.value?.system?.page_total, unit: '个', icon: 'bi-files', tone: 'orange' },
  { label: '操作权限', value: summary.value?.system?.permission_total, unit: '项', icon: 'bi-shield-check', tone: 'blue' },
].filter((item) => item.value !== undefined && item.value !== null))

const connectedModuleCount = computed(() => [
  summary.value?.system,
  summary.value?.products,
  summary.value?.inventory,
  summary.value?.orders,
  summary.value?.finance,
].filter(Boolean).length)

async function loadOverview() {
  isLoading.value = true
  errorMessage.value = ''

  try {
    const result = await getOverviewDashboard()
    summary.value = result.data
  } catch (error) {
    errorMessage.value = getApiErrorMessage(error)
  } finally {
    isLoading.value = false
  }
}

onMounted(loadOverview)
</script>

<template>
  <section class="overview-dashboard">
    <!-- ============ 综合总览加载状态 ============ -->
    <div v-if="isLoading" class="overview-skeleton">
      <span class="is-summary"></span><span class="is-todo"></span><span class="is-system"></span><span class="is-modules"></span>
    </div>

    <div v-else-if="errorMessage" class="overview-state">
      <i class="bi bi-exclamation-circle" aria-hidden="true"></i>
      <strong>综合数据加载失败</strong>
      <p>{{ errorMessage }}</p>
      <button type="button" @click="loadOverview">重新加载</button>
    </div>

    <!-- ============ 综合总览便当盒 ============ -->
    <div v-else class="overview-grid">
      <!-- ============ 今日概况 ============ -->
      <article class="summary-card">
        <div class="summary-copy">
          <span class="summary-label"><i class="bi bi-stars" aria-hidden="true"></i> 综合总览</span>
          <h2>{{ displayName }}，欢迎回来</h2>
          <p>当前已接入 {{ connectedModuleCount }} 个业务模块，重要信息都集中在这里。</p>
        </div>

        <div class="summary-status">
          <span class="status-icon"><i class="bi bi-check2" aria-hidden="true"></i></span>
          <div><small>系统状态</small><strong>运行正常</strong></div>
        </div>
      </article>

      <!-- ============ 当前待办 ============ -->
      <article class="todo-card">
        <header class="card-heading">
          <div>
            <span class="card-icon is-warning"><i class="bi bi-hourglass-split" aria-hidden="true"></i></span>
            <div><strong>当前待办</strong><small>需要关注的事项</small></div>
          </div>
          <b>{{ pendingCount }}</b>
        </header>

        <div v-if="pendingCount" class="todo-content has-todo">
          <span><i class="bi bi-person-check" aria-hidden="true"></i></span>
          <div><strong>用户审核</strong><small>{{ pendingCount }} 位用户等待审核</small></div>
        </div>
        <div v-else class="todo-content is-empty">
          <i class="bi bi-check-circle" aria-hidden="true"></i>
          <span>当前没有待处理事项</span>
        </div>
      </article>

      <!-- ============ 系统核心数据 ============ -->
      <article class="system-card">
        <header class="section-heading">
          <div><strong>系统概况</strong><small>用户与权限体系的核心数据</small></div>
          <span class="status-badge"><i></i>数据正常</span>
        </header>

        <div class="system-stat-grid">
          <div v-for="item in systemStats" :key="item.label" class="system-stat">
            <span class="card-icon" :class="`is-${item.tone}`">
              <i class="bi" :class="item.icon" aria-hidden="true"></i>
            </span>
            <div>
              <small>{{ item.label }}</small>
              <strong>{{ item.value }}<b>{{ item.unit }}</b></strong>
            </div>
          </div>
        </div>
      </article>

      <!-- ============ 模块接入情况 ============ -->
      <article class="module-card">
        <header class="section-heading">
          <div><strong>业务模块</strong><small>当前综合总览的数据来源</small></div>
          <b>{{ connectedModuleCount }} / 5</b>
        </header>

        <div class="module-list">
          <div class="is-ready"><span><i class="bi bi-gear"></i></span><div><strong>系统</strong><small>已接入</small></div><i class="bi bi-check-circle"></i></div>
          <div><span><i class="bi bi-box"></i></span><div><strong>商品</strong><small>等待接入</small></div></div>
          <div><span><i class="bi bi-archive"></i></span><div><strong>库存</strong><small>等待接入</small></div></div>
          <div><span><i class="bi bi-bag"></i></span><div><strong>订单</strong><small>等待接入</small></div></div>
          <div><span><i class="bi bi-bar-chart"></i></span><div><strong>财务</strong><small>等待接入</small></div></div>
        </div>
      </article>
    </div>
  </section>
</template>

<style scoped>
.overview-dashboard {
  width: 100%;
  font-family: var(--font-family-base);
  font-size: var(--font-size-body);
}

.overview-grid,
.overview-skeleton {
  display: grid;
  grid-template-columns: repeat(12, minmax(0, 1fr));
  gap: var(--space-4);
}

.overview-grid article {
  min-width: 0;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-card);
  background: var(--color-surface);
  box-shadow: var(--shadow-card);
}

.summary-card {
  display: flex;
  min-height: 156px;
  align-items: center;
  justify-content: space-between;
  grid-column: span 8;
  gap: var(--space-6);
  padding: var(--space-6);
}

.summary-label {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--color-primary);
  font-size: var(--font-size-caption);
  font-weight: 700;
}

.summary-copy h2 {
  margin: 10px 0 5px;
  color: var(--color-heading);
  font-size: var(--font-size-heading);
  line-height: 1.4;
}

.summary-copy p {
  margin: 0;
  color: var(--color-text-muted);
  font-size: var(--font-size-body);
}

.summary-status {
  display: flex;
  min-width: 150px;
  align-items: center;
  gap: 10px;
  padding: 13px 15px;
  border-radius: var(--radius-control);
  background: #f1faf6;
}

.status-icon {
  display: grid;
  width: 34px;
  height: 34px;
  flex: 0 0 auto;
  border-radius: var(--radius-small);
  color: #138265;
  background: #e2f6ed;
  place-items: center;
}

.summary-status div,
.card-heading > div > div,
.section-heading > div,
.system-stat > div,
.module-list > div > div {
  display: flex;
  min-width: 0;
  gap: 2px;
  flex-direction: column;
}

.summary-status small,
.card-heading small,
.section-heading small,
.system-stat small,
.module-list small {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

.summary-status strong,
.card-heading strong,
.section-heading strong,
.module-list strong {
  color: var(--color-heading);
  font-size: var(--font-size-body);
}

.todo-card {
  min-height: 156px;
  grid-column: span 4;
  padding: var(--space-5);
}

.card-heading,
.card-heading > div,
.section-heading,
.system-stat,
.module-list > div {
  display: flex;
  align-items: center;
}

.card-heading,
.section-heading {
  justify-content: space-between;
  gap: 14px;
}

.card-heading > div {
  gap: 9px;
}

.card-heading > b {
  color: var(--color-heading);
  font-size: 25px;
}

.card-icon {
  display: grid;
  width: 40px;
  height: 40px;
  flex: 0 0 auto;
  border-radius: var(--radius-control);
  font-size: 16px;
  place-items: center;
}

.card-icon.is-warning { color: #a66c13; background: #fff3de; }
.card-icon.is-purple { color: var(--color-primary); background: #efefff; }
.card-icon.is-green { color: #138265; background: #e9f8f2; }
.card-icon.is-orange { color: #a66c13; background: #fff3de; }
.card-icon.is-blue { color: #3476a8; background: #eaf5fc; }

.todo-content {
  display: flex;
  min-height: 57px;
  align-items: center;
  margin-top: 18px;
  border-radius: var(--radius-control);
  background: #f7f8fb;
}

.todo-content.has-todo { gap: 9px; padding: 10px 12px; }
.todo-content.has-todo > span { display: grid; width: 32px; height: 32px; border-radius: var(--radius-small); color: #a66c13; background: #fff3de; place-items: center; }
.todo-content.has-todo > div { display: flex; gap: 2px; flex-direction: column; }
.todo-content.has-todo strong { color: var(--color-heading); font-size: 13px; }
.todo-content.has-todo small { color: var(--color-text-muted); font-size: var(--font-size-caption); }
.todo-content.is-empty { justify-content: center; gap: 7px; color: var(--color-text-muted); font-size: 12px; }
.todo-content.is-empty i { color: var(--color-status-success); }

.system-card {
  grid-column: span 8;
  padding: var(--space-5);
}

.status-badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 8px;
  border-radius: var(--radius-pill);
  color: #138265;
  background: #e9f8f2;
  font-size: var(--font-size-caption);
  font-weight: 700;
}

.status-badge i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--color-status-success);
}

.system-stat-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 9px;
  margin-top: 18px;
}

.system-stat {
  gap: 9px;
  padding: 12px;
  border-radius: var(--radius-control);
  background: #f7f8fb;
}

.system-stat strong {
  color: var(--color-heading);
  font-size: 18px;
  line-height: 1.2;
}

.system-stat strong b {
  margin-left: 3px;
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
  font-weight: 500;
}

.module-card {
  grid-column: span 4;
  padding: var(--space-5);
}

.module-card .section-heading > b {
  color: var(--color-primary);
  font-size: 13px;
}

.module-list {
  display: grid;
  gap: 7px;
  margin-top: 17px;
}

.module-list > div {
  min-height: 48px;
  gap: 9px;
  padding: 7px 9px;
  border-radius: var(--radius-small);
  color: var(--color-text-muted);
  background: #f7f8fb;
}

.module-list > div > span {
  display: grid;
  width: 32px;
  height: 32px;
  flex: 0 0 auto;
  border-radius: var(--radius-small);
  color: #7d8798;
  background: #fff;
  place-items: center;
}

.module-list > div > .bi-check-circle {
  margin-left: auto;
  color: var(--color-status-success);
}

.module-list .is-ready {
  background: #f1faf6;
}

.module-list .is-ready > span {
  color: #138265;
  background: #e2f6ed;
}

.module-list .is-ready strong,
.module-list .is-ready small {
  color: #138265;
}

.overview-skeleton span {
  height: 180px;
  grid-column: span 4;
  border-radius: var(--radius-card);
  background: linear-gradient(100deg, #f3f5f8 30%, #fafbfc 50%, #f3f5f8 70%);
  background-size: 220% 100%;
  animation: skeleton 1.4s ease infinite;
}

.overview-skeleton .is-summary { height: 156px; grid-column: span 8; }
.overview-skeleton .is-todo { height: 156px; }
.overview-skeleton .is-system { grid-column: span 8; }

@keyframes skeleton { to { background-position: -220% 0; } }

.overview-state {
  display: flex;
  min-height: 280px;
  align-items: center;
  justify-content: center;
  gap: 7px;
  border: 1px dashed var(--color-border);
  border-radius: var(--radius-card);
  color: var(--color-text-muted);
  background: rgb(255 255 255 / 60%);
  flex-direction: column;
  text-align: center;
}

.overview-state i { color: var(--color-status-danger); font-size: 25px; }
.overview-state strong { color: var(--color-heading); font-size: 14px; }
.overview-state p { margin: 0; font-size: 13px; }
.overview-state button { min-height: var(--control-height-default); margin-top: var(--space-1); padding: 0 var(--space-3); border: 1px solid var(--color-border); border-radius: var(--radius-control); color: var(--color-text); background: #fff; font: 600 var(--font-size-body) inherit; cursor: pointer; }

@media (max-width: 1050px) {
  .summary-card,
  .todo-card,
  .system-card,
  .module-card { grid-column: span 12; }

  .module-list { grid-template-columns: 1fr 1fr; }
}

@media (max-width: 700px) {
  .summary-card { min-height: auto; align-items: flex-start; padding: 20px; flex-direction: column; }
  .summary-status { width: 100%; }
  .summary-copy h2 { font-size: 19px; }
  .system-stat-grid { grid-template-columns: 1fr 1fr; }
}

@media (max-width: 420px) {
  .system-stat-grid,
  .module-list { grid-template-columns: 1fr; }
}
</style>
