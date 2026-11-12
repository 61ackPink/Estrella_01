<script setup lang="ts">
// 这个页面负责：查询操作日志、筛选操作记录并查看完整日志详情

import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue'

import { getApiErrorMessage } from '@/api/error'
import AppDataState from '@/components/common/AppDataState.vue'
import AppDateTimeRange from '@/components/common/AppDateTimeRange.vue'
import AppDetailFields from '@/components/common/AppDetailFields.vue'
import AppRefreshButton from '@/components/common/AppRefreshButton.vue'
import AppSearchInput from '@/components/common/AppSearchInput.vue'
import AppSelect from '@/components/common/AppSelect.vue'
import AppStatCard from '@/components/common/AppStatCard.vue'
import AppStatusBadge from '@/components/common/AppStatusBadge.vue'
import AppTabs from '@/components/common/AppTabs.vue'
import { useMessage } from '@/composables/useMessage'
import { appConfig } from '@/config/app'
import { getAuditLogDetail, getAuditLogList } from '@/modules/audit-log/api'
import type { AuditLogDetail, AuditLogItem, AuditLogListParams, AuditLogResult, AuditPresentationChange } from '@/modules/audit-log/types'

type ResultFilter = 'all' | AuditLogResult
type ActionBadgeVariant = 'success' | 'warning' | 'neutral' | 'danger' | 'info'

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

const detailChanges = computed<AuditPresentationChange[]>(() => {
  if (detailTarget.value?.presentation?.changes.length) return detailTarget.value.presentation.changes
  if (!detailTarget.value?.changes) return []
  return Object.entries(detailTarget.value.changes).map(([field, value]) => ({ field, label: field, value }))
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
    const selectedLog = logs.value.find((log) => log.id === selectedLogId.value)
    if (!selectedLog && logs.value[0]) {
      void openDetail(logs.value[0], false)
    } else if (!logs.value.length) {
      selectedLogId.value = null
      detailTarget.value = null
      detailError.value = ''
    }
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
const selectedLogId = ref<number | null>(null)
let latestDetailRequestId = 0

async function openDetail(log: AuditLogItem, openMobilePanel = true) {
  const requestId = ++latestDetailRequestId
  selectedLogId.value = log.id
  isDetailOpen.value = openMobilePanel
  isDetailLoading.value = true
  detailError.value = ''
  detailTarget.value = null

  try {
    const result = await getAuditLogDetail(log.id)
    if (requestId !== latestDetailRequestId) return
    detailTarget.value = result.data
  } catch (error) {
    if (requestId !== latestDetailRequestId) return
    detailError.value = getApiErrorMessage(error)
    message.error(detailError.value)
  } finally {
    if (requestId === latestDetailRequestId) isDetailLoading.value = false
  }
}

function closeMobileDetail() {
  isDetailOpen.value = false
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

function getLogModuleLabel(log: AuditLogItem) {
  const businessModuleLabels: Record<string, string> = {
    user: '用户管理',
    role: '角色管理',
    page: '页面管理',
    permission: '操作权限管理',
  }
  return businessModuleLabels[log.target_type] || getModuleLabel(log.module)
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

function getActionMeta(log: AuditLogItem): { label: string; variant: ActionBadgeVariant } {
  const action = log.action.toLowerCase()
  const suffix = action.split('.').pop() || action

  if (/(create|add)/.test(suffix)) return { label: '新增', variant: 'success' }
  if (/(delete|remove)/.test(suffix)) return { label: '删除', variant: 'danger' }
  if (/(disable|deactivate|suspend)/.test(suffix)) return { label: '停用', variant: 'warning' }
  if (/(enable|activate|restore)/.test(suffix)) return { label: '启用', variant: 'success' }
  if (/(logout|signout)/.test(suffix)) return { label: '登出', variant: 'neutral' }
  if (/(login|signin)/.test(suffix)) return { label: '登录', variant: 'info' }
  if (/(review|approve|reject)/.test(suffix)) return { label: '审核', variant: 'warning' }
  if (/(authorize|authorization|assign|grant|revoke)/.test(suffix)) return { label: '授权', variant: 'info' }
  if (/(update|edit|change|reset)/.test(suffix)) return { label: '修改', variant: 'info' }
  return { label: '操作', variant: 'neutral' }
}

function formatListValue(value: unknown) {
  if (value === null || value === undefined || value === '') return '空'
  if (typeof value === 'boolean') return value ? '是' : '否'
  if (typeof value === 'string' || typeof value === 'number') return String(value)
  return '已更新'
}

function getSummaryTarget(log: AuditLogItem) {
  const targetName = getTargetName(log)
  return {
    type: getTargetTypeLabel(log.target_type),
    name: targetName === '—' ? '' : targetName,
  }
}

function getListSummary(log: AuditLogItem) {
  if (log.failure_message) return { before: '', targetType: '', targetName: '', after: log.failure_message }

  const actionType = getActionMeta(log).label
  const target = getSummaryTarget(log)
  const targetFields = { targetType: target.type, targetName: target.name }
  if (actionType === '新增') return { before: '新增了', ...targetFields, after: '' }
  if (actionType === '删除') return { before: '删除了', ...targetFields, after: '' }
  if (actionType === '启用') return { before: '启用了', ...targetFields, after: '' }
  if (actionType === '停用') return { before: '停用了', ...targetFields, after: '' }
  if (actionType === '登录') return { before: '', ...targetFields, after: '完成了登录' }
  if (actionType === '登出') return { before: '', ...targetFields, after: '退出了登录状态' }
  if (actionType === '审核') return { before: '审核了', ...targetFields, after: '' }
  if (actionType === '授权') return { before: '调整了', ...targetFields, after: '的授权配置' }
  return { before: `${getActionName(log)}：`, ...targetFields, after: log.summary || '' }
}

function getListChangeSummary(log: AuditLogItem) {
  if (getActionMeta(log).label !== '修改') return null
  const changes = log.presentation?.changes || []
  const change = changes[0]
  if (!change) return null
  return {
    label: change.label,
    before: change.before?.label || formatListValue(change.before?.value),
    after: change.after?.label || formatListValue(change.after?.value ?? change.value ?? change.extra),
    more: changes.length > 1 ? `，另有 ${changes.length - 1} 项变更` : '',
  }
}

function getListIconChange(log: AuditLogItem) {
  const change = log.presentation?.changes[0]
  if (change?.field !== 'icon') return null
  const before = typeof change.before?.value === 'string' && /^[a-z0-9-]+$/.test(change.before.value) ? change.before.value : ''
  const after = typeof change.after?.value === 'string' && /^[a-z0-9-]+$/.test(change.after.value) ? change.after.value : ''
  return before || after ? { before, after } : null
}

function getChangeBefore(change: AuditPresentationChange) {
  return change.before?.label || formatListValue(change.before?.value)
}

function getChangeAfter(change: AuditPresentationChange) {
  return change.after?.label || formatListValue(change.after?.value ?? change.value ?? change.extra)
}

function getChangeIconName(change: AuditPresentationChange, side: 'before' | 'after') {
  if (change.field !== 'icon') return ''
  const value = side === 'before' ? change.before?.value : change.after?.value
  return typeof value === 'string' && /^[a-z0-9-]+$/.test(value) ? value : ''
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

    <!-- ============ 日志列表和常驻详情 ============ -->
    <div class="audit-workspace">
      <div class="audit-main">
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
              :class="{ 'is-failed': log.result === 'failed', 'is-selected': selectedLogId === log.id }"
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
                <div><strong>{{ getOperatorName(log) }}</strong><span v-if="log.operator_role_name">{{ log.operator_role_name }}</span></div>
              </div>
              <span class="audit-list-module">{{ getLogModuleLabel(log) }}</span>
              <div class="audit-list-target">
                <strong>{{ getTargetName(log) }}</strong>
              </div>
              <div class="audit-list-summary">
                <AppStatusBadge class="audit-action-badge" :variant="getActionMeta(log).variant" compact>{{ getActionMeta(log).label }}</AppStatusBadge>
                <span v-if="getListIconChange(log)" class="audit-summary-text">将图标</span>
                <span v-if="getListIconChange(log)" class="audit-list-icon-change">
                  <span class="audit-list-icon-value">【<i v-if="getListIconChange(log)?.before" :class="`bi bi-${getListIconChange(log)?.before}`" :title="getListIconChange(log)?.before"></i><template v-else>无</template>】</span>
                  <span>修改为</span>
                  <span class="audit-list-icon-value">【<i v-if="getListIconChange(log)?.after" :class="`bi bi-${getListIconChange(log)?.after}`" :title="getListIconChange(log)?.after"></i><template v-else>无</template>】</span>
                </span>
                <span v-else-if="getListChangeSummary(log)" class="audit-summary-text">将{{ getListChangeSummary(log)?.label }}【<strong class="audit-summary-value">{{ getListChangeSummary(log)?.before }}</strong>】修改为【<strong class="audit-summary-value">{{ getListChangeSummary(log)?.after }}</strong>】{{ getListChangeSummary(log)?.more }}</span>
                <span v-else class="audit-summary-text">{{ getListSummary(log).before }}{{ getListSummary(log).targetType }}<template v-if="getListSummary(log).targetName">【<strong class="audit-summary-value">{{ getListSummary(log).targetName }}</strong>】</template>{{ getListSummary(log).after }}</span>
              </div>
              <AppStatusBadge class="audit-result-badge" :variant="getResultVariant(log.result)">{{ getResultLabel(log.result) }}</AppStatusBadge>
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
      </div>

      <!-- ============ 常驻日志详情 ============ -->
      <aside class="audit-detail-panel" :class="{ 'is-mobile-open': isDetailOpen }" aria-label="操作日志详情">
        <header class="audit-detail-header">
          <div><i class="bi bi-layers" aria-hidden="true"></i><h2>操作详情</h2></div>
          <button type="button" aria-label="关闭详情" @click="closeMobileDetail"><i class="bi bi-x-lg"></i></button>
        </header>
      <Transition name="app-fade-slide" mode="out-in">
      <div v-if="isDetailLoading" key="detail-loading" class="detail-state"><i class="bi bi-arrow-repeat is-spinning"></i><span>正在加载完整日志</span></div>
      <div v-else-if="detailError" key="detail-error" class="detail-state is-error">
        <i class="bi bi-exclamation-circle"></i><span>{{ detailError }}</span>
      </div>
      <div v-else-if="detailTarget" :key="`detail-${detailTarget.id}`" class="detail-content">
        <section class="detail-identity">
          <span class="detail-avatar" aria-hidden="true">
            <span>{{ getOperatorName(detailTarget).slice(0, 1).toUpperCase() }}</span>
            <img v-if="getOperatorAvatar(detailTarget)" :src="getOperatorAvatar(detailTarget)" alt="" @error="handleAvatarError" />
          </span>
          <div><strong>{{ getOperatorName(detailTarget) }}</strong><span>{{ detailTarget.operator_role_name || '未记录角色' }}</span></div>
          <AppStatusBadge :variant="getResultVariant(detailTarget.result)">{{ getResultLabel(detailTarget.result) }}</AppStatusBadge>
        </section>
        <section class="detail-summary-block" :class="{ 'is-failed': detailTarget.result === 'failed' }">
          <h3>{{ getActionName(detailTarget) }}</h3>
          <p>{{ detailTarget.failure_message || detailTarget.summary || '暂无操作摘要' }}</p>
        </section>
        <AppDetailFields :columns="2">
          <div>
            <dt>操作时间</dt>
            <dd>{{ formatDateTime(detailTarget.created_at) }}</dd>
          </div>
          <div>
            <dt>所属模块</dt>
            <dd>{{ getLogModuleLabel(detailTarget) }}</dd>
          </div>
          <div>
            <dt>操作对象</dt>
            <dd>{{ getTargetName(detailTarget) }}</dd>
          </div>
          <div>
            <dt>操作类型</dt>
            <dd>{{ getActionName(detailTarget) }}</dd>
          </div>
        </AppDetailFields>
        <section class="detail-section">
          <h4>字段变化</h4>
          <div v-if="detailChanges.length" class="detail-change-table">
            <div class="detail-change-header"><span>字段</span><span>修改前</span><span>修改后</span></div>
            <div v-for="change in detailChanges" :key="change.field" class="detail-change-row">
              <strong>{{ change.label }}</strong>
              <span>
                <i v-if="getChangeIconName(change, 'before')" :class="`bi bi-${getChangeIconName(change, 'before')}`" :title="getChangeBefore(change)"></i>
                <template v-else>{{ getChangeBefore(change) }}</template>
              </span>
              <span>
                <i v-if="getChangeIconName(change, 'after')" :class="`bi bi-${getChangeIconName(change, 'after')}`" :title="getChangeAfter(change)"></i>
                <template v-else>{{ getChangeAfter(change) }}</template>
              </span>
            </div>
          </div>
          <p v-else class="empty-detail">本次操作没有字段变化</p>
        </section>
        <details class="detail-environment">
          <summary><span><i class="bi bi-display" aria-hidden="true"></i>环境信息</span><i class="bi bi-chevron-down" aria-hidden="true"></i></summary>
          <dl>
            <div><dt>请求方法</dt><dd>{{ detailTarget.request_method || '—' }}</dd></div>
            <div><dt>IP 地址</dt><dd>{{ detailTarget.ip_address || '—' }}</dd></div>
            <div class="is-full"><dt>请求路径</dt><dd><code>{{ detailTarget.request_path || '—' }}</code></dd></div>
            <div class="is-full"><dt>追踪标识</dt><dd>{{ detailTarget.request_id || '—' }}</dd></div>
          </dl>
        </details>
      </div>
      <AppDataState v-else key="detail-empty" title="暂无日志详情" description="当前列表没有可查看的日志。" icon="bi bi-file-earmark-text" />
      </Transition>
      </aside>
      <button v-if="isDetailOpen" class="audit-detail-backdrop" type="button" aria-label="关闭详情" @click="closeMobileDetail"></button>
    </div>
  </section>
</template>

<style scoped>
.audit-page {
  display: flex;
  height: 100%;
  min-height: 0;
  flex-direction: column;
  gap: var(--space-4);
  overflow: hidden;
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
  display: flex;
  flex: 1;
  min-height: 0;
  flex-direction: column;
  overflow-x: hidden;
  overflow-y: auto;
  background: var(--color-surface);
}

.content-area :deep(.app-data-state) {
  min-height: 0;
  flex: 1;
  border: 0;
  border-radius: 0;
  background: var(--color-surface);
}

.audit-workspace {
  display: grid;
  min-width: 0;
  min-height: 0;
  flex: 1;
  grid-template-columns: minmax(0, 1fr) minmax(400px, 30%);
  gap: var(--space-4);
  align-items: stretch;
}

.audit-main {
  display: flex;
  min-width: 0;
  height: 100%;
  flex-direction: column;
  overflow: hidden;
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-card);
  background: var(--color-surface);
  box-shadow: var(--shadow-card);
}

.audit-detail-panel {
  position: sticky;
  top: var(--space-4);
  display: flex;
  min-width: 0;
  height: 100%;
  flex-direction: column;
  overflow: hidden;
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-card);
  background: var(--color-surface);
  box-shadow: var(--shadow-card);
}

.audit-detail-header {
  display: flex;
  min-height: 56px;
  align-items: center;
  justify-content: space-between;
  padding: 0 var(--space-4);
  border-bottom: 1px solid var(--color-divider);
}

.audit-detail-header > div {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.audit-detail-header > div > i {
  color: var(--color-primary);
}

.audit-detail-header h2 {
  margin: 0;
  color: var(--color-heading);
  font-size: 16px;
}

.audit-detail-header button {
  display: none;
  width: var(--control-height-default);
  height: var(--control-height-default);
  border: 0;
  border-radius: var(--radius-control);
  color: var(--color-text-muted);
  background: transparent;
  cursor: pointer;
  place-items: center;
}

.audit-detail-panel .detail-content {
  min-height: 0;
  flex: 1;
  padding: var(--space-4);
  overflow: auto;
}

.audit-detail-panel > .app-data-state {
  flex: 1;
}

.audit-detail-backdrop {
  display: none;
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
  flex: 0 0 auto;
  overflow: visible;
  border: 0;
  border-radius: 0;
  background: var(--color-surface);
  box-shadow: none;
}

.audit-list-header,
.audit-list-row {
  display: grid;
  grid-template-columns: 84px minmax(130px, 0.85fr) 100px minmax(120px, 0.8fr) minmax(300px, 2fr) 64px 16px;
  align-items: center;
  gap: var(--space-4);
  padding: 0 var(--space-4);
}

.audit-list-header {
  position: sticky;
  z-index: 2;
  top: 0;
  min-height: 44px;
  border-bottom: 1px solid var(--color-border);
  color: var(--color-text);
  background: var(--color-surface);
  font-size: var(--font-size-caption);
  font-weight: 600;
  box-shadow: 0 2px 6px rgb(30 41 59 / 4%);
}

.audit-list-header > span:nth-child(6),
.audit-list-row .audit-result-badge {
  justify-self: center;
}

.audit-list-date {
  position: sticky;
  z-index: 1;
  top: 44px;
  display: flex;
  min-height: 36px;
  align-items: center;
  gap: var(--space-2);
  padding: 0 var(--space-4);
  border-top: 1px solid var(--color-divider);
  border-bottom: 1px solid var(--color-divider);
  color: var(--color-text-secondary);
  background: var(--color-surface);
  font-size: var(--font-size-secondary);
  font-weight: 600;
}

.audit-list-date span {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
  font-weight: 400;
}

.audit-list-row {
  min-height: 68px;
  border-bottom: 1px solid var(--color-divider);
  cursor: pointer;
  outline: 0;
  transition: var(--transition-hover);
}

.audit-list-group:last-child .audit-list-row:last-child {
  border-bottom: 0;
}

.audit-list-row.is-failed {
  background: var(--color-status-danger-background);
}

.audit-list-row.is-selected,
.audit-list-row.is-selected:hover,
.audit-list-row.is-selected:focus-visible {
  background: color-mix(in srgb, var(--color-primary-soft) 56%, var(--color-surface));
  box-shadow: inset 3px 0 0 var(--color-primary), inset 0 1px 0 color-mix(in srgb, var(--color-primary) 16%, transparent), inset 0 -1px 0 color-mix(in srgb, var(--color-primary) 16%, transparent);
}

.audit-list-row.is-selected .audit-list-icon-value i {
  border: 1px solid color-mix(in srgb, var(--color-primary) 32%, transparent);
  color: var(--color-primary);
  background: var(--color-surface);
  box-shadow: 0 1px 3px rgb(79 70 229 / 12%);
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

.audit-list-operator > div {
  display: grid;
  min-width: 0;
  gap: 3px;
}

.audit-list-operator strong,
.audit-list-operator > div > span,
.audit-summary-text {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.audit-list-summary .audit-list-icon-change {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  overflow: visible;
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

.audit-list-icon-value i {
  display: grid;
  width: 24px;
  height: 24px;
  border-radius: var(--radius-round);
  color: var(--color-primary);
  background: var(--color-primary-soft);
  font-size: 13px;
  place-items: center;
}

.audit-list-icon-value {
  display: inline-flex;
  align-items: center;
}

.audit-list-operator strong {
  color: var(--color-heading);
  font-size: var(--font-size-secondary);
  font-weight: 600;
}

.audit-list-operator > div > span,
.audit-summary-text {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

.audit-list-summary {
  display: flex;
  min-width: 0;
  align-items: center;
  flex: 1;
  gap: var(--space-2);
}

.audit-list-summary .audit-action-badge {
  flex: 0 0 auto;
}

.audit-summary-text {
  min-width: 0;
}

.audit-summary-text .audit-summary-value {
  color: var(--color-primary);
  font-weight: 600;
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

.audit-list-target strong {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.audit-list-target strong {
  color: var(--color-heading);
  font-size: var(--font-size-secondary);
  font-weight: 600;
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
  padding: 0 var(--space-4);
  border-top: 1px solid var(--color-divider);
  color: var(--color-text-muted);
  background: var(--color-surface);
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

.detail-identity {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  align-items: center;
  gap: var(--space-3);
  padding-bottom: var(--space-4);
  border-bottom: 1px solid var(--color-divider);
}

.detail-avatar {
  position: relative;
  display: grid;
  width: 44px;
  height: 44px;
  overflow: hidden;
  border-radius: var(--radius-round);
  color: var(--color-primary);
  background: var(--color-primary-soft);
  font-weight: 700;
  place-items: center;
}

.detail-avatar img {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.detail-identity > div {
  display: grid;
  min-width: 0;
  gap: 3px;
}

.detail-identity strong {
  overflow: hidden;
  color: var(--color-heading);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.detail-identity > div > span {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

.detail-summary-block {
  margin-top: var(--space-4);
  padding: var(--space-3) var(--space-4);
  border-radius: var(--radius-control);
  background: var(--color-page-background);
}

.detail-summary-block.is-failed {
  color: var(--color-status-danger);
  background: var(--color-status-danger-background);
}

.detail-summary-block h3,
.detail-summary-block p {
  margin: 0;
}

.detail-summary-block h3 {
  color: var(--color-heading);
  font-size: var(--font-size-body);
}

.detail-summary-block p {
  margin-top: var(--space-1);
  color: var(--color-text-secondary);
  font-size: var(--font-size-secondary);
  line-height: 1.6;
}

.detail-summary-block.is-failed h3,
.detail-summary-block.is-failed p {
  color: inherit;
}

.detail-section {
  margin-top: var(--space-5);
}

.detail-section h4 {
  margin: 0 0 var(--space-3);
  color: var(--color-heading);
  font-size: 14px;
}

.detail-change-table {
  overflow: hidden;
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-control);
}

.detail-change-header,
.detail-change-row {
  display: grid;
  grid-template-columns: minmax(72px, 0.8fr) repeat(2, minmax(0, 1fr));
  gap: var(--space-2);
  padding: var(--space-2) var(--space-3);
  font-size: var(--font-size-caption);
}

.detail-change-header {
  color: var(--color-text-muted);
  background: var(--color-page-background);
  font-weight: 600;
}

.detail-change-row + .detail-change-row {
  border-top: 1px solid var(--color-divider);
}

.detail-change-row strong,
.detail-change-row span {
  min-width: 0;
  overflow-wrap: anywhere;
}

.detail-change-row strong {
  color: var(--color-text-secondary);
}

.detail-change-row span:last-child {
  color: var(--color-primary);
  font-weight: 600;
}

.detail-change-row i {
  display: grid;
  width: 28px;
  height: 28px;
  border-radius: var(--radius-round);
  color: var(--color-primary);
  background: var(--color-primary-soft);
  place-items: center;
}

.empty-detail {
  margin: 0;
  padding: var(--space-4);
  border-radius: var(--radius-control);
  color: var(--color-text-muted);
  background: var(--color-page-background);
  text-align: center;
}

.detail-environment {
  margin-top: var(--space-5);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  background: var(--color-surface);
}

.detail-environment summary {
  display: flex;
  min-height: 44px;
  align-items: center;
  justify-content: space-between;
  padding: 0 var(--space-3);
  color: var(--color-heading);
  cursor: pointer;
  font-size: var(--font-size-secondary);
  font-weight: 600;
  list-style: none;
}

.detail-environment summary::-webkit-details-marker {
  display: none;
}

.detail-environment summary span {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.detail-environment summary > i {
  color: var(--color-text-muted);
  transition: var(--transition-hover);
}

.detail-environment[open] summary > i {
  transform: rotate(180deg);
}

.detail-environment dl {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--space-3);
  margin: 0;
  padding: 0 var(--space-3) var(--space-3);
}

.detail-environment dl > div {
  min-width: 0;
}

.detail-environment dl > .is-full {
  grid-column: 1/-1;
}

.detail-environment dt {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

.detail-environment dd {
  margin: var(--space-1) 0 0;
  overflow-wrap: anywhere;
  color: var(--color-text-secondary);
  font-size: var(--font-size-secondary);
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

@media (max-width: 980px) {
  .audit-workspace {
    display: block;
  }

  .audit-detail-panel {
    position: fixed;
    z-index: 52;
    top: 0;
    right: 0;
    width: min(440px, 92vw);
    height: 100dvh;
    border-radius: var(--radius-card) 0 0 var(--radius-card);
    visibility: hidden;
    transform: translateX(100%);
    transition: transform 180ms ease, visibility 180ms ease;
  }

  .audit-detail-panel.is-mobile-open {
    visibility: visible;
    transform: translateX(0);
  }

  .audit-detail-header button {
    display: grid;
  }

  .audit-detail-backdrop {
    position: fixed;
    z-index: 51;
    inset: 0;
    display: block;
    border: 0;
    background: rgb(15 23 42 / 38%);
  }
}

@media (max-width: 760px) {
  .audit-page {
    height: auto;
    min-height: var(--admin-page-min-height);
    gap: var(--space-3);
    overflow: visible;
  }

  .audit-main {
    height: auto;
    overflow: visible;
    border: 0;
    border-radius: 0;
    background: transparent;
    box-shadow: none;
  }

  .content-area {
    overflow: visible;
  }

  .content-area :deep(.app-data-state) {
    min-height: 220px;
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
    position: static;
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

  .audit-list-row .audit-result-badge {
    grid-column: 2;
    grid-row: 1;
  }

  .audit-list-arrow {
    grid-column: 2;
    grid-row: 3/5;
    align-self: center;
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
.audit-list-row:not(.is-selected):hover,
.audit-list-row:not(.is-selected):focus-visible {
  outline: 0;
  background: var(--color-hover-background);
  box-shadow: inset 3px 0 0 var(--color-primary), inset 0 0 0 1px var(--color-hover-border);
  transform: none;
}

.audit-list-row.is-failed:not(.is-selected):hover,
.audit-list-row.is-failed:not(.is-selected):focus-visible {
  background: var(--color-status-danger-background);
  box-shadow: inset 3px 0 var(--color-status-danger), inset 0 0 0 1px var(--color-hover-border);
}

@media (hover: none) {
  .audit-list-row:not(.is-selected):hover { background: var(--color-surface); box-shadow: none; }
  .audit-list-row.is-failed:not(.is-selected):hover { background: var(--color-status-danger-background); box-shadow: none; }
}
</style>
