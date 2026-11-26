<script setup lang="ts">
// 这个组件负责：用列表或卡片布局展示同一份商品摘要，并统一详情与批量选择入口

import { computed, ref, watch } from 'vue'

import AppSelectionIndicator from '@/components/data-display/AppSelectionIndicator.vue'
import AppStatusBadge from '@/components/data-display/AppStatusBadge.vue'
import type { AppViewMode } from '@/components/navigation/AppViewSwitch.vue'
import { getImageThumbnailUrl } from '@/modules/assets/image'
import type { ProductListItem, ProductStatus } from '@/modules/products/types'

const props = withDefaults(defineProps<{
  product: ProductListItem
  viewMode: AppViewMode
  selectionMode?: boolean
  selected?: boolean
  disabled?: boolean
  hasActions?: boolean
}>(), {
  selectionMode: false,
  selected: false,
  disabled: false,
  hasActions: false,
})

const emit = defineEmits<{
  activate: []
}>()

const imageFailed = ref(false)
const imageUrl = computed(() => (
  props.product.primary_image
    ? getImageThumbnailUrl(props.product.primary_image)
    : ''
))

watch(imageUrl, () => {
  imageFailed.value = false
})

function getStatusVariant(status: ProductStatus) {
  if (status === 'active') return 'success'
  if (status === 'draft') return 'warning'
  return 'neutral'
}

function formatDate(value: string) {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value

  return new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(date)
}
</script>

<template>
  <button type="button" class="product-entry" :class="[
    `is-${viewMode}`,
    {
      'is-selecting': selectionMode,
      'is-selected': selected,
      'has-actions': hasActions,
    },
  ]" :disabled="disabled" :aria-label="selectionMode
    ? `${selected ? '取消选择' : '选择'}商品：${product.name_zh || product.sku || product.id}`
    : `查看商品详情：${product.name_zh || product.sku || product.id}`"
    :aria-pressed="selectionMode ? selected : undefined" @click="emit('activate')">
    <Transition name="app-fade">
      <AppSelectionIndicator v-if="selectionMode" class="product-selection-indicator" :selected="selected" />
    </Transition>

    <div class="product-image">
      <img v-if="imageUrl && !imageFailed" :src="imageUrl"
        :alt="product.primary_image?.original_filename || product.name_zh || product.sku || '商品主图'" loading="lazy"
        decoding="async" fetchpriority="low" @error="imageFailed = true" />
      <span v-else aria-hidden="true"><i class="bi bi-image"></i></span>
    </div>

    <div class="product-identity">
      <div class="product-title-line">
        <h2>{{ product.name_zh || '未填写中文名称' }}</h2>
        <AppStatusBadge :variant="getStatusVariant(product.status)" compact>
          {{ product.status_label }}
        </AppStatusBadge>
      </div>
      <p v-if="product.name_en">{{ product.name_en }}</p>
      <code>{{ product.sku || '暂无 SKU' }}</code>
    </div>

    <dl class="product-facts">
      <div class="product-category-field">
        <dt>主分类</dt>
        <dd>{{ product.primary_category?.name || '暂无分类' }}</dd>
      </div>
      <div class="product-updated-field">
        <dt>更新时间</dt>
        <dd>{{ formatDate(product.updated_at) }}</dd>
      </div>
    </dl>

    <div v-if="viewMode === 'list'" class="product-tags-field">
      <small class="product-field-label">商品标签</small>
      <div class="product-tags" aria-label="商品标签">
        <span v-for="tag in product.tags.slice(0, 3)" :key="tag.id">{{ tag.name }}</span>
        <span v-if="product.tags.length > 3">+{{ product.tags.length - 3 }}</span>
        <small v-if="!product.tags.length">暂无标签</small>
      </div>
    </div>

    <div v-if="viewMode === 'list'" class="product-list-status">
      <small class="product-field-label">商品状态</small>
      <AppStatusBadge :variant="getStatusVariant(product.status)" compact>
        {{ product.status_label }}
      </AppStatusBadge>
    </div>
  </button>
</template>

<style scoped>
.product-entry {
  position: relative;
  display: grid;
  width: 100%;
  min-width: 0;
  height: 100%;
  align-items: center;
  gap: var(--space-4);
  padding: var(--space-3);
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-card);
  color: var(--color-text);
  background: var(--color-surface);
  cursor: pointer;
  font: inherit;
  text-align: left;
  transition: var(--transition-hover);
}

.product-entry.is-list {
  grid-template-columns:
    72px
    minmax(180px, 1.15fr)
    minmax(120px, .7fr)
    minmax(110px, .65fr)
    minmax(170px, 1fr)
    minmax(88px, .45fr);
}

.product-entry.is-list.has-actions,
.product-entry.is-list.is-selecting {
  padding-right: calc(var(--control-height-default) + var(--space-5));
}

.product-entry.is-grid {
  align-content: start;
  grid-template-columns: minmax(0, 1fr);
}

.product-entry.is-selected {
  border-color: var(--color-primary);
  background: var(--color-surface);
  box-shadow: var(--shadow-card);
}

.product-selection-indicator {
  top: 50%;
  right: var(--space-5);
  transform: translateY(-50%);
}

.product-entry.is-grid .product-selection-indicator {
  top: var(--space-5);
  transform: none;
}

.product-entry.is-grid:hover,
.product-entry.is-grid:focus-visible {
  border-color: var(--color-hover-border);
  background: var(--color-surface);
  box-shadow: var(--shadow-card-hover);
  outline: none;
}

.product-entry.is-list:hover,
.product-entry.is-list:focus-visible {
  border-color: var(--color-divider);
  background: var(--color-hover-background);
  box-shadow: inset 3px 0 0 var(--color-primary), inset 0 0 0 1px var(--color-hover-border);
  outline: none;
}

.product-entry.is-selected:hover,
.product-entry.is-selected:focus-visible {
  border-color: var(--color-primary);
  background: var(--color-surface);
  box-shadow: var(--shadow-card);
}

.product-entry:disabled {
  cursor: progress;
  opacity: .72;
}

.product-image {
  display: grid;
  width: 72px;
  height: 72px;
  overflow: hidden;
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-control);
  color: var(--color-text-muted);
  background: var(--color-surface-muted);
  place-items: center;
}

.is-grid .product-image {
  width: calc(100% - var(--space-4));
  height: auto;
  box-sizing: border-box;
  margin: var(--space-2) var(--space-2) 0;
  aspect-ratio: 1;
}

.product-image img {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: contain;
  object-position: center;
}

.product-image i {
  font-size: var(--font-size-section-title);
}

.product-identity,
.product-facts,
.product-tags-field,
.product-list-status {
  min-width: 0;
}

.product-title-line,
.product-tags,
.product-list-status {
  display: flex;
  align-items: center;
}

.product-title-line {
  min-width: 0;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-2);
}

.product-title-line h2 {
  min-width: 0;
  margin: 0;
  overflow: hidden;
  color: var(--color-heading);
  font-size: var(--font-size-body);
  font-weight: 600;
  line-height: 1.5;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.product-identity p,
.product-identity code {
  display: block;
  margin-top: var(--space-1);
  overflow: hidden;
  color: var(--color-text-muted);
  font-family: var(--font-family-base);
  font-size: var(--font-size-caption);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.product-facts {
  display: grid;
  margin: 0;
  gap: var(--space-2);
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

.is-list .product-facts {
  display: contents;
}

.is-grid .product-updated-field {
  justify-self: end;
  text-align: left;
}

.product-facts div {
  min-width: 0;
}

.product-facts dt,
.product-field-label {
  display: block;
  margin-bottom: var(--space-1);
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
  font-weight: 400;
}

.product-facts dd {
  margin: var(--space-1) 0 0;
  overflow: hidden;
  color: var(--color-text);
  font-size: var(--font-size-secondary);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.product-tags {
  min-width: 0;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.product-list-status {
  align-items: flex-start;
  flex-direction: column;
}

.is-list .product-title-line :deep(.app-status-badge) {
  display: none;
}

.product-tags span {
  max-width: 100%;
  padding: 3px var(--space-2);
  overflow: hidden;
  border-radius: var(--radius-small);
  color: var(--color-info);
  background: var(--color-info-soft);
  font-size: var(--font-size-caption);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.product-tags small {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

@media (max-width: 1180px) {
  .product-entry.is-list {
    grid-template-columns: 72px minmax(180px, 1fr) minmax(120px, .7fr) minmax(110px, .65fr) minmax(88px, .45fr);
  }

  .is-list .product-tags-field {
    display: none;
  }
}

@media (max-width: 820px) {
  .product-entry.is-list {
    grid-template-columns: 64px minmax(0, 1fr);
  }

  .is-list .product-image {
    width: 64px;
    height: 64px;
  }

  .is-list .product-facts,
  .is-list .product-tags-field,
  .is-list .product-list-status {
    display: none;
  }

  .is-list .product-title-line :deep(.app-status-badge) {
    display: inline-flex;
  }
}

@media (max-width: 640px) {
  .product-entry {
    height: auto;
    gap: var(--space-2);
    padding: var(--space-2) var(--space-3);
  }

  .product-entry.is-list {
    align-content: center;
    min-height: 72px;
    padding-right: calc(var(--control-height-default) + var(--space-3));
    grid-template-columns: 56px minmax(0, 1fr);
  }

  .product-entry.is-grid {
    height: 100%;
    min-height: 0;
    align-content: start;
    grid-template-columns: minmax(0, 1fr);
  }

  .product-entry.is-list.has-actions,
  .product-entry.is-list.is-selecting {
    padding-right: calc(var(--control-height-default) + var(--control-height-default) + var(--space-5));
  }

  .is-list .product-image {
    width: 56px;
    height: 56px;
    margin: 0;
    grid-column: 1;
    grid-row: 1;
  }

  .is-grid .product-image {
    width: 100%;
    height: auto;
    margin: 0;
    aspect-ratio: 1;
    grid-column: 1;
    grid-row: 1;
  }

  .is-list .product-identity {
    align-self: center;
    grid-column: 2;
    grid-row: 1;
  }

  .is-grid .product-identity {
    grid-column: 1;
    grid-row: 2;
  }

  .is-grid .product-title-line {
    align-items: center;
    justify-content: space-between;
  }

  .is-list .product-title-line {
    align-items: center;
    justify-content: flex-start;
  }

  .product-title-line h2 {
    flex: 0 1 auto;
  }

  .product-identity p {
    display: none;
  }

  .product-identity code {
    margin-top: 2px;
  }

  .is-grid .product-facts,
  .is-grid .product-tags-field,
  .is-list .product-facts,
  .is-list .product-tags-field,
  .is-list .product-list-status {
    display: none;
  }
}

@media (hover: none) {
  .product-entry:not(.is-selected):hover {
    border-color: var(--color-divider);
    background: var(--color-surface);
    box-shadow: none;
  }
}

@media (prefers-reduced-motion: reduce) {
  .product-entry {
    transition-duration: .01ms !important;
  }
}
</style>
