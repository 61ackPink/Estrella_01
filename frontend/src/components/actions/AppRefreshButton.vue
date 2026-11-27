<script setup lang="ts">
// 全项目共用的刷新按钮，统一处理禁用状态、加载旋转和无障碍文字

import AppIconButton from './AppIconButton.vue'

withDefaults(defineProps<{
  loading?: boolean
  disabled?: boolean
  label?: string
}>(), {
  loading: false,
  disabled: false,
  label: '刷新数据',
})

defineEmits<{
  refresh: []
}>()
</script>

<template>
  <AppIconButton
    :label="label"
    :disabled="disabled || loading"
    :loading="loading"
    @click="$emit('refresh')"
  >
    <i class="bi bi-arrow-clockwise" aria-hidden="true"></i>
  </AppIconButton>
</template>
