<script setup lang="ts">
// 全站共用的分段 Tab，统一字体、圆角、悬浮和切换动画

import { computed } from 'vue'

export interface AppTabOption {
  label: string
  value: string
}

const props = withDefaults(defineProps<{
  modelValue: string
  options: AppTabOption[]
  ariaLabel?: string
}>(), {
  ariaLabel: '页面切换',
})

const emit = defineEmits<{
  'update:modelValue': [value: string]
}>()

const activeIndex = computed(() => Math.max(
  props.options.findIndex((item) => item.value === props.modelValue),
  0,
))
</script>

<template>
  <div class="app-tabs" role="tablist" :aria-label="ariaLabel"
    :style="{ '--tab-count': options.length, '--tab-index': activeIndex }">
    <span class="app-tabs-indicator" aria-hidden="true"></span>
    <button v-for="option in options" :key="option.value" type="button" role="tab"
      :aria-selected="modelValue === option.value" :class="{ 'is-active': modelValue === option.value }"
      @click="emit('update:modelValue', option.value)">
      {{ option.label }}
    </button>
  </div>
</template>

<style scoped>
.app-tabs {
  position: relative;
  display: grid;
  grid-template-columns: repeat(var(--tab-count), minmax(88px, 1fr));
  gap: var(--space-1);
  padding: var(--space-1);
  overflow: hidden;
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-card);
  background: var(--color-surface);
  box-shadow: var(--shadow-card)
}

.app-tabs-indicator {
  position: absolute;
  z-index: 0;
  top: var(--space-1);
  left: var(--space-1);
  width: calc((100% - (var(--tab-count) * 4px + 4px)) / var(--tab-count));
  height: var(--control-height-small);
  border-radius: var(--radius-control);
  background: var(--color-tab-active-background);
  box-shadow: var(--shadow-navigation-active);
  transform: translateX(calc(var(--tab-index) * (100% + 4px)));
  transition: transform 300ms ease-in-out
}

.app-tabs button {
  position: relative;
  z-index: 1;
  min-height: var(--control-height-small);
  padding: 0 var(--control-padding-inline);
  border: 0;
  border-radius: var(--radius-control);
  color: var(--color-tab-text);
  background: transparent;
  cursor: pointer;
  font-family: inherit;
  font-size: var(--font-size-tab);
  font-weight: var(--font-weight-tab);
  transition: color 180ms ease-in-out, background-color 180ms ease-in-out
}

.app-tabs button:hover:not(.is-active) {
  color: var(--color-tab-hover);
  background: var(--color-tab-hover-background)
}

.app-tabs button.is-active {
  color: var(--color-primary)
}

.app-tabs button:focus-visible {
  outline: 0;
  box-shadow: var(--shadow-focus)
}

@media(max-width:640px) {
  .app-tabs {
    display: flex;
    overflow-x: auto;
    scrollbar-width: none
  }

  .app-tabs::-webkit-scrollbar {
    display: none
  }

  .app-tabs-indicator {
    display: none
  }

  .app-tabs button {
    min-width: 88px;
    flex: 1 0 auto;
    padding-inline: var(--space-3)
  }

  .app-tabs button.is-active {
    background: var(--color-tab-active-background)
  }
}
</style>
