<script setup lang="ts">
// 全项目共用的可搜索多选框：在同一控件内完成远程搜索、选择、移除和拖动排序。

import {
  computed,
  nextTick,
  onMounted,
  onUnmounted,
  ref,
  watch,
} from 'vue'
import type { CSSProperties } from 'vue'

import AppIconButton from '@/components/actions/AppIconButton.vue'
import AppStatusBadge from '@/components/data-display/AppStatusBadge.vue'

export interface MultiSelectOption {
  label: string
  value: string
  disabled?: boolean
  unavailable?: boolean
}

const props = withDefaults(defineProps<{
  modelValue: MultiSelectOption[]
  options: MultiSelectOption[]
  controlId?: string
  placeholder?: string
  ariaLabel?: string
  ariaDescribedby?: string
  ariaInvalid?: boolean
  disabled?: boolean
  sortable?: boolean
  clearable?: boolean
  allowCreate?: boolean
  creating?: boolean
  createText?: string
  searchValue?: string
  loading?: boolean
  loaded?: boolean
  hasMore?: boolean
  emptyText?: string
  loadingText?: string
}>(), {
  placeholder: '搜索并选择',
  ariaLabel: '搜索并选择',
  disabled: false,
  sortable: false,
  clearable: true,
  allowCreate: false,
  creating: false,
  createText: '创建',
  searchValue: '',
  loading: false,
  loaded: true,
  hasMore: false,
  emptyText: '没有匹配选项',
  loadingText: '正在加载选项',
})

const emit = defineEmits<{
  'update:modelValue': [value: MultiSelectOption[]]
  'update:searchValue': [value: string]
  open: []
  search: [value: string]
  create: [value: string]
  clear: []
  'load-more': []
}>()

const root = ref<HTMLElement | null>(null)
const input = ref<HTMLInputElement | null>(null)
const menu = ref<HTMLElement | null>(null)
const isOpen = ref(false)
const activeIndex = ref(-1)
const showLoading = ref(false)
const draggedIndex = ref<number | null>(null)
const targetIndex = ref<number | null>(null)
const opensUpward = ref(false)
const menuStyle = ref<CSSProperties>({})
let loadMoreRequested = false
let activePointerId: number | null = null
let loadingDelayTimer: ReturnType<typeof setTimeout> | null = null

const selectedIds = computed(() => new Set(props.modelValue.map((item) => item.value)))
const availableOptions = computed(() => props.options.filter((item) => !selectedIds.value.has(item.value)))
const normalizedSearchValue = computed(() => props.searchValue.trim())
const exactSearchOption = computed(() => props.options.find(
  (item) => item.label.trim().toLocaleLowerCase() === normalizedSearchValue.value.toLocaleLowerCase(),
))
const canCreateSearchValue = computed(() => (
  props.allowCreate
  && Boolean(normalizedSearchValue.value)
  && !exactSearchOption.value
))

function updateMenuPosition() {
  if (!isOpen.value || !root.value) return

  const trigger = root.value.getBoundingClientRect()
  const renderedMenu = menu.value?.getBoundingClientRect()
  const menuWidth = Math.max(trigger.width, 240)
  const menuHeight = renderedMenu?.height || 280
  const spaceBelow = window.innerHeight - trigger.bottom - 12
  const spaceAbove = trigger.top - 12
  opensUpward.value = spaceBelow < menuHeight && spaceAbove > spaceBelow

  menuStyle.value = {
    top: `${opensUpward.value ? Math.max(8, trigger.top - menuHeight - 7) : trigger.bottom + 7}px`,
    left: `${Math.min(Math.max(trigger.left, 8), window.innerWidth - menuWidth - 8)}px`,
    width: `${menuWidth}px`,
  }
}

function openSelect() {
  if (props.disabled) return
  if (!isOpen.value) {
    isOpen.value = true
    activeIndex.value = availableOptions.value.length ? 0 : -1
    emit('open')
  }
  nextTick(() => {
    updateMenuPosition()
    input.value?.focus()
  })
}

function closeSelect() {
  isOpen.value = false
  activeIndex.value = -1
}

function handleSearch(event: Event) {
  const value = (event.target as HTMLInputElement).value
  activeIndex.value = 0
  loadMoreRequested = false
  emit('update:searchValue', value)
  emit('search', value)
  openSelect()
}

function selectOption(option: MultiSelectOption) {
  if (props.disabled || option.disabled || option.unavailable) return
  emit('update:modelValue', [...props.modelValue, option])
  emit('update:searchValue', '')
  emit('search', '')
  activeIndex.value = 0
  nextTick(() => {
    updateMenuPosition()
    input.value?.focus()
  })
}

function removeOption(index: number) {
  if (props.disabled) return
  emit('update:modelValue', props.modelValue.filter((_, itemIndex) => itemIndex !== index))
  nextTick(() => input.value?.focus())
}

function clearAll() {
  if (props.disabled || props.creating || !props.modelValue.length) return
  emit('update:modelValue', [])
  emit('clear')
  nextTick(() => input.value?.focus())
}

function createSearchValue() {
  if (!canCreateSearchValue.value || props.creating) return
  emit('create', normalizedSearchValue.value)
}

function reorderOption(fromIndex: number, toIndex: number) {
  if (!props.sortable || props.disabled || fromIndex === toIndex) return
  if (toIndex < 0 || toIndex >= props.modelValue.length) return

  const nextValue = [...props.modelValue]
  const [moved] = nextValue.splice(fromIndex, 1)
  if (!moved) return
  nextValue.splice(toIndex, 0, moved)
  emit('update:modelValue', nextValue)
}

function handleSelectedKeydown(event: KeyboardEvent, index: number) {
  if (props.sortable && event.key === 'ArrowLeft') {
    event.preventDefault()
    reorderOption(index, index - 1)
  } else if (props.sortable && event.key === 'ArrowRight') {
    event.preventDefault()
    reorderOption(index, index + 1)
  } else if (props.sortable && event.key === 'Home') {
    event.preventDefault()
    reorderOption(index, 0)
  } else if (props.sortable && event.key === 'End') {
    event.preventDefault()
    reorderOption(index, props.modelValue.length - 1)
  } else if (event.key === 'Delete' || event.key === 'Backspace') {
    event.preventDefault()
    removeOption(index)
  }
}

function handleInputKeydown(event: KeyboardEvent) {
  if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
    event.preventDefault()
    openSelect()
    if (!availableOptions.value.length) return
    const direction = event.key === 'ArrowDown' ? 1 : -1
    activeIndex.value = (activeIndex.value + direction + availableOptions.value.length) % availableOptions.value.length
  } else if (event.key === 'Enter' && isOpen.value && normalizedSearchValue.value) {
    event.preventDefault()
    if (canCreateSearchValue.value) {
      createSearchValue()
    } else if (exactSearchOption.value && !selectedIds.value.has(exactSearchOption.value.value)) {
      selectOption(exactSearchOption.value)
    } else if (exactSearchOption.value) {
      emit('update:searchValue', '')
      emit('search', '')
    }
  } else if (event.key === 'Enter' && isOpen.value && activeIndex.value >= 0) {
    event.preventDefault()
    const option = availableOptions.value[activeIndex.value]
    if (option) selectOption(option)
  } else if (event.key === 'Escape' && isOpen.value) {
    event.preventDefault()
    event.stopPropagation()
    closeSelect()
  } else if (event.key === 'Backspace' && !props.searchValue && props.modelValue.length) {
    removeOption(props.modelValue.length - 1)
  }
}

function updatePointerTarget(event: PointerEvent) {
  const target = document.elementsFromPoint(event.clientX, event.clientY)
    .map((element) => element.closest<HTMLElement>('[data-multi-select-index]'))
    .find((element): element is HTMLElement => Boolean(element))
  const nextIndex = Number(target?.dataset.multiSelectIndex)
  if (Number.isInteger(nextIndex) && nextIndex >= 0 && nextIndex < props.modelValue.length) {
    targetIndex.value = nextIndex
  }
}

function startPointerSort(event: PointerEvent, index: number) {
  if (!props.sortable || props.disabled) return
  if (event.pointerType === 'mouse' && event.button !== 0) return
  if (event.target instanceof Element && event.target.closest('button, input, a')) return

  event.preventDefault()
  activePointerId = event.pointerId
  draggedIndex.value = index
  targetIndex.value = index
  if (event.currentTarget instanceof HTMLElement) {
    event.currentTarget.setPointerCapture?.(event.pointerId)
  }
}

function movePointerSort(event: PointerEvent) {
  if (activePointerId !== event.pointerId || draggedIndex.value === null) return
  event.preventDefault()
  updatePointerTarget(event)
}

function finishPointerSort(event: PointerEvent, shouldCommit = true) {
  if (activePointerId !== event.pointerId || draggedIndex.value === null) return
  const fromIndex = draggedIndex.value
  const toIndex = targetIndex.value ?? fromIndex
  activePointerId = null
  draggedIndex.value = null
  targetIndex.value = null
  if (shouldCommit) reorderOption(fromIndex, toIndex)
}

function handleOptionsScroll(event: Event) {
  if (!props.hasMore || props.loading || loadMoreRequested) return
  const viewport = event.currentTarget as HTMLElement
  if (viewport.scrollHeight - viewport.scrollTop - viewport.clientHeight > 32) return
  loadMoreRequested = true
  emit('load-more')
}

function handleOutsideClick(event: MouseEvent) {
  const target = event.target as Node
  if (!root.value?.contains(target) && !menu.value?.contains(target)) closeSelect()
}

function isControlVisible() {
  const currentRoot = root.value
  if (!currentRoot) return false

  const controlBounds = currentRoot.getBoundingClientRect()
  if (
    controlBounds.bottom <= 0
    || controlBounds.top >= window.innerHeight
    || controlBounds.right <= 0
    || controlBounds.left >= window.innerWidth
  ) return false

  // 弹窗正文有独立滚动区；控件进入头部或底部操作栏背后时也视为不可见。
  const scrollRegion = currentRoot.closest<HTMLElement>('.modal-body')
  if (!scrollRegion) return true
  const regionBounds = scrollRegion.getBoundingClientRect()
  return controlBounds.bottom > regionBounds.top && controlBounds.top < regionBounds.bottom
}

function handleViewportChange(event?: Event) {
  if (!isOpen.value) return

  // 下拉选项自身滚动时保持开启，只处理页面或弹窗正文的滚动。
  const target = event?.target
  if (target instanceof Node && menu.value?.contains(target)) return

  if (!isControlVisible()) {
    closeSelect()
    return
  }
  updateMenuPosition()
}

watch([() => props.loading, () => props.loaded], ([loading, loaded], previousValues) => {
  const previousLoading = previousValues?.[0] ?? false
  if (loadingDelayTimer) clearTimeout(loadingDelayTimer)
  loadingDelayTimer = null

  if (!loading) {
    showLoading.value = false
    if (previousLoading) loadMoreRequested = false
    return
  }

  // 首次加载立即反馈；已有数据后的快速搜索延迟展示加载态，避免短请求造成闪烁。
  if (!loaded) {
    showLoading.value = true
    return
  }

  loadingDelayTimer = setTimeout(() => {
    showLoading.value = true
  }, 180)
}, { immediate: true })

watch([() => availableOptions.value.length, () => props.loading], () => {
  if (activeIndex.value >= availableOptions.value.length) activeIndex.value = availableOptions.value.length - 1
  if (isOpen.value) nextTick(updateMenuPosition)
})

onMounted(() => {
  document.addEventListener('mousedown', handleOutsideClick)
  document.addEventListener('scroll', handleViewportChange, true)
  window.addEventListener('resize', handleViewportChange)
})

onUnmounted(() => {
  if (loadingDelayTimer) clearTimeout(loadingDelayTimer)
  document.removeEventListener('mousedown', handleOutsideClick)
  document.removeEventListener('scroll', handleViewportChange, true)
  window.removeEventListener('resize', handleViewportChange)
})
</script>

<template>
  <div ref="root" class="app-multi-select" :class="{ 'is-open': isOpen, 'is-disabled': disabled, 'is-invalid': ariaInvalid }">
    <div
      class="multi-select-control"
      :aria-invalid="ariaInvalid || undefined"
      :aria-describedby="ariaDescribedby"
      @click="openSelect"
    >
      <div
        v-for="(option, index) in modelValue"
        :key="option.value"
        class="selected-item"
        :class="{
          'is-sortable': sortable && !disabled,
          'is-dragging': draggedIndex === index,
          'is-target-before': targetIndex === index && draggedIndex !== null && draggedIndex > index,
          'is-target-after': targetIndex === index && draggedIndex !== null && draggedIndex < index,
        }"
        :data-multi-select-index="index"
        :tabindex="disabled ? -1 : 0"
        :aria-label="`${option.label}，按 Delete 移除${sortable ? '，按左右方向键、Home 或 End 调整顺序' : ''}`"
        @click.stop
        @keydown="handleSelectedKeydown($event, index)"
        @pointerdown="startPointerSort($event, index)"
        @pointermove="movePointerSort"
        @pointerup="finishPointerSort($event)"
        @pointercancel="finishPointerSort($event, false)"
      >
        <slot name="selected" :option="option" :index="index" :remove="() => removeOption(index)" :sortable="sortable">
          <AppStatusBadge :variant="option.unavailable ? 'neutral' : 'info'" compact>
            <span class="selected-label">{{ option.label }}</span>
            <button type="button" class="remove-button" :aria-label="`移除：${option.label}`" :disabled="disabled" @click.stop="removeOption(index)">
              <i class="bi bi-x-lg" aria-hidden="true"></i>
            </button>
          </AppStatusBadge>
        </slot>
      </div>

      <input
        :id="controlId"
        ref="input"
        class="multi-select-input"
        type="search"
        autocomplete="off"
        :value="searchValue"
        :disabled="disabled"
        :placeholder="modelValue.length ? '' : placeholder"
        :aria-label="ariaLabel"
        role="combobox"
        aria-autocomplete="list"
        aria-haspopup="listbox"
        :aria-expanded="isOpen"
        @focus="openSelect"
        @input="handleSearch"
        @keydown="handleInputKeydown"
      />
      <AppIconButton
        v-if="clearable && modelValue.length"
        class="clear-button"
        label="清除全部已选项"
        size="compact"
        :disabled="disabled || creating"
        @click.stop="clearAll"
      >
        <i class="bi bi-x-lg" aria-hidden="true"></i>
      </AppIconButton>
      <i class="bi bi-chevron-down control-chevron" aria-hidden="true"></i>
    </div>

    <Teleport to="body">
      <Transition name="multi-select-options">
        <div v-if="isOpen" ref="menu" class="multi-select-menu" :class="{ 'opens-upward': opensUpward }" :style="menuStyle">
          <div class="options-viewport" role="listbox" :aria-label="ariaLabel" @scroll="handleOptionsScroll">
            <button v-if="canCreateSearchValue" type="button" class="create-option" :disabled="creating" @mousedown.prevent @click="createSearchValue">
              <i class="bi" :class="creating ? 'bi-arrow-repeat is-spinning' : 'bi-plus-circle'" aria-hidden="true"></i>
              <span>{{ createText }}“{{ normalizedSearchValue }}”</span>
            </button>
            <div v-if="showLoading && !availableOptions.length && !canCreateSearchValue" class="select-state" role="status">
              <i class="bi bi-arrow-repeat is-spinning" aria-hidden="true"></i>
              <span>{{ loadingText }}</span>
            </div>
            <div v-else-if="!availableOptions.length && !canCreateSearchValue" class="select-state">
              <i class="bi bi-inbox" aria-hidden="true"></i>
              <span>{{ emptyText }}</span>
            </div>
            <template v-else>
              <button
              v-for="(option, index) in availableOptions"
              :key="option.value"
              type="button"
              role="option"
              :class="{ 'is-active': activeIndex === index, 'is-unavailable': option.unavailable }"
              :disabled="option.disabled || option.unavailable"
              :aria-selected="false"
              @mousedown.prevent
              @click="selectOption(option)"
            >
              <span>{{ option.label }}</span>
              <i class="bi bi-plus-lg" aria-hidden="true"></i>
              </button>
            </template>
          </div>
          <div v-if="availableOptions.length && (showLoading || hasMore)" class="load-state" role="status">
            <i v-if="showLoading" class="bi bi-arrow-repeat is-spinning" aria-hidden="true"></i>
            <span>{{ showLoading ? '正在加载更多' : '向下滚动加载更多' }}</span>
          </div>
        </div>
      </Transition>
    </Teleport>
  </div>
</template>

<style scoped>
.app-multi-select {
  min-width: 0;
}

.multi-select-control {
  display: flex;
  width: 100%;
  min-height: var(--control-height-default);
  align-items: center;
  flex-wrap: wrap;
  gap: var(--space-1);
  padding: var(--space-1) var(--space-3);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  color: var(--color-text);
  background: var(--color-surface);
  cursor: text;
  transition: border-color 180ms ease-in-out, box-shadow 180ms ease-in-out;
}

.multi-select-control:hover,
.app-multi-select.is-open .multi-select-control {
  border-color: var(--color-hover-border);
}

.app-multi-select.is-open .multi-select-control,
.multi-select-control:focus-within {
  box-shadow: var(--shadow-focus);
}

.app-multi-select.is-invalid .multi-select-control {
  border-color: var(--color-status-danger);
}

.app-multi-select.is-disabled {
  opacity: .55;
}

.selected-item {
  position: relative;
  min-width: 0;
  cursor: default;
  outline: none;
}

.selected-item.is-sortable {
  cursor: grab;
  touch-action: pan-y;
  user-select: none;
}

.selected-item:focus-visible {
  border-radius: var(--radius-round);
  box-shadow: var(--shadow-focus);
}

.selected-item.is-dragging {
  opacity: .45;
  pointer-events: none;
}

.selected-item::before,
.selected-item::after {
  position: absolute;
  z-index: 2;
  top: 2px;
  bottom: 2px;
  width: 2px;
  border-radius: var(--radius-round);
  background: var(--color-primary);
  content: '';
  opacity: 0;
}

.selected-item::before {
  left: -3px;
}

.selected-item::after {
  right: -3px;
}

.selected-item.is-target-before::before,
.selected-item.is-target-after::after {
  opacity: 1;
}

.selected-item :deep(.app-status-badge) {
  max-width: 100%;
  gap: var(--space-1);
}

.selected-label {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.remove-button {
  display: grid;
  width: 18px;
  height: 18px;
  padding: 0;
  border: 0;
  border-radius: var(--radius-round);
  color: inherit;
  background: transparent;
  cursor: pointer;
  font-size: 10px;
  place-items: center;
}

.remove-button:hover:not(:disabled),
.remove-button:focus-visible {
  background: color-mix(in srgb, currentColor 12%, transparent);
  outline: none;
}

.multi-select-input {
  min-width: 96px;
  min-height: calc(var(--control-height-default) - var(--space-2));
  padding: 0;
  border: 0;
  outline: 0;
  color: var(--color-text);
  background: transparent;
  flex: 1 1 120px;
  font: inherit;
}

.multi-select-input:focus,
.multi-select-input:focus-visible {
  box-shadow: none;
}

.multi-select-input::placeholder,
.control-chevron {
  color: var(--color-text-muted);
}

.clear-button {
  margin-left: auto;
}

.clear-button + .control-chevron {
  margin-left: 0;
}

.multi-select-input::-webkit-search-cancel-button {
  display: none;
}

.control-chevron {
  margin-left: auto;
  font-size: 12px;
  pointer-events: none;
  transition: transform 180ms ease-in-out;
}

.is-open .control-chevron {
  transform: rotate(180deg);
}

.multi-select-menu {
  position: fixed;
  z-index: 1100;
  display: grid;
  gap: var(--space-1);
  min-width: 0;
  max-height: min(320px, calc(100dvh - 24px));
  padding: var(--space-2);
  overflow: hidden;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  background: var(--color-surface);
  box-shadow: var(--shadow-dropdown);
}

.options-viewport {
  display: grid;
  min-height: 0;
  max-height: 240px;
  gap: var(--space-1);
  overflow-y: auto;
}

.options-viewport button {
  display: flex;
  min-height: var(--control-height-default);
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  padding: var(--space-2) var(--space-3);
  border: 0;
  border-radius: var(--radius-small);
  color: var(--color-text);
  background: transparent;
  cursor: pointer;
  font: inherit;
  text-align: left;
}

.options-viewport .create-option {
  justify-content: center;
  border: 1px dashed var(--color-primary);
  color: var(--color-primary);
  font-weight: 600;
}

.options-viewport button:hover,
.options-viewport button:focus-visible,
.options-viewport button.is-active {
  outline: none;
  color: var(--color-primary);
  background: var(--color-navigation-hover-background);
}

.options-viewport button.is-unavailable {
  color: var(--color-text-muted);
  cursor: not-allowed;
  opacity: .65;
}

.select-state,
.load-state {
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

.load-state {
  min-height: var(--control-height-small);
  border-top: 1px solid var(--color-divider);
}

.is-spinning {
  animation: multi-select-loading .8s linear infinite;
}

@keyframes multi-select-loading {
  to { transform: rotate(360deg); }
}

.multi-select-options-enter-active,
.multi-select-options-leave-active {
  transition: opacity 150ms ease-in-out, transform 150ms ease-in-out;
  transform-origin: top;
}

.multi-select-options-enter-from,
.multi-select-options-leave-to {
  opacity: 0;
  transform: translateY(-5px) scale(.98);
}

@media (prefers-reduced-motion: reduce) {
  .multi-select-control,
  .control-chevron,
  .multi-select-options-enter-active,
  .multi-select-options-leave-active,
  .is-spinning {
    transition-duration: .01ms !important;
    animation-duration: .01ms !important;
  }
}
</style>
