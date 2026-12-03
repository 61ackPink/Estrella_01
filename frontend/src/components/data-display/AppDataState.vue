<script setup lang="ts">
// 这个组件负责：统一列表和数据区域的加载、空数据、搜索无结果与请求失败状态

withDefaults(defineProps<{
  title: string
  description?: string
  icon?: string
  variant?: 'default' | 'loading' | 'error'
  actionText?: string
  compact?: boolean
  embedded?: boolean
  fill?: boolean
}>(), {
  description: '',
  icon: 'bi bi-inbox',
  variant: 'default',
  actionText: '',
  compact: false,
  embedded: false,
  fill: false,
})

const emit = defineEmits<{
  action: []
}>()
</script>

<template>
  <section class="app-data-state" :class="[
    `is-${variant}`,
    {
      'is-compact': compact,
      'is-embedded': embedded,
      'is-fill': fill,
    },
  ]" role="status" aria-live="polite">
    <span class="state-icon" aria-hidden="true">
      <i :class="[icon, { 'is-spinning': variant === 'loading' }]"></i>
    </span>
    <strong>{{ title }}</strong>
    <p v-if="description">{{ description }}</p>
    <button v-if="actionText" type="button" @click="emit('action')">{{ actionText }}</button>
  </section>
</template>

<style scoped>
.app-data-state {
  display: flex;
  min-height: 280px;
  align-items: center;
  justify-content: center;
  gap: var(--space-2);
  padding: var(--space-6);
  border: 1px dashed var(--color-border);
  border-radius: var(--radius-card);
  color: var(--color-text-muted);
  background: color-mix(in srgb, var(--color-surface) 72%, transparent);
  flex-direction: column;
  text-align: center;
}

.state-icon {
  display: grid;
  width: 48px;
  height: 48px;
  margin-bottom: var(--space-1);
  border-radius: var(--radius-round);
  color: var(--color-primary);
  background: var(--color-primary-soft);
  font-size: var(--font-size-section-title);
  place-items: center;
}

/* 只转箭头，让图标的圆形背景保持原位。 */
@media (prefers-reduced-motion: no-preference) {
  .state-icon .is-spinning {
    display: inline-flex;
    animation: app-data-state-spin 900ms linear infinite;
  }
}

@keyframes app-data-state-spin {
  to {
    transform: rotate(360deg);
  }
}

.app-data-state.is-error .state-icon {
  color: var(--color-danger);
  background: var(--color-danger-soft);
}

.app-data-state.is-compact {
  min-height: 200px;
  gap: var(--space-3);
  padding: var(--space-5);
}

.app-data-state.is-embedded {
  min-height: 0;
  border: 0;
  border-radius: 0;
  background: var(--color-surface);
  flex: 1;
}

.app-data-state.is-fill {
  width: 100%;
  min-height: 0;
  box-sizing: border-box;
  flex: 1 1 auto;
}

.app-data-state strong {
  color: var(--color-heading);
  font-size: var(--font-size-card-title);
  font-weight: 600;
}

.app-data-state p {
  max-width: 420px;
  margin: 0;
  font-size: var(--font-size-secondary);
  line-height: 1.6;
}

.app-data-state button {
  min-height: var(--control-height-default);
  margin-top: var(--space-2);
  padding: 0 var(--space-4);
  border: 1px solid var(--color-primary);
  border-radius: var(--radius-control);
  color: var(--color-primary);
  background: var(--color-surface);
  cursor: pointer;
  font: inherit;
  font-size: var(--font-size-body);
  font-weight: 600;
  transition: var(--transition-hover);
}

.app-data-state button:hover {
  border-color: var(--color-primary-hover);
  background: var(--color-primary-soft);
  box-shadow: var(--shadow-card);
}

@media (max-width: 820px) {
  .app-data-state.is-embedded {
    min-height: 220px;
  }
}

@media (max-width: 620px) {
  .app-data-state {
    min-height: 220px;
    padding: var(--space-5) var(--space-4);
  }
}
</style>
