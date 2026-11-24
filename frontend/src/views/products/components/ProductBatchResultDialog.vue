<script setup lang="ts">
// 这个弹窗负责：展示商品批量操作的成功数量和逐项业务失败结果

import { computed } from 'vue'

import AppButton from '@/components/actions/AppButton.vue'
import AppStatusBadge from '@/components/data-display/AppStatusBadge.vue'
import AppModal from '@/components/overlays/AppModal.vue'
import type { ProductBatchOperationResult } from '@/modules/products/types'

const props = defineProps<{
  modelValue: boolean
  title: string
  result: ProductBatchOperationResult | null
  productLabels: Record<number, string>
  detailLabels?: Record<string, string>
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
}>()

const failedResults = computed(() => (
  props.result?.results.filter((item) => item.result === 'failed') ?? []
))

function getProductLabel(productId: number) {
  return props.productLabels[productId] || `商品 #${productId}`
}

function getMissingFieldLabels(details: Record<string, unknown>) {
  if (!Array.isArray(details.missing_fields)) return []

  return details.missing_fields
    .filter((field): field is string => typeof field === 'string')
    .map((field) => props.detailLabels?.[field] || field)
}
</script>

<template>
  <AppModal :model-value="modelValue" :title="title" size="medium"
    @update:model-value="emit('update:modelValue', $event)">
    <section v-if="result" class="batch-result-content">
      <div class="batch-result-summary" aria-label="批量操作结果统计">
        <div>
          <span>处理数量</span>
          <strong>{{ result.requested_count }}</strong>
        </div>
        <div class="is-success">
          <span>成功</span>
          <strong>{{ result.success_count }}</strong>
        </div>
        <div class="is-failed">
          <span>失败</span>
          <strong>{{ result.failed_count }}</strong>
        </div>
      </div>

      <div v-if="failedResults.length" class="failed-result-section">
        <div class="failed-result-heading">
          <h3>未处理项目</h3>
          <AppStatusBadge variant="warning">可根据原因调整后重试</AppStatusBadge>
        </div>
        <ul class="failed-result-list">
          <li v-for="item in failedResults" :key="item.product_id">
            <strong>{{ getProductLabel(item.product_id) }}</strong>
            <p>{{ item.message }}</p>
            <small v-if="getMissingFieldLabels(item.details).length">
              需要补充：{{ getMissingFieldLabels(item.details).join('、') }}
            </small>
          </li>
        </ul>
      </div>
      <p v-else class="all-success-message">
        <i class="bi bi-check-circle" aria-hidden="true"></i>
        所选商品已全部处理完成。
      </p>
    </section>

    <template #footer>
      <AppButton @click="emit('update:modelValue', false)">关闭</AppButton>
    </template>
  </AppModal>
</template>

<style scoped>
.batch-result-content,
.failed-result-section {
  display: grid;
  gap: var(--space-4);
}

.batch-result-summary {
  display: grid;
  overflow: hidden;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-card);
  background: var(--color-surface-muted);
  grid-template-columns: repeat(3, minmax(0, 1fr));
}

.batch-result-summary > div {
  display: grid;
  min-width: 0;
  gap: var(--space-1);
  padding: var(--space-4);
}

.batch-result-summary > div + div {
  border-left: 1px solid var(--color-divider);
}

.batch-result-summary span {
  color: var(--color-text-muted);
  font-size: var(--font-size-secondary);
}

.batch-result-summary strong {
  color: var(--color-heading);
  font-size: var(--font-size-section-title);
}

.batch-result-summary .is-success strong {
  color: var(--color-success);
}

.batch-result-summary .is-failed strong {
  color: var(--color-danger);
}

.failed-result-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
}

.failed-result-heading h3 {
  margin: 0;
  color: var(--color-heading);
  font-size: var(--font-size-body);
}

.failed-result-list {
  display: grid;
  max-height: min(42dvh, 360px);
  margin: 0;
  padding: 0;
  overflow-y: auto;
  gap: var(--space-2);
  list-style: none;
}

.failed-result-list li {
  padding: var(--space-3);
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-control);
  background: var(--color-surface);
}

.failed-result-list strong,
.failed-result-list p,
.failed-result-list small,
.all-success-message {
  margin: 0;
}

.failed-result-list strong {
  color: var(--color-heading);
}

.failed-result-list p,
.failed-result-list small {
  display: block;
  margin-top: var(--space-1);
  font-size: var(--font-size-secondary);
  line-height: 1.5;
}

.failed-result-list p {
  color: var(--color-text);
}

.failed-result-list small {
  color: var(--color-danger);
}

.all-success-message {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 96px;
  gap: var(--space-2);
  color: var(--color-success);
}

@media (max-width: 640px) {
  .batch-result-summary > div {
    padding: var(--space-3);
  }

  .failed-result-heading {
    align-items: flex-start;
    flex-direction: column;
  }
}
</style>
