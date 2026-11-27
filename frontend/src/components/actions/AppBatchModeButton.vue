<script setup lang="ts">
// 全项目共用的批量管理模式入口，统一进入与退出时的尺寸和文字变化

import AppButton from '@/components/actions/AppButton.vue'

withDefaults(defineProps<{
  active: boolean
  disabled?: boolean
  enterLabel?: string
  exitLabel?: string
}>(), {
  disabled: false,
  enterLabel: '批量管理',
  exitLabel: '退出批量管理',
})

const emit = defineEmits<{
  click: []
}>()
</script>

<template>
  <AppButton class="app-batch-mode-button" :class="{ 'is-selection-mode': active }" variant="secondary"
    :disabled="disabled" :aria-pressed="active" @click="emit('click')">
    <template #icon>
      <i :class="active ? 'bi bi-x-lg' : 'bi bi-check2-square'" aria-hidden="true"></i>
    </template>
    {{ active ? exitLabel : enterLabel }}
  </AppButton>
</template>

<style scoped>
.app-batch-mode-button {
  width: 112px;
  flex: 0 0 auto;
  white-space: nowrap;
  transition: width 180ms ease, color 180ms ease, border-color 180ms ease,
    background-color 180ms ease, box-shadow 180ms ease, transform 180ms ease;
}

.app-batch-mode-button.is-selection-mode {
  width: 140px;
}

@media (max-width: 820px) {
  .app-batch-mode-button,
  .app-batch-mode-button.is-selection-mode {
    width: 100%;
  }
}
</style>
