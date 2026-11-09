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
  width: 150px;
  min-width: 150px;
  height: 64px;
  align-items: center;
  gap: 12px;
  padding: 10px 18px 10px 10px;
  border: 1px solid rgb(226 232 240 / 65%);
  border-radius: 17px;
  background: #fff;
  box-shadow: 0 9px 25px rgb(71 85 105 / 6%)
}

.app-stat-icon {
  display: grid;
  width: 42px;
  height: 42px;
  flex: 0 0 42px;
  border-radius: 50%;
  place-items: center
}

.app-stat-card small,
.app-stat-card strong {
  display: block
}

.app-stat-card small {
  color: #778399;
  font-size: var(--font-size-body)
}

.app-stat-card strong {
  margin-top: 2px;
  color: var(--color-heading);
  font-size: 20px;
  line-height: 1.2
}

.is-primary .app-stat-icon {
  color: var(--color-primary);
  background: #eeeeff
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
    min-width: 0
  }
}
</style>
