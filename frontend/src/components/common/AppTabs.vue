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
  gap: 5px;
  padding: 5px;
  overflow: hidden;
  border: 1px solid rgb(226 232 240 / 65%);
  border-radius: 15px;
  background: #fff;
  box-shadow: 0 8px 22px rgb(71 85 105 / 5%)
}

.app-tabs-indicator {
  position: absolute;
  z-index: 0;
  top: 5px;
  left: 5px;
  width: calc((100% - (var(--tab-count) * 5px + 5px)) / var(--tab-count));
  height: 36px;
  border-radius: 11px;
  background: var(--color-tab-active-background);
  box-shadow: 0 6px 15px rgb(99 102 241 / 10%);
  transform: translateX(calc(var(--tab-index) * (100% + 5px)));
  transition: transform 300ms ease-in-out
}

.app-tabs button {
  position: relative;
  z-index: 1;
  min-height: 36px;
  padding: 0 14px;
  border: 0;
  border-radius: 11px;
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
  box-shadow: 0 0 0 3px rgb(99 102 241 / 14%)
}

@media(max-width:640px) {
  .app-tabs {
    grid-template-columns: repeat(3, minmax(0, 1fr));
    overflow: visible
  }

  .app-tabs-indicator {
    display: none
  }

  .app-tabs button {
    min-width: 0;
    padding-inline: 8px
  }

  .app-tabs button.is-active {
    background: var(--color-tab-active-background)
  }
}
</style>
