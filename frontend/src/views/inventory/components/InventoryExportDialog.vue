<script setup lang="ts">
// 这个弹窗负责：选择库存导出范围和列，不发起业务请求。

import { computed, ref, watch } from 'vue'

import AppButton from '@/components/actions/AppButton.vue'
import AppSelectionIndicator from '@/components/data-display/AppSelectionIndicator.vue'
import AppTabs from '@/components/navigation/AppTabs.vue'
import AppModal from '@/components/overlays/AppModal.vue'

export interface InventoryExportFieldOption {
  value: string
  label: string
}

const props = withDefaults(
  defineProps<{
    modelValue: boolean
    title?: string
    fields: InventoryExportFieldOption[]
    defaultFields: string[]
    selectedCount?: number
    loading?: boolean
  }>(),
  {
    title: '导出库存 Excel',
    selectedCount: 0,
    loading: false,
  },
)

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  submit: [payload: { scope: 'all' | 'selected'; fields: string[] }]
}>()

const scope = ref<'all' | 'selected'>('all')
const selectedFields = ref<string[]>([])

const scopeOptions = computed(() => [
  { label: '当前筛选结果', value: 'all' },
  { label: `已选记录（${props.selectedCount}）`, value: 'selected' },
])

watch(
  () => props.modelValue,
  (open) => {
    if (!open) return
    scope.value = props.selectedCount ? 'selected' : 'all'
    selectedFields.value = [...props.defaultFields]
  },
)

function toggleField(value: string) {
  selectedFields.value = selectedFields.value.includes(value)
    ? selectedFields.value.filter((item) => item !== value)
    : [...selectedFields.value, value]
}

function submit() {
  if (!selectedFields.value.length || (scope.value === 'selected' && !props.selectedCount)) return
  emit('submit', { scope: scope.value, fields: selectedFields.value })
}
</script>

<template>
  <AppModal
    :model-value="modelValue"
    :title="title"
    size="large"
    :close-disabled="loading"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <div class="export-dialog-body">
      <section class="export-section">
        <h3>导出范围</h3>
        <AppTabs v-model="scope" :options="scopeOptions" aria-label="选择库存导出范围" />
        <p v-if="scope === 'selected' && !selectedCount" class="field-hint">
          请先在列表中选择至少一条记录。
        </p>
      </section>

      <section class="export-section">
        <div class="section-heading">
          <h3>导出列</h3>
          <span>已选 {{ selectedFields.length }} 列</span>
        </div>
        <div class="field-grid">
          <button
            v-for="field in fields"
            :key="field.value"
            type="button"
            class="field-option"
            :class="{ 'is-selected': selectedFields.includes(field.value) }"
            :aria-pressed="selectedFields.includes(field.value)"
            @click="toggleField(field.value)"
          >
            <span>{{ field.label }}</span>
            <AppSelectionIndicator :selected="selectedFields.includes(field.value)" />
          </button>
        </div>
      </section>
    </div>

    <template #footer>
      <AppButton variant="secondary" :disabled="loading" @click="emit('update:modelValue', false)"
        >取消</AppButton
      >
      <AppButton
        :loading="loading"
        :disabled="!selectedFields.length || (scope === 'selected' && !selectedCount)"
        @click="submit"
      >
        <template #icon><i class="bi bi-download" aria-hidden="true"></i></template>
        下载 Excel
      </AppButton>
    </template>
  </AppModal>
</template>

<style scoped>
.export-dialog-body,
.export-section {
  display: grid;
  gap: var(--space-3);
}

.export-dialog-body {
  min-height: 360px;
  align-content: start;
  gap: var(--space-5);
}

.export-section h3,
.field-hint {
  margin: 0;
}

.export-section h3 {
  color: var(--color-heading);
  font-size: var(--font-size-body);
}

.section-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

.field-grid {
  display: grid;
  gap: var(--space-2);
  grid-template-columns: repeat(3, minmax(0, 1fr));
}

.field-option {
  display: flex;
  min-height: var(--control-height-large);
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
  padding: var(--space-2) var(--space-3);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  color: var(--color-text);
  background: var(--color-surface);
  cursor: pointer;
}

.field-option:hover,
.field-option:focus-visible,
.field-option.is-selected {
  border-color: var(--color-hover-border);
  background: var(--color-hover-background);
  outline: none;
}

.field-hint {
  color: var(--color-warning);
  font-size: var(--font-size-secondary);
}

@media (max-width: 640px) {
  .field-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .export-dialog-body {
    min-height: 300px;
  }
}
</style>
