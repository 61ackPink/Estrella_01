<script setup lang="ts">
// 这个组件展示批次汇总和单项明细列表；单项完整详情仍交给普通详情组件。

import { onUnmounted, ref, watch } from 'vue'

import { getApiErrorMessage } from '@/api/error'
import AppButton from '@/components/actions/AppButton.vue'
import AppDataState from '@/components/data-display/AppDataState.vue'
import AppDetailFields from '@/components/data-display/AppDetailFields.vue'
import AppPagination from '@/components/data-display/AppPagination.vue'
import AppStatusBadge from '@/components/data-display/AppStatusBadge.vue'
import { appConfig } from '@/config/app'
import { getAuditPlainSummary, getAuditTargetName } from '@/config/auditLogPresentation'
import { getAuditLogBatchDetailList, getAuditLogDetail } from '@/modules/audit-log/api'
import type {
  AuditLogBatchRecord,
  AuditLogDetail,
  AuditLogItem,
} from '@/modules/audit-log/types'
import AuditLogDetailContent from './AuditLogDetailContent.vue'

const props = defineProps<{
  batch: AuditLogBatchRecord
}>()

const detailItems = ref<AuditLogItem[]>([])
const isLoading = ref(false)
const errorMessage = ref('')
const currentPage = ref(1)
const pageSize = 5
const count = ref(0)
const totalPages = ref(1)
const selectedDetailId = ref<number | null>(null)
const selectedDetail = ref<AuditLogDetail | null>(null)
const isDetailLoading = ref(false)
const detailError = ref('')

let latestRequestId = 0
let latestDetailRequestId = 0

async function loadBatchItems(options: { reset?: boolean } = {}) {
  if (options.reset) {
    currentPage.value = 1
    detailItems.value = []
  }

  const requestId = ++latestRequestId
  isLoading.value = true
  errorMessage.value = ''

  try {
    const result = await getAuditLogBatchDetailList(props.batch, {
      page: currentPage.value,
      page_size: pageSize,
    })
    if (requestId !== latestRequestId) return

    detailItems.value = result.data.results
    currentPage.value = result.data.page
    count.value = result.data.count
    totalPages.value = Math.max(result.data.total_pages, 1)
  } catch (error) {
    if (requestId !== latestRequestId) return
    errorMessage.value = getApiErrorMessage(error)
  } finally {
    if (requestId === latestRequestId) isLoading.value = false
  }
}

function changePage(page: number) {
  if (page < 1 || page > totalPages.value || page === currentPage.value || isLoading.value) return
  currentPage.value = page
  void loadBatchItems()
}

function closeItemDetail() {
  // 返回批次时让尚未完成的详情请求失效，避免它稍后把详情重新打开。
  latestDetailRequestId += 1
  selectedDetailId.value = null
  selectedDetail.value = null
  isDetailLoading.value = false
  detailError.value = ''
}

async function openItemDetail(item: AuditLogItem) {
  const requestId = ++latestDetailRequestId
  selectedDetailId.value = item.id
  selectedDetail.value = null
  isDetailLoading.value = true
  detailError.value = ''

  try {
    const result = await getAuditLogDetail(item.id)
    if (requestId !== latestDetailRequestId) return
    selectedDetail.value = result.data
  } catch (error) {
    if (requestId !== latestDetailRequestId) return
    detailError.value = getApiErrorMessage(error)
  } finally {
    if (requestId === latestDetailRequestId) isDetailLoading.value = false
  }
}

watch(
  () => props.batch.record_key,
  () => {
    closeItemDetail()
    void loadBatchItems({ reset: true })
  },
  { immediate: true },
)

onUnmounted(() => {
  // 让离开当前批次后才返回的旧请求失效，避免覆盖下一次打开的数据。
  latestRequestId += 1
  latestDetailRequestId += 1
})

function operatorName() {
  return props.batch.operator_nickname || props.batch.operator_username || '系统'
}

function operatorAvatar() {
  const avatar = props.batch.operator_avatar
  if (!avatar) return ''
  if (avatar.startsWith('http://') || avatar.startsWith('https://')) return avatar
  return `${appConfig.apiBaseUrl}${avatar.startsWith('/') ? avatar : `/${avatar}`}`
}

function hideBrokenImage(event: Event) {
  ;(event.currentTarget as HTMLImageElement).hidden = true
}

function resultVariant() {
  if (props.batch.batch_result === 'success') return 'success'
  if (props.batch.batch_result === 'partial') return 'warning'
  return 'danger'
}

function resultLabel() {
  if (props.batch.batch_result === 'success') return '全部成功'
  if (props.batch.batch_result === 'partial') return '部分成功'
  return '全部失败'
}

function itemResultVariant(item: AuditLogItem) {
  return item.result === 'success' ? 'success' : 'danger'
}

function itemResultLabel(item: AuditLogItem) {
  return item.result === 'success' ? '成功' : '失败'
}

function formatItemTime(value: string) {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return new Intl.DateTimeFormat('zh-CN', {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  }).format(date)
}

function formatDateTime(value: string) {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value || '—'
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
</script>

<template>
  <div class="batch-detail-content">
    <Transition name="app-fade-slide" mode="out-in">
      <div v-if="selectedDetailId === null" key="batch-overview" class="batch-overview">
    <section class="batch-identity">
      <span class="batch-avatar" aria-hidden="true">
        <span>{{ operatorName().slice(0, 1).toUpperCase() }}</span>
        <img v-if="operatorAvatar()" :src="operatorAvatar()" alt="" @error="hideBrokenImage" />
      </span>
      <div>
        <strong>{{ operatorName() }}</strong>
        <span>{{ batch.operator_role_name || '未记录角色' }}</span>
      </div>
      <AppStatusBadge :variant="resultVariant()">{{ resultLabel() }}</AppStatusBadge>
    </section>

    <section class="batch-summary">
      <h3>{{ batch.action_name || batch.action }}</h3>
      <p>{{ batch.summary }}</p>
    </section>

    <section class="batch-counts" aria-label="批次处理结果">
      <div><span>总数</span><strong>{{ batch.total_count }}</strong></div>
      <div class="is-success"><span>成功</span><strong>{{ batch.success_count }}</strong></div>
      <div class="is-failed"><span>失败</span><strong>{{ batch.failed_count }}</strong></div>
    </section>

    <AppDetailFields :columns="2">
      <div>
        <dt>开始时间</dt>
        <dd>{{ formatDateTime(batch.started_at) }}</dd>
      </div>
      <div>
        <dt>完成时间</dt>
        <dd>{{ formatDateTime(batch.finished_at) }}</dd>
      </div>
      <div>
        <dt>所属模块</dt>
        <dd>{{ batch.module_name || batch.module }}</dd>
      </div>
      <div>
        <dt>操作类型</dt>
        <dd>{{ batch.action_name || batch.action }}</dd>
      </div>
    </AppDetailFields>

    <section class="batch-items" aria-label="批次单项明细">
      <header>
        <h4>单项明细</h4>
        <span>共 {{ count }} 条</span>
      </header>

      <AppDataState v-if="isLoading" title="正在加载批次明细" icon="bi bi-arrow-repeat"
        variant="loading" compact embedded />
      <AppDataState v-else-if="errorMessage" title="批次明细加载失败" :description="errorMessage"
        icon="bi bi-exclamation-circle" variant="error" action-text="重新加载" compact embedded
        @action="loadBatchItems" />
      <AppDataState v-else-if="!detailItems.length" title="没有批次明细"
        description="当前批次没有可以展示的单项日志。" icon="bi bi-inbox" compact embedded />

      <div v-else class="batch-item-list">
        <button v-for="item in detailItems" :key="item.id" type="button" class="batch-item"
          :aria-label="`查看单项日志详情：${getAuditTargetName(item)}`" @click="openItemDetail(item)">
          <div>
            <strong>{{ getAuditTargetName(item) }}</strong>
            <span class="batch-item-meta">{{ getAuditPlainSummary(item) }}</span>
          </div>
          <div class="batch-item-side">
            <AppStatusBadge :variant="itemResultVariant(item)" compact>
              {{ itemResultLabel(item) }}
            </AppStatusBadge>
            <time>{{ formatItemTime(item.created_at) }}</time>
          </div>
        </button>
      </div>

      <AppPagination v-if="detailItems.length" :current-page="currentPage" :total-pages="totalPages"
        :total-items="count" :page-size="pageSize" item-label="条明细" :disabled="isLoading"
        aria-label="批次明细分页" variant="integrated" @change="changePage" />
    </section>
      </div>

    <section v-else key="item-detail" class="item-detail-drilldown">
      <header>
        <AppButton variant="secondary" @click="closeItemDetail">
          <template #icon><i class="bi bi-arrow-left" aria-hidden="true"></i></template>
          返回批次详情
        </AppButton>
      </header>
      <AuditLogDetailContent :detail="selectedDetail" :loading="isDetailLoading"
        :error="detailError" :animate="false" />
    </section>
    </Transition>
  </div>
</template>

<style scoped>
.batch-detail-content {
  min-height: 0;
}

.batch-overview {
  display: flex;
  min-height: 0;
  flex-direction: column;
  gap: var(--space-4);
}

.batch-identity {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  align-items: center;
  gap: var(--space-3);
  padding-bottom: var(--space-4);
  border-bottom: 1px solid var(--color-divider);
}

.batch-avatar {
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

.batch-avatar img {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.batch-identity > div {
  display: grid;
  min-width: 0;
  gap: 3px;
}

.batch-identity strong {
  color: var(--color-heading);
}

.batch-identity div span {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

.batch-summary {
  padding: var(--space-3);
  border-radius: var(--radius-control);
  color: var(--color-text-secondary);
  background: var(--color-surface-muted);
}

.batch-summary h3,
.batch-summary p {
  margin: 0;
}

.batch-summary h3 {
  color: var(--color-heading);
  font-size: var(--font-size-body);
}

.batch-summary p {
  margin-top: var(--space-1);
  font-size: var(--font-size-secondary);
}

.batch-counts {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: var(--space-2);
}

.batch-counts div {
  display: grid;
  gap: var(--space-1);
  padding: var(--space-3);
  border-radius: var(--radius-control);
  color: var(--color-text-muted);
  background: var(--color-page-background);
}

.batch-counts span {
  font-size: var(--font-size-caption);
}

.batch-counts strong {
  color: var(--color-heading);
  font-size: var(--font-size-card-title);
}

.batch-counts .is-success strong {
  color: var(--color-success);
}

.batch-counts .is-failed strong {
  color: var(--color-danger);
}

.batch-items {
  display: grid;
  min-width: 0;
  gap: var(--space-3);
}

.batch-items > header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
}

.batch-items h4 {
  margin: 0;
  color: var(--color-heading);
  font-size: var(--font-size-body);
}

.batch-items header span {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

.batch-item-list {
  display: grid;
  overflow: hidden;
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-control);
}

.batch-item {
  display: grid;
  width: 100%;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  gap: var(--space-2);
  min-height: 64px;
  padding: var(--space-2) var(--space-3);
  border: 0;
  border-bottom: 1px solid var(--color-divider);
  color: inherit;
  background: var(--color-surface);
  cursor: pointer;
  font: inherit;
  text-align: left;
  transition: var(--transition-hover);
}

.batch-item:last-child {
  border-bottom: 0;
}

.batch-item:hover,
.batch-item:focus-visible {
  outline: none;
  background: var(--color-hover-background);
  box-shadow: inset 3px 0 0 var(--color-primary);
}

.batch-item > div {
  display: grid;
  min-width: 0;
  gap: 3px;
}

.batch-item strong,
.batch-item-meta {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.batch-item strong {
  color: var(--color-heading);
  font-size: var(--font-size-body);
}

.batch-item-meta {
  color: var(--color-text-muted);
  font-size: var(--font-size-secondary);
}

.batch-item-side {
  justify-items: end;
}

.batch-item-side time {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
  font-variant-numeric: tabular-nums;
}

.batch-items :deep(.app-pagination) {
  /* 抵消详情正文的底部内边距，滚到底时与左侧分页底栏保持相同距离。 */
  margin-bottom: calc(-1 * var(--space-4));
}

.item-detail-drilldown {
  display: grid;
  min-width: 0;
  gap: var(--space-4);
}

.item-detail-drilldown > header {
  display: flex;
  justify-content: flex-start;
}

</style>
