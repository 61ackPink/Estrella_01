<script setup lang="ts">
// 这个面板负责：展示商品、分类、标签和图片资源的统计。

import { computed, onMounted, ref } from 'vue'

import { getApiErrorMessage } from '@/api/error'
import AppDataState from '@/components/data-display/AppDataState.vue'
import AppStatusBadge from '@/components/data-display/AppStatusBadge.vue'
import { getProductDashboard } from '@/modules/dashboard/api'
import type { ProductDashboardSummary } from '@/modules/dashboard/types'
import DashboardMetricCard from '@/views/dashboard/DashboardMetricCard.vue'

const summary = ref<ProductDashboardSummary | null>(null)
const isLoading = ref(true)
const errorMessage = ref('')

const hasNoVisibleStats = computed(() => (
  summary.value !== null && Object.values(summary.value).every((item) => item === null)
))

async function loadSummary() {
  isLoading.value = true
  errorMessage.value = ''

  try {
    const result = await getProductDashboard()
    summary.value = result.data
  } catch (error) {
    errorMessage.value = getApiErrorMessage(error)
  } finally {
    isLoading.value = false
  }
}

defineExpose({ refresh: loadSummary })
onMounted(loadSummary)
</script>

<template>
  <section class="product-dashboard" aria-label="商品仪表盘" :aria-busy="isLoading">
    <AppDataState
      v-if="hasNoVisibleStats"
      title="暂无可查看的商品模块统计"
      icon="bi bi-lock"
      compact
    />
    <div v-else class="dashboard-metrics-grid">
      <DashboardMetricCard v-if="!summary || summary.products" label="商品主档" icon="bi bi-box-seam"
        :total="summary?.products?.total" unit="件商品"
        :shortcut="{ pageCode: 'products_master', permission: 'products.view' }">
        <AppStatusBadge variant="success" compact>正常 {{ summary?.products?.active ?? '—' }}</AppStatusBadge>
        <AppStatusBadge variant="warning" compact>草稿 {{ summary?.products?.draft ?? '—' }}</AppStatusBadge>
        <AppStatusBadge variant="neutral" compact>停用 {{ summary?.products?.disabled ?? '—' }}</AppStatusBadge>
      </DashboardMetricCard>
      <DashboardMetricCard v-if="!summary || summary.categories" label="商品分类" icon="bi bi-diagram-3"
        tone="success" :total="summary?.categories?.total"
        :shortcut="{ pageCode: 'products_taxonomy', permission: 'products_taxonomy.view', query: { tab: 'category' } }"
        unit="个分类">
        <AppStatusBadge variant="success" compact>正常 {{ summary?.categories?.active ?? '—' }}</AppStatusBadge>
        <AppStatusBadge variant="neutral" compact>停用 {{ summary?.categories?.disabled ?? '—' }}</AppStatusBadge>
      </DashboardMetricCard>
      <DashboardMetricCard v-if="!summary || summary.tags" label="商品标签" icon="bi bi-tags"
        tone="warning" :total="summary?.tags?.total"
        :shortcut="{ pageCode: 'products_taxonomy', permission: 'products_taxonomy.view', query: { tab: 'tag' } }"
        unit="个标签">
        <AppStatusBadge variant="success" compact>正常 {{ summary?.tags?.active ?? '—' }}</AppStatusBadge>
        <AppStatusBadge variant="neutral" compact>停用 {{ summary?.tags?.disabled ?? '—' }}</AppStatusBadge>
      </DashboardMetricCard>
      <DashboardMetricCard v-if="!summary || summary.images" label="图片资源" icon="bi bi-images"
        :total="summary?.images?.total" unit="张图片"
        :shortcut="{ pageCode: 'products_asset', permission: 'assets.view' }">
        <AppStatusBadge variant="warning" compact>JPEG {{ summary?.images?.jpeg ?? '—' }}</AppStatusBadge>
        <AppStatusBadge variant="success" compact>PNG {{ summary?.images?.png ?? '—' }}</AppStatusBadge>
        <AppStatusBadge variant="neutral" compact>WebP {{ summary?.images?.webp ?? '—' }}</AppStatusBadge>
      </DashboardMetricCard>
    </div>
    <AppDataState
      v-if="errorMessage"
      title="商品统计加载失败"
      :description="errorMessage"
      icon="bi bi-exclamation-circle"
      variant="error"
      compact
    />
  </section>
</template>

<style scoped>
.product-dashboard {
  display: grid;
  gap: var(--space-4);
}
</style>
