<script setup lang="ts">
// 对象详情共用的最近操作记录，按对象类型和 ID 按需查询

import { onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import { getApiErrorMessage } from '@/api/error'
import AppDataState from '@/components/data-display/AppDataState.vue'
import AppModal from '@/components/overlays/AppModal.vue'
import AppStatusBadge from '@/components/data-display/AppStatusBadge.vue'
import { getAuditActionMeta, getAuditPlainSummary } from '@/config/auditLogPresentation'
import { getAuditLogDetail, getAuditLogList } from '@/modules/audit-log/api'
import type { AuditLogDetail, AuditLogItem } from '@/modules/audit-log/types'
import AuditLogDetailContent from './AuditLogDetailContent.vue'

const props = defineProps<{
  targetType: string
  targetId: number
  targetName: string
}>()

const router = useRouter()
const logs = ref<AuditLogItem[]>([])
const isLoading = ref(false)
const errorMessage = ref('')
const detail = ref<AuditLogDetail | null>(null)
const isDetailOpen = ref(false)
const isDetailLoading = ref(false)
const detailError = ref('')
let requestId = 0

async function loadLogs() {
  const currentRequestId = ++requestId
  isLoading.value = true
  errorMessage.value = ''
  try {
    const result = await getAuditLogList({ target_type: props.targetType, target_id: props.targetId, page: 1, page_size: 5 })
    if (currentRequestId === requestId) logs.value = result.data.results
  } catch (error) {
    if (currentRequestId === requestId) errorMessage.value = getApiErrorMessage(error)
  } finally {
    if (currentRequestId === requestId) isLoading.value = false
  }
}

async function openLog(log: AuditLogItem) {
  isDetailLoading.value = true
  detailError.value = ''
  detail.value = null
  isDetailOpen.value = true
  try {
    const result = await getAuditLogDetail(log.id)
    detail.value = result.data
  } catch (error) {
    detailError.value = getApiErrorMessage(error)
  } finally {
    isDetailLoading.value = false
  }
}

function formatTime(value: string) {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return new Intl.DateTimeFormat('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false }).format(date)
}

function viewAll() {
  isDetailOpen.value = false
  router.push({
    path: '/admin/audit-logs',
    query: {
      target_type: props.targetType,
      target_id: String(props.targetId),
      target_name: props.targetName,
    },
  })
}

watch(() => [props.targetType, props.targetId], loadLogs)
onMounted(loadLogs)
</script>

<template>
  <div class="object-audit-logs">
    <AppDataState v-if="isLoading" title="正在加载操作记录" icon="bi bi-arrow-repeat" variant="loading" compact />
    <AppDataState v-else-if="errorMessage" title="操作记录加载失败" :description="errorMessage" icon="bi bi-exclamation-circle"
      variant="error" action-text="重新加载" compact @action="loadLogs" />
    <AppDataState v-else-if="!logs.length" title="暂无操作记录" description="当前对象还没有相关操作日志。" icon="bi bi-clock-history"
      compact />
    <div v-else class="records-content">
      <div class="records-toolbar">
        <span>最近 {{ logs.length }} 条记录</span>
        <button type="button" @click="viewAll">查看全部<i class="bi bi-arrow-right"></i></button>
      </div>
      <div class="audit-records">
        <button v-for="log in logs" :key="log.id" type="button" @click="openLog(log)">
          <span class="record-mark"><i class="bi bi-clock-history"></i></span>
          <div class="record-main"><strong>{{ getAuditActionMeta(log).label }}</strong><span>{{ getAuditPlainSummary(log) }}</span></div>
          <time>{{ formatTime(log.created_at) }}</time>
          <AppStatusBadge :variant="log.result === 'success' ? 'success' : 'danger'" compact>{{ log.result === 'success'
            ? '成功' : '失败' }}</AppStatusBadge>
        </button>
      </div>
    </div>

    <AppModal v-model="isDetailOpen" title="操作详情" size="medium">
      <AuditLogDetailContent :detail="detail" :loading="isDetailLoading" :error="detailError" :animate="false" />
    </AppModal>
  </div>
</template>

<style scoped>
.object-audit-logs {
  padding-top: var(--space-3);
}

.records-content {
  display: grid;
  gap: var(--space-2);
}

.records-toolbar {
  display: flex;
  min-height: 36px;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
}

.records-toolbar>span {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

.records-toolbar button {
  display: inline-flex;
  min-height: var(--control-height-small);
  align-items: center;
  gap: var(--space-2);
  padding: 0 var(--space-3);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  color: var(--color-primary);
  background: var(--color-surface);
  cursor: pointer;
  font: 600 var(--font-size-secondary) var(--font-family-base);
}

.records-toolbar button:hover {
  border-color: var(--color-hover-border);
  background: var(--color-hover-background);
  box-shadow: var(--shadow-card);
}

.audit-records {
  display: grid;
  overflow: hidden;
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-control);
}

.audit-records>button {
  display: grid;
  grid-template-columns: 34px minmax(0, 1fr) auto auto;
  align-items: center;
  gap: var(--space-3);
  min-height: 64px;
  padding: var(--space-2) var(--space-3);
  border: 0;
  border-bottom: 1px solid var(--color-divider);
  color: var(--color-text);
  background: var(--color-surface);
  cursor: pointer;
  text-align: left;
}

.audit-records>button:last-child {
  border-bottom: 0;
}

.audit-records>button:hover {
  background: var(--color-hover-background);
}

.record-mark {
  display: grid;
  width: 32px;
  height: 32px;
  border-radius: var(--radius-round);
  color: var(--color-primary);
  background: var(--color-primary-soft);
  place-items: center;
}

.record-main {
  display: grid;
  min-width: 0;
  gap: 2px;
}

.record-main strong,
.record-main span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.record-main strong {
  color: var(--color-heading);
  font-size: var(--font-size-secondary);
}

.record-main span,
.audit-records time {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

@media (max-width: 560px) {
  .object-audit-logs {
    padding-top: var(--space-2);
  }

  .audit-records>button {
    grid-template-columns: 32px minmax(0, 1fr) auto;
    gap: var(--space-2);
  }

  .record-main {
    grid-column: 2;
  }

  .audit-records time {
    grid-column: 2;
  }

  .audit-records :deep(.app-status-badge) {
    grid-column: 3;
    grid-row: 1;
  }
}
</style>
