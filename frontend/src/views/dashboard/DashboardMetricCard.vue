<script setup lang="ts">
// 商品与系统面板共用同一套统计卡片结构，状态明细由各面板提供。
withDefaults(defineProps<{
  label: string
  icon: string
  total?: number
  unit: string
  tone?: 'primary' | 'success' | 'warning'
}>(), {
  tone: 'primary',
})
</script>

<template>
  <article class="dashboard-metric-card">
    <header>
      <span class="metric-icon" :class="`is-${tone}`"><i :class="icon" aria-hidden="true"></i></span>
      <strong>{{ label }}</strong>
    </header>
    <div class="main-number">{{ total ?? '—' }}<small>{{ unit }}</small></div>
    <footer><slot /></footer>
  </article>
</template>

<style scoped>
.dashboard-metric-card {
  min-width: 0;
  padding: var(--space-5);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-card);
  background: var(--color-surface);
  box-shadow: var(--shadow-card);
}

header {
  display: flex;
  align-items: center;
  gap: 10px;
}

header strong {
  color: var(--color-heading);
  font-size: var(--font-size-body);
}

.metric-icon {
  display: grid;
  width: 42px;
  height: 42px;
  border-radius: var(--radius-control);
  color: var(--color-primary);
  background: var(--color-primary-soft);
  font-size: var(--font-size-section-title);
  place-items: center;
}

.metric-icon.is-success {
  color: var(--color-success);
  background: var(--color-success-soft);
}

.metric-icon.is-warning {
  color: var(--color-warning);
  background: var(--color-warning-soft);
}

.main-number {
  display: flex;
  align-items: baseline;
  gap: 7px;
  margin: 25px 0 19px;
  color: var(--color-heading);
  font-size: var(--font-size-metric);
  font-weight: 750;
  line-height: 1;
}

.main-number small {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
  font-weight: 500;
}

footer {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
</style>
