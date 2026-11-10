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
  {
    label: '用户',
    value: summary.value?.system?.user_total,
    unit: '位',
    icon: 'bi-people',
    tone: 'purple',
  },
  {
    label: '角色',
    value: summary.value?.system?.role_total,
    unit: '个',
    icon: 'bi-person-badge',
    tone: 'green',
  },
  {
    label: '页面',
    value: summary.value?.system?.page_total,
    unit: '个',
    icon: 'bi-files',
    tone: 'orange',
  },
  {
    label: '操作权限',
    value: summary.value?.system?.permission_total,
    unit: '项',
    icon: 'bi-shield-check',
    tone: 'blue',
  },
].filter((item) => item.value !== undefined && item.value !== null))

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
      <span class="is-welcome"></span><span class="is-todo"></span><span></span><span></span>
    </div>

    <div v-else-if="errorMessage" class="overview-state">
      <i class="bi bi-exclamation-circle" aria-hidden="true"></i>
      <strong>综合数据加载失败</strong>
      <p>{{ errorMessage }}</p>
      <button type="button" @click="loadOverview">重新加载</button>
    </div>

    <!-- ============ 综合总览便当盒 ============ -->
    <div v-else class="overview-grid">
      <article class="welcome-card">
        <div class="welcome-copy">
          <span class="welcome-tag"><i class="bi bi-stars" aria-hidden="true"></i> 今日概况</span>
          <h2>{{ displayName }}，欢迎回来</h2>
          <p>从这里查看各模块最重要的数据和需要处理的事项。</p>
        </div>

        <div class="welcome-mark" aria-hidden="true">
          <span class="mark-ring is-outer"></span>
          <span class="mark-ring is-inner"></span>
          <span class="mark-core"><i class="bi bi-star-fill"></i></span>
          <i class="mark-dot is-one"></i>
          <i class="mark-dot is-two"></i>
        </div>
      </article>

      <!-- ============ 当前待办 ============ -->
      <article class="todo-card">
        <header>
          <div>
            <span class="card-icon is-warning"><i class="bi bi-hourglass-split" aria-hidden="true"></i></span>
            <div><strong>当前待办</strong><small>需要关注的事项</small></div>
          </div>
          <span class="todo-total">{{ pendingCount }}</span>
        </header>

        <div v-if="pendingCount" class="todo-item">
          <span><i class="bi bi-person-check" aria-hidden="true"></i></span>
          <div><strong>用户审核</strong><small>有新用户等待审核</small></div>
          <b>{{ pendingCount }}</b>
        </div>
        <div v-else class="todo-empty">
          <i class="bi bi-check-circle" aria-hidden="true"></i>
          <span>当前没有待处理事项</span>
        </div>
      </article>

      <!-- ============ 系统核心数据 ============ -->
      <article class="system-summary-card">
        <header class="section-heading">
          <div>
            <strong>系统管理</strong>
            <small>当前系统的基础数据</small>
          </div>
          <span><i class="bi bi-activity" aria-hidden="true"></i> 数据正常</span>
        </header>

        <div class="system-stat-grid">
          <div v-for="item in systemStats" :key="item.label" class="system-stat">
            <span class="card-icon" :class="`is-${item.tone}`">
              <i class="bi" :class="item.icon" aria-hidden="true"></i>
            </span>
            <div><small>{{ item.label }}</small><strong>{{ item.value }}<b>{{ item.unit }}</b></strong></div>
          </div>
        </div>
      </article>

      <!-- ============ 模块范围 ============ -->
      <article class="module-card">
        <header class="section-heading">
          <div><strong>业务模块</strong><small>综合总览的数据范围</small></div>
        </header>

        <div class="module-list">
          <div class="is-ready"><i class="bi bi-gear"></i><span>系统</span><b>已接入</b></div>
          <div><i class="bi bi-box"></i><span>商品</span><b>待接入</b></div>
          <div><i class="bi bi-archive"></i><span>库存</span><b>待接入</b></div>
          <div><i class="bi bi-bag"></i><span>订单</span><b>待接入</b></div>
          <div><i class="bi bi-bar-chart"></i><span>财务</span><b>待接入</b></div>
        </div>
      </article>
    </div>
  </section>
</template>

<style scoped>
.overview-dashboard {
  width: 100%;
  font-family: var(--font-family-base);
  font-size: 15px;
}

.overview-grid,
.overview-skeleton {
  display: grid;
  grid-template-columns: repeat(12, minmax(0, 1fr));
  gap: 15px;
}

.overview-grid article {
  min-width: 0;
  overflow: hidden;
  border: 1px solid var(--color-border);
  border-radius: 16px;
  background: var(--color-surface);
  box-shadow: var(--shadow-card);
}

.welcome-card {
  position: relative;
  display: grid;
  min-height: 215px;
  grid-column: span 8;
  grid-template-columns: 1fr 260px;
  padding: 28px;
  background:
    radial-gradient(circle at 82% 50%, rgb(99 102 241 / 8%), transparent 34%),
    var(--color-surface) !important;
}

.welcome-copy {
  z-index: 1;
  align-self: center;
}

.welcome-tag {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 9px;
  border-radius: 8px;
  color: var(--color-primary);
  background: #efefff;
  font-size: 11px;
  font-weight: 700;
}

.welcome-copy h2 {
  margin: 16px 0 7px;
  color: var(--color-heading);
  font-size: 23px;
  line-height: 1.4;
}

.welcome-copy p {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 13px;
}

.welcome-mark {
  position: relative;
}

.mark-ring,
.mark-core,
.mark-dot {
  position: absolute;
  border-radius: 50%;
}

.mark-ring {
  top: 50%;
  left: 50%;
  border: 1px solid #dfdefe;
  transform: translate(-50%, -50%);
}

.mark-ring.is-outer { width: 168px; height: 168px; }
.mark-ring.is-inner { width: 105px; height: 105px; }

.mark-core {
  display: grid;
  top: 50%;
  left: 50%;
  width: 52px;
  height: 52px;
  color: #fff;
  background: var(--color-primary);
  box-shadow: 0 12px 25px rgb(99 102 241 / 25%);
  place-items: center;
  transform: translate(-50%, -50%);
}

.mark-dot { width: 10px; height: 10px; border: 3px solid #fff; }
.mark-dot.is-one { top: 16%; right: 19%; background: var(--color-status-danger); }
.mark-dot.is-two { bottom: 14%; left: 18%; background: var(--color-status-success); }

.todo-card {
  grid-column: span 4;
  padding: 21px;
}

.todo-card header,
.todo-card header > div,
.section-heading,
.system-stat {
  display: flex;
  align-items: center;
}

.todo-card header { justify-content: space-between; gap: 12px; }
.todo-card header > div { gap: 10px; }
.todo-card header > div > div,
.section-heading > div,
.system-stat > div { display: flex; min-width: 0; gap: 2px; flex-direction: column; }

.todo-card header strong,
.section-heading strong {
  color: var(--color-heading);
  font-size: 14px;
}

.todo-card header small,
.section-heading small,
.system-stat small {
  color: var(--color-text-muted);
  font-size: 11px;
}

.card-icon {
  display: grid;
  width: 41px;
  height: 41px;
  flex: 0 0 auto;
  border-radius: 12px;
  font-size: 16px;
  place-items: center;
}

.card-icon.is-warning { color: #a66c13; background: #fff3de; }
.card-icon.is-purple { color: var(--color-primary); background: #efefff; }
.card-icon.is-green { color: #138265; background: #e9f8f2; }
.card-icon.is-orange { color: #a66c13; background: #fff3de; }
.card-icon.is-blue { color: #3476a8; background: #eaf5fc; }

.todo-total {
  color: var(--color-heading);
  font-size: 27px;
  font-weight: 750;
}

.todo-item,
.todo-empty {
  display: flex;
  min-height: 72px;
  align-items: center;
  margin-top: 24px;
  border-radius: 12px;
  background: #f7f8fb;
}

.todo-item { gap: 10px; padding: 12px; }
.todo-item > span { display: grid; width: 34px; height: 34px; border-radius: 10px; color: #a66c13; background: #fff3de; place-items: center; }
.todo-item > div { display: flex; min-width: 0; gap: 2px; flex: 1; flex-direction: column; }
.todo-item strong { color: var(--color-heading); font-size: 13px; }
.todo-item small { color: var(--color-text-muted); font-size: 11px; }
.todo-item b { color: #a66c13; font-size: 16px; }
.todo-empty { justify-content: center; gap: 8px; color: var(--color-text-muted); font-size: 12px; }
.todo-empty i { color: var(--color-status-success); }

.system-summary-card {
  grid-column: span 8;
  padding: 21px;
}

.section-heading {
  justify-content: space-between;
  gap: 16px;
}

.section-heading > span {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 5px 8px;
  border-radius: 7px;
  color: #138265;
  background: #e9f8f2;
  font-size: 11px;
  font-weight: 700;
}

.system-stat-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 9px;
  margin-top: 19px;
}

.system-stat {
  gap: 9px;
  padding: 12px;
  border-radius: 12px;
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
  font-size: 10px;
  font-weight: 500;
}

.module-card {
  grid-column: span 4;
  padding: 21px;
}

.module-list {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
  margin-top: 19px;
}

.module-list > div {
  display: grid;
  min-height: 60px;
  align-content: center;
  gap: 2px 7px;
  padding: 10px;
  border: 1px solid #edf0f4;
  border-radius: 11px;
  color: var(--color-text-muted);
  background: #fafbfc;
  grid-template-columns: auto 1fr;
}

.module-list i { grid-row: span 2; align-self: center; font-size: 15px; }
.module-list span { color: var(--color-text); font-size: 12px; font-weight: 650; }
.module-list b { font-size: 10px; font-weight: 500; }
.module-list .is-ready { border-color: #dcefe7; color: #138265; background: #f1faf6; }
.module-list .is-ready span,
.module-list .is-ready b { color: #138265; }

.overview-skeleton span {
  height: 190px;
  grid-column: span 4;
  border-radius: 16px;
  background: linear-gradient(100deg, #f3f5f8 30%, #fafbfc 50%, #f3f5f8 70%);
  background-size: 220% 100%;
  animation: skeleton 1.4s ease infinite;
}

.overview-skeleton .is-welcome { height: 215px; grid-column: span 8; }
.overview-skeleton .is-todo { height: 215px; }
.overview-skeleton span:nth-child(3) { grid-column: span 8; }

@keyframes skeleton { to { background-position: -220% 0; } }

.overview-state {
  display: flex;
  min-height: 280px;
  align-items: center;
  justify-content: center;
  gap: 7px;
  border: 1px dashed var(--color-border);
  border-radius: 16px;
  color: var(--color-text-muted);
  background: rgb(255 255 255 / 60%);
  flex-direction: column;
  text-align: center;
}

.overview-state i { color: var(--color-status-danger); font-size: 25px; }
.overview-state strong { color: var(--color-heading); font-size: 14px; }
.overview-state p { margin: 0; font-size: 13px; }
.overview-state button { min-height: 38px; margin-top: 5px; padding: 0 13px; border: 1px solid var(--color-border); border-radius: 10px; color: var(--color-text); background: #fff; font: 600 13px inherit; cursor: pointer; }

@media (max-width: 1050px) {
  .welcome-card,
  .todo-card,
  .system-summary-card,
  .module-card { grid-column: span 12; }
}

@media (max-width: 700px) {
  .welcome-card { min-height: auto; grid-template-columns: 1fr; padding: 21px; }
  .welcome-mark { display: none; }
  .welcome-copy h2 { font-size: 20px; }
  .system-stat-grid { grid-template-columns: 1fr 1fr; }
}

@media (max-width: 420px) {
  .system-stat-grid,
  .module-list { grid-template-columns: 1fr; }
}
</style>
