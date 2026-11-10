<script setup lang="ts">
// 这个页面负责：切换不同业务的仪表盘，并把当前选择保存在地址里

import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import AppSelect from '@/components/common/AppSelect.vue'
import FinanceDashboard from '@/views/dashboard/panels/FinanceDashboard.vue'
import InventoryDashboard from '@/views/dashboard/panels/InventoryDashboard.vue'
import OrderDashboard from '@/views/dashboard/panels/OrderDashboard.vue'
import OverviewDashboard from '@/views/dashboard/panels/OverviewDashboard.vue'
import ProductDashboard from '@/views/dashboard/panels/ProductDashboard.vue'
import SystemDashboard from '@/views/dashboard/panels/SystemDashboard.vue'

type DashboardViewKey = 'overview' | 'system' | 'product' | 'inventory' | 'order' | 'finance'

const route = useRoute()
const router = useRouter()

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

const activeView = computed<DashboardViewKey>(() => {
  const queryView = typeof route.query.view === 'string' ? route.query.view : ''
  return viewKeys.includes(queryView as DashboardViewKey)
    ? queryView as DashboardViewKey
    : 'overview'
})

const activeComponent = computed(() => dashboardComponents[activeView.value])

function changeDashboard(value: string) {
  const nextView = viewKeys.includes(value as DashboardViewKey)
    ? value as DashboardViewKey
    : 'overview'

  router.replace({
    query: {
      ...route.query,
      view: nextView,
    },
  })
}
</script>

<template>
  <section class="dashboard-page">
    <!-- ============ 仪表盘标题和切换 ============ -->
    <header class="dashboard-header">
      <div>
        <h1>仪表盘</h1>
        <p>选择不同模块，查看对应的业务概况。</p>
      </div>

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
  font-family: inherit;
}

.dashboard-header {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 24px;
  margin-bottom: 22px;
  padding-top: 6px;
}

.dashboard-header h1,
.dashboard-header p {
  margin: 0;
}

.dashboard-header h1 {
  color: var(--color-heading);
  font-size: 24px;
  line-height: 1.35;
}

.dashboard-header p {
  margin-top: 5px;
  color: var(--color-text-muted);
  font-size: 13px;
}

.dashboard-switcher {
  width: 180px;
  flex: 0 0 auto;
}

@media (max-width: 620px) {
  .dashboard-header {
    align-items: stretch;
    gap: 14px;
    flex-direction: column;
  }

  .dashboard-header h1 {
    font-size: 21px;
  }

  .dashboard-switcher {
    width: 100%;
  }
}
</style>
