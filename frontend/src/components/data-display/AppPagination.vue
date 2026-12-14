<script setup lang="ts">
// 这个组件负责：统一管理页面的分页说明、前后翻页按钮和手机端布局

import { computed } from 'vue'

const props = withDefaults(
  defineProps<{
    currentPage: number
    totalPages: number
    totalItems: number
    pageSize: number
    itemLabel?: string
    disabled?: boolean
    loading?: boolean
    ariaLabel?: string
    variant?: 'default' | 'integrated'
  }>(),
  {
    itemLabel: '条数据',
    disabled: false,
    loading: false,
    ariaLabel: '数据分页',
    variant: 'default',
  },
)

const emit = defineEmits<{
  change: [page: number]
}>()

const safeTotalPages = computed(() => Math.max(props.totalPages, 1))

// 窄屏只隐藏当前页的范围，总数和翻页按钮始终保留。
const pageRange = computed(() => {
  const start = (props.currentPage - 1) * props.pageSize + 1
  const end = Math.min(props.currentPage * props.pageSize, props.totalItems)
  return `显示 ${start}-${end}，`
})

function changePage(page: number) {
  // 公共组件再守一次边界，避免连续点击或调用方状态变化时发出无效页码。
  if (props.disabled || page < 1 || page > safeTotalPages.value || page === props.currentPage) {
    return
  }

  emit('change', page)
}
</script>

<template>
  <footer class="app-pagination" :class="[`is-${variant}`, { 'is-loading': loading }]" :aria-label="ariaLabel">
    <span v-if="loading" class="pagination-description">正在加载数据</span>
    <span v-else class="pagination-description">
      <span v-if="totalItems" class="pagination-range">{{ pageRange }}</span>共 {{ totalItems }} {{ itemLabel }}
    </span>

    <div class="pagination-controls">
      <button
        type="button"
        aria-label="上一页"
        :disabled="loading || disabled || currentPage <= 1"
        @click="changePage(currentPage - 1)"
      >
        <i class="bi bi-chevron-left" aria-hidden="true"></i>
      </button>

      <strong aria-live="polite">{{ loading ? '—' : `${currentPage} / ${safeTotalPages}` }}</strong>

      <button
        type="button"
        aria-label="下一页"
        :disabled="loading || disabled || currentPage >= safeTotalPages"
        @click="changePage(currentPage + 1)"
      >
        <i class="bi bi-chevron-right" aria-hidden="true"></i>
      </button>
    </div>
  </footer>
</template>

<style scoped>
.app-pagination,
.pagination-controls {
  display: flex;
  align-items: center;
}

.app-pagination {
  container-type: inline-size;
  justify-content: space-between;
  gap: var(--space-4);
  margin-top: auto;
  padding: var(--space-5) 2px 0;
  color: var(--color-text-muted);
  font-size: var(--font-size-secondary);
}

.app-pagination.is-integrated {
  box-sizing: border-box;
  width: 100%;
  min-height: 64px;
  padding: var(--space-3) var(--space-4);
  border-top: 1px solid var(--color-divider);
}

.pagination-description {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.pagination-controls {
  flex: 0 0 auto;
  gap: 10px;
}

.pagination-controls button {
  display: grid;
  width: var(--control-height-small);
  height: var(--control-height-small);
  padding: 0;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  color: var(--color-text-secondary);
  background: var(--color-surface);
  cursor: pointer;
  place-items: center;
  transition: var(--transition-hover);
}

.pagination-controls button:hover:not(:disabled) {
  border-color: var(--color-hover-border);
  color: var(--color-primary);
  background: var(--color-hover-background);
}

.pagination-controls button:disabled {
  cursor: not-allowed;
  opacity: 0.4;
}

.pagination-controls strong {
  min-width: 58px;
  color: var(--color-text-secondary);
  font-weight: 600;
  text-align: center;
  white-space: nowrap;
}

/* 弹窗里的分页比页面窄，按分页本身的可用宽度决定是否精简。 */
@container (max-width: 380px) {
  .pagination-range {
    display: none;
  }

  .pagination-description {
    white-space: normal;
    overflow-wrap: anywhere;
  }
}

@media (max-width: 820px) {
  .app-pagination.is-integrated {
    min-height: 68px;
    padding: var(--space-3);
  }
}

@media (max-width: 640px) {
  .app-pagination {
    gap: var(--space-2);
    padding-top: var(--space-4);
  }

  .pagination-controls {
    gap: var(--space-1);
  }

  .pagination-controls button {
    width: var(--control-height-large);
    height: var(--control-height-large);
  }

  .pagination-controls strong {
    min-width: 46px;
  }
}
</style>
