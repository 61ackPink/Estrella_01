<script setup lang="ts">
// 这个面板负责：展示用户、角色、页面和操作权限的系统统计

import { onMounted, ref } from 'vue'

import { getApiErrorMessage } from '@/api/error'
import { getSystemDashboard } from '@/modules/dashboard/api'
import type { SystemDashboardSummary } from '@/modules/dashboard/types'

const isLoading = ref(true)
const errorMessage = ref('')
const summary = ref<SystemDashboardSummary | null>(null)

async function loadSystemSummary() {
  isLoading.value = true
  errorMessage.value = ''

  try {
    const result = await getSystemDashboard()
    summary.value = result.data
  } catch (error) {
    errorMessage.value = getApiErrorMessage(error)
  } finally {
    isLoading.value = false
  }
}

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
          <span>正常 {{ summary.users.active }}</span>
          <span>待审核 {{ summary.users.pending }}</span>
          <span>拒绝 {{ summary.users.rejected }}</span>
          <span>停用 {{ summary.users.disabled }}</span>
        </footer>
      </article>

      <article v-if="summary.roles">
        <header><span class="is-role"><i class="bi bi-person-badge"></i></span><strong>角色</strong></header>
        <div class="main-number">{{ summary.roles.total }}<small>个角色</small></div>
        <footer><span>正常 {{ summary.roles.active }}</span><span>停用 {{ summary.roles.disabled }}</span></footer>
      </article>

      <article v-if="summary.pages">
        <header><span class="is-page"><i class="bi bi-files"></i></span><strong>页面</strong></header>
        <div class="main-number">{{ summary.pages.total }}<small>个节点</small></div>
        <footer><span>目录 {{ summary.pages.directories }}</span><span>页面 {{ summary.pages.pages }}</span></footer>
      </article>

      <article v-if="summary.permissions">
        <header><span class="is-permission"><i class="bi bi-shield-check"></i></span><strong>操作权限</strong></header>
        <div class="main-number">{{ summary.permissions.total }}<small>项权限</small></div>
        <footer><span>正常 {{ summary.permissions.active }}</span><span>停用 {{ summary.permissions.disabled }}</span></footer>
      </article>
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
  font-size: 17px;
  place-items: center;
}

.system-grid header strong {
  color: var(--color-heading);
  font-size: 14px;
}

.is-user,
.is-permission {
  color: var(--color-primary);
  background: #efefff;
}

.is-role {
  color: #138265;
  background: #e9f8f2;
}

.is-page {
  color: #a66c13;
  background: #fff3de;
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

.system-grid footer span {
  padding: 5px 7px;
  border-radius: var(--radius-pill);
  color: var(--color-text-muted);
  background: #f4f6f9;
  font-size: var(--font-size-caption);
  font-weight: 600;
}

.system-grid.is-loading span {
  height: 190px;
  border-radius: var(--radius-card);
  background: linear-gradient(100deg, #f3f5f8 30%, #fafbfc 50%, #f3f5f8 70%);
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
  background: rgb(255 255 255 / 60%);
  flex-direction: column;
  text-align: center;
}

.system-state i {
  color: var(--color-status-danger);
  font-size: 25px;
}

.system-state strong {
  color: var(--color-heading);
  font-size: 14px;
}

.system-state p {
  margin: 0;
  font-size: 13px;
}

.system-state button {
  min-height: 38px;
  margin-top: 5px;
  padding: 0 13px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  color: var(--color-text);
  background: #fff;
  font: 600 13px inherit;
  cursor: pointer;
}

@media (max-width: 1100px) {
  .system-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}

@media (max-width: 620px) {
  .system-grid { grid-template-columns: 1fr; gap: 11px; }
}
</style>
