<script setup lang="ts">
// 操作日志详情内容，供桌面常驻面板和手机公共弹窗共同复用

import { computed } from 'vue'

import AppDataState from '@/components/data-display/AppDataState.vue'
import AppDetailFields from '@/components/data-display/AppDetailFields.vue'
import AppStatusBadge from '@/components/data-display/AppStatusBadge.vue'
import { appConfig } from '@/config/app'
import { getAuditPlainSummary } from '@/config/auditLogPresentation'
import type { AuditLogDetail, AuditPresentationChange } from '@/modules/audit-log/types'

const props = withDefaults(defineProps<{
  detail: AuditLogDetail | null
  loading?: boolean
  error?: string
  animate?: boolean
}>(), {
  loading: false,
  error: '',
  animate: true,
})

const changes = computed<AuditPresentationChange[]>(() => {
  if (props.detail?.presentation?.changes.length) return props.detail.presentation.changes
  if (!props.detail?.changes) return []
  return Object.entries(props.detail.changes).map(([field, value]) => ({ field, label: field, value }))
})

function operatorName() {
  return props.detail?.operator_nickname || props.detail?.operator_username || '系统'
}

function operatorAvatar() {
  const avatar = props.detail?.operator_avatar
  if (!avatar) return ''
  if (avatar.startsWith('http://') || avatar.startsWith('https://')) return avatar
  return `${appConfig.apiBaseUrl}${avatar.startsWith('/') ? avatar : `/${avatar}`}`
}

function hideBrokenImage(event: Event) {
  ; (event.currentTarget as HTMLImageElement).hidden = true
}

function resultVariant() {
  return props.detail?.result === 'success' ? 'success' : 'danger'
}

function resultLabel() {
  return props.detail?.result === 'success' ? '成功' : '失败'
}

function actionName() {
  return props.detail?.presentation?.action.name || props.detail?.action_name || props.detail?.action || '执行操作'
}

function targetName() {
  if (!props.detail) return '—'
  return props.detail.target_name || (props.detail.target_id ? `${props.detail.target_type} #${props.detail.target_id}` : '—')
}

function formatValue(value: unknown) {
  if (value === null || value === undefined || value === '') return '空'
  if (typeof value === 'boolean') return value ? '是' : '否'
  if (typeof value === 'string' || typeof value === 'number') return String(value)
  return '已更新'
}

function beforeValue(change: AuditPresentationChange) {
  return change.before?.label || formatValue(change.before?.value)
}

function afterValue(change: AuditPresentationChange) {
  return change.after?.label || formatValue(change.after?.value ?? change.value ?? change.extra)
}

function iconName(change: AuditPresentationChange, side: 'before' | 'after') {
  if (change.field !== 'icon') return ''
  const value = side === 'before' ? change.before?.value : change.after?.value
  return typeof value === 'string' && /^[a-z0-9-]+$/.test(value) ? value : ''
}

function formatDateTime(value: string) {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value || '—'
  return new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false,
  }).format(date)
}
</script>

<template>
  <Transition :name="animate ? 'app-fade-slide' : 'app-fade'" mode="out-in">
    <div v-if="loading" key="loading" class="detail-state">
      <i class="bi bi-arrow-repeat is-spinning"></i><span>正在加载完整日志</span>
    </div>
    <div v-else-if="error" key="error" class="detail-state is-error">
      <i class="bi bi-exclamation-circle"></i><span>{{ error }}</span>
    </div>
    <div v-else-if="detail" :key="detail.id" class="detail-content">
      <section class="detail-identity">
        <span class="detail-avatar"><span>{{ operatorName().slice(0, 1).toUpperCase() }}</span><img
            v-if="operatorAvatar()" :src="operatorAvatar()" alt="" @error="hideBrokenImage" /></span>
        <div><strong>{{ operatorName() }}</strong><span>{{ detail.operator_role_name || '未记录角色' }}</span></div>
        <AppStatusBadge :variant="resultVariant()">{{ resultLabel() }}</AppStatusBadge>
      </section>
      <section class="detail-summary-block" :class="{ 'is-failed': detail.result === 'failed' }">
        <h3>{{ actionName() }}</h3>
        <p>{{ getAuditPlainSummary(detail) }}</p>
      </section>
      <AppDetailFields :columns="2">
        <div>
          <dt>操作时间</dt>
          <dd>{{ formatDateTime(detail.created_at) }}</dd>
        </div>
        <div>
          <dt>所属模块</dt>
          <dd>{{ detail.module_name || detail.module }}</dd>
        </div>
        <div>
          <dt>操作对象</dt>
          <dd>{{ targetName() }}</dd>
        </div>
        <div>
          <dt>操作类型</dt>
          <dd>{{ actionName() }}</dd>
        </div>
      </AppDetailFields>
      <section class="detail-section">
        <h4>字段变化</h4>
        <div v-if="changes.length" class="detail-change-table">
          <div class="detail-change-header"><span>字段</span><span>修改前</span><span>修改后</span></div>
          <div v-for="change in changes" :key="change.field" class="detail-change-row">
            <strong>{{ change.label }}</strong>
            <span><i v-if="iconName(change, 'before')" :class="`bi bi-${iconName(change, 'before')}`"></i><template
                v-else>{{ beforeValue(change) }}</template></span>
            <span><i v-if="iconName(change, 'after')" :class="`bi bi-${iconName(change, 'after')}`"></i><template
                v-else>{{ afterValue(change) }}</template></span>
          </div>
        </div>
        <p v-else class="empty-detail">本次操作没有字段变化</p>
      </section>
      <details class="detail-environment">
        <summary><span><i class="bi bi-display"></i>环境信息</span><i class="bi bi-chevron-down"></i></summary>
        <dl>
          <div>
            <dt>请求方法</dt>
            <dd>{{ detail.request_method || '—' }}</dd>
          </div>
          <div>
            <dt>IP 地址</dt>
            <dd>{{ detail.ip_address || '—' }}</dd>
          </div>
          <div class="is-full">
            <dt>请求路径</dt>
            <dd><code>{{ detail.request_path || '—' }}</code></dd>
          </div>
          <div class="is-full">
            <dt>追踪标识</dt>
            <dd>{{ detail.request_id || '—' }}</dd>
          </div>
        </dl>
      </details>
    </div>
    <AppDataState v-else key="empty" title="暂无日志详情" description="当前列表没有可查看的日志。" icon="bi bi-file-earmark-text" />
  </Transition>
</template>

<style scoped>
.detail-content {
  display: flex;
  min-height: 0;
  flex-direction: column;
  gap: var(--space-4);
}

.detail-state {
  display: flex;
  min-height: 280px;
  align-items: center;
  justify-content: center;
  flex-direction: column;
  gap: var(--space-3);
  color: var(--color-text-muted);
}

.detail-state i {
  color: var(--color-primary);
  font-size: 24px;
}

.detail-state.is-error i {
  color: var(--color-danger);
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

.detail-identity>div {
  display: grid;
  min-width: 0;
  gap: 3px;
}

.detail-identity strong {
  color: var(--color-heading);
}

.detail-identity div span {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

.detail-summary-block {
  padding: var(--space-3);
  border-radius: var(--radius-control);
  background: var(--color-surface-muted);
}

.detail-summary-block.is-failed {
  color: var(--color-danger);
  background: var(--color-danger-soft);
}

.detail-summary-block h3 {
  margin: 0;
  color: inherit;
  font-size: var(--font-size-body);
}

.detail-summary-block p {
  margin: var(--space-1) 0 0;
  color: inherit;
  font-size: var(--font-size-secondary);
}

.detail-section h4 {
  margin: 0 0 var(--space-3);
  color: var(--color-heading);
  font-size: var(--font-size-body);
}

.detail-change-table {
  overflow: hidden;
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-control);
}

.detail-change-header,
.detail-change-row {
  display: grid;
  grid-template-columns: minmax(80px, .8fr) repeat(2, minmax(0, 1fr));
  gap: var(--space-2);
  padding: var(--space-2) var(--space-3);
  font-size: var(--font-size-secondary);
}

.detail-change-header {
  color: var(--color-text-muted);
  background: var(--color-page-background);
  font-weight: 600;
}

.detail-change-row+.detail-change-row {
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
  margin-top: var(--space-1);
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

.detail-environment summary>i {
  color: var(--color-text-muted);
  transition: var(--transition-hover);
}

.detail-environment[open] summary>i {
  transform: rotate(180deg);
}

.detail-environment dl {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--space-3);
  margin: 0;
  padding: 0 var(--space-3) var(--space-3);
}

.detail-environment dl>div {
  min-width: 0;
}

.detail-environment .is-full {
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

.detail-environment code {
  color: inherit;
  font-family: inherit;
  font-size: inherit;
}

.is-spinning {
  animation: spin 800ms linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

@media (max-width: 560px) {

  .detail-change-header,
  .detail-change-row {
    grid-template-columns: minmax(64px, .7fr) repeat(2, minmax(0, 1fr));
    padding-inline: var(--space-2);
  }
}
</style>
