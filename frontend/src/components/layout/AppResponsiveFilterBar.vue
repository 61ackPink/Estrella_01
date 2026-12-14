<script setup lang="ts">
// 管理页响应式筛选栏：桌面内联展示，手机端折叠次要筛选条件

import { computed, onMounted, onUnmounted, ref, useSlots } from 'vue'


const props = withDefaults(defineProps<{
  activeFilterCount?: number
  mobileFilterLabel?: string
  canReset?: boolean
  mobileFilters?: boolean
  wrapOnDesktop?: boolean
}>(), {
  activeFilterCount: 0,
  mobileFilterLabel: '筛选',
  canReset: false,
  mobileFilters: true,
  wrapOnDesktop: false,
})

const emit = defineEmits<{
  reset: []
}>()

const slots = useSlots()
const isMobileFiltersOpen = ref(false)
const isMobileViewport = ref(false)
const hasPrimary = computed(() => Boolean(slots.primary))
const hasTools = computed(() => Boolean(slots.tools))
const hasMobileFilterActions = computed(() => props.mobileFilters && Boolean(slots['mobile-filter-actions']))
let mobileMediaQuery: MediaQueryList | null = null

const filterButtonText = computed(() => (
  props.activeFilterCount > 0
    ? `${props.mobileFilterLabel}（${props.activeFilterCount}）`
    : props.mobileFilterLabel
))

function toggleMobileFilters() {
  isMobileFiltersOpen.value = !isMobileFiltersOpen.value
}

function syncMobileViewport(event: MediaQueryListEvent | MediaQueryList) {
  isMobileViewport.value = event.matches
  if (!event.matches) isMobileFiltersOpen.value = false
}

function resetFilters() {
  emit('reset')
}

onMounted(() => {
  mobileMediaQuery = window.matchMedia('(max-width: 820px)')
  syncMobileViewport(mobileMediaQuery)
  mobileMediaQuery.addEventListener('change', syncMobileViewport)
})

onUnmounted(() => {
  mobileMediaQuery?.removeEventListener('change', syncMobileViewport)
})
</script>

<template>
  <div class="app-responsive-filter-shell">
    <section
      class="app-responsive-filter-bar"
      :class="{
        'has-primary': hasPrimary,
        'has-tools': hasTools,
        'has-mobile-filters': mobileFilters,
        'has-mobile-filter-actions': hasMobileFilterActions,
        'wrap-on-desktop': wrapOnDesktop,
      }"
    >
      <div v-if="hasPrimary" class="filter-primary">
        <slot name="primary"></slot>
      </div>

      <AppButton
        v-if="mobileFilters"
        class="mobile-filter-toggle"
        variant="secondary"
        :aria-expanded="isMobileFiltersOpen"
        @click="toggleMobileFilters"
      >
        <template #icon>
          <i class="bi bi-funnel" aria-hidden="true"></i>
        </template>
        {{ filterButtonText }}
      </AppButton>

      <!-- 手机需要在筛选按钮旁保留一个常用控件时，把其余工具放到下一行。 -->
      <div v-if="isMobileViewport && hasMobileFilterActions" class="mobile-filter-actions">
        <slot name="mobile-filter-actions"></slot>
      </div>

      <div v-if="!isMobileViewport" class="filter-controls">
        <slot name="filters"></slot>
      </div>

      <div v-if="hasTools" class="filter-tools">
        <slot name="tools"></slot>
      </div>
    </section>

    <AppModal
      v-if="isMobileViewport && mobileFilters"
      v-model="isMobileFiltersOpen"
      :title="mobileFilterLabel"
      size="small"
    >
      <div class="mobile-filter-form">
        <slot name="filters"></slot>
      </div>

      <template #footer>
        <AppButton v-if="canReset" variant="secondary" @click="resetFilters">
          重置筛选
        </AppButton>
        <AppButton @click="isMobileFiltersOpen = false">查看结果</AppButton>
      </template>
    </AppModal>
  </div>
</template>

<style scoped>
.app-responsive-filter-shell {
  width: 100%;
  min-width: 0;
}

.app-responsive-filter-bar,
.filter-primary,
.filter-controls,
.filter-tools {
  display: flex;
  min-width: 0;
  align-items: center;
}

.app-responsive-filter-bar {
  min-height: var(--control-height-default);
  justify-content: flex-end;
  gap: var(--space-3);
}

.app-responsive-filter-bar.has-primary {
  justify-content: space-between;
}

.filter-primary {
  flex: 0 0 auto;
}

.filter-controls,
.filter-tools {
  gap: var(--space-2);
}

.filter-controls {
  margin-left: auto;
  justify-content: flex-end;
}

.app-responsive-filter-bar:not(.has-primary) .filter-controls {
  margin-right: auto;
  margin-left: 0;
  justify-content: flex-start;
}

.filter-tools {
  flex: 0 0 auto;
}

.mobile-filter-toggle {
  display: none;
}

@media (min-width: 821px) {
  .app-responsive-filter-bar.wrap-on-desktop {
    flex-wrap: wrap;
  }
}

@media (min-width: 821px) and (max-width: 1480px) {
  .app-responsive-filter-bar.has-primary {
    align-items: stretch;
    flex-wrap: wrap;
  }

  .has-primary .filter-primary {
    width: 100%;
  }

  .has-primary .filter-controls {
    margin-left: 0;
    justify-content: flex-start;
  }
}

@media (max-width: 820px) {
  .app-responsive-filter-bar,
  .app-responsive-filter-bar.has-primary {
    display: grid;
    align-items: stretch;
    justify-content: stretch;
    gap: var(--space-2);
    grid-template-areas:
      'primary primary'
      'toggle tools';
    grid-template-columns: minmax(0, 1fr) auto;
  }

  .app-responsive-filter-bar:not(.has-primary) {
    grid-template-areas:
      'toggle tools';
  }

  .app-responsive-filter-bar:not(.has-mobile-filters) {
    grid-template-areas:
      'primary primary'
      'tools tools';
  }

  .app-responsive-filter-bar:not(.has-primary):not(.has-mobile-filters) {
    grid-template-areas: 'tools tools';
  }

  .app-responsive-filter-bar.has-mobile-filter-actions {
    grid-template-areas:
      'primary primary'
      'toggle filter-actions'
      'tools tools';
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .app-responsive-filter-bar.has-mobile-filter-actions:not(.has-primary) {
    grid-template-areas:
      'toggle filter-actions'
      'tools tools';
  }

  .filter-primary {
    width: 100%;
    grid-area: primary;
  }

  .filter-primary :deep(.app-tabs) {
    width: 100%;
  }

  .mobile-filter-toggle {
    display: inline-flex;
    min-width: 0;
    padding-inline: var(--space-2);
    gap: var(--space-1);
    grid-area: toggle;
  }

  .mobile-filter-actions {
    min-width: 0;
    grid-area: filter-actions;
  }

  .filter-tools {
    min-width: 0;
    flex-wrap: wrap;
    justify-content: flex-end;
    grid-area: tools;
  }

}

@media (max-width: 380px) {
  /* 有筛选数量时优先留住文字，给旁边的排序框腾出空间。 */
  .mobile-filter-toggle > i {
    display: none;
  }
}

.mobile-filter-form {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-3);
}

.mobile-filter-form > :slotted(*) {
  width: 100%;
}

.mobile-filter-form > :slotted([data-desktop-filter-only]) {
  display: none;
}
</style>
