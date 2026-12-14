<script setup lang="ts">
// 管理页统计组：桌面端使用统计卡，手机端使用紧凑文字指标栏

import { computed } from 'vue'


export interface AppStatItem {
  label: string
  value: string | number | null | undefined
  icon: string
  variant?: 'primary' | 'success' | 'warning' | 'neutral' | 'danger'
}

const props = withDefaults(defineProps<{
  items: AppStatItem[]
  ariaLabel?: string
  mobileColumns?: 2 | 3 | 4
}>(), {
  ariaLabel: '数据统计',
  mobileColumns: undefined,
})

const resolvedMobileColumns = computed(() => (
  props.mobileColumns ?? Math.min(Math.max(props.items.length, 2), 4)
))
</script>

<template>
  <section
    class="app-stat-group"
    :style="{ '--mobile-stat-columns': resolvedMobileColumns }"
    :aria-label="ariaLabel"
  >
    <div class="desktop-stat-cards">
      <AppStatCard
        v-for="item in items"
        :key="item.label"
        :label="item.label"
        :value="item.value ?? '—'"
        :icon="item.icon"
        :variant="item.variant"
      />
    </div>

    <dl class="mobile-stat-summary">
      <div v-for="item in items" :key="item.label" :class="`is-${item.variant || 'primary'}`">
        <dt>{{ item.label }}</dt>
        <dd>{{ item.value ?? '—' }}</dd>
      </div>
    </dl>
  </section>
</template>

<style scoped>
.app-stat-group {
  min-width: 0;
}

.desktop-stat-cards {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--space-3);
}

.mobile-stat-summary {
  display: none;
}

@media (max-width: 820px) {
  .desktop-stat-cards {
    display: none;
  }

  .mobile-stat-summary {
    display: grid;
    margin: 0;
    gap: 0;
    padding: var(--space-3);
    border: 1px solid var(--color-border);
    border-radius: var(--radius-card);
    background: var(--color-surface);
    box-shadow: var(--shadow-card);
    grid-template-columns: repeat(var(--mobile-stat-columns), minmax(0, 1fr));
  }

  .mobile-stat-summary > div {
    position: relative;
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    min-width: 0;
    gap: 2px;
    padding: 2px clamp(var(--space-1), calc(5vw - 12px), var(--space-3));
  }

  .mobile-stat-summary > div:first-child {
    padding-left: 0;
  }

  .mobile-stat-summary > div:last-child {
    padding-right: 0;
  }

  .mobile-stat-summary > div + div::before {
    position: absolute;
    top: 4px;
    bottom: 4px;
    left: 0;
    width: 1px;
    background: var(--color-divider);
    content: '';
  }

  .mobile-stat-summary dt {
    overflow: hidden;
    color: var(--color-text-muted);
    font-size: var(--font-size-caption);
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .mobile-stat-summary dd {
    margin: 0;
    overflow-wrap: anywhere;
    font-variant-numeric: tabular-nums;
    color: var(--color-heading);
    font-size: var(--font-size-section-title);
    font-weight: 750;
    line-height: 1.2;
  }

  .mobile-stat-summary .is-success dd {
    color: var(--color-success);
  }

  .mobile-stat-summary .is-warning dd {
    color: var(--color-warning);
  }

  .mobile-stat-summary .is-danger dd {
    color: var(--color-danger);
  }

  .mobile-stat-summary .is-neutral dd {
    color: var(--color-text-secondary);
  }
}
</style>
