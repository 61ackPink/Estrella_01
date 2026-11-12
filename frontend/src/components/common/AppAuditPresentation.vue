<script setup lang="ts">
// 这个组件负责：把后端操作日志模板转换成统一、可读的语义化内容

import { computed } from 'vue'

import type {
  AuditPresentation,
  AuditPresentationChange,
  AuditPresentationValue,
} from '@/modules/audit-log/types'

type PresentationMode = 'inline' | 'compact' | 'detail'

const props = withDefaults(defineProps<{
  presentation?: AuditPresentation | null
  fallback?: string
  mode?: PresentationMode
  maxChanges?: number
}>(), {
  presentation: null,
  fallback: '',
  mode: 'compact',
  maxChanges: 1,
})

const supportedTemplates = new Set([
  'audit.operation.created',
  'audit.operation.changed',
  'audit.operation.deleted',
  'audit.operation.succeeded',
  'audit.operation.failed',
])

const canRenderPresentation = computed(() => Boolean(
  props.presentation && supportedTemplates.has(props.presentation.template),
))

const visibleChanges = computed(() => {
  if (!props.presentation || props.mode === 'inline') return []
  if (props.mode === 'detail') return props.presentation.changes
  return props.presentation.changes.slice(0, Math.max(props.maxChanges, 0))
})

const hiddenChangeCount = computed(() => {
  if (!props.presentation || props.mode !== 'compact') return 0
  return Math.max(props.presentation.changes.length - visibleChanges.value.length, 0)
})

const operatorName = computed(() => {
  const operator = props.presentation?.operator
  return operator?.display_name || operator?.nickname || operator?.username || '系统'
})

const actionName = computed(() => props.presentation?.action.name || '执行了操作')
const targetName = computed(() => props.presentation?.target.name || '')
const isFailed = computed(() => props.presentation?.result === 'failed')

function formatUnknownValue(value: unknown) {
  if (value === null || value === undefined || value === '') return '空'
  if (typeof value === 'boolean') return value ? '是' : '否'
  if (typeof value === 'string' || typeof value === 'number') return String(value)

  try {
    return JSON.stringify(value)
  } catch {
    return String(value)
  }
}

function formatPresentationValue(value?: AuditPresentationValue) {
  if (!value) return '空'
  return value.label || formatUnknownValue(value.value)
}

function formatChangeValue(change: AuditPresentationChange) {
  return formatUnknownValue(change.value ?? change.extra)
}

function getIconName(value?: AuditPresentationValue) {
  const icon = typeof value?.value === 'string' ? value.value : ''
  return /^[a-z0-9-]+$/.test(icon) ? icon : ''
}
</script>

<template>
  <div class="app-audit-presentation" :class="[`is-${mode}`, { 'is-failed': isFailed }]">
    <template v-if="canRenderPresentation && presentation">
      <!-- ============ 谁做了什么 ============ -->
      <p class="audit-sentence">
        <strong class="audit-operator">{{ operatorName }}</strong>
        <span class="audit-action">{{ actionName }}</span>
        <strong v-if="targetName" class="audit-target">“{{ targetName }}”</strong>
        <span v-if="isFailed" class="audit-result">失败</span>
      </p>

      <!-- ============ 字段变化和失败原因 ============ -->
      <div v-if="visibleChanges.length" class="audit-changes">
        <p v-for="change in visibleChanges" :key="change.field" class="audit-change">
          <span class="change-label">{{ change.label }}</span>
          <template v-if="change.before || change.after">
            <span v-if="change.field === 'icon' && getIconName(change.before)" class="change-value change-icon is-before" :title="formatPresentationValue(change.before)">
              <i :class="`bi bi-${getIconName(change.before)}`" aria-hidden="true"></i>
              <span class="visually-hidden">{{ formatPresentationValue(change.before) }}</span>
            </span>
            <span v-else class="change-value is-before">{{ formatPresentationValue(change.before) }}</span>
            <i class="bi bi-arrow-right" aria-hidden="true"></i>
            <span v-if="change.field === 'icon' && getIconName(change.after)" class="change-value change-icon is-after" :title="formatPresentationValue(change.after)">
              <i :class="`bi bi-${getIconName(change.after)}`" aria-hidden="true"></i>
              <span class="visually-hidden">{{ formatPresentationValue(change.after) }}</span>
            </span>
            <span v-else class="change-value is-after">{{ formatPresentationValue(change.after) }}</span>
          </template>
          <span v-else class="change-value is-after">{{ formatChangeValue(change) }}</span>
        </p>
        <span v-if="hiddenChangeCount" class="change-more">等 {{ hiddenChangeCount + visibleChanges.length }} 项变化</span>
      </div>

      <p v-if="isFailed && presentation.failure?.message && mode !== 'inline'" class="audit-failure">
        {{ presentation.failure.message }}
      </p>
    </template>

    <!-- ============ 不支持模板时使用原始摘要 ============ -->
    <p v-else class="audit-fallback">{{ fallback || '暂无操作摘要' }}</p>
  </div>
</template>

<style scoped>
.app-audit-presentation {
  min-width: 0;
  color: var(--color-text);
  font-family: var(--font-family-base);
}

.audit-sentence {
  display: flex;
  min-width: 0;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 0 var(--space-1);
  margin: 0;
  font-size: var(--font-size-body);
  line-height: 1.65;
}

.audit-operator,
.audit-target {
  color: var(--color-primary);
  font-weight: 600;
}

.audit-action {
  color: var(--color-text);
}

.audit-result {
  color: var(--color-status-danger);
  font-weight: 600;
}

.audit-changes {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--space-2);
  margin-top: var(--space-2);
}

.audit-change {
  display: inline-flex;
  min-width: 0;
  align-items: center;
  gap: var(--space-2);
  margin: 0;
  color: var(--color-text-muted);
  font-size: var(--font-size-secondary);
  line-height: 1.5;
}

.change-label {
  color: var(--color-text-secondary);
  font-weight: 600;
}

.change-value {
  display: inline-flex;
  min-height: 24px;
  align-items: center;
  padding: 1px var(--space-2) 0;
  border-radius: var(--radius-round);
  font-size: var(--font-size-caption);
  font-weight: 600;
  line-height: 20px;
}

.change-value.is-before {
  color: var(--color-status-disabled);
  background: var(--color-status-disabled-background);
}

.change-value.is-after {
  color: var(--color-status-info);
  background: var(--color-status-info-background);
}

.change-icon {
  width: 28px;
  min-width: 28px;
  justify-content: center;
  padding-right: 0;
  padding-left: 0;
  font-size: 14px;
}

.visually-hidden {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}

.audit-change i {
  color: var(--color-text-muted);
  font-size: 11px;
}

.change-more {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

.audit-failure {
  margin: var(--space-2) 0 0;
  color: var(--color-status-danger);
  font-size: var(--font-size-secondary);
  line-height: 1.6;
}

.audit-fallback {
  margin: 0;
  color: var(--color-text-secondary);
  font-size: var(--font-size-body);
  line-height: 1.65;
}

.is-inline .audit-sentence {
  flex-wrap: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.is-detail .audit-sentence {
  font-size: 15px;
}

.is-detail .audit-changes {
  align-items: stretch;
  flex-direction: column;
}

.is-detail .audit-change {
  width: 100%;
  min-height: 42px;
  padding: var(--space-2) var(--space-3);
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-control);
  background: var(--color-page-background);
}

@media (max-width: 640px) {
  .audit-sentence {
    font-size: 14px;
  }

  .audit-change {
    flex-wrap: wrap;
  }
}
</style>
