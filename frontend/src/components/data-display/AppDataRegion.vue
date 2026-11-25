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
  updatingLabel?: string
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
  updatingLabel: '正在更新',
  ariaLabel: '数据内容区',
  scrollable: false,
})

const emit = defineEmits<{
  retry: []
}>()

const currentState = computed(() => {
  if (props.loading || (props.updating && props.empty)) return 'loading'
  if (props.error) return 'error'
  if (props.empty) return 'empty'
  return 'content'
})

const stateKey = computed(() => currentState.value === 'content'
  ? `content-${String(props.contentKey)}`
  : currentState.value)

const showUpdatingState = computed(() => (
  props.updating
  && currentState.value === 'content'
))
</script>

<template>
  <section
    class="app-data-region"
    :class="[`is-${currentState}`, { 'is-updating': showUpdatingState, 'is-scrollable': scrollable }]"
    :aria-label="ariaLabel"
    :aria-busy="loading || updating"
  >
    <div class="region-stage">
      <Transition name="app-data-region-crossfade">
        <AppDataState
          v-if="currentState === 'loading'"
          :key="stateKey"
          class="region-state"
          :title="loadingTitle"
          :description="loadingDescription"
          icon="bi bi-arrow-repeat"
          variant="loading"
          fill
        />

        <AppDataState
          v-else-if="currentState === 'error'"
          :key="stateKey"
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
          :key="stateKey"
          class="region-state"
          :title="emptyTitle"
          :description="emptyDescription"
          :icon="emptyIcon"
          fill
        />

        <div v-else :key="stateKey" class="region-content">
          <slot />
        </div>
      </Transition>

      <Transition name="app-fade">
        <div v-if="showUpdatingState" class="region-updating" role="status" aria-live="polite">
          <i class="bi bi-arrow-repeat" aria-hidden="true"></i>
          <span>{{ updatingLabel }}</span>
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
.region-content {
  width: 100%;
  min-height: 0;
  box-sizing: border-box;
}

.region-content {
  align-self: start;
  transition: opacity 120ms ease-in-out;
}

.app-data-region.is-updating .region-content {
  opacity: 0.72;
}

.app-data-region.is-scrollable .region-stage {
  overflow: hidden;
}

.app-data-region.is-scrollable .region-content {
  height: 100%;
  align-self: stretch;
  overflow-x: hidden;
  overflow-y: auto;
}

.region-updating {
  position: absolute;
  z-index: 4;
  top: var(--space-2);
  right: var(--space-2);
  display: inline-flex;
  min-height: var(--control-height-small);
  align-items: center;
  gap: var(--space-2);
  padding: 0 var(--space-3);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-round);
  color: var(--color-text-secondary);
  background: color-mix(in srgb, var(--color-surface) 94%, transparent);
  box-shadow: var(--shadow-card);
  font-size: var(--font-size-secondary);
  pointer-events: none;
}

.region-updating i {
  color: var(--color-primary);
  animation: app-data-region-spin 800ms linear infinite;
}

.region-footer {
  flex: 0 0 auto;
}

.app-data-region-crossfade-enter-active {
  transition: opacity 140ms ease-out;
}

.app-data-region-crossfade-leave-active {
  z-index: 1;
  transition: opacity 100ms ease-in;
  pointer-events: none;
}

.app-data-region-crossfade-enter-from,
.app-data-region-crossfade-leave-to {
  opacity: 0;
}

@keyframes app-data-region-spin {
  to {
    transform: rotate(360deg);
  }
}

@media (max-width: 760px) {
  .app-data-region.is-scrollable .region-stage,
  .app-data-region.is-scrollable .region-content {
    height: auto;
    overflow: visible;
  }
}

@media (prefers-reduced-motion: reduce) {
  .region-content,
  .app-data-region-crossfade-enter-active,
  .app-data-region-crossfade-leave-active {
    transition-duration: 0.01ms !important;
  }

  .region-updating i {
    animation-duration: 0.01ms;
  }
}
</style>
