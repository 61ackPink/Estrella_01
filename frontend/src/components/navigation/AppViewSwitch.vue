<script setup lang="ts">
// 管理页公共视图切换：统一卡片/列表互斥状态、图标按钮和无障碍语义

import AppIconButton from '@/components/actions/AppIconButton.vue'

export type AppViewMode = 'grid' | 'list'

withDefaults(defineProps<{
  modelValue: AppViewMode
  ariaLabel?: string
  gridLabel?: string
  listLabel?: string
  disabled?: boolean
}>(), {
  ariaLabel: '列表显示方式',
  gridLabel: '卡片视图',
  listLabel: '列表视图',
  disabled: false,
})

const emit = defineEmits<{
  'update:modelValue': [value: AppViewMode]
}>()
</script>

<template>
  <div class="app-view-switch" role="group" :aria-label="ariaLabel">
    <AppIconButton
      :label="gridLabel"
      :active="modelValue === 'grid'"
      :disabled="disabled"
      :aria-pressed="modelValue === 'grid'"
      @click="emit('update:modelValue', 'grid')"
    >
      <i class="bi bi-grid" aria-hidden="true"></i>
    </AppIconButton>
    <AppIconButton
      :label="listLabel"
      :active="modelValue === 'list'"
      :disabled="disabled"
      :aria-pressed="modelValue === 'list'"
      @click="emit('update:modelValue', 'list')"
    >
      <i class="bi bi-list-ul" aria-hidden="true"></i>
    </AppIconButton>
  </div>
</template>

<style scoped>
.app-view-switch {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: var(--space-2);
}
</style>
