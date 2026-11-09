<script setup lang="ts">
// 全项目共用的 Bootstrap 图标选择器，负责搜索、预览和选择图标

import { computed, ref, watch } from 'vue'
import bootstrapIcons from 'bootstrap-icons/font/bootstrap-icons.json'

import AppModal from '@/components/common/AppModal.vue'

const props = defineProps<{
  modelValue: string
}>()

const emit = defineEmits<{
  'update:modelValue': [value: string]
}>()

const isOpen = ref(false)
const keyword = ref('')
const visibleCount = ref(96)
const iconNames = Object.keys(bootstrapIcons).sort((first, second) => first.localeCompare(second))

const filteredIcons = computed(() => {
  const value = keyword.value.trim().toLowerCase()
  if (!value) return iconNames
  return iconNames.filter((name) => name.includes(value))
})
const visibleIcons = computed(() => filteredIcons.value.slice(0, visibleCount.value))

watch(keyword, () => {
  visibleCount.value = 96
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
</script>

<template>
  <div class="icon-picker">
    <!-- ============ 当前选择 ============ -->
    <button class="icon-picker-trigger" type="button" @click="isOpen = true">
      <span><i :class="modelValue ? `bi bi-${modelValue}` : 'bi bi-grid'"></i></span>
      <strong>{{ modelValue || '选择 Bootstrap 图标' }}</strong>
      <i class="bi bi-chevron-down"></i>
    </button>

    <!-- ============ 图标搜索和列表 ============ -->
    <AppModal v-model="isOpen" title="选择图标" size="large">
      <div class="icon-picker-panel">
        <label class="icon-search">
          <i class="bi bi-search"></i>
          <input v-model="keyword" type="search" placeholder="搜索图标名称，例如 person、apple、shield" />
          <button v-if="keyword" type="button" aria-label="清空搜索" @click="keyword = ''"><i
              class="bi bi-x-lg"></i></button>
        </label>

        <div class="icon-result-text">找到 {{ filteredIcons.length }} 个图标，点击图标即可选择</div>
        <div v-if="visibleIcons.length" class="icon-grid" @scroll.passive="handleIconScroll">
          <button v-for="iconName in visibleIcons" :key="iconName" type="button"
            :class="{ 'is-selected': iconName === modelValue }" :title="iconName" @click="selectIcon(iconName)">
            <i :class="`bi bi-${iconName}`"></i><span>{{ iconName }}</span>
          </button>
          <div v-if="visibleIcons.length < filteredIcons.length" class="auto-load-hint"><i
              class="bi bi-arrow-down"></i>继续向下滚动加载更多</div>
        </div>
        <div v-else class="icon-empty"><i class="bi bi-search"></i><strong>没有找到对应图标</strong><span>换一个关键词试试。</span></div>
      </div>
      <template #footer>
        <button class="clear-button" type="button" :disabled="!modelValue" @click="clearIcon">清除图标</button>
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
  min-height: 44px;
  grid-template-columns: 30px minmax(0, 1fr) auto;
  align-items: center;
  gap: 9px;
  padding: 6px 12px;
  border: 1px solid #dfe4ee;
  border-radius: 11px;
  outline: 0;
  color: var(--color-text);
  background: #fafbfe;
  cursor: pointer;
  text-align: left;
  transition: border-color 180ms ease, background-color 180ms ease, box-shadow 180ms ease
}

.icon-picker-trigger:hover,
.icon-picker-trigger:focus-visible {
  border-color: rgb(99 102 241 / 45%);
  background: #fff;
  box-shadow: 0 0 0 4px rgb(99 102 241 / 10%)
}

.icon-picker-trigger>span {
  display: grid;
  width: 30px;
  height: 30px;
  border-radius: 8px;
  color: var(--color-primary);
  background: #eeeeff;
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
  color: #8a94a6;
  font-size: 11px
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
  min-height: 44px;
  flex: 0 0 auto;
  align-items: center;
  gap: 9px;
  padding: 0 13px;
  border: 1px solid #dfe4ee;
  border-radius: 10px;
  background: #fafbfe
}

.icon-search>i {
  color: #8a94a6
}

.icon-search input {
  min-width: 0;
  flex: 1;
  appearance: none;
  border: 0;
  outline: 0;
  color: var(--color-heading);
  background: transparent;
  font: var(--font-size-base) var(--font-family-base)
}

.icon-search input::-webkit-search-cancel-button {
  display: none
}

.icon-search button {
  display: grid;
  width: 28px;
  height: 28px;
  border: 0;
  border-radius: 8px;
  color: #8a94a6;
  background: transparent;
  place-items: center
}

.icon-result-text {
  margin: 12px 2px;
  color: var(--color-text-muted);
  font-size: var(--font-size-sm)
}

.icon-grid {
  display: grid;
  min-height: 0;
  flex: 1;
  grid-template-columns: repeat(6, minmax(0, 1fr));
  align-content: start;
  gap: 8px;
  padding: 2px;
  overflow-y: auto
}

.icon-grid>button {
  display: flex;
  height: 82px;
  min-width: 0;
  align-items: center;
  justify-content: center;
  gap: 7px;
  padding: 9px 6px;
  border: 1px solid #e8ebf1;
  border-radius: 11px;
  color: #59677b;
  background: #fafbfc;
  cursor: pointer;
  flex-direction: column
}

.icon-grid>button:hover {
  border-color: rgb(99 102 241 / 32%);
  color: var(--color-primary);
  background: #f3f3ff
}

.icon-grid>button.is-selected {
  border-color: rgb(99 102 241 / 38%);
  color: var(--color-primary);
  background: #eeeeff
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
  min-height: 34px;
  grid-column: 1/-1;
  align-items: center;
  justify-content: center;
  gap: 6px;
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
  min-height: 40px;
  align-items: center;
  justify-content: center;
  padding: 0 15px;
  border: 0;
  border-radius: 10px;
  font: 600 var(--font-size-body) var(--font-family-base)
}

.clear-button {
  color: var(--color-status-danger);
  background: var(--color-status-danger-background)
}

.clear-button:disabled {
  opacity: .45
}

.close-button {
  color: #59677b;
  background: #edf0f5
}

@media(max-width:620px) {
  .icon-picker-panel {
    height: 56dvh;
    min-height: 320px
  }

  .icon-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr))
  }

  .icon-grid>button {
    height: 74px
  }
}
</style>
