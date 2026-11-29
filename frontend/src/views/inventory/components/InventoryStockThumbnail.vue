<script setup lang="ts">
// 展示库存商品缩略图，缺图或加载失败时使用占位。
import { ref, watch } from 'vue'

const props = defineProps<{ url?: string | null }>()
const imageFailed = ref(false)

// 行更新为新的图片地址后重新尝试加载。
watch(
  () => props.url,
  () => {
    imageFailed.value = false
  },
)
</script>

<template>
  <div class="stock-thumbnail" aria-hidden="true">
    <img
      v-if="url && !imageFailed"
      :key="url"
      :src="url"
      alt=""
      loading="lazy"
      decoding="async"
      referrerpolicy="no-referrer"
      @error="imageFailed = true"
    />
    <i v-else class="bi bi-image"></i>
  </div>
</template>

<style scoped>
.stock-thumbnail {
  display: grid;
  width: 100%;
  aspect-ratio: 1;
  overflow: hidden;
  place-items: center;
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-small);
  color: var(--color-text-muted);
  background: var(--color-surface-muted);
}

.stock-thumbnail img {
  width: 100%;
  height: 100%;
  object-fit: contain;
}
</style>
