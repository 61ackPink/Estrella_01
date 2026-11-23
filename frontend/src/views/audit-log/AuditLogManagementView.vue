<script setup lang="ts">
// 这个页面负责：查询操作日志、筛选操作记录并查看完整日志详情

import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { getApiErrorMessage } from '@/api/error'
import AppButton from '@/components/actions/AppButton.vue'
import AppDataState from '@/components/data-display/AppDataState.vue'
import AppPagination from '@/components/data-display/AppPagination.vue'
import AppDateTimeRange from '@/components/forms/AppDateTimeRange.vue'
import AppFilterField from '@/components/forms/AppFilterField.vue'
import AppModal from '@/components/overlays/AppModal.vue'
import AppRefreshButton from '@/components/actions/AppRefreshButton.vue'
import AppSearchInput from '@/components/forms/AppSearchInput.vue'
import AppSelect from '@/components/forms/AppSelect.vue'
import AppResponsiveFilterBar from '@/components/layout/AppResponsiveFilterBar.vue'
import AppStatGroup from '@/components/data-display/AppStatGroup.vue'
import AppStatusBadge from '@/components/data-display/AppStatusBadge.vue'
import AppTabs from '@/components/navigation/AppTabs.vue'
import { useMessage } from '@/composables/useMessage'
import { appConfig } from '@/config/app'
import {
  getAuditActionMeta as getActionMeta,
  getAuditPlainSummary,
  getAuditSpecialChange,
  getAuditTargetName as getTargetName,
} from '@/config/auditLogPresentation'
import {
  getAuditLogDetail,
  getAuditLogList,
  getCollapsedAuditLogList,
} from '@/modules/audit-log/api'
import type {
  AuditLogBatchRecord,
  AuditLogBatchResult,
  AuditLogDetail,
  AuditLogListParams,
  AuditLogResult,
  AuditLogSingleRecord,
  AuditLogTimelineRecord,
} from '@/modules/audit-log/types'
import AuditLogBatchDetailContent from './components/AuditLogBatchDetailContent.vue'
import AuditLogDetailContent from './components/AuditLogDetailContent.vue'

type ResultFilter = 'all' | AuditLogResult
const logs = ref<AuditLogTimelineRecord[]>([])
const route = useRoute()
const router = useRouter()
const isLoading = ref(false)
const isUpdating = ref(false)
const hasLoaded = ref(false)
const errorMessage = ref('')
const searchKeyword = ref('')
const resultFilter = ref<ResultFilter>('all')
const moduleFilter = ref('')
const targetTypeFilter = ref(typeof route.query.target_type === 'string' ? route.query.target_type : '')
const targetIdFilter = ref(typeof route.query.target_id === 'string' && Number.isFinite(Number(route.query.target_id)) ? Number(route.query.target_id) : undefined)
const targetNameFilter = ref(typeof route.query.target_name === 'string' ? route.query.target_name : '')
const startTime = ref('')
const endTime = ref('')
const currentPage = ref(1)
const pageSize = ref(12)
const activeSecondaryFilterCount = computed(() => [
  moduleFilter.value,
  targetTypeFilter.value,
  startTime.value || endTime.value,
].filter(Boolean).length)
const count = ref(0)
const totalPages = ref(1)
const contentVersion = ref(0)
const stats = reactive({ total: 0, success: 0, failed: 0 })
const statItems = computed(() => [
  { label: '日志总数', value: stats.total, icon: 'bi bi-clock-history' },
  { label: '操作成功', value: stats.success, icon: 'bi bi-check-circle', variant: 'success' as const },
  { label: '操作失败', value: stats.failed, icon: 'bi bi-x-circle', variant: 'danger' as const },
])
const message = useMessage()
const isMobileViewport = ref(false)

let latestRequestId = 0
let searchTimer: ReturnType<typeof setTimeout> | null = null
let mobileMediaQuery: MediaQueryList | null = null

function syncMobileViewport(event: MediaQueryListEvent | MediaQueryList) {
  isMobileViewport.value = event.matches
}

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
  { label: '图片资源', value: 'assets' },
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
  { label: '图片资源', value: 'image_asset' },
]

const pageSizeOptions = [8, 12, 20].map((value) => ({
  label: `每页 ${value} 条`,
  value: String(value),
}))

const activeObjectScope = computed(() => {
  if (!targetTypeFilter.value || targetIdFilter.value === undefined) return null
  const type = targetTypeOptions.find((item) => item.value === targetTypeFilter.value)?.label || targetTypeFilter.value
  const matchingLog = logs.value.find(
    (log): log is AuditLogSingleRecord => log.record_type === 'single'
      && String(log.target_id) === String(targetIdFilter.value),
  )
  const name = targetNameFilter.value
    || matchingLog?.target_name
    || `${type} #${targetIdFilter.value}`
  return { type, name }
})

const groupedLogs = computed(() => {
  const groups = new Map<string, { key: string; label: string; logs: AuditLogTimelineRecord[] }>()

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
    target_id: targetIdFilter.value,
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
    const result = await getCollapsedAuditLogList(getListParams())
    if (requestId !== latestRequestId) return
    logs.value = result.data.results
    count.value = result.data.count
    currentPage.value = result.data.page
    totalPages.value = Math.max(result.data.total_pages, 1)
    const selectedRecord = logs.value.find(
      (record) => record.record_key === selectedRecordKey.value,
    )
    if (selectedRecord?.record_type === 'batch') selectedBatch.value = selectedRecord

    if (!selectedRecord && logs.value[0] && !isMobileViewport.value) {
      void openRecord(logs.value[0], false)
    } else if (!logs.value.length || (!selectedRecord && isMobileViewport.value)) {
      selectedRecordKey.value = null
      selectedBatch.value = null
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

async function removeObjectScopeQuery() {
  const query = { ...route.query }
  delete query.target_type
  delete query.target_id
  delete query.target_name
  await router.replace({ query })
}

function changeTargetTypeFilter() {
  targetIdFilter.value = undefined
  targetNameFilter.value = ''
  void removeObjectScopeQuery()
  resetAndLoad()
}

function clearObjectScope() {
  targetTypeFilter.value = ''
  targetIdFilter.value = undefined
  targetNameFilter.value = ''
  currentPage.value = 1
  void removeObjectScopeQuery()
  loadLogs()
}

function clearSecondaryFilters() {
  moduleFilter.value = ''
  targetTypeFilter.value = ''
  targetIdFilter.value = undefined
  targetNameFilter.value = ''
  startTime.value = ''
  endTime.value = ''
  currentPage.value = 1
  void removeObjectScopeQuery()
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
const selectedRecordKey = ref<string | null>(null)
const selectedBatch = ref<AuditLogBatchRecord | null>(null)
let latestDetailRequestId = 0

function openBatchDetail(batch: AuditLogBatchRecord, openMobilePanel = true) {
  // 切换到批次时让尚未返回的单项详情失效，避免旧请求覆盖当前面板。
  latestDetailRequestId += 1
  selectedRecordKey.value = batch.record_key
  selectedBatch.value = batch
  detailTarget.value = null
  detailError.value = ''
  isDetailLoading.value = false
  isDetailOpen.value = openMobilePanel
}

function openRecord(record: AuditLogTimelineRecord, openMobilePanel = true) {
  if (record.record_type === 'batch') {
    openBatchDetail(record, openMobilePanel)
    return
  }

  void openDetail(record, openMobilePanel)
}

async function openDetail(log: AuditLogSingleRecord, openMobilePanel = true) {
  if (detailTarget.value?.id === log.id && !detailError.value) {
    selectedRecordKey.value = log.record_key
    selectedBatch.value = null
    isDetailOpen.value = openMobilePanel
    return
  }

  const requestId = ++latestDetailRequestId
  selectedRecordKey.value = log.record_key
  selectedBatch.value = null
  isDetailLoading.value = true
  detailError.value = ''
  detailTarget.value = null

  try {
    const result = await getAuditLogDetail(log.id)
    if (requestId !== latestDetailRequestId) return
    detailTarget.value = result.data
    isDetailOpen.value = openMobilePanel
  } catch (error) {
    if (requestId !== latestDetailRequestId) return
    detailError.value = getApiErrorMessage(error)
    message.error(detailError.value)
  } finally {
    if (requestId === latestDetailRequestId) isDetailLoading.value = false
  }
}

// ============ 页面显示文字 ============
function getResultVariant(result: AuditLogBatchResult) {
  if (result === 'success') return 'success'
  if (result === 'partial') return 'warning'
  return 'danger'
}

function getResultLabel(result: AuditLogBatchResult) {
  if (result === 'success') return '成功'
  if (result === 'partial') return '部分成功'
  return '失败'
}

function getOperatorName(log: AuditLogTimelineRecord) {
  return log.operator_nickname || log.operator_username || '系统'
}

function getOperatorAvatar(log: AuditLogTimelineRecord) {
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

function getLogModuleLabel(log: AuditLogTimelineRecord) {
  return log.module_name || getModuleLabel(log.module)
}

function getRecordTarget(record: AuditLogTimelineRecord) {
  return record.record_type === 'batch'
    ? `共 ${record.total_count} 条明细`
    : getTargetName(record)
}

function getRecordSummary(record: AuditLogTimelineRecord) {
  return record.record_type === 'batch' ? record.summary : getAuditPlainSummary(record)
}

function getRecordResult(record: AuditLogTimelineRecord) {
  return record.record_type === 'batch' ? record.batch_result : record.result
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
  mobileMediaQuery = window.matchMedia('(max-width: 980px)')
  syncMobileViewport(mobileMediaQuery)
  mobileMediaQuery.addEventListener('change', syncMobileViewport)
  loadLogs()
  loadStats()
})

onUnmounted(() => {
  if (searchTimer) clearTimeout(searchTimer)
  mobileMediaQuery?.removeEventListener('change', syncMobileViewport)
})
</script>

<template>
  <section class="audit-page">
    <!-- ============ 顶部统计和搜索 ============ -->
    <div class="page-topbar">
      <AppStatGroup :items="statItems" aria-label="操作日志统计" :mobile-columns="3" />
      <AppSearchInput v-model="searchKeyword" class="audit-search" placeholder="搜索操作人、对象或操作摘要" aria-label="搜索操作日志" />
    </div>

    <!-- ============ 日志筛选 ============ -->
    <AppResponsiveFilterBar class="management-toolbar" :active-filter-count="activeSecondaryFilterCount"
      mobile-filter-label="日志筛选" :can-reset="activeSecondaryFilterCount > 0" @reset="clearSecondaryFilters">
      <template #primary>
        <AppTabs v-model="resultFilter" :options="resultTabs" aria-label="操作结果筛选"
          @update:model-value="resetAndLoad" />
      </template>
      <template #filters>
        <AppFilterField label="所属模块">
          <AppSelect v-model="moduleFilter" :options="moduleOptions" aria-label="筛选所属模块" @change="resetAndLoad" />
        </AppFilterField>
        <AppFilterField label="操作对象">
          <AppSelect v-model="targetTypeFilter" :options="targetTypeOptions" aria-label="筛选操作对象"
            @change="changeTargetTypeFilter" />
        </AppFilterField>
        <AppSelect :model-value="String(pageSize)" :options="pageSizeOptions" aria-label="选择每页数量"
          data-desktop-filter-only @update:model-value="pageSize = Number($event)" @change="resetAndLoad" />
        <AppFilterField label="操作时间">
          <AppDateTimeRange v-model:start="startTime" v-model:end="endTime" compact @change="resetAndLoad" />
        </AppFilterField>
      </template>
      <template #tools>
        <AppRefreshButton :loading="isUpdating" @refresh="refreshData" />
      </template>
    </AppResponsiveFilterBar>

    <div v-if="activeObjectScope" class="object-scope" role="status">
      <div><i class="bi bi-funnel" aria-hidden="true"></i><span>当前日志范围：</span><strong>{{ activeObjectScope.type }}【{{ activeObjectScope.name }}】</strong></div>
      <AppButton variant="secondary" @click="clearObjectScope">
        <template #icon><i class="bi bi-x-lg" aria-hidden="true"></i></template>
        <span class="scope-reset-desktop">查看全部日志</span><span
          class="scope-reset-mobile">全部日志</span>
      </AppButton>
    </div>

    <!-- ============ 日志列表和常驻详情 ============ -->
    <div class="audit-workspace">
      <div class="audit-main">
        <div class="content-area">
          <Transition name="app-fade-slide" mode="out-in">
            <AppDataState v-if="isLoading" key="loading" title="正在加载操作日志" description="正在获取最新操作记录。"
              icon="bi bi-arrow-repeat" variant="loading" embedded />
            <AppDataState v-else-if="errorMessage && !logs.length" key="error" title="操作日志加载失败"
              :description="errorMessage" icon="bi bi-exclamation-circle" variant="error" action-text="重新加载"
              embedded @action="refreshData" />
            <AppDataState v-else-if="!logs.length" :key="`empty-${contentVersion}`" title="没有符合条件的操作日志"
              description="可以调整搜索内容、日志状态或筛选条件。" icon="bi bi-inbox" embedded />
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
                <header class="audit-list-date"><time>{{ group.label }}</time><span>{{ group.logs.length }} 条</span>
                </header>
                <article v-for="log in group.logs" :key="log.record_key" class="audit-list-row"
                  :class="{ 'is-selected': selectedRecordKey === log.record_key }" role="row" tabindex="0"
                  @click="openRecord(log)" @keydown.enter="openRecord(log)">
                  <time class="audit-list-time">{{ formatTime(log.created_at) }}</time>
                  <div class="audit-list-operator">
                    <span class="audit-list-avatar" aria-hidden="true">
                      <span>{{ getOperatorName(log).slice(0, 1).toUpperCase() }}</span>
                      <img v-if="getOperatorAvatar(log)" :src="getOperatorAvatar(log)" alt=""
                        @error="handleAvatarError" />
                    </span>
                    <div><strong>{{ getOperatorName(log) }}</strong><span v-if="log.operator_role_name">{{
                      log.operator_role_name }}</span></div>
                  </div>
                  <AppStatusBadge class="audit-list-module" variant="info" compact>{{ getLogModuleLabel(log) }}
                  </AppStatusBadge>
                  <div class="audit-list-target">
                    <strong>{{ getRecordTarget(log) }}</strong>
                  </div>
                  <div class="audit-list-summary">
                    <AppStatusBadge class="audit-action-badge" :variant="getActionMeta(log).variant" compact>{{
                      getActionMeta(log).label }}</AppStatusBadge>
                    <span v-if="log.record_type === 'single' && getAuditSpecialChange(log)"
                      class="audit-summary-text">{{ getAuditSpecialChange(log)?.label }}</span>
                    <span v-if="log.record_type === 'single' && getAuditSpecialChange(log)"
                      class="audit-list-icon-change">
                      <span class="audit-list-icon-value"><i
                          v-if="getAuditSpecialChange(log)?.kind === 'icon' && getAuditSpecialChange(log)?.before !== '无'"
                          :class="`bi bi-${getAuditSpecialChange(log)?.before}`"
                          :title="getAuditSpecialChange(log)?.before"></i><strong v-else class="audit-summary-value">{{
                            getAuditSpecialChange(log)?.before }}</strong></span>
                      <span>→</span>
                      <span class="audit-list-icon-value"><i
                          v-if="getAuditSpecialChange(log)?.kind === 'icon' && getAuditSpecialChange(log)?.after !== '无'"
                          :class="`bi bi-${getAuditSpecialChange(log)?.after}`"
                          :title="getAuditSpecialChange(log)?.after"></i><strong v-else class="audit-summary-value">{{
                            getAuditSpecialChange(log)?.after }}</strong></span>
                    </span>
                    <span v-else class="audit-summary-text">{{ getRecordSummary(log) }}</span>
                  </div>
                  <AppStatusBadge class="audit-result-badge" :variant="getResultVariant(getRecordResult(log))">{{
                    getResultLabel(getRecordResult(log)) }}
                  </AppStatusBadge>
                  <i class="bi bi-chevron-right audit-list-arrow" aria-hidden="true"></i>
                </article>
              </section>
            </div>
          </Transition>
        </div>

        <!-- ============ 页码 ============ -->
        <AppPagination :current-page="currentPage" :total-pages="totalPages" :total-items="count" :page-size="pageSize"
          item-label="条操作日志" :disabled="isLoading || isUpdating" aria-label="操作日志分页" variant="integrated"
          @change="changePage" />
      </div>

      <!-- ============ 常驻日志详情 ============ -->
      <aside v-if="!isMobileViewport" class="audit-detail-panel" aria-label="操作日志详情">
        <header class="audit-detail-header">
          <div><i class="bi bi-layers" aria-hidden="true"></i>
            <h2>{{ selectedBatch ? '批次详情' : '操作详情' }}</h2>
          </div>
        </header>
        <div class="audit-detail-body">
          <Transition name="app-fade-slide" mode="out-in">
            <AuditLogBatchDetailContent v-if="selectedBatch" :key="selectedBatch.record_key"
              :batch="selectedBatch" />
            <AuditLogDetailContent v-else :key="selectedRecordKey ?? 'empty-detail'" :detail="detailTarget"
              :loading="isDetailLoading" :error="detailError" />
          </Transition>
        </div>
      </aside>
    </div>

    <AppModal v-if="isMobileViewport" v-model="isDetailOpen" :title="selectedBatch ? '批次详情' : '操作详情'"
      size="medium">
      <Transition name="app-fade-slide" mode="out-in">
        <AuditLogBatchDetailContent v-if="selectedBatch" :key="selectedBatch.record_key"
          :batch="selectedBatch" />
        <AuditLogDetailContent v-else :key="selectedRecordKey ?? 'empty-detail'" :detail="detailTarget"
          :loading="isDetailLoading" :error="detailError" :animate="false" />
      </Transition>
    </AppModal>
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
.filter-actions,
.view-switch {
  display: flex;
  align-items: center;
}

.page-topbar,
.filter-topbar {
  justify-content: space-between;
  gap: var(--space-4);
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

.filter-refresh {
  display: flex;
  align-items: center;
}

.object-scope {
  display: flex;
  min-height: var(--control-height-default);
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  padding: var(--space-2) var(--space-3);
  border: 1px solid var(--color-hover-border);
  border-radius: var(--radius-control);
  color: var(--color-text-secondary);
  background: var(--color-primary-soft);
}

.object-scope > div,
.object-scope button {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.object-scope > div {
  min-width: 0;
}

.object-scope strong {
  overflow: hidden;
  color: var(--color-primary);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.object-scope button {
  min-height: var(--control-height-small);
  flex: 0 0 auto;
}

.scope-reset-mobile {
  display: none;
}

.filter-actions :deep(.app-select) {
  min-width: 150px;
}

.view-switch {
  gap: var(--space-2);
}

.view-switch button,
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

.audit-detail-header>div {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.audit-detail-header>div>i {
  color: var(--color-primary);
}

.audit-detail-header h2 {
  margin: 0;
  color: var(--color-heading);
  font-size: 16px;
}

.audit-detail-body {
  min-height: 0;
  flex: 1;
  padding: var(--space-4);
  overflow: auto;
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

.audit-list-header>span:nth-child(6),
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
  border: 0;
  cursor: pointer;
  outline: 0;
  transition: var(--transition-hover);
}

.audit-list-group:last-child .audit-list-row:last-child {
  border-bottom: 0;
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

.audit-list-operator>div {
  display: grid;
  min-width: 0;
  gap: 3px;
}

.audit-list-operator strong,
.audit-list-operator>div>span,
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

.audit-list-operator>div>span,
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
  justify-self: start;
}

.audit-list-arrow {
  color: var(--color-text-muted);
  font-size: 12px;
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
    overflow: hidden;
    box-shadow: none;
  }

  .object-scope {
    min-height: var(--control-height-large);
    padding: var(--space-1) var(--space-2) var(--space-1) var(--space-3);
  }

  .object-scope button {
    min-height: var(--control-height-small);
    padding-inline: var(--space-2);
  }

  .object-scope > div > span,
  .scope-reset-desktop {
    display: none;
  }

  .scope-reset-mobile {
    display: inline;
  }

  .content-area {
    overflow: visible;
  }

  .page-topbar {
    align-items: stretch;
    flex-direction: column;
  }

  .audit-search {
    width: 100%;
  }

  .filter-topbar :deep(.app-tabs) {
    width: 100%;
  }

  .filter-actions {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .filter-actions :deep(.app-select:first-child) {
    grid-column: 1/-1;
    grid-row: 1;
    margin-right: calc(var(--control-height-large) + var(--space-2));
  }

  .filter-actions :deep(.app-select) {
    min-width: 0;
  }

  .filter-actions :deep(.app-date-time-range) {
    grid-column: 1/-1;
  }

  .filter-refresh {
    grid-column: 1/-1;
    grid-row: 1;
    justify-self: end;
  }

  .audit-list {
    overflow: visible;
    border: 0;
    border-radius: 0;
    background: var(--color-surface);
    box-shadow: none;
  }

  .audit-list-header {
    display: none;
  }

  .audit-list-date {
    position: static;
    min-height: 36px;
    padding: 0 var(--space-3);
    border-top: 0;
    background: var(--color-surface-muted);
  }

  .audit-list-group+.audit-list-group {
    margin-top: 0;
  }

  .audit-list-row {
    grid-template-columns: 58px minmax(0, 1fr) auto;
    grid-template-rows: auto auto;
    gap: var(--space-1) var(--space-2);
    min-height: 0;
    margin: 0;
    padding: var(--space-3);
    border: 0;
    border-radius: 0;
    background: var(--color-surface);
    box-shadow: none;
  }

  .audit-list-row.is-selected,
  .audit-list-row.is-selected:hover,
  .audit-list-row.is-selected:focus-visible {
    box-shadow: inset 3px 0 0 var(--color-primary);
  }

  .audit-list-time {
    grid-column: 1;
    grid-row: 1/3;
    align-self: center;
  }

  .audit-list-operator {
    grid-column: 2;
    grid-row: 1;
  }

  .audit-list-target {
    display: none;
  }

  .audit-list-module {
    display: none;
  }

  .audit-list-summary {
    grid-column: 2/4;
    grid-row: 2;
    padding-top: var(--space-1);
    border-top: 0;
  }

  .audit-list-row .audit-result-badge {
    grid-column: 3;
    grid-row: 1;
  }

  .audit-list-arrow {
    display: none;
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

@media (hover: none) {
  .audit-list-row:not(.is-selected):hover {
    background: var(--color-surface);
    box-shadow: none;
  }
}
</style>
