<script setup lang="ts">
// 这个页面负责：查询操作日志、筛选操作记录并查看完整日志详情

import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue'

import { getApiErrorMessage } from '@/api/error'
import AppAuditPresentation from '@/components/common/AppAuditPresentation.vue'
import AppDataState from '@/components/common/AppDataState.vue'
import AppDateTimeRange from '@/components/common/AppDateTimeRange.vue'
import AppDetailFields from '@/components/common/AppDetailFields.vue'
import AppModal from '@/components/common/AppModal.vue'
import AppRefreshButton from '@/components/common/AppRefreshButton.vue'
import AppSearchInput from '@/components/common/AppSearchInput.vue'
import AppSelect from '@/components/common/AppSelect.vue'
import AppStatCard from '@/components/common/AppStatCard.vue'
import AppStatusBadge from '@/components/common/AppStatusBadge.vue'
import AppTabs from '@/components/common/AppTabs.vue'
import { useMessage } from '@/composables/useMessage'
import { appConfig } from '@/config/app'
import { getAuditLogDetail, getAuditLogList } from '@/modules/audit-log/api'
import type { AuditLogDetail, AuditLogItem, AuditLogListParams, AuditLogResult } from '@/modules/audit-log/types'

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
    const key = validDate ? `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}` : 'unknown'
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

function getOperatorAvatar(log: AuditLogItem) {
  const avatar = log.operator_avatar
  if (!avatar) return ''
  if (avatar.startsWith('http://') || avatar.startsWith('https://')) return avatar
  return `${appConfig.apiBaseUrl}${avatar.startsWith('/') ? avatar : `/${avatar}`}`
}

function handleAvatarError(event: Event) {
  const image = event.currentTarget as HTMLImageElement
  image.hidden = true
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

function getActionName(log: AuditLogItem) {
  return log.presentation?.action.name || log.action_name || log.action || '执行操作'
}

function formatListValue(value: unknown) {
  if (value === null || value === undefined || value === '') return '空'
  if (typeof value === 'boolean') return value ? '是' : '否'
  if (typeof value === 'string' || typeof value === 'number') return String(value)
  return '已更新'
}

function getListSummary(log: AuditLogItem) {
  const changes = log.presentation?.changes || []
  const firstChange = changes[0]
  if (firstChange) {
    const before = firstChange.before?.label || formatListValue(firstChange.before?.value)
    const after = firstChange.after?.label || formatListValue(firstChange.after?.value ?? firstChange.value ?? firstChange.extra)
    const more = changes.length > 1 ? `，另有 ${changes.length - 1} 项` : ''
    return `${firstChange.label}：${before} → ${after}${more}`
  }
  return log.failure_message || log.summary || '暂无操作摘要'
}

function getListIconChange(log: AuditLogItem) {
  const change = log.presentation?.changes[0]
  if (change?.field !== 'icon') return null
  const before = typeof change.before?.value === 'string' && /^[a-z0-9-]+$/.test(change.before.value) ? change.before.value : ''
  const after = typeof change.after?.value === 'string' && /^[a-z0-9-]+$/.test(change.after.value) ? change.after.value : ''
  return before || after ? { before, after } : null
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
      <AppSearchInput v-model="searchKeyword" class="audit-search" placeholder="搜索操作人、对象或操作摘要" aria-label="搜索操作日志" />
    </div>

    <!-- ============ 日志筛选 ============ -->
    <div class="filter-topbar">
      <AppTabs v-model="resultFilter" :options="resultTabs" aria-label="操作结果筛选" @update:model-value="resetAndLoad" />
      <div class="filter-actions">
        <AppSelect v-model="moduleFilter" :options="moduleOptions" aria-label="筛选所属模块" @change="resetAndLoad" />
        <AppSelect v-model="targetTypeFilter" :options="targetTypeOptions" aria-label="筛选操作对象" @change="resetAndLoad" />
        <AppSelect :model-value="String(pageSize)" :options="pageSizeOptions" aria-label="选择每页数量" @update:model-value="pageSize = Number($event)" @change="resetAndLoad" />
        <AppDateTimeRange v-model:start="startTime" v-model:end="endTime" compact @change="resetAndLoad" />
        <AppRefreshButton :loading="isUpdating" @refresh="refreshData" />
      </div>
    </div>

    <!-- ============ 日志内容 ============ -->
    <div class="content-area">
      <Transition name="app-fade-slide" mode="out-in">
        <AppDataState v-if="isLoading" key="loading" title="正在加载操作日志" description="正在获取最新操作记录。" icon="bi bi-arrow-repeat" variant="loading" />
        <AppDataState
          v-else-if="errorMessage && !logs.length"
          key="error"
          title="操作日志加载失败"
          :description="errorMessage"
          icon="bi bi-exclamation-circle"
          variant="error"
          action-text="重新加载"
          @action="refreshData"
        />
        <AppDataState v-else-if="!logs.length" :key="`empty-${contentVersion}`" title="没有符合条件的操作日志" description="可以调整搜索内容、日志状态或筛选条件。" icon="bi bi-inbox" />
        <div v-else :key="`list-${contentVersion}`" class="audit-list" role="table" aria-label="操作日志列表">
          <div class="audit-list-header" role="row">
            <span>操作时间</span>
            <span>操作人</span>
            <span>所属模块</span>
            <span>操作对象</span>
            <span>操作类型 / 摘要</span>
            <span>结果</span>
            <span aria-hidden="true"></span>
          </div>
          <section v-for="group in groupedLogs" :key="group.key" class="audit-list-group">
            <header class="audit-list-date"><time>{{ group.label }}</time><span>{{ group.logs.length }} 条</span></header>
            <article
              v-for="log in group.logs"
              :key="log.id"
              class="audit-list-row"
              :class="{ 'is-failed': log.result === 'failed' }"
              role="row"
              tabindex="0"
              @click="openDetail(log)"
              @keydown.enter="openDetail(log)"
            >
              <time class="audit-list-time">{{ formatTime(log.created_at) }}</time>
              <div class="audit-list-operator">
                <span class="audit-list-avatar" aria-hidden="true">
                  <span>{{ getOperatorName(log).slice(0, 1).toUpperCase() }}</span>
                  <img v-if="getOperatorAvatar(log)" :src="getOperatorAvatar(log)" alt="" @error="handleAvatarError" />
                </span>
                <div><strong>{{ getOperatorName(log) }}</strong><span>{{ log.operator_role_name || '未记录角色' }}</span></div>
              </div>
              <span class="audit-list-module">{{ getModuleLabel(log.module) }}</span>
              <div class="audit-list-target">
                <strong>{{ getTargetName(log) }}</strong>
                <span>{{ getTargetTypeLabel(log.target_type) }}</span>
              </div>
              <div class="audit-list-summary">
                <strong>{{ getActionName(log) }}</strong>
                <span v-if="getListIconChange(log)" class="audit-list-icon-change">
                  <i v-if="getListIconChange(log)?.before" :class="`bi bi-${getListIconChange(log)?.before}`" :title="getListIconChange(log)?.before"></i>
                  <span v-else>无</span>
                  <i class="bi bi-arrow-right" aria-hidden="true"></i>
                  <i v-if="getListIconChange(log)?.after" :class="`bi bi-${getListIconChange(log)?.after}`" :title="getListIconChange(log)?.after"></i>
                  <span v-else>无</span>
                </span>
                <span v-else>{{ getListSummary(log) }}</span>
              </div>
              <AppStatusBadge :variant="getResultVariant(log.result)">{{ getResultLabel(log.result) }}</AppStatusBadge>
              <i class="bi bi-chevron-right audit-list-arrow" aria-hidden="true"></i>
            </article>
          </section>
        </div>
      </Transition>
    </div>

    <!-- ============ 页码 ============ -->
    <footer class="pagination">
      <span>{{ pageDescription }}</span>
      <div>
        <button type="button" :disabled="currentPage <= 1" aria-label="上一页" @click="changePage(currentPage - 1)">
          <i class="bi bi-chevron-left"></i>
        </button>
        <strong>{{ currentPage }} / {{ totalPages }}</strong>
        <button type="button" :disabled="currentPage >= totalPages" aria-label="下一页" @click="changePage(currentPage + 1)">
          <i class="bi bi-chevron-right"></i>
        </button>
      </div>
    </footer>

    <!-- ============ 日志详情 ============ -->
    <AppModal v-model="isDetailOpen" title="操作日志详情" size="large">
      <div v-if="isDetailLoading" class="detail-state"><i class="bi bi-arrow-repeat is-spinning"></i><span>正在加载完整日志</span></div>
      <div v-else-if="detailError" class="detail-state is-error">
        <i class="bi bi-exclamation-circle"></i><span>{{ detailError }}</span>
      </div>
      <div v-else-if="detailTarget" class="detail-content">
        <header class="detail-presentation">
          <AppAuditPresentation :presentation="detailTarget.presentation" :fallback="detailTarget.summary" mode="detail" />
          <AppStatusBadge :variant="getResultVariant(detailTarget.result)">{{ getResultLabel(detailTarget.result) }} </AppStatusBadge>
        </header>
        <AppDetailFields :columns="3">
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
            <dd>
              <code>{{ detailTarget.request_method || '—' }}</code>
            </dd>
          </div>
        </AppDetailFields>
        <section class="detail-section">
          <h4>原始变化数据</h4>
          <pre v-if="detailChanges">{{ detailChanges }}</pre>
          <p v-else class="empty-detail">本次操作没有原始变化数据</p>
        </section>
        <section class="detail-section request-detail">
          <h4>请求信息</h4>
          <AppDetailFields :columns="4">
            <div class="is-span-2">
              <dt>请求路径</dt>
              <dd>
                <code>{{ detailTarget.request_path || '—' }}</code>
              </dd>
            </div>
            <div>
              <dt>IP 地址</dt>
              <dd>{{ detailTarget.ip_address || '—' }}</dd>
            </div>
            <div>
              <dt>追踪标识</dt>
              <dd>{{ detailTarget.request_id || '—' }}</dd>
            </div>
          </AppDetailFields>
        </section>
      </div>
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
.pagination > div {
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

.audit-search {
  width: min(360px, 100%);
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

.content-area {
  flex: 1;
}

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

.detail-state i {
  color: var(--color-primary);
  font-size: 24px;
}

/* ============ 操作日志列表 ============ */
.audit-list {
  overflow: hidden;
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-card);
  background: var(--color-surface);
  box-shadow: var(--shadow-card);
}

.audit-list-header,
.audit-list-row {
  display: grid;
  grid-template-columns: 92px minmax(140px, 0.9fr) 110px minmax(130px, 0.9fr) minmax(260px, 1.8fr) 72px 20px;
  align-items: center;
  gap: var(--space-4);
  padding: 0 var(--space-4);
}

.audit-list-header {
  min-height: 44px;
  color: var(--color-text-muted);
  background: var(--color-page-background);
  font-size: var(--font-size-caption);
  font-weight: 600;
}

.audit-list-date {
  display: flex;
  min-height: 40px;
  align-items: center;
  gap: var(--space-2);
  padding: 0 var(--space-4);
  border-top: 1px solid var(--color-divider);
  border-bottom: 1px solid var(--color-divider);
  color: var(--color-text-secondary);
  background: color-mix(in srgb, var(--color-page-background) 70%, var(--color-surface));
  font-size: var(--font-size-secondary);
  font-weight: 600;
}

.audit-list-date span {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
  font-weight: 400;
}

.audit-list-row {
  min-height: 76px;
  border-bottom: 1px solid var(--color-divider);
  cursor: pointer;
  outline: 0;
  transition: var(--transition-hover);
}

.audit-list-group:last-child .audit-list-row:last-child {
  border-bottom: 0;
}

.audit-list-row:hover,
.audit-list-row:focus-visible {
  background: var(--color-hover-background);
}

.audit-list-row.is-failed {
  background: var(--color-status-danger-background);
}

.audit-list-row.is-failed:hover,
.audit-list-row.is-failed:focus-visible {
  box-shadow: inset 3px 0 var(--color-status-danger);
}

.audit-list-time {
  color: var(--color-text-secondary);
  font-size: var(--font-size-secondary);
  font-variant-numeric: tabular-nums;
}

.audit-list-operator {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: var(--space-3);
}

.audit-list-operator > div,
.audit-list-summary {
  display: grid;
  min-width: 0;
  gap: 3px;
}

.audit-list-operator strong,
.audit-list-operator > div > span,
.audit-list-summary strong,
.audit-list-summary span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.audit-list-summary .audit-list-icon-change {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  overflow: visible;
}

.audit-list-icon-change > i:not(.bi-arrow-right) {
  display: grid;
  width: 24px;
  height: 24px;
  border-radius: var(--radius-round);
  color: var(--color-primary);
  background: var(--color-primary-soft);
  font-size: 13px;
  place-items: center;
}

.audit-list-operator strong,
.audit-list-summary strong {
  color: var(--color-heading);
  font-size: var(--font-size-secondary);
  font-weight: 600;
}

.audit-list-operator > div > span,
.audit-list-summary span {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

.audit-list-summary {
  flex: 1;
}

.audit-list-avatar {
  position: relative;
  display: grid;
  width: 34px;
  height: 34px;
  flex: 0 0 34px;
  border-radius: var(--radius-round);
  color: var(--color-primary);
  background: var(--color-primary-soft);
  font-size: var(--font-size-secondary);
  font-weight: 700;
  place-items: center;
  overflow: hidden;
}

.audit-list-avatar img {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.audit-list-target {
  display: grid;
  min-width: 0;
  gap: 3px;
}

.audit-list-target strong,
.audit-list-target span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.audit-list-target strong {
  color: var(--color-heading);
  font-size: var(--font-size-secondary);
  font-weight: 600;
}

.audit-list-target span {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

.audit-list-module {
  display: inline-flex;
  width: fit-content;
  padding: 3px var(--space-2);
  border-radius: var(--radius-round);
  color: var(--color-primary);
  background: var(--color-primary-soft);
  font-size: var(--font-size-caption);
  font-weight: 600;
}

.audit-list-arrow {
  color: var(--color-text-muted);
  font-size: 12px;
  transition: var(--transition-hover);
}

.audit-list-row:hover .audit-list-arrow,
.audit-list-row:focus-visible .audit-list-arrow {
  color: var(--color-primary);
  transform: translateX(2px);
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

.is-list .card-footer > span {
  display: none;
}

.pagination {
  min-height: 48px;
  margin-top: auto;
  color: var(--color-text-muted);
  font-size: var(--font-size-secondary);
}

.pagination > div {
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
  opacity: 0.4;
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

.detail-summary > div {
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

@media (max-width: 1200px) {
  .audit-collection.is-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .filter-topbar {
    align-items: flex-start;
    flex-direction: column;
  }

  .filter-actions {
    width: 100%;
    flex-wrap: wrap;
  }
}

@media (max-width: 760px) {
  .audit-page {
    gap: var(--space-3);
  }

  .page-topbar {
    align-items: stretch;
    flex-direction: column;
  }

  .stats {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }

  .stats :deep(.app-stat-card) {
    width: 100%;
    min-width: 0;
  }

  .audit-search {
    width: 100%;
  }

  .filter-topbar :deep(.app-tabs) {
    width: 100%;
  }

  .filter-actions {
    position: relative;
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .filter-actions :deep(.app-select:first-child) {
    grid-column: 1/-1;
    margin-right: calc(var(--control-height-default) + var(--space-2));
  }

  .filter-actions :deep(.app-select) {
    min-width: 0;
  }

  .filter-actions :deep(.app-date-time-range) {
    grid-column: 1/-1;
  }

  .filter-actions :deep(.app-refresh-button) {
    position: absolute;
    top: 0;
    right: 0;
    width: var(--control-height-default);
    height: var(--control-height-default);
  }

  .audit-list {
    overflow: visible;
    border: 0;
    background: transparent;
    box-shadow: none;
  }

  .audit-list-header {
    display: none;
  }

  .audit-list-date {
    min-height: 36px;
    padding: 0 var(--space-1);
    border: 0;
    background: transparent;
  }

  .audit-list-group + .audit-list-group {
    margin-top: var(--space-3);
  }

  .audit-list-row {
    grid-template-columns: minmax(0, 1fr) auto;
    gap: var(--space-3);
    min-height: 0;
    margin-bottom: var(--space-3);
    padding: var(--space-4);
    border: 1px solid var(--color-divider);
    border-radius: var(--radius-card);
    background: var(--color-surface);
    box-shadow: var(--shadow-card);
  }

  .audit-list-time {
    grid-column: 1;
    grid-row: 1;
  }

  .audit-list-operator {
    grid-column: 1/-1;
    grid-row: 2;
  }

  .audit-list-target {
    grid-column: 1;
    grid-row: 4;
  }

  .audit-list-module {
    grid-column: 1;
    grid-row: 3;
  }

  .audit-list-summary {
    grid-column: 1/-1;
    grid-row: 5;
    padding-top: var(--space-3);
    border-top: 1px solid var(--color-divider);
  }

  .audit-list-row :deep(.app-status-badge) {
    grid-column: 2;
    grid-row: 1;
  }

  .audit-list-arrow {
    grid-column: 2;
    grid-row: 3/5;
    align-self: center;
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

  .is-list .card-footer > span {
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

  .pagination > div {
    align-self: flex-end;
  }

}

@media (prefers-reduced-motion: reduce) {
  .is-spinning {
    animation-duration: 0.01ms;
  }
}
/* ============ 统一数据项悬浮反馈 ============ */
.audit-list-row:hover,
.audit-list-row:focus-visible {
  outline: 0;
  background: var(--color-hover-background);
  box-shadow: inset 3px 0 0 var(--color-primary), inset 0 0 0 1px var(--color-hover-border);
  transform: none;
}

.audit-list-row.is-failed:hover,
.audit-list-row.is-failed:focus-visible {
  background: var(--color-status-danger-background);
  box-shadow: inset 3px 0 var(--color-status-danger), inset 0 0 0 1px var(--color-hover-border);
}

@media (hover: none) {
  .audit-list-row:hover { background: var(--color-surface); box-shadow: none; }
  .audit-list-row.is-failed:hover { background: var(--color-status-danger-background); box-shadow: none; }
}
</style>
