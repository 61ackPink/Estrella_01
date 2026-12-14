<script setup lang="ts">
// 全项目共用的下拉框，负责选项展示、键盘操作和关闭逻辑

import {
  computed,
  nextTick,
  onBeforeUpdate,
  onMounted,
  onUnmounted,
  ref,
  watch,
} from 'vue'
import type { CSSProperties } from 'vue'

export interface SelectOption {
  label: string
  value: string
  disabled?: boolean
  unavailable?: boolean
}

interface Props {
  modelValue: string
  options: SelectOption[]
  controlId?: string
  placeholder?: string
  ariaLabel?: string
  ariaDescribedby?: string
  ariaInvalid?: boolean
  disabled?: boolean
  variant?: 'default' | 'icon'
  remote?: boolean
  searchValue?: string
  searchPlaceholder?: string
  loading?: boolean
  hasMore?: boolean
  emptyText?: string
  loadingText?: string
}

const props = withDefaults(defineProps<Props>(), {
  placeholder: '请选择',
  ariaLabel: '请选择',
  disabled: false,
  variant: 'default',
  remote: false,
  searchValue: '',
  searchPlaceholder: '搜索选项',
  loading: false,
  hasMore: false,
  emptyText: '没有匹配选项',
  loadingText: '正在加载选项',
})

const emit = defineEmits<{
  'update:modelValue': [value: string]
  'update:searchValue': [value: string]
  change: [value: string]
  open: []
  search: [value: string]
  'load-more': []
}>()

const selectRoot = ref<HTMLElement | null>(null)
const triggerButton = ref<HTMLButtonElement | null>(null)
const menuRoot = ref<HTMLElement | null>(null)
const searchInput = ref<HTMLInputElement | null>(null)
const optionElements = ref<HTMLButtonElement[]>([])
const isOpen = ref(false)
const activeIndex = ref(-1)
const opensUpward = ref(false)
const menuStyle = ref<CSSProperties>({})
let loadMoreRequested = false

const selectedOption = computed(() => {
  return props.options.find((option) => option.value === props.modelValue)
})

// ============ 打开和关闭下拉框 ============
function updateMenuPosition() {
  if (!isOpen.value || !selectRoot.value) return

  const trigger = selectRoot.value.getBoundingClientRect()
  const renderedMenu = menuRoot.value?.getBoundingClientRect()
  const menuWidth = props.variant === 'icon'
    ? renderedMenu?.width || 120
    : Math.max(trigger.width, props.remote ? 240 : 0)
  const menuHeight = renderedMenu?.height
    || (props.remote ? 300 : props.options.length * 44 + 16)
  const spaceBelow = window.innerHeight - trigger.bottom - 12
  const spaceAbove = trigger.top - 12

  opensUpward.value = spaceBelow < menuHeight && spaceAbove > spaceBelow

  const left = props.variant === 'icon'
    ? trigger.right - menuWidth
    : trigger.left
  const safeLeft = Math.min(
    Math.max(left, 8),
    window.innerWidth - menuWidth - 8,
  )
  const top = opensUpward.value
    ? Math.max(8, trigger.top - menuHeight - 7)
    : trigger.bottom + 7

  menuStyle.value = {
    top: `${top}px`,
    left: `${safeLeft}px`,
    width: `${menuWidth}px`,
  }
}

function openSelect() {
  if (props.disabled) return

  menuStyle.value = {}
  isOpen.value = true
  activeIndex.value = props.remote
    ? -1
    : Math.max(
      props.options.findIndex((option) => option.value === props.modelValue),
      0,
    )
  emit('open')

  nextTick(() => {
    updateMenuPosition()

    if (props.remote) {
      searchInput.value?.focus()
    } else {
      optionElements.value[activeIndex.value]?.focus()
    }
  })
}

function closeSelect(restoreFocus = false) {
  isOpen.value = false
  activeIndex.value = -1

  if (restoreFocus) {
    nextTick(() => triggerButton.value?.focus())
  }
}

function toggleSelect() {
  if (isOpen.value) {
    closeSelect()
    return
  }

  openSelect()
}

// ============ 选择选项 ============
function selectOption(option: SelectOption) {
  if (option.disabled) return

  emit('update:modelValue', option.value)
  emit('change', option.value)
  closeSelect(true)
}

function moveActive(direction: 1 | -1) {
  if (!isOpen.value) {
    openSelect()
    return
  }

  if (!props.options.length) return

  let nextIndex = activeIndex.value

  for (let count = 0; count < props.options.length; count += 1) {
    nextIndex = (nextIndex + direction + props.options.length) % props.options.length

    if (!props.options[nextIndex]?.disabled) {
      activeIndex.value = nextIndex
      optionElements.value[nextIndex]?.focus()
      break
    }
  }
}

// ============ 远程搜索和分页加载 ============
function handleRemoteSearch(event: Event) {
  const value = (event.target as HTMLInputElement).value
  activeIndex.value = -1
  loadMoreRequested = false
  emit('update:searchValue', value)
  emit('search', value)
}

function handleOptionsScroll(event: Event) {
  if (!props.remote || !props.hasMore || props.loading || loadMoreRequested) return

  const viewport = event.currentTarget as HTMLElement
  const distanceToBottom = viewport.scrollHeight - viewport.scrollTop - viewport.clientHeight

  if (distanceToBottom > 32) return

  // 一次滚动只申请一页；等调用方结束加载后再允许申请下一页。
  loadMoreRequested = true
  emit('load-more')
}

function handleKeydown(event: KeyboardEvent) {
  if (event.key === 'ArrowDown') {
    event.preventDefault()
    moveActive(1)
  } else if (event.key === 'ArrowUp') {
    event.preventDefault()
    moveActive(-1)
  } else if (event.key === 'Escape') {
    event.preventDefault()
    event.stopPropagation()
    closeSelect(true)
  }
}

function handleOutsideClick(event: MouseEvent) {
  const target = event.target as Node

  if (
    !selectRoot.value?.contains(target) &&
    !menuRoot.value?.contains(target)
  ) {
    closeSelect()
  }
}

function handleViewportChange() {
  if (isOpen.value) updateMenuPosition()
}

onBeforeUpdate(() => {
  optionElements.value = []
})

watch(
  () => props.loading,
  (loading, previousLoading) => {
    if (previousLoading && !loading) loadMoreRequested = false
  },
)

watch(
  [() => props.options.length, () => props.loading],
  () => {
    if (isOpen.value) nextTick(updateMenuPosition)
  },
)

onMounted(() => {
  document.addEventListener('mousedown', handleOutsideClick)
  document.addEventListener('scroll', handleViewportChange, true)
  window.addEventListener('resize', handleViewportChange)
})

onUnmounted(() => {
  document.removeEventListener('mousedown', handleOutsideClick)
  document.removeEventListener('scroll', handleViewportChange, true)
  window.removeEventListener('resize', handleViewportChange)
})
</script>

<template>
  <div ref="selectRoot" class="app-select"
    :class="{ 'is-open': isOpen, 'is-disabled': disabled, 'is-icon': variant === 'icon', 'is-remote': remote }"
    @keydown="handleKeydown">
    <!-- ============ 下拉框按钮 ============ -->
    <button :id="controlId" ref="triggerButton" class="select-trigger" type="button" :disabled="disabled" :aria-label="ariaLabel"
      :aria-describedby="ariaDescribedby" :aria-invalid="ariaInvalid || undefined" aria-haspopup="listbox"
      :aria-expanded="isOpen" @click="toggleSelect">
      <slot name="trigger" :selected-option="selectedOption">
        <span :class="{ 'is-placeholder': !selectedOption }">
          {{ selectedOption?.label || placeholder }}
        </span>
        <i class="bi bi-chevron-down" aria-hidden="true"></i>
      </slot>
    </button>

    <!-- ============ 下拉选项 ============ -->
    <Teleport to="body">
      <Transition name="select-options">
        <div v-if="isOpen" ref="menuRoot" class="select-menu"
          :class="{ 'opens-upward': opensUpward, 'is-icon-menu': variant === 'icon', 'is-remote-menu': remote }"
          :style="menuStyle" @keydown="handleKeydown">
          <label v-if="remote" class="select-search">
            <i class="bi bi-search" aria-hidden="true"></i>
            <input ref="searchInput" type="search" :value="searchValue" :placeholder="searchPlaceholder"
              :aria-label="searchPlaceholder" autocomplete="off" @input="handleRemoteSearch" />
          </label>

          <div class="select-options-viewport" role="listbox" :aria-label="ariaLabel" @scroll="handleOptionsScroll">
            <div v-if="remote && loading && !options.length" class="select-state" role="status">
              <i class="bi bi-arrow-repeat is-spinning" aria-hidden="true"></i>
              <span>{{ loadingText }}</span>
            </div>
            <div v-else-if="remote && !options.length" class="select-state">
              <i class="bi bi-inbox" aria-hidden="true"></i>
              <span>{{ emptyText }}</span>
            </div>
            <template v-else>
              <button v-for="(option, index) in options" :key="option.value"
                :ref="(element) => { if (element) optionElements[index] = element as HTMLButtonElement }" type="button"
                role="option" :disabled="option.disabled"
                :aria-disabled="option.disabled || option.unavailable || undefined"
                :aria-selected="option.value === modelValue"
                :class="{ 'is-selected': option.value === modelValue, 'is-unavailable': option.unavailable }"
                @click="selectOption(option)">
                <span>{{ option.label }}</span>
                <i v-if="option.value === modelValue" class="bi bi-check-lg" aria-hidden="true"></i>
              </button>
            </template>
          </div>

          <div v-if="remote && options.length && (loading || hasMore)" class="select-load-state" role="status">
            <i v-if="loading" class="bi bi-arrow-repeat is-spinning" aria-hidden="true"></i>
            <span>{{ loading ? '正在加载更多' : '向下滚动加载更多' }}</span>
          </div>
        </div>
      </Transition>
    </Teleport>
  </div>
</template>

<style scoped>
/* ============ 下拉框主体 ============ */
.app-select {
  position: relative;
  min-width: 150px;
}

.select-trigger {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
  min-height: var(--control-height-default);
  gap: var(--space-4);
  padding: 0 var(--space-3) 0 var(--control-padding-inline);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  outline: none;
  color: var(--color-text);
  background: var(--color-surface);
  cursor: pointer;
  font-family: var(--font-family-base);
  font-size: var(--font-size-body);
  text-align: left;
  transition:
    border-color 180ms ease-in-out,
    box-shadow 180ms ease-in-out,
    background 180ms ease-in-out;
}

.select-trigger:hover:not(:disabled),
.app-select.is-open .select-trigger {
  border-color: var(--color-hover-border);
  background: var(--color-surface);
}

.app-select.is-open .select-trigger {
  box-shadow: var(--shadow-focus);
}

.select-trigger:focus-visible {
  border-color: var(--color-hover-border);
  box-shadow: var(--shadow-focus);
}

.select-trigger .is-placeholder {
  color: var(--color-text-muted);
}

.select-trigger span {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.select-trigger i {
  color: var(--color-text-muted);
  font-size: 12px;
  transition: transform 180ms ease-in-out;
}

.app-select.is-open .select-trigger i {
  transform: rotate(180deg);
}

.app-select.is-disabled {
  opacity: 0.55;
}

.app-select.is-icon {
  min-width: 0;
}

.is-icon .select-trigger {
  width: var(--control-height-default);
  min-height: var(--control-height-default);
  justify-content: center;
  gap: 0;
  padding: 0;
  border: 0;
  border-radius: var(--radius-control);
  background: var(--color-surface-muted);
}

/* ============ 下拉选项 ============ */
.select-menu {
  position: fixed;
  z-index: 1100;
  display: grid;
  gap: var(--space-1);
  min-width: 0;
  padding: var(--space-2);
  overflow: visible;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  background: var(--color-surface);
  box-shadow: var(--shadow-dropdown);
}

.select-menu.is-icon-menu {
  width: max-content;
  min-width: 112px;
  max-width: min(180px, calc(100vw - 16px));
}

.select-menu.opens-upward {
  transform-origin: bottom;
}

.select-menu.is-remote-menu {
  gap: var(--space-2);
  max-height: min(360px, calc(100dvh - 24px));
  overflow: hidden;
}

.select-search {
  display: flex;
  min-height: var(--control-height-default);
  align-items: center;
  gap: var(--space-2);
  padding: 0 var(--space-3);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-small);
  color: var(--color-text-muted);
  background: var(--color-input-background);
}

.select-search:focus-within {
  border-color: var(--color-hover-border);
  background: var(--color-surface);
  box-shadow: var(--shadow-focus);
}

.select-search input {
  width: 100%;
  min-width: 0;
  padding: 0;
  border: 0;
  outline: 0;
  color: var(--color-text);
  background: transparent;
}

.select-search input:focus,
.select-search input:focus-visible {
  /* 焦点反馈由搜索框外壳统一绘制，避免原生输入框在内部再出现一层光晕。 */
  box-shadow: none;
}

.select-search input::placeholder {
  color: var(--color-text-muted);
}

.select-search input::-webkit-search-cancel-button {
  display: none;
}

.select-options-viewport {
  display: grid;
  /* 长选项跟着菜单宽度收缩，给末尾的勾选图标留出空间。 */
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-1);
  overflow: visible;
}

.is-remote-menu .select-options-viewport {
  min-height: 0;
  max-height: 240px;
  gap: var(--space-2);
  overflow-y: auto;
}

.select-menu button {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
  min-height: var(--control-height-default);
  gap: var(--space-3);
  padding: var(--space-2) var(--space-3);
  border: 0;
  border-radius: var(--radius-small);
  color: var(--color-text);
  background: transparent;
  cursor: pointer;
  font-family: var(--font-family-base);
  font-size: var(--font-size-body);
  text-align: left;
}

.select-menu button:hover,
.select-menu button:focus-visible {
  outline: none;
  color: var(--color-primary);
  background: var(--color-navigation-hover-background);
}

.select-menu button.is-selected {
  color: var(--color-primary);
  background: var(--color-primary-soft);
  font-weight: 600;
}

.select-menu button:disabled {
  cursor: not-allowed;
  opacity: 0.45;
}

.select-menu button.is-unavailable {
  color: var(--color-text-muted);
  cursor: help;
  opacity: 0.65;
}

.select-menu button.is-unavailable:hover,
.select-menu button.is-unavailable:focus-visible {
  color: var(--color-text-muted);
  background: var(--color-hover-background);
}

.select-menu button i {
  flex: 0 0 auto;
  font-size: 14px;
}

.select-menu button span {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.select-state,
.select-load-state {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: var(--space-2);
  color: var(--color-text-muted);
  font-size: var(--font-size-secondary);
  text-align: center;
}

.select-state {
  min-height: 96px;
  flex-direction: column;
}

.select-state i {
  font-size: 20px;
}

.select-load-state {
  min-height: var(--control-height-small);
  border-top: 1px solid var(--color-divider);
}

.is-spinning {
  animation: select-loading-rotate .8s linear infinite;
}

@keyframes select-loading-rotate {
  to {
    transform: rotate(360deg);
  }
}

/* 手机筛选栏一行要放两个控件，给选中的文字留出空间。 */
@media (max-width: 380px) {
  .app-select:not(.is-icon) .select-trigger {
    gap: var(--space-1);
    padding-inline: var(--space-2);
  }
}

/* ============ 展开动画 ============ */
.select-options-enter-active,
.select-options-leave-active {
  transition:
    opacity 150ms ease-in-out,
    transform 150ms ease-in-out;
  transform-origin: top;
}

.select-options-enter-from,
.select-options-leave-to {
  opacity: 0;
  transform: translateY(-5px) scale(0.98);
}

@media (prefers-reduced-motion: reduce) {

  .select-trigger,
  .select-trigger i,
  .select-options-enter-active,
  .select-options-leave-active,
  .is-spinning {
    transition-duration: 0.01ms !important;
    animation-duration: 0.01ms !important;
  }
}
</style>
