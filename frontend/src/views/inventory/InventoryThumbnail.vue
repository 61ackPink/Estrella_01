<script setup lang="ts">
// 库存图片统一用正方形缩略图，缺图或坏图时显示同一个占位。

import { ref, watch } from 'vue'

const props = withDefaults(defineProps<{ src: string | null; alt?: string }>(), { alt: '' })
const failed = ref(false)

watch(() => props.src, () => {
  // 换了图片地址后可以重新加载，避免沿用上一张图的失败状态。
  failed.value = false
})
</script>

<template>
  <div class="inventory-thumbnail" :aria-hidden="!alt || undefined">
    <img v-if="src && !failed" :key="src" :src="src" :alt="alt"
      loading="lazy" decoding="async" @error="failed = true" />
    <i v-else class="bi bi-image" :aria-hidden="!alt || undefined"
      :role="alt ? 'img' : undefined" :aria-label="alt ? '暂无图片' : undefined"></i>
  </div>
</template>

<style scoped>
.inventory-thumbnail {
  display: grid;
  width: 48px;
  aspect-ratio: 1;
  grid-template: minmax(0, 1fr) / minmax(0, 1fr);
  overflow: hidden;
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-control);
  color: var(--color-text-muted);
  background: var(--color-surface-muted);
  font-size: var(--font-size-section-title);
  place-items: center;
}

.inventory-thumbnail img {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: contain;
}
</style>
