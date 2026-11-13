<script setup lang="ts">
// 这个面板负责：展示用户、角色、页面和操作权限的系统统计

import { onMounted, ref } from 'vue'

import { getApiErrorMessage } from '@/api/error'
import AppStatusBadge from '@/components/data-display/AppStatusBadge.vue'
import { getSystemDashboard } from '@/modules/dashboard/api'
import type { SystemDashboardSummary } from '@/modules/dashboard/types'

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
    <div v-if="isLoading" class="system-grid is-loading">
      <span></span><span></span><span></span><span></span>
    </div>

    <div v-else-if="errorMessage" class="system-state">
      <i class="bi bi-exclamation-circle" aria-hidden="true"></i>
      <strong>系统数据加载失败</strong>
      <p>{{ errorMessage }}</p>
      <button type="button" @click="loadSystemSummary">重新加载</button>
    </div>

    <!-- ============ 系统统计卡片 ============ -->
    <div v-else-if="summary" class="system-grid">
      <article v-if="summary.users">
        <header><span class="is-user"><i class="bi bi-people"></i></span><strong>用户</strong></header>
        <div class="main-number">{{ summary.users.total }}<small>位用户</small></div>
        <footer>
          <AppStatusBadge variant="success" compact>正常 {{ summary.users.active }}</AppStatusBadge>
          <AppStatusBadge variant="warning" compact>待审核 {{ summary.users.pending }}</AppStatusBadge>
          <AppStatusBadge variant="danger" compact>拒绝 {{ summary.users.rejected }}</AppStatusBadge>
          <AppStatusBadge variant="neutral" compact>停用 {{ summary.users.disabled }}</AppStatusBadge>
        </footer>
      </article>

      <article v-if="summary.roles">
        <header><span class="is-role"><i class="bi bi-person-badge"></i></span><strong>角色</strong></header>
        <div class="main-number">{{ summary.roles.total }}<small>个角色</small></div>
        <footer><AppStatusBadge variant="success" compact>正常 {{ summary.roles.active }}</AppStatusBadge><AppStatusBadge variant="neutral" compact>停用 {{ summary.roles.disabled }}</AppStatusBadge></footer>
      </article>

      <article v-if="summary.pages">
        <header><span class="is-page"><i class="bi bi-files"></i></span><strong>页面</strong></header>
        <div class="main-number">{{ summary.pages.total }}<small>个节点</small></div>
        <footer><AppStatusBadge variant="directory" compact>目录 {{ summary.pages.directories }}</AppStatusBadge><AppStatusBadge variant="info" compact>页面 {{ summary.pages.pages }}</AppStatusBadge></footer>
      </article>

      <article v-if="summary.permissions">
        <header><span class="is-permission"><i class="bi bi-shield-check"></i></span><strong>操作权限</strong></header>
        <div class="main-number">{{ summary.permissions.total }}<small>项权限</small></div>
        <footer><AppStatusBadge variant="success" compact>正常 {{ summary.permissions.active }}</AppStatusBadge><AppStatusBadge variant="neutral" compact>停用 {{ summary.permissions.disabled }}</AppStatusBadge></footer>
      </article>
    </div>

    <div v-else class="system-state">
      <i class="bi bi-inbox" aria-hidden="true"></i>
      <strong>暂无系统数据</strong>
      <p>当前接口没有返回可展示的统计信息。</p>
      <button type="button" @click="loadSystemSummary">重新加载</button>
    </div>
  </section>
</template>

<style scoped>
.system-dashboard {
  width: 100%;
  font-family: var(--font-family-base);
  font-size: var(--font-size-body);
}

.system-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--space-4);
}

.system-grid article {
  min-width: 0;
  padding: var(--space-5);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-card);
  background: var(--color-surface);
  box-shadow: var(--shadow-card);
}

.system-grid header {
  display: flex;
  align-items: center;
  gap: 10px;
}

.system-grid header > span {
  display: grid;
  width: 42px;
  height: 42px;
  border-radius: var(--radius-control);
  font-size: var(--font-size-section-title);
  place-items: center;
}

.system-grid header strong {
  color: var(--color-heading);
  font-size: var(--font-size-body);
}

.is-user,
.is-permission {
  color: var(--color-primary);
  background: var(--color-primary-soft);
}

.is-role {
  color: var(--color-success);
  background: var(--color-success-soft);
}

.is-page {
  color: var(--color-warning);
  background: var(--color-warning-soft);
}

.main-number {
  display: flex;
  align-items: baseline;
  gap: 7px;
  margin: 25px 0 19px;
  color: var(--color-heading);
  font-size: var(--font-size-metric);
  font-weight: 750;
  line-height: 1;
}

.main-number small {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
  font-weight: 500;
}

.system-grid footer {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.system-grid.is-loading span {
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

.system-state button {
  min-height: var(--control-height-default);
  margin-top: var(--space-1);
  padding: 0 var(--space-4);
  border: 1px solid var(--color-primary);
  border-radius: var(--radius-control);
  color: var(--color-primary);
  background: var(--color-surface);
  font: 600 var(--font-size-body) inherit;
  cursor: pointer;
  transition: var(--transition-hover);
}

.system-state button:hover {
  border-color: var(--color-hover-border);
  background: var(--color-hover-background);
  box-shadow: var(--shadow-card-hover);
}

@media (max-width: 1100px) {
  .system-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}

@media (max-width: 620px) {
  .system-grid { grid-template-columns: 1fr; gap: 11px; }
}
</style>
