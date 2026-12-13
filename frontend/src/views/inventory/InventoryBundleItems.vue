<script setup lang="ts">
// 卡片和列表共用这份明细，展开时直接读取当前仓返回的子商品。
import type { InventoryBundle } from '@/modules/inventory/types'
import InventoryThumbnail from './InventoryThumbnail.vue'

defineProps<{ bundle: InventoryBundle }>()
</script>

<template>
  <section class="bundle-items" :aria-label="`${bundle.bundle_sku} 子商品明细`">
    <strong>{{ bundle.bundle_sku }} · 子商品明细（{{ bundle.items.length }}）</strong>
    <p v-if="!bundle.items.length">暂无子商品</p>
    <div v-for="item in bundle.items" :key="item.product_sku" class="bundle-item">
      <InventoryThumbnail :src="item.img_url" />
      <div>
        <strong>{{ item.product_name || '未提供商品名称' }}</strong>
        <AppCopyText :text="item.product_sku" :label="`复制 SKU ${item.product_sku}`" />
      </div>
      <dl>
        <div><dt>ERP SKU</dt><dd>{{ item.erp_sku || '—' }}</dd></div>
        <div><dt>每套用量</dt><dd>{{ item.required_quantity }}</dd></div>
        <div><dt>可用库存</dt><dd :class="{ 'is-empty': item.available_quantity === 0 }">{{ item.available_quantity }}</dd></div>
      </dl>
    </div>
  </section>
</template>

<style scoped>
.bundle-items {
  padding: var(--space-3) var(--space-4);
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-control);
  color: var(--color-text-secondary);
  background: var(--color-surface);
  overflow-wrap: anywhere;
  font-size: var(--font-size-secondary);
}

strong {
  display: block;
  color: var(--color-heading);
  font-size: var(--font-size-body);
  font-weight: 600;
}

.bundle-item {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) minmax(0, 2fr);
  align-items: center;
  gap: var(--space-3);
  padding-top: var(--space-3);
  margin-top: var(--space-3);
  border-top: 1px solid var(--color-divider);
}

dl {
  display: grid;
  grid-template-columns: minmax(0, 2fr) repeat(2, minmax(0, 1fr));
  gap: var(--space-2);
  margin: 0;
}

dt {
  color: var(--list-label-color);
  font-size: var(--font-size-caption);
}

dd {
  margin: var(--space-1) 0 0;
  color: var(--color-heading);
  font-variant-numeric: tabular-nums;
}

dd.is-empty { color: var(--color-status-danger); }

@media (max-width: 820px) {
  .bundle-item { grid-template-columns: auto minmax(0, 1fr); }
  dl { grid-column: 1 / -1; grid-template-columns: repeat(3, minmax(0, 1fr)); }
}
</style>
