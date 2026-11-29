<script setup lang="ts">
// 在库存列表和详情中显示各自的实时读取时间。
import { formatInventoryDateTime } from '@/modules/inventory/format'
defineProps<{ fetchedAt: string }>()
</script>

<template>
  <div class="live-stock-status" role="status">
    <i class="bi bi-clock-history" aria-hidden="true"></i>
    <span>
      实时库存读取时间
      <time :datetime="fetchedAt">{{ formatInventoryDateTime(fetchedAt) }}</time>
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
</style>
