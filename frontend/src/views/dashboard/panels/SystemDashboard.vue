<script setup lang="ts">
// 这个面板负责：展示用户、角色、页面和操作权限的系统统计

import { onMounted, ref } from 'vue'

import { getApiErrorMessage } from '@/api/error'
import AppButton from '@/components/actions/AppButton.vue'
import AppStatusBadge from '@/components/data-display/AppStatusBadge.vue'
import { getSystemDashboard } from '@/modules/dashboard/api'
import type { SystemDashboardSummary } from '@/modules/dashboard/types'
import DashboardMetricCard from '@/views/dashboard/DashboardMetricCard.vue'

const isLoading = ref(true)
const errorMessage = ref('')
const summary = ref<SystemDashboardSummary | null>(null)

async function loadSystemSummary() {
  const isInitialLoad = summary.value === null
  if (isInitialLoad) isLoading.value = true
  errorMessage.value = ''

  try {
    const result = await getSystemDashboard()
    summary.value = result.data
  } catch (error) {
    if (isInitialLoad) errorMessage.value = getApiErrorMessage(error)
  } finally {
    if (isInitialLoad) isLoading.value = false
  }
}

defineExpose({ refresh: loadSystemSummary })

onMounted(loadSystemSummary)
</script>

<template>
  <section class="system-dashboard">
    <!-- ============ 系统数据加载状态 ============ -->
    <div v-if="isLoading" class="dashboard-metrics-grid is-loading">
      <span></span><span></span><span></span><span></span>
    </div>

    <div v-else-if="errorMessage" class="system-state">
      <i class="bi bi-exclamation-circle" aria-hidden="true"></i>
      <strong>系统数据加载失败</strong>
      <p>{{ errorMessage }}</p>
      <AppButton class="retry-button" variant="secondary" @click="loadSystemSummary">重新加载</AppButton>
    </div>

    <!-- ============ 系统统计卡片 ============ -->
    <div v-else-if="summary" class="dashboard-metrics-grid">
      <DashboardMetricCard v-if="summary.users" label="用户" icon="bi bi-people" :total="summary.users.total" unit="位用户"
        :shortcut="{ pageCode: 'system_user', permission: 'users.view' }">
        <AppStatusBadge variant="success" compact>正常 {{ summary.users.active }}</AppStatusBadge>
        <AppStatusBadge variant="warning" compact>待审核 {{ summary.users.pending }}</AppStatusBadge>
        <AppStatusBadge variant="danger" compact>拒绝 {{ summary.users.rejected }}</AppStatusBadge>
        <AppStatusBadge variant="neutral" compact>停用 {{ summary.users.disabled }}</AppStatusBadge>
      </DashboardMetricCard>

      <DashboardMetricCard v-if="summary.roles" label="角色" icon="bi bi-person-badge" tone="success" :total="summary.roles.total" unit="个角色"
        :shortcut="{ pageCode: 'system_role', permission: 'roles.view' }">
        <AppStatusBadge variant="success" compact>正常 {{ summary.roles.active }}</AppStatusBadge>
        <AppStatusBadge variant="neutral" compact>停用 {{ summary.roles.disabled }}</AppStatusBadge>
      </DashboardMetricCard>

      <DashboardMetricCard v-if="summary.pages" label="页面" icon="bi bi-files" tone="warning" :total="summary.pages.total" unit="个节点"
        :shortcut="{ pageCode: 'system_page', permission: 'pages.view' }">
        <AppStatusBadge variant="directory" compact>目录 {{ summary.pages.directories }}</AppStatusBadge>
        <AppStatusBadge variant="info" compact>页面 {{ summary.pages.pages }}</AppStatusBadge>
      </DashboardMetricCard>

      <DashboardMetricCard v-if="summary.permissions" label="操作权限" icon="bi bi-shield-check" :total="summary.permissions.total" unit="项权限"
        :shortcut="{ pageCode: 'system_permission', permission: 'permissions.view' }">
        <AppStatusBadge variant="success" compact>正常 {{ summary.permissions.active }}</AppStatusBadge>
        <AppStatusBadge variant="neutral" compact>停用 {{ summary.permissions.disabled }}</AppStatusBadge>
      </DashboardMetricCard>
    </div>

    <div v-else class="system-state">
      <i class="bi bi-inbox" aria-hidden="true"></i>
      <strong>暂无系统数据</strong>
      <p>当前接口没有返回可展示的统计信息。</p>
      <AppButton class="retry-button" variant="secondary" @click="loadSystemSummary">重新加载</AppButton>
    </div>
  </section>
</template>

<style scoped>
.system-dashboard {
  width: 100%;
  font-family: var(--font-family-base);
  font-size: var(--font-size-body);
}

.is-loading > span {
  height: 190px;
  border-radius: var(--radius-card);
  background: linear-gradient(100deg, var(--color-surface-muted) 30%, var(--color-surface) 50%, var(--color-surface-muted) 70%);
  background-size: 220% 100%;
  animation: skeleton 1.4s ease infinite;
}

@keyframes skeleton {
  to { background-position: -220% 0; }
}

.system-state {
  display: flex;
  min-height: 280px;
  align-items: center;
  justify-content: center;
  gap: 7px;
  border: 1px dashed var(--color-border);
  border-radius: var(--radius-card);
  color: var(--color-text-muted);
  background: color-mix(in srgb, var(--color-surface) 72%, transparent);
  flex-direction: column;
  text-align: center;
}

.system-state i {
  color: var(--color-danger);
  font-size: var(--font-size-section-title);
}

.system-state strong {
  color: var(--color-heading);
  font-size: var(--font-size-card-title);
}

.system-state p {
  margin: 0;
  font-size: var(--font-size-secondary);
}

.system-state .retry-button {
  margin-top: var(--space-1);
}

</style>
