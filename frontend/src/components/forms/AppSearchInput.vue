<script setup lang="ts">
// 这个组件负责：统一全站搜索框的外观、焦点光晕、清空和键盘提交

import { ref } from 'vue'

withDefaults(defineProps<{
  modelValue: string
  placeholder?: string
  ariaLabel?: string
  disabled?: boolean
}>(), {
  placeholder: '请输入搜索内容',
  ariaLabel: '搜索',
  disabled: false,
})

const emit = defineEmits<{
  'update:modelValue': [value: string]
  search: [value: string]
  clear: []
}>()

const inputElement = ref<HTMLInputElement | null>(null)

function updateValue(event: Event) {
  emit('update:modelValue', (event.target as HTMLInputElement).value)
}

function submitSearch() {
  emit('search', inputElement.value?.value ?? '')
}

function clearSearch() {
  emit('update:modelValue', '')
  emit('clear')
  inputElement.value?.focus()
}
</script>

<template>
  <form class="app-search-input" :class="{ 'is-disabled': disabled }" role="search" @submit.prevent="submitSearch">
    <i class="bi bi-search" aria-hidden="true"></i>
    <input
      ref="inputElement"
      type="search"
      :value="modelValue"
      :placeholder="placeholder"
      :aria-label="ariaLabel"
      :disabled="disabled"
      autocomplete="off"
      @input="updateValue"
    />
    <button
      v-if="modelValue"
      type="button"
      aria-label="清空搜索"
      :disabled="disabled"
      @click="clearSearch"
    >
      <i class="bi bi-x-lg" aria-hidden="true"></i>
    </button>
  </form>
</template>

<style scoped>
.app-search-input {
  display: flex;
  width: min(330px, 100%);
  min-height: var(--control-height-default);
  align-items: center;
  gap: var(--space-2);
  padding: 0 var(--space-3);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  background: var(--color-surface);
  box-shadow: var(--shadow-card);
  transition: var(--transition-hover);
}

.app-search-input:hover:not(.is-disabled) {
  border-color: var(--color-hover-border);
}

.app-search-input.is-disabled {
  cursor: not-allowed;
  opacity: .55;
}

.app-search-input:focus-within {
  border-color: var(--color-primary);
  background: var(--color-surface);
  box-shadow: var(--shadow-focus);
}

.app-search-input > i {
  flex: 0 0 auto;
  color: var(--color-text-muted);
}

.app-search-input input {
  width: 100%;
  min-width: 0;
  min-height: calc(var(--control-height-default) - 2px);
  flex: 1;
  padding: 0;
  border: 0;
  outline: 0;
  color: var(--color-text);
  background: transparent;
  box-shadow: none;
  font-family: var(--font-family-base);
  font-size: var(--font-size-body);
}

.app-search-input input:focus,
.app-search-input input:focus-visible {
  outline: 0;
  box-shadow: none;
}

.app-search-input input::-webkit-search-cancel-button {
  display: none;
}

.app-search-input input::placeholder {
  color: var(--color-text-muted);
}

.app-search-input button {
  display: grid;
  width: 30px;
  height: 30px;
  flex: 0 0 30px;
  padding: 0;
  border: 0;
  border-radius: var(--radius-round);
  color: var(--color-text-muted);
  background: transparent;
  cursor: pointer;
  place-items: center;
  transition: var(--transition-hover);
}

.app-search-input button:hover:not(:disabled) {
  color: var(--color-primary);
  background: var(--color-hover-background);
}

.app-search-input button:disabled,
.app-search-input input:disabled {
  cursor: not-allowed;
}

@media (max-width: 620px) {
  .app-search-input {
    width: 100%;
    min-height: var(--control-height-large);
  }

  .app-search-input input {
    min-height: calc(var(--control-height-large) - 2px);
  }
}
</style>
