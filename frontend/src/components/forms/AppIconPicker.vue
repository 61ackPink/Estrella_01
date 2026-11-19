<script setup lang="ts">
// 全项目共用的 Bootstrap 图标选择器，负责搜索、预览和选择图标

import { computed, nextTick, ref, watch } from 'vue'
import bootstrapIcons from 'bootstrap-icons/font/bootstrap-icons.json'

import AppIconButton from '@/components/actions/AppIconButton.vue'
import AppModal from '@/components/overlays/AppModal.vue'

const props = defineProps<{
  modelValue: string
}>()

const emit = defineEmits<{
  'update:modelValue': [value: string]
}>()

const isOpen = ref(false)
const keyword = ref('')
const visibleCount = ref(96)
const searchInput = ref<HTMLInputElement | null>(null)
const iconGrid = ref<HTMLElement | null>(null)
const iconButtons = ref<HTMLButtonElement[]>([])
const iconNames = Object.keys(bootstrapIcons).sort((first, second) => first.localeCompare(second))

const filteredIcons = computed(() => {
  const value = keyword.value.trim().toLowerCase()
  if (!value) return iconNames
  return iconNames.filter((name) => name.includes(value))
})
const visibleIcons = computed(() => filteredIcons.value.slice(0, visibleCount.value))

watch(keyword, async () => {
  visibleCount.value = 96
  iconButtons.value = []
  await nextTick()
  iconGrid.value?.scrollTo({ top: 0 })
})

watch(isOpen, async (open) => {
  if (!open) return

  keyword.value = ''
  visibleCount.value = 96
  iconButtons.value = []

  // 等公共弹窗完成初始聚焦后，再把焦点放到搜索框。
  await nextTick()
  await nextTick()
  iconGrid.value?.scrollTo({ top: 0 })
  searchInput.value?.focus()
})

function selectIcon(iconName: string) {
  emit('update:modelValue', iconName)
  isOpen.value = false
}

function clearIcon() {
  emit('update:modelValue', '')
  isOpen.value = false
}

function handleIconScroll(event: Event) {
  const element = event.currentTarget as HTMLElement
  const isNearBottom = element.scrollHeight - element.scrollTop - element.clientHeight < 80
  if (isNearBottom && visibleCount.value < filteredIcons.value.length) {
    visibleCount.value = Math.min(visibleCount.value + 96, filteredIcons.value.length)
  }
}

// ============ 使用方向键浏览图标 ============
async function handleIconKeydown(event: KeyboardEvent, index: number) {
  const columns = window.innerWidth <= 620 ? 3 : 6
  let nextIndex = index

  if (event.key === 'ArrowRight') nextIndex += 1
  else if (event.key === 'ArrowLeft') nextIndex -= 1
  else if (event.key === 'ArrowDown') nextIndex += columns
  else if (event.key === 'ArrowUp') nextIndex -= columns
  else if (event.key === 'Home') nextIndex = 0
  else if (event.key === 'End') nextIndex = visibleIcons.value.length - 1
  else return

  event.preventDefault()

  if (
    nextIndex >= visibleIcons.value.length &&
    visibleCount.value < filteredIcons.value.length
  ) {
    visibleCount.value = Math.min(
      visibleCount.value + 96,
      filteredIcons.value.length,
    )
    await nextTick()
  }

  const safeIndex = Math.min(
    Math.max(nextIndex, 0),
    visibleIcons.value.length - 1,
  )
  iconButtons.value[safeIndex]?.focus()
}
</script>

<template>
  <div class="icon-picker">
    <!-- ============ 当前选择 ============ -->
    <button class="icon-picker-trigger" type="button" aria-haspopup="dialog" :aria-expanded="isOpen"
      @click="isOpen = true">
      <span><i :class="props.modelValue ? `bi bi-${props.modelValue}` : 'bi bi-grid'" aria-hidden="true"></i></span>
      <strong>{{ props.modelValue || '选择 Bootstrap 图标' }}</strong>
      <i class="bi bi-chevron-down" aria-hidden="true"></i>
    </button>

    <!-- ============ 图标搜索和列表 ============ -->
    <AppModal v-model="isOpen" title="选择图标" size="large">
      <div class="icon-picker-panel">
        <label class="icon-search">
          <i class="bi bi-search" aria-hidden="true"></i>
          <input ref="searchInput" v-model="keyword" type="search" aria-label="搜索图标"
            placeholder="搜索图标名称，例如 person、apple、shield" />
          <!-- 固定保留清空区域，搜索前后输入框宽度保持一致。 -->
          <span class="icon-search-clear-slot">
            <AppIconButton v-if="keyword" label="清空图标搜索" size="small" @click="keyword = ''">
              <i class="bi bi-x-lg" aria-hidden="true"></i>
            </AppIconButton>
          </span>
        </label>

        <div class="icon-result-text">找到 {{ filteredIcons.length }} 个图标，点击图标即可选择</div>
        <div v-if="visibleIcons.length" ref="iconGrid" class="icon-grid" @scroll.passive="handleIconScroll">
          <button v-for="(iconName, index) in visibleIcons" :key="iconName"
            :ref="(element) => { if (element) iconButtons[index] = element as HTMLButtonElement }" type="button"
            :class="{ 'is-selected': iconName === props.modelValue }" :title="iconName"
            :tabindex="iconName === props.modelValue || (index === 0 && !visibleIcons.includes(props.modelValue)) ? 0 : -1"
            @click="selectIcon(iconName)" @keydown="handleIconKeydown($event, index)">
            <i :class="`bi bi-${iconName}`" aria-hidden="true"></i><span>{{ iconName }}</span>
          </button>
          <div v-if="visibleIcons.length < filteredIcons.length" class="auto-load-hint"><i
              class="bi bi-arrow-down"></i>继续向下滚动加载更多</div>
        </div>
        <div v-else class="icon-empty"><i class="bi bi-search"></i><strong>没有找到对应图标</strong><span>换一个关键词试试。</span></div>
      </div>
      <template #footer>
        <button class="clear-button" type="button" :disabled="!props.modelValue" @click="clearIcon">清除图标</button>
        <button class="close-button" type="button" @click="isOpen = false">关闭</button>
      </template>
    </AppModal>
  </div>
</template>

<style scoped>
.icon-picker {
  width: 100%
}

.icon-picker-trigger {
  display: grid;
  width: 100%;
  min-height: var(--control-height-large);
  grid-template-columns: 30px minmax(0, 1fr) auto;
  align-items: center;
  gap: var(--space-2);
  padding: var(--space-1) var(--space-3);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  outline: 0;
  color: var(--color-text);
  background: var(--color-surface-muted);
  cursor: pointer;
  text-align: left;
  transition: border-color 180ms ease, background-color 180ms ease, box-shadow 180ms ease
}

.icon-picker-trigger:hover,
.icon-picker-trigger:focus-visible {
  border-color: var(--color-hover-border);
  background: var(--color-surface);
  box-shadow: var(--shadow-focus)
}

.icon-picker-trigger>span {
  display: grid;
  width: 30px;
  height: 30px;
  border-radius: var(--radius-small);
  color: var(--color-primary);
  background: var(--color-primary-soft);
  font-size: 15px;
  place-items: center
}

.icon-picker-trigger>strong {
  overflow: hidden;
  font-size: var(--font-size-body);
  font-weight: 500;
  text-overflow: ellipsis;
  white-space: nowrap
}

.icon-picker-trigger>i {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption)
}

.icon-picker-panel {
  display: flex;
  height: min(500px, calc(100dvh - 250px));
  min-height: 360px;
  font-family: var(--font-family-base);
  flex-direction: column
}

.icon-search {
  display: flex;
  min-height: var(--control-height-large);
  flex: 0 0 auto;
  align-items: center;
  gap: var(--space-2);
  padding: 0 var(--control-padding-inline);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  background: var(--color-surface-muted);
  transition: border-color 180ms ease-in-out, background-color 180ms ease-in-out, box-shadow 180ms ease-in-out
}

.icon-search:focus-within {
  border-color: var(--color-hover-border);
  background: var(--color-surface);
  box-shadow: var(--shadow-focus)
}

.icon-search>i {
  color: var(--color-text-muted)
}

.icon-search input {
  min-width: 0;
  flex: 1;
  appearance: none;
  border: 0;
  outline: 0;
  box-shadow: none;
  color: var(--color-heading);
  background: transparent;
  font: var(--font-size-body) var(--font-family-base)
}

.icon-search input:focus,
.icon-search input:focus-visible {
  outline: 0;
  box-shadow: none
}

.icon-search input::-webkit-search-cancel-button {
  display: none
}

.icon-search-clear-slot {
  display: grid;
  width: var(--control-height-small);
  height: var(--control-height-small);
  flex: 0 0 var(--control-height-small);
  place-items: center;
}

.icon-result-text {
  margin: var(--space-3) 0;
  color: var(--color-text-muted);
  font-size: var(--font-size-sm)
}

.icon-grid {
  display: grid;
  min-height: 0;
  flex: 1;
  grid-template-columns: repeat(6, minmax(0, 1fr));
  align-content: start;
  gap: var(--space-2);
  padding: var(--space-1);
  overflow-y: auto
}

.icon-grid>button {
  display: flex;
  height: 82px;
  min-width: 0;
  align-items: center;
  justify-content: center;
  gap: var(--space-2);
  padding: var(--space-2);
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-control);
  color: var(--color-text);
  background: var(--color-surface-muted);
  cursor: pointer;
  flex-direction: column
}

.icon-grid>button:hover {
  border-color: var(--color-hover-border);
  color: var(--color-primary);
  background: var(--color-hover-background)
}

.icon-grid>button.is-selected {
  border-color: var(--color-hover-border);
  color: var(--color-primary);
  background: var(--color-primary-soft)
}

.icon-grid i {
  font-size: 20px
}

.icon-grid span {
  width: 100%;
  overflow: hidden;
  font-size: var(--font-size-sm);
  text-align: center;
  text-overflow: ellipsis;
  white-space: nowrap
}

.auto-load-hint {
  display: flex;
  min-height: var(--control-height-small);
  grid-column: 1/-1;
  align-items: center;
  justify-content: center;
  gap: var(--space-2);
  color: var(--color-primary);
  font-size: var(--font-size-sm);
  font-weight: 600
}

.auto-load-hint i {
  font-size: 12px
}

.icon-empty {
  display: flex;
  min-height: 0;
  flex: 1;
  align-items: center;
  justify-content: center;
  gap: 6px;
  color: var(--color-text-muted);
  flex-direction: column
}

.icon-empty>i {
  color: var(--color-primary);
  font-size: 28px
}

.icon-empty strong {
  color: var(--color-heading);
  font-size: var(--font-size-base)
}

.icon-empty span {
  font-size: var(--font-size-sm)
}

.clear-button,
.close-button {
  display: inline-flex;
  min-height: var(--control-height-default);
  align-items: center;
  justify-content: center;
  padding: 0 var(--control-padding-inline);
  border: 1px solid transparent;
  border-radius: var(--radius-control);
  cursor: pointer;
  font: 600 var(--font-size-body) var(--font-family-base);
  transition: var(--transition-hover)
}

.clear-button {
  color: var(--color-status-danger);
  background: var(--color-status-danger-background)
}

.clear-button:disabled {
  cursor: not-allowed;
  opacity: .45
}

.close-button {
  color: var(--color-text);
  background: var(--color-divider)
}

.clear-button:hover:not(:disabled),
.close-button:hover:not(:disabled) {
  border-color: var(--color-hover-border);
  box-shadow: var(--shadow-card-hover)
}

.clear-button:focus-visible,
.close-button:focus-visible {
  outline: none;
  box-shadow: var(--shadow-focus)
}

@media(max-width:620px) {
  .icon-picker-panel {
    height: min(440px, calc(100dvh - 180px));
    min-height: 0
  }

  .icon-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr))
  }

  .icon-grid>button {
    height: 76px
  }

  .clear-button,
  .close-button {
    min-height: var(--control-height-large)
  }
}
</style>
