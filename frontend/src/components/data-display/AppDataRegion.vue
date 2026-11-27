<script setup lang="ts">
// 这个组件负责：统一主数据区的稳定高度、状态切换、后台更新提示和分页承载。

import { computed } from 'vue'

import AppDataState from '@/components/data-display/AppDataState.vue'

const props = withDefaults(defineProps<{
  loading?: boolean
  updating?: boolean
  error?: string
  empty?: boolean
  contentKey?: string | number
  loadingTitle?: string
  loadingDescription?: string
  errorTitle?: string
  emptyTitle?: string
  emptyDescription?: string
  emptyIcon?: string
  retryText?: string
  ariaLabel?: string
  scrollable?: boolean
}>(), {
  loading: false,
  updating: false,
  error: '',
  empty: false,
  contentKey: 'default',
  loadingTitle: '正在加载数据',
  loadingDescription: '正在获取最新信息。',
  errorTitle: '数据加载失败',
  emptyTitle: '暂无数据',
  emptyDescription: '',
  emptyIcon: 'bi bi-inbox',
  retryText: '重新加载',
  ariaLabel: '数据内容区',
  scrollable: false,
})

const emit = defineEmits<{
  retry: []
}>()

const currentState = computed(() => {
  // 只有首次阻塞加载进入整区加载态；后台更新保留现有空态或内容，避免连续播放两次切换动画。
  if (props.loading) return 'loading'
  if (props.error) return 'error'
  if (props.empty) return 'empty'
  return 'content'
})
</script>

<template>
  <section
    class="app-data-region"
    :class="[`is-${currentState}`, { 'is-scrollable': scrollable }]"
    :aria-label="ariaLabel"
    :aria-busy="loading || updating"
  >
    <div class="region-stage">
      <!-- 状态和正常内容之间也复用页面路由过渡，保持全站内容切换节奏一致。 -->
      <Transition name="app-fade-slide" mode="out-in">
        <AppDataState
          v-if="currentState === 'loading'"
          key="loading"
          class="region-state"
          :title="loadingTitle"
          :description="loadingDescription"
          icon="bi bi-arrow-repeat"
          variant="loading"
          fill
        />

        <AppDataState
          v-else-if="currentState === 'error'"
          :key="`error-${String(contentKey)}`"
          class="region-state"
          :title="errorTitle"
          :description="error"
          icon="bi bi-exclamation-circle"
          variant="error"
          :action-text="retryText"
          fill
          @action="emit('retry')"
        />

        <AppDataState
          v-else-if="currentState === 'empty'"
          :key="`empty-${String(contentKey)}`"
          class="region-state"
          :title="emptyTitle"
          :description="emptyDescription"
          :icon="emptyIcon"
          fill
        />

        <div v-else key="content" class="region-content-shell">
          <!-- 数据版本变化代表 Tab、筛选或视图内容切换，复用与页面路由一致的公共过渡。 -->
          <Transition name="app-fade-slide" mode="out-in">
            <div :key="String(contentKey)" class="region-content">
              <slot />
            </div>
          </Transition>
        </div>
      </Transition>

    </div>

    <div v-if="$slots.footer" class="region-footer">
      <slot name="footer" />
    </div>
  </section>
</template>

<style scoped>
.app-data-region {
  display: flex;
  width: 100%;
  min-width: 0;
  min-height: 0;
  flex: 1 1 auto;
  flex-direction: column;
}

.region-stage {
  position: relative;
  display: grid;
  width: 100%;
  min-width: 0;
  min-height: 0;
  flex: 1 1 auto;
}

.region-stage > * {
  min-width: 0;
  grid-area: 1 / 1;
}

.region-state,
.region-content-shell,
.region-content {
  width: 100%;
  min-height: 0;
  box-sizing: border-box;
}

.region-content-shell {
  align-self: start;
}

.app-data-region.is-scrollable .region-stage {
  overflow: hidden;
}

.app-data-region.is-scrollable .region-content-shell,
.app-data-region.is-scrollable .region-content {
  height: 100%;
  align-self: stretch;
}

.app-data-region.is-scrollable .region-content {
  overflow-x: hidden;
  overflow-y: auto;
}

.region-footer {
  flex: 0 0 auto;
}

@media (max-width: 760px) {
  .app-data-region.is-scrollable .region-stage,
  .app-data-region.is-scrollable .region-content-shell,
  .app-data-region.is-scrollable .region-content {
    height: auto;
    overflow: visible;
  }
}

</style>
