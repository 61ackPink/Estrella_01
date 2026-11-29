<script setup lang="ts">
import { formatInventoryDateTime } from '@/modules/inventory/format'
import type { InventoryLiveStockPage } from '@/modules/inventory/types'

defineProps<{ stock: InventoryLiveStockPage }>()
</script>

<template>
  <div
    class="live-stock-status"
    :class="{ 'is-fallback': stock.data_source === 'fallback' }"
    role="status"
  >
    <i
      :class="
        stock.data_source === 'fallback' ? 'bi bi-exclamation-triangle' : 'bi bi-clock-history'
      "
      aria-hidden="true"
    ></i>
    <span>{{
      stock.data_source === 'fallback' ? '实时查询失败，当前显示上次库存' : '实时库存'
    }}</span>
    <span>
      {{ stock.data_source === 'fallback' ? '原读取时间' : '读取时间' }}
      <time :datetime="stock.fetched_at">{{ formatInventoryDateTime(stock.fetched_at) }}</time>
    </span>
  </div>
</template>

<style scoped>
.live-stock-status {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--space-1) var(--space-2);
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

.live-stock-status.is-fallback {
  padding: var(--space-1) var(--space-2);
  border-radius: var(--radius-control);
  color: var(--color-warning);
  background: var(--color-warning-soft);
}
</style>
