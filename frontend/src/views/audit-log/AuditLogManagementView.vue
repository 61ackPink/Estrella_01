<script setup lang="ts">
// 这个页面负责：查询操作日志、筛选操作记录并查看完整日志详情

import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue'

import { getApiErrorMessage } from '@/api/error'
import AppAuditPresentation from '@/components/common/AppAuditPresentation.vue'
import AppModal from '@/components/common/AppModal.vue'
import AppRefreshButton from '@/components/common/AppRefreshButton.vue'
import AppSelect from '@/components/common/AppSelect.vue'
import AppStatCard from '@/components/common/AppStatCard.vue'
import AppStatusBadge from '@/components/common/AppStatusBadge.vue'
import AppTabs from '@/components/common/AppTabs.vue'
import { useMessage } from '@/composables/useMessage'
import { getAuditLogDetail, getAuditLogList } from '@/modules/audit-log/api'
import type {
  AuditLogDetail,
  AuditLogItem,
  AuditLogListParams,
  AuditLogResult,
} from '@/modules/audit-log/types'

type ResultFilter = 'all' | AuditLogResult

const logs = ref<AuditLogItem[]>([])
const isLoading = ref(false)
const isUpdating = ref(false)
const hasLoaded = ref(false)
const errorMessage = ref('')
const searchKeyword = ref('')
const resultFilter = ref<ResultFilter>('all')
const moduleFilter = ref('')
const targetTypeFilter = ref('')
const startTime = ref('')
const endTime = ref('')
const currentPage = ref(1)
const pageSize = ref(12)
const count = ref(0)
const totalPages = ref(1)
const contentVersion = ref(0)
const stats = reactive({ total: 0, success: 0, failed: 0 })
const message = useMessage()

let latestRequestId = 0
let searchTimer: ReturnType<typeof setTimeout> | null = null

const resultTabs = [
  { label: '全部日志', value: 'all' },
  { label: '操作成功', value: 'success' },
  { label: '操作失败', value: 'failed' },
]

const moduleOptions = [
  { label: '全部模块', value: '' },
  { label: '用户管理', value: 'users' },
  { label: '权限管理', value: 'rbac' },
  { label: '系统审计', value: 'audit' },
  { label: '商品管理', value: 'products' },
  { label: '库存管理', value: 'inventory' },
  { label: '订单管理', value: 'orders' },
  { label: '财务管理', value: 'finance' },
]

const targetTypeOptions = [
  { label: '全部操作对象', value: '' },
  { label: '用户', value: 'user' },
  { label: '角色', value: 'role' },
  { label: '页面', value: 'page' },
  { label: '操作权限', value: 'permission' },
]

const pageSizeOptions = [8, 12, 20].map((value) => ({
  label: `每页 ${value} 条`,
  value: String(value),
}))

const pageDescription = computed(() => {
  if (!count.value) return '共 0 条操作日志'
  const start = (currentPage.value - 1) * pageSize.value + 1
  const end = Math.min(currentPage.value * pageSize.value, count.value)
  return `显示 ${start}-${end}，共 ${count.value} 条操作日志`
})

const detailChanges = computed(() => {
  if (!detailTarget.value?.changes) return ''
  return JSON.stringify(detailTarget.value.changes, null, 2)
})

const groupedLogs = computed(() => {
  const groups = new Map<string, { key: string; label: string; logs: AuditLogItem[] }>()

  logs.value.forEach((log) => {
    const date = new Date(log.created_at)
    const validDate = !Number.isNaN(date.getTime())
    const key = validDate
      ? `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`
      : 'unknown'
    const label = validDate ? key : '时间未知'

    const group = groups.get(key) ?? { key, label, logs: [] }
    group.logs.push(log)
    groups.set(key, group)
  })

  return Array.from(groups.values())
})

// ============ 获取日志列表和统计 ============
function toApiTime(value: string) {
  if (!value) return undefined
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? undefined : date.toISOString()
}

function getListParams(): AuditLogListParams {
  return {
    page: currentPage.value,
    page_size: pageSize.value,
    keyword: searchKeyword.value.trim() || undefined,
    module: moduleFilter.value || undefined,
    result: resultFilter.value === 'all' ? undefined : resultFilter.value,
    target_type: targetTypeFilter.value || undefined,
    start_time: toApiTime(startTime.value),
    end_time: toApiTime(endTime.value),
  }
}

async function loadLogs() {
  const requestId = ++latestRequestId
  const firstLoad = !hasLoaded.value
  if (firstLoad) isLoading.value = true
  else isUpdating.value = true
  errorMessage.value = ''

  try {
    const result = await getAuditLogList(getListParams())
    if (requestId !== latestRequestId) return
    logs.value = result.data.results
    count.value = result.data.count
    currentPage.value = result.data.page
    totalPages.value = Math.max(result.data.total_pages, 1)
    if (!firstLoad) contentVersion.value += 1
  } catch (error) {
    if (requestId !== latestRequestId) return
    if (firstLoad) logs.value = []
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
    const [all, success, failed] = await Promise.all([
      getAuditLogList({ page: 1, page_size: 1 }),
      getAuditLogList({ result: 'success', page: 1, page_size: 1 }),
      getAuditLogList({ result: 'failed', page: 1, page_size: 1 }),
    ])
    stats.total = all.data.count
    stats.success = success.data.count
    stats.failed = failed.data.count
  } catch {
    // 统计加载失败不影响日志列表继续使用。
  }
}

async function refreshData() {
  if (isLoading.value || isUpdating.value) return
  await Promise.all([loadLogs(), loadStats()])
}

function resetAndLoad() {
  currentPage.value = 1
  loadLogs()
}

function changePage(nextPage: number) {
  if (nextPage < 1 || nextPage > totalPages.value || nextPage === currentPage.value) return
  currentPage.value = nextPage
  loadLogs()
}

watch(searchKeyword, () => {
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(resetAndLoad, 150)
})

// ============ 查看完整日志详情 ============
const isDetailOpen = ref(false)
const isDetailLoading = ref(false)
const detailTarget = ref<AuditLogDetail | null>(null)
const detailError = ref('')

async function openDetail(log: AuditLogItem) {
  isDetailOpen.value = true
  isDetailLoading.value = true
  detailError.value = ''
  detailTarget.value = null

  try {
    const result = await getAuditLogDetail(log.id)
    detailTarget.value = result.data
  } catch (error) {
    detailError.value = getApiErrorMessage(error)
    message.error(detailError.value)
  } finally {
    isDetailLoading.value = false
  }
}

// ============ 页面显示文字 ============
function getResultVariant(result: AuditLogResult) {
  return result === 'success' ? 'success' : 'danger'
}

function getResultLabel(result: AuditLogResult) {
  return result === 'success' ? '成功' : '失败'
}

function getOperatorName(log: AuditLogItem) {
  return log.operator_nickname || log.operator_username || '系统'
}

function getModuleLabel(value: string) {
  return moduleOptions.find((item) => item.value === value)?.label || value || '未分类'
}

function getTargetTypeLabel(value: string) {
  return targetTypeOptions.find((item) => item.value === value)?.label || value || '其他对象'
}

function getTargetName(log: AuditLogItem) {
  return log.target_name || (log.target_id ? `${getTargetTypeLabel(log.target_type)} #${log.target_id}` : '—')
}

function formatDateTime(value: string) {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  }).format(date)
}

function formatTime(value: string) {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return new Intl.DateTimeFormat('zh-CN', {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  }).format(date)
}

onMounted(() => {
  loadLogs()
  loadStats()
})

onUnmounted(() => {
  if (searchTimer) clearTimeout(searchTimer)
})
</script>

<template>
  <section class="audit-page">
    <!-- ============ 顶部统计和搜索 ============ -->
    <div class="page-topbar">
      <div class="stats">
        <AppStatCard label="日志总数" :value="stats.total" icon="bi bi-clock-history" />
        <AppStatCard label="操作成功" :value="stats.success" icon="bi bi-check-circle" variant="success" />
        <AppStatCard label="操作失败" :value="stats.failed" icon="bi bi-x-circle" variant="danger" />
      </div>
      <div class="search-box">
        <i class="bi bi-search" aria-hidden="true"></i>
        <input v-model="searchKeyword" type="search" placeholder="搜索操作人、对象或操作摘要" aria-label="搜索操作日志" />
      </div>
    </div>

    <!-- ============ 日志筛选 ============ -->
    <div class="filter-topbar">
      <AppTabs v-model="resultFilter" :options="resultTabs" aria-label="操作结果筛选" @update:model-value="resetAndLoad" />
      <div class="filter-actions">
        <AppSelect v-model="moduleFilter" :options="moduleOptions" aria-label="筛选所属模块" @change="resetAndLoad" />
        <AppSelect v-model="targetTypeFilter" :options="targetTypeOptions" aria-label="筛选操作对象" @change="resetAndLoad" />
        <AppSelect :model-value="String(pageSize)" :options="pageSizeOptions" aria-label="选择每页数量"
          @update:model-value="pageSize = Number($event)" @change="resetAndLoad" />
        <AppRefreshButton :loading="isUpdating" @refresh="refreshData" />
      </div>
    </div>

    <div class="time-filters">
      <label><span>开始时间</span><input v-model="startTime" type="datetime-local" @change="resetAndLoad" /></label>
      <i class="bi bi-arrow-right" aria-hidden="true"></i>
      <label><span>结束时间</span><input v-model="endTime" type="datetime-local" @change="resetAndLoad" /></label>
      <button v-if="startTime || endTime" type="button"
        @click="startTime = ''; endTime = ''; resetAndLoad()">清空时间</button>
    </div>

    <!-- ============ 日志内容 ============ -->
    <div class="content-area">
      <div v-if="isLoading" class="state-card"><i class="bi bi-arrow-repeat is-spinning"></i><span>正在加载操作日志</span></div>
      <div v-else-if="errorMessage && !logs.length" class="state-card is-error">
        <i class="bi bi-exclamation-circle"></i><span>{{ errorMessage }}</span><button type="button"
          @click="refreshData">重新加载</button>
      </div>
      <div v-else-if="!logs.length" class="state-card"><i class="bi bi-inbox"></i><span>没有找到符合条件的操作日志</span></div>

      <Transition v-else name="app-fade-slide" mode="out-in">
        <div v-if="!isLoading && logs.length" :key="contentVersion" class="audit-timeline">
          <section v-for="group in groupedLogs" :key="group.key" class="timeline-group">
            <header class="timeline-date"><time>{{ group.label }}</time><span aria-hidden="true"></span></header>
            <div class="timeline-items">
              <article v-for="log in group.logs" :key="log.id" class="timeline-item" tabindex="0"
                @click="openDetail(log)" @keydown.enter="openDetail(log)">
                <time class="timeline-time">{{ formatTime(log.created_at) }}</time>
                <span class="timeline-marker" :class="{ 'is-failed': log.result === 'failed' }" aria-hidden="true"></span>
                <div class="timeline-content">
                  <div class="timeline-main">
                    <AppAuditPresentation :presentation="log.presentation" :fallback="log.summary" mode="compact" />
                  </div>
                  <div class="timeline-meta">
                    <time>{{ formatDateTime(log.created_at) }}</time>
                    <span>{{ getModuleLabel(log.module) }}</span>
                  </div>
                </div>
              </article>
            </div>
          </section>
        </div>
      </Transition>
    </div>

    <!-- ============ 页码 ============ -->
    <footer class="pagination">
      <span>{{ pageDescription }}</span>
      <div><button type="button" :disabled="currentPage <= 1" aria-label="上一页" @click="changePage(currentPage - 1)"><i
            class="bi bi-chevron-left"></i></button>
        <strong>{{ currentPage }} / {{ totalPages }}</strong>
        <button type="button" :disabled="currentPage >= totalPages" aria-label="下一页"
          @click="changePage(currentPage + 1)"><i class="bi bi-chevron-right"></i></button>
      </div>
    </footer>

    <!-- ============ 日志详情 ============ -->
    <AppModal v-model="isDetailOpen" title="操作日志详情" size="large">
      <div v-if="isDetailLoading" class="detail-state"><i
          class="bi bi-arrow-repeat is-spinning"></i><span>正在加载完整日志</span></div>
      <div v-else-if="detailError" class="detail-state is-error"><i class="bi bi-exclamation-circle"></i><span>{{
          detailError }}</span></div>
      <div v-else-if="detailTarget" class="detail-content">
        <header class="detail-presentation">
          <AppAuditPresentation :presentation="detailTarget.presentation" :fallback="detailTarget.summary" mode="detail" />
          <AppStatusBadge :variant="getResultVariant(detailTarget.result)">{{ getResultLabel(detailTarget.result) }}
          </AppStatusBadge>
        </header>
        <dl class="detail-grid">
          <div>
            <dt>操作人</dt>
            <dd>{{ getOperatorName(detailTarget) }}</dd>
          </div>
          <div>
            <dt>操作角色</dt>
            <dd>{{ detailTarget.operator_role_name || '—' }}</dd>
          </div>
          <div>
            <dt>所属模块</dt>
            <dd>{{ getModuleLabel(detailTarget.module) }}</dd>
          </div>
          <div>
            <dt>操作对象</dt>
            <dd>{{ getTargetName(detailTarget) }}</dd>
          </div>
          <div>
            <dt>操作时间</dt>
            <dd>{{ formatDateTime(detailTarget.created_at) }}</dd>
          </div>
          <div>
            <dt>请求方法</dt>
            <dd><code>{{ detailTarget.request_method || '—' }}</code></dd>
          </div>
        </dl>
        <section class="detail-section">
          <h4>原始变化数据</h4>
          <pre v-if="detailChanges">{{ detailChanges }}</pre>
          <p v-else class="empty-detail">本次操作没有原始变化数据</p>
        </section>
        <section class="detail-section request-detail">
          <h4>请求信息</h4>
          <dl>
            <div>
              <dt>请求路径</dt>
              <dd><code>{{ detailTarget.request_path || '—' }}</code></dd>
            </div>
            <div>
              <dt>IP 地址</dt>
              <dd>{{ detailTarget.ip_address || '—' }}</dd>
            </div>
            <div>
              <dt>追踪标识</dt>
              <dd>{{ detailTarget.request_id || '—' }}</dd>
            </div>
          </dl>
        </section>
      </div>
      <template #footer><button class="secondary-button" type="button"
          @click="isDetailOpen = false">关闭</button></template>
    </AppModal>
  </section>
</template>

<style scoped>
.audit-page {
  display: flex;
  min-height: var(--admin-page-min-height);
  flex-direction: column;
  gap: var(--space-4);
  font-family: var(--font-family-base);
}

.page-topbar,
.filter-topbar,
.stats,
.filter-actions,
.view-switch,
.pagination,
.pagination>div,
.time-filters {
  display: flex;
  align-items: center;
}

.page-topbar,
.filter-topbar,
.pagination {
  justify-content: space-between;
  gap: var(--space-4);
}

.stats {
  gap: var(--space-3);
}

.search-box {
  position: relative;
  width: min(360px, 100%);
}

.search-box i {
  position: absolute;
  top: 50%;
  left: var(--space-4);
  color: var(--color-text-muted);
  transform: translateY(-50%);
}

.search-box input,
.time-filters input {
  width: 100%;
  height: var(--control-height-default);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  color: var(--color-text);
  background: var(--color-surface);
  font: inherit;
  outline: 0;
  transition: var(--transition-hover);
}

.search-box input {
  padding: 0 var(--space-4) 0 42px;
}

.search-box input:focus,
.time-filters input:focus {
  border-color: var(--color-primary);
  box-shadow: var(--shadow-focus);
}

.filter-topbar :deep(.app-tabs) {
  width: 360px;
}

.filter-actions {
  gap: var(--space-2);
}

.filter-actions :deep(.app-select) {
  min-width: 150px;
}

.view-switch {
  gap: var(--space-2);
}

.view-switch button,
.pagination button,
.card-footer button {
  display: grid;
  width: var(--control-height-default);
  height: var(--control-height-default);
  border: 1px solid transparent;
  border-radius: var(--radius-control);
  color: var(--color-text-muted);
  background: var(--color-surface);
  cursor: pointer;
  place-items: center;
  transition: var(--transition-hover);
}

.view-switch button:hover,
.view-switch button.is-active,
.card-footer button:hover {
  border-color: var(--color-hover-border);
  color: var(--color-primary);
  background: var(--color-hover-background);
  box-shadow: var(--shadow-card-hover);
}

.time-filters {
  min-height: 48px;
  gap: var(--space-2);
  padding: var(--space-2) var(--space-3);
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-card);
  background: var(--color-surface);
}

.time-filters label {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  color: var(--color-text-muted);
  font-size: var(--font-size-secondary);
}

.time-filters input {
  width: 190px;
  padding: 0 var(--space-3);
}

.time-filters>i {
  color: var(--color-text-muted);
}

.time-filters button {
  margin-left: auto;
  border: 0;
  color: var(--color-primary);
  background: transparent;
  cursor: pointer;
  font: inherit;
  font-size: var(--font-size-secondary);
}

.content-area {
  flex: 1;
}

.state-card,
.detail-state {
  display: flex;
  min-height: 220px;
  align-items: center;
  justify-content: center;
  flex-direction: column;
  gap: var(--space-3);
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-card);
  color: var(--color-text-muted);
  background: var(--color-surface);
}

.state-card i,
.detail-state i {
  color: var(--color-primary);
  font-size: 24px;
}

.state-card button {
  border: 0;
  color: var(--color-primary);
  background: transparent;
  cursor: pointer;
  font: inherit;
}

/* ============ 操作日志时间线 ============ */
.audit-timeline {
  padding: var(--space-4) var(--space-5);
  border: 0;
  border-radius: var(--radius-card);
  background: var(--color-surface);
  box-shadow: none;
}

.timeline-group + .timeline-group {
  margin-top: var(--space-5);
}

.timeline-date {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  color: var(--color-text-muted);
  font-size: var(--font-size-secondary);
  font-weight: 600;
}

.timeline-date span {
  height: 1px;
  flex: 1;
  background: var(--color-divider);
}

.timeline-items {
  margin-top: var(--space-2);
}

.timeline-item {
  position: relative;
  display: grid;
  min-height: 76px;
  grid-template-columns: 74px 18px minmax(0, 1fr);
  align-items: start;
  column-gap: var(--space-3);
  padding: var(--space-3) var(--space-2);
  border-radius: var(--radius-control);
  cursor: pointer;
  outline: 0;
  transition: var(--transition-hover);
}

.timeline-item:hover,
.timeline-item:focus-visible {
  background: var(--color-hover-background);
}

.timeline-time {
  padding-top: 2px;
  color: var(--color-text-muted);
  font-size: var(--font-size-secondary);
  font-variant-numeric: tabular-nums;
  line-height: 1.65;
  text-align: right;
}

.timeline-marker {
  position: relative;
  display: block;
  width: 9px;
  height: 9px;
  margin: 7px auto 0;
  border: 2px solid var(--color-surface);
  border-radius: var(--radius-round);
  background: var(--color-primary);
  box-shadow: 0 0 0 2px var(--color-primary-soft);
}

.timeline-marker::after {
  position: absolute;
  top: 14px;
  left: 50%;
  width: 1px;
  height: 55px;
  background: var(--color-divider);
  content: '';
  transform: translateX(-50%);
}

.timeline-item:last-child .timeline-marker::after {
  display: none;
}

.timeline-marker.is-failed {
  background: var(--color-status-danger);
  box-shadow: 0 0 0 2px var(--color-status-danger-background);
}

.timeline-content {
  min-width: 0;
}

.timeline-main {
  display: flex;
  min-width: 0;
  align-items: flex-start;
  justify-content: flex-start;
}

.timeline-main :deep(.app-audit-presentation) {
  flex: 1;
}

.timeline-meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--space-2);
  margin-top: var(--space-2);
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

.timeline-meta span::before {
  margin-right: var(--space-2);
  color: var(--color-divider-strong);
  content: '·';
}

.timeline-meta time {
  display: inline;
}

.timeline-detail-button {
  display: grid;
  width: 32px;
  height: 32px;
  margin-top: -3px;
  border: 0;
  border-radius: var(--radius-control);
  color: var(--color-text-muted);
  background: transparent;
  cursor: pointer;
  place-items: center;
  transition: var(--transition-hover);
}

.timeline-item:hover .timeline-detail-button,
.timeline-detail-button:hover {
  color: var(--color-primary);
  background: var(--color-surface);
  box-shadow: var(--shadow-card);
}

.is-error i {
  color: var(--color-status-danger);
}

.is-spinning {
  animation: spin 800ms linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

.audit-collection.is-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: var(--space-4);
}

.list-header {
  display: none;
}

.audit-card {
  position: relative;
  display: grid;
  min-width: 0;
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-card);
  background: var(--color-surface);
  box-shadow: var(--shadow-card);
  cursor: pointer;
  outline: 0;
  transition: var(--transition-hover);
}

.audit-card:hover,
.audit-card:focus-visible {
  border-color: var(--color-hover-border);
  box-shadow: var(--shadow-card-hover);
}

.is-grid .audit-card {
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: var(--space-3);
  padding: var(--space-4);
}

.action-cell {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: var(--space-3);
}

.action-icon {
  display: grid;
  width: 42px;
  height: 42px;
  flex: 0 0 42px;
  border-radius: var(--radius-control);
  color: var(--color-status-success);
  background: var(--color-status-success-background);
  place-items: center;
}

.action-icon.is-failed {
  color: var(--color-status-danger);
  background: var(--color-status-danger-background);
}

.action-cell div {
  min-width: 0;
}

.is-grid .action-cell {
  grid-column: 1/-1;
  padding-right: 72px;
}

.action-cell strong,
.meta-cell strong {
  display: block;
  overflow: hidden;
  color: var(--color-heading);
  font-size: 14px;
  font-weight: 600;
  line-height: 1.4;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.action-cell code,
.meta-cell span {
  display: block;
  margin-top: 3px;
  overflow: hidden;
  color: var(--color-text-muted);
  font-family: var(--font-family-base);
  font-size: 12px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.summary {
  grid-column: 1/-1;
  min-height: 42px;
  margin: 0;
  padding: var(--space-3);
  border-radius: var(--radius-control);
  color: var(--color-text-secondary);
  background: var(--color-page-background);
  font-size: var(--font-size-body);
  line-height: 1.6;
}

.meta-cell small,
.result-cell small,
.time-cell small {
  display: block;
  margin-bottom: 4px;
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

.result-cell {
  text-align: right;
}

.is-grid .result-cell {
  position: absolute;
  top: var(--space-4);
  right: var(--space-4);
}

.is-grid .result-cell small {
  display: none;
}

.time-cell {
  text-align: right;
}

.is-grid .time-cell {
  text-align: left;
}

.time-cell time {
  color: var(--color-text);
  font-size: var(--font-size-secondary);
}

.card-footer {
  display: flex;
  grid-column: 1/-1;
  align-items: center;
  justify-content: space-between;
  padding-top: var(--space-3);
  border-top: 1px solid var(--color-divider);
  color: var(--color-text-muted);
  font-size: var(--font-size-secondary);
}

.card-footer button {
  width: 32px;
  height: 32px;
}

.audit-collection.is-list {
  display: grid;
  overflow: hidden;
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-card);
  background: var(--color-surface);
  box-shadow: var(--shadow-card);
}

.is-list .list-header,
.is-list .audit-card {
  display: grid;
  grid-template-columns: minmax(260px, 2fr) minmax(130px, 1fr) minmax(150px, 1fr) 90px 170px 44px;
  align-items: center;
  column-gap: var(--space-4);
}

.is-list .list-header {
  min-height: 44px;
  padding: 0 var(--space-4);
  color: var(--color-text-muted);
  background: var(--color-page-background);
  font-size: var(--font-size-caption);
}

.is-list .audit-card {
  min-height: 78px;
  padding: var(--space-3) var(--space-4);
  border: 0;
  border-top: 1px solid var(--color-divider);
  border-radius: 0;
  box-shadow: none;
}

.is-list .audit-card:hover {
  background: var(--color-hover-background);
}

.is-list .summary {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
}

.is-list .action-cell {
  grid-column: 1;
}

.is-list .operator {
  grid-column: 2;
}

.is-list .target {
  grid-column: 3;
}

.is-list .result-cell {
  grid-column: 4;
  text-align: left;
}

.is-list .time-cell {
  grid-column: 5;
  text-align: left;
}

.is-list .card-footer {
  display: block;
  grid-column: 6;
  padding: 0;
  border: 0;
}

.is-list .card-footer>span {
  display: none;
}

.pagination {
  min-height: 48px;
  margin-top: auto;
  color: var(--color-text-muted);
  font-size: var(--font-size-secondary);
}

.pagination>div {
  gap: var(--space-3);
}

.pagination button {
  border-color: var(--color-divider);
}

.pagination button:hover:not(:disabled) {
  color: var(--color-primary);
  border-color: var(--color-hover-border);
  background: var(--color-hover-background);
}

.pagination button:disabled {
  cursor: not-allowed;
  opacity: .4;
}

.pagination strong {
  color: var(--color-text);
  font-weight: 600;
}

.detail-state {
  min-height: 300px;
  border: 0;
}

.detail-presentation {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-4);
  padding: var(--space-4);
  border-radius: var(--radius-control);
  background: var(--color-page-background);
}

.detail-presentation :deep(.app-audit-presentation) {
  flex: 1;
}

.detail-summary {
  display: flex;
  align-items: center;
  gap: var(--space-3);
}

.detail-summary>div {
  flex: 1;
}

.detail-summary h3 {
  margin: 0;
  color: var(--color-heading);
  font-size: 18px;
}

.detail-summary code {
  color: var(--color-text-muted);
  font-family: var(--font-family-base);
  font-size: 12px;
}

.detail-description {
  margin: var(--space-4) 0;
  padding: var(--space-3) var(--space-4);
  border-radius: var(--radius-control);
  color: var(--color-text-secondary);
  background: var(--color-page-background);
  line-height: 1.6;
}

.detail-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  margin: 0;
  gap: 0 var(--space-4);
}

.detail-grid div,
.request-detail dl div {
  padding: var(--space-3) 0;
  border-bottom: 1px solid var(--color-divider);
}

.detail-grid dt,
.request-detail dt {
  margin-bottom: 5px;
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

.detail-grid dd,
.request-detail dd {
  margin: 0;
  color: var(--color-text);
  font-size: var(--font-size-body);
  overflow-wrap: anywhere;
}

.detail-section,
.failure-panel {
  margin-top: var(--space-5);
}

.detail-section h4,
.failure-panel h4 {
  margin: 0 0 var(--space-3);
  color: var(--color-heading);
  font-size: 14px;
}

.detail-section pre {
  max-height: 280px;
  margin: 0;
  padding: var(--space-4);
  overflow: auto;
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-control);
  color: var(--color-text);
  background: var(--color-page-background);
  font-size: 12px;
  line-height: 1.65;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  user-select: text;
}

.empty-detail {
  margin: 0;
  padding: var(--space-4);
  border-radius: var(--radius-control);
  color: var(--color-text-muted);
  background: var(--color-page-background);
  text-align: center;
}

.failure-panel {
  padding: var(--space-4);
  border-radius: var(--radius-control);
  color: var(--color-status-danger);
  background: var(--color-status-danger-background);
}

.failure-panel p {
  margin: 0;
  line-height: 1.6;
}

.request-detail dl {
  display: grid;
  grid-template-columns: 2fr 1fr 1fr;
  margin: 0;
  gap: 0 var(--space-4);
}

.secondary-button {
  min-height: var(--control-height-default);
  padding: 0 var(--space-4);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  color: var(--color-text-secondary);
  background: var(--color-control-background);
  cursor: pointer;
  font: inherit;
  font-weight: 600;
  transition: var(--transition-hover);
}

.secondary-button:hover {
  border-color: var(--color-hover-border);
  background: var(--color-hover-background);
  box-shadow: var(--shadow-card-hover);
}

@media (max-width:1200px) {
  .audit-collection.is-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .filter-topbar {
    align-items: flex-start;
    flex-direction: column;
  }

  .filter-actions {
    width: 100%;
  }
}

@media (max-width:760px) {
  .audit-page {
    gap: var(--space-3);
  }

  .page-topbar {
    align-items: stretch;
    flex-direction: column;
  }

  .stats {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .stats :deep(.app-stat-card) {
    width: 100%;
    min-width: 0;
  }

  .stats :deep(.app-stat-card:first-child) {
    grid-column: 1/-1;
  }

  .search-box {
    width: 100%;
  }

  .filter-topbar :deep(.app-tabs) {
    width: 100%;
  }

  .filter-actions {
    display: grid;
    grid-template-columns: 1fr 1fr auto auto;
  }

  .filter-actions :deep(.app-select:first-child) {
    grid-column: 1/-1;
  }

  .filter-actions :deep(.app-select) {
    min-width: 0;
  }

  .time-filters {
    display: grid;
    grid-template-columns: 1fr;
  }

  .time-filters label {
    display: block;
  }

  .time-filters label span {
    display: block;
    margin-bottom: var(--space-2);
  }

  .time-filters input {
    width: 100%;
  }

  .time-filters>i {
    display: none;
  }

  .time-filters button {
    margin: 0;
    justify-self: start;
  }

  .audit-timeline {
    padding: var(--space-3);
  }

  .timeline-group + .timeline-group {
    margin-top: var(--space-4);
  }

  .timeline-item {
    grid-template-columns: 18px minmax(0, 1fr);
    column-gap: var(--space-2);
    padding: var(--space-3) var(--space-1);
  }

  .timeline-time {
    display: none;
  }

  .timeline-marker {
    grid-column: 1;
  }

  .timeline-content {
    grid-column: 2;
  }

  .timeline-main {
    gap: var(--space-2);
  }

  .timeline-meta time {
    display: inline;
  }

  .detail-presentation {
    flex-direction: column;
  }

  .audit-collection.is-grid {
    grid-template-columns: 1fr;
  }

  .is-grid .audit-card {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .is-grid .time-cell {
    grid-column: 1/-1;
  }

  .is-list .list-header {
    display: none;
  }

  .is-list.audit-collection {
    display: grid;
    gap: var(--space-3);
    overflow: visible;
    border: 0;
    background: transparent;
    box-shadow: none;
  }

  .is-list .audit-card {
    display: grid;
    min-height: 0;
    grid-template-columns: 1fr 1fr;
    gap: var(--space-3);
    padding: var(--space-4);
    border: 1px solid var(--color-divider);
    border-radius: var(--radius-card);
    box-shadow: var(--shadow-card);
  }

  .is-list .action-cell {
    grid-column: 1/-1;
  }

  .is-list .operator,
  .is-list .target,
  .is-list .result-cell,
  .is-list .time-cell {
    grid-column: auto;
  }

  .is-list .card-footer {
    display: flex;
    grid-column: 1/-1;
    padding-top: var(--space-3);
    border-top: 1px solid var(--color-divider);
  }

  .is-list .card-footer>span {
    display: block;
  }

  .result-cell,
  .time-cell {
    text-align: left;
  }

  .pagination {
    align-items: flex-start;
    flex-direction: column;
  }

  .pagination>div {
    align-self: flex-end;
  }

  .detail-grid,
  .request-detail dl {
    grid-template-columns: 1fr;
  }
}

@media (prefers-reduced-motion:reduce) {
  .is-spinning {
    animation-duration: .01ms;
  }
}
</style>
