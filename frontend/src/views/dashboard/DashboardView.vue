<script setup lang="ts">
// 这个页面负责：切换不同业务的仪表盘，并记住用户上次的选择

import { computed, onMounted, ref } from 'vue'

import AppSelect from '@/components/common/AppSelect.vue'
import FinanceDashboard from '@/views/dashboard/panels/FinanceDashboard.vue'
import InventoryDashboard from '@/views/dashboard/panels/InventoryDashboard.vue'
import OrderDashboard from '@/views/dashboard/panels/OrderDashboard.vue'
import OverviewDashboard from '@/views/dashboard/panels/OverviewDashboard.vue'
import ProductDashboard from '@/views/dashboard/panels/ProductDashboard.vue'
import SystemDashboard from '@/views/dashboard/panels/SystemDashboard.vue'

type DashboardViewKey = 'overview' | 'system' | 'product' | 'inventory' | 'order' | 'finance'

const DASHBOARD_VIEW_STORAGE_KEY = 'estrella:dashboard-view'

const dashboardOptions = [
  { label: '综合总览', value: 'overview' },
  { label: '系统', value: 'system' },
  { label: '商品', value: 'product' },
  { label: '库存', value: 'inventory' },
  { label: '订单', value: 'order' },
  { label: '财务', value: 'finance' },
]

const dashboardComponents = {
  overview: OverviewDashboard,
  system: SystemDashboard,
  product: ProductDashboard,
  inventory: InventoryDashboard,
  order: OrderDashboard,
  finance: FinanceDashboard,
}

const viewKeys = Object.keys(dashboardComponents) as DashboardViewKey[]

const savedView = localStorage.getItem(DASHBOARD_VIEW_STORAGE_KEY)
const activeView = ref<DashboardViewKey>(
  viewKeys.includes(savedView as DashboardViewKey)
    ? savedView as DashboardViewKey
    : 'overview',
)

const activeComponent = computed(() => dashboardComponents[activeView.value])

function changeDashboard(value: string) {
  const nextView = viewKeys.includes(value as DashboardViewKey)
    ? value as DashboardViewKey
    : 'overview'

  activeView.value = nextView
  localStorage.setItem(DASHBOARD_VIEW_STORAGE_KEY, nextView)
}

onMounted(() => {
  const url = new URL(window.location.href)

  if (url.searchParams.has('view')) {
    url.searchParams.delete('view')
    window.history.replaceState(window.history.state, '', `${url.pathname}${url.search}${url.hash}`)
  }
})
</script>

<template>
  <section class="dashboard-page">
    <!-- ============ 仪表盘标题和切换 ============ -->
    <header class="dashboard-header">
      <AppSelect
        class="dashboard-switcher"
        :model-value="activeView"
        :options="dashboardOptions"
        aria-label="选择仪表盘"
        @update:model-value="changeDashboard"
      />
    </header>

    <!-- ============ 当前仪表盘内容 ============ -->
    <Transition name="app-fade-slide" mode="out-in">
      <component :is="activeComponent" :key="activeView" />
    </Transition>
  </section>
</template>

<style scoped>
.dashboard-page {
  width: 100%;
  min-width: 0;
  font-family: var(--font-family-base);
  font-size: var(--font-size-body);
}

.dashboard-header {
  display: flex;
  justify-content: flex-end;
  margin-bottom: var(--space-5);
}

.dashboard-switcher {
  width: 180px;
  flex: 0 0 auto;
}

@media (max-width: 620px) {
  .dashboard-header {
    display: block;
  }

  .dashboard-switcher {
    width: 100%;
  }
}
</style>
