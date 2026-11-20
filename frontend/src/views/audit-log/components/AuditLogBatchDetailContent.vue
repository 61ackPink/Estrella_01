<script setup lang="ts">
// 这个组件只展示批次汇总；单项日志仍由普通详情组件负责，避免混用两套字段。

import AppDetailFields from '@/components/data-display/AppDetailFields.vue'
import AppStatusBadge from '@/components/data-display/AppStatusBadge.vue'
import { appConfig } from '@/config/app'
import type { AuditLogBatchRecord } from '@/modules/audit-log/types'

const props = defineProps<{
  batch: AuditLogBatchRecord
}>()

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
  </div>
</template>

<style scoped>
.batch-detail-content {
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
</style>
