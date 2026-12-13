<script setup lang="ts">
// 卡片和列表共用这份明细，打开弹窗时直接读取当前仓返回的子商品。
import type { InventoryBundle } from '@/modules/inventory/types'
import InventoryThumbnail from './InventoryThumbnail.vue'

defineProps<{ bundle: InventoryBundle }>()
</script>

<template>
  <section class="bundle-items" :aria-label="`${bundle.bundle_sku} 子商品明细`">
    <div class="bundle-heading">
      <InventoryThumbnail :src="bundle.img_url" />
      <div>
        <strong>{{ bundle.bundle_name || '未提供组合名称' }}</strong>
        <AppCopyText :text="bundle.bundle_sku" :label="`复制组合 SKU ${bundle.bundle_sku}`" />
      </div>
      <AppStatusBadge :variant="bundle.available_sets ? 'success' : 'danger'">
        可组 {{ bundle.available_sets }} 套
      </AppStatusBadge>
    </div>
    <strong>子商品明细（{{ bundle.items.length }}）</strong>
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

.bundle-heading {
  grid-template-columns: auto minmax(0, 1fr) auto;
  margin-bottom: var(--space-5);
}

.bundle-heading .inventory-thumbnail {
  width: 72px;
}

.bundle-heading strong {
  font-size: var(--font-size-section-title);
  margin-bottom: var(--space-1);
}

.bundle-heading, .bundle-item {
  display: grid;
  align-items: center;
  gap: var(--space-3);
}

.bundle-item {
  grid-template-columns: auto minmax(0, 1fr) minmax(0, 1.4fr);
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

@media (max-width: 640px) {
  .bundle-heading, .bundle-item { grid-template-columns: auto minmax(0, 1fr); }
  .bundle-heading {
    row-gap: var(--space-1);
  }

  .bundle-heading .inventory-thumbnail {
    grid-row: span 2;
    width: 60px;
  }

  .bundle-heading > :last-child { justify-self: start; }

  dl { grid-column: 1 / -1; grid-template-columns: repeat(3, minmax(0, 1fr)); }
}
</style>
