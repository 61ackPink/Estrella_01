<script setup lang="ts">
// 全站共用的顶部统计卡片，颜色和状态标签使用同一套语义

withDefaults(defineProps<{
  label: string
  value: string | number
  icon: string
  variant?: 'primary' | 'success' | 'warning' | 'neutral' | 'danger'
}>(), {
  variant: 'primary',
})
</script>

<template>
  <article class="app-stat-card" :class="`is-${variant}`">
    <span class="app-stat-icon"><i :class="icon" aria-hidden="true"></i></span>
    <span><small>{{ label }}</small><strong>{{ value }}</strong></span>
  </article>
</template>

<style scoped>
.app-stat-card {
  display: flex;
  /* 常规数字保持原宽度，位数多时随内容扩展，由统计组负责换行。 */
  width: max-content;
  flex-shrink: 0;
  min-width: 150px;
  height: 76px;
  min-height: 76px;
  box-sizing: border-box;
  align-items: center;
  gap: var(--space-3);
  padding: var(--space-3) var(--space-4);
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-card);
  background: var(--color-surface);
  box-shadow: var(--shadow-card)
}

.app-stat-icon {
  display: grid;
  width: 44px;
  height: 44px;
  flex: 0 0 44px;
  border-radius: var(--radius-round);
  place-items: center
}

.app-stat-card small,
.app-stat-card strong {
  display: block
}

.app-stat-card small {
  color: var(--color-text-muted);
  font-size: var(--font-size-secondary)
}

.app-stat-card strong {
  margin-top: 2px;
  color: var(--color-heading);
  font-size: var(--font-size-metric);
  font-weight: 600;
  line-height: 1.2
}

/* 数字沿用手机统计栏的语义色，同一项统计换个屏幕也用同一个颜色。 */
.is-success strong {
  color: var(--color-success);
}

.is-warning strong {
  color: var(--color-warning);
}

.is-danger strong {
  color: var(--color-danger);
}

.is-neutral strong {
  color: var(--color-text-secondary);
}

.is-primary .app-stat-icon {
  color: var(--color-primary);
  background: var(--color-primary-soft)
}

.is-success .app-stat-icon {
  color: var(--color-status-success);
  background: var(--color-status-success-background)
}

.is-warning .app-stat-icon {
  color: var(--color-status-warning);
  background: var(--color-status-warning-background)
}

.is-neutral .app-stat-icon {
  color: var(--color-status-disabled);
  background: var(--color-status-disabled-background)
}

.is-danger .app-stat-icon {
  color: var(--color-status-danger);
  background: var(--color-status-danger-background)
}

@media(max-width:640px) {
  .app-stat-card {
    width: 100%;
    min-width: 0;
    height: 56px;
    min-height: 56px;
    gap: 6px;
    padding: var(--space-2)
  }

  .app-stat-icon {
    width: 32px;
    height: 32px;
    flex-basis: 32px
  }

  .app-stat-card small {
    font-size: var(--font-size-caption)
  }

  .app-stat-card strong {
    margin-top: 0;
    font-size: 20px
  }
}
</style>
