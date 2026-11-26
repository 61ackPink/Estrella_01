<script setup lang="ts">
// 这个弹窗负责：确定商品导出范围、选择普通或敏感字段，并下载后端生成的 Excel。

import { computed, ref, watch } from 'vue'

import { getApiErrorMessage } from '@/api/error'
import AppButton from '@/components/actions/AppButton.vue'
import AppStatusBadge from '@/components/data-display/AppStatusBadge.vue'
import AppTabs from '@/components/navigation/AppTabs.vue'
import AppModal from '@/components/overlays/AppModal.vue'
import { exportProductExcel } from '@/modules/products/api'
import type {
  ProductExcelExportFieldCode,
  ProductExcelExportFilters,
  ProductExcelExportPayload,
  ProductExcelExportScope,
} from '@/modules/products/types'
import { useMessage } from '@/composables/useMessage'

interface ExportField {
  code: ProductExcelExportFieldCode
  label: string
}

interface ExportFieldGroup {
  label: string
  description: string
  sensitive?: boolean
  fields: ExportField[]
}

const props = withDefaults(defineProps<{
  modelValue: boolean
  preferredScope?: ProductExcelExportScope
  selectedProductIds?: number[]
  filteredCount?: number
  filters?: ProductExcelExportFilters
  filterSummary?: string[]
  canViewSensitive?: boolean
}>(), {
  preferredScope: 'filtered',
  selectedProductIds: () => [],
  filteredCount: 0,
  filters: () => ({}),
  filterSummary: () => [],
  canViewSensitive: false,
})

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
}>()

const ordinaryFieldGroups: ExportFieldGroup[] = [
  {
    label: '基础资料',
    description: '商品编号、名称、描述和状态',
    fields: [
      { code: 'id', label: '商品编号' },
      { code: 'sku', label: '内部 SKU' },
      { code: 'name_zh', label: '中文名称' },
      { code: 'name_en', label: '英文名称' },
      { code: 'description_zh', label: '中文描述' },
      { code: 'description_en', label: '英文描述' },
      { code: 'status', label: '状态编码' },
      { code: 'status_label', label: '商品状态' },
    ],
  },
  {
    label: '规格与关系',
    description: '尺寸、分类、标签和图片关系',
    fields: [
      { code: 'length_cm', label: '长度（cm）' },
      { code: 'width_cm', label: '宽度（cm）' },
      { code: 'height_cm', label: '高度（cm）' },
      { code: 'weight_g', label: '重量（g）' },
      { code: 'category_names', label: '分类名称' },
      { code: 'tag_names', label: '标签名称' },
      { code: 'image_asset_ids', label: '图片资源 ID' },
      { code: 'image_urls', label: '图片公开链接' },
    ],
  },
  {
    label: '记录信息',
    description: '创建和最后修改记录',
    fields: [
      { code: 'created_by', label: '创建人' },
      { code: 'updated_by', label: '最后修改人' },
      { code: 'created_at', label: '创建时间' },
      { code: 'updated_at', label: '更新时间' },
    ],
  },
]

const sensitiveFieldGroup: ExportFieldGroup = {
  label: '敏感资料',
  description: '仅拥有商品敏感资料查看权限时可以导出',
  sensitive: true,
  fields: [
    { code: 'purchase_cost', label: '采购成本' },
    { code: 'purchase_currency', label: '采购币种' },
    { code: 'reference_price', label: '参考售价' },
    { code: 'reference_currency', label: '售价币种' },
    { code: 'purchase_url', label: '采购链接' },
    { code: 'contact_phone', label: '联系电话' },
    { code: 'purchase_notes', label: '采购备注' },
  ],
}

const defaultFieldCodes = ordinaryFieldGroups.flatMap((group) => (
  group.fields.map((field) => field.code)
))
const allFieldCodes = [...defaultFieldCodes, ...sensitiveFieldGroup.fields.map((field) => field.code)]

const message = useMessage()
const scope = ref<ProductExcelExportScope>('filtered')
const selectedFieldCodes = ref(new Set<ProductExcelExportFieldCode>(defaultFieldCodes))
const isExporting = ref(false)
const errorMessage = ref('')

const scopeOptions = computed(() => [
  { label: `当前筛选（${props.filteredCount}）`, value: 'filtered' },
  ...(props.selectedProductIds.length
    ? [{ label: `已选商品（${props.selectedProductIds.length}）`, value: 'selected' }]
    : []),
])

const visibleFieldGroups = computed(() => (
  props.canViewSensitive
    ? [...ordinaryFieldGroups, sensitiveFieldGroup]
    : ordinaryFieldGroups
))

const orderedSelectedFields = computed(() => (
  allFieldCodes.filter((code) => selectedFieldCodes.value.has(code))
))

const currentScopeCount = computed(() => (
  scope.value === 'selected' ? props.selectedProductIds.length : props.filteredCount
))

const currentScopeDescription = computed(() => {
  if (scope.value === 'selected') {
    return `仅导出当前手动勾选的 ${props.selectedProductIds.length} 件商品。`
  }

  if (!props.filterSummary.length) {
    return '当前没有筛选条件，将导出全部符合权限范围的商品。'
  }

  return `按当前条件导出：${props.filterSummary.join('；')}`
})

const sensitiveSelectedCount = computed(() => (
  sensitiveFieldGroup.fields.filter((field) => selectedFieldCodes.value.has(field.code)).length
))

const canExport = computed(() => (
  currentScopeCount.value > 0
  && orderedSelectedFields.value.length > 0
  && !isExporting.value
))

function resetDialog() {
  const canUsePreferredScope = props.preferredScope !== 'selected' || props.selectedProductIds.length > 0
  scope.value = canUsePreferredScope ? props.preferredScope : 'filtered'
  selectedFieldCodes.value = new Set(defaultFieldCodes)
  isExporting.value = false
  errorMessage.value = ''
}

function setScope(value: string) {
  scope.value = value as ProductExcelExportScope
  errorMessage.value = ''
}

function toggleField(code: ProductExcelExportFieldCode) {
  const next = new Set(selectedFieldCodes.value)
  if (next.has(code)) next.delete(code)
  else next.add(code)
  selectedFieldCodes.value = next
  errorMessage.value = ''
}

function selectDefaultFields() {
  selectedFieldCodes.value = new Set(defaultFieldCodes)
}

function clearFields() {
  selectedFieldCodes.value = new Set()
}

function saveBlob(blob: Blob, filename: string) {
  const objectUrl = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = objectUrl
  link.download = filename
  link.click()
  URL.revokeObjectURL(objectUrl)
}

async function submitExport() {
  if (!canExport.value) return

  errorMessage.value = ''
  isExporting.value = true

  const payload: ProductExcelExportPayload = {
    scope: scope.value,
    fields: orderedSelectedFields.value,
    ...(scope.value === 'selected'
      ? { product_ids: [...props.selectedProductIds] }
      : { filters: { ...props.filters } }),
  }

  try {
    const result = await exportProductExcel(payload)
    saveBlob(result.blob, result.filename)
    emit('update:modelValue', false)
    message.success(`已导出 ${result.exportedCount ?? currentScopeCount.value} 件商品`)
  } catch (error) {
    errorMessage.value = getApiErrorMessage(error)
  } finally {
    isExporting.value = false
  }
}

watch(
  () => props.modelValue,
  (isOpen) => {
    if (isOpen) resetDialog()
  },
)
</script>

<template>
  <AppModal :model-value="modelValue" title="导出商品 Excel" size="large" :body-scroll="false"
    :close-disabled="isExporting" @update:model-value="emit('update:modelValue', $event)"
    @after-leave="resetDialog">
    <section class="excel-export-dialog">
      <AppTabs v-if="scopeOptions.length > 1" :model-value="scope" :options="scopeOptions"
        aria-label="商品 Excel 导出范围"
        @update:model-value="setScope" />

      <div class="scope-summary">
        <span class="scope-icon"><i class="bi bi-funnel" aria-hidden="true"></i></span>
        <div>
          <strong>{{ scope === 'selected' ? '导出已选商品' : '导出当前筛选结果' }}</strong>
          <p>{{ currentScopeDescription }}</p>
        </div>
        <AppStatusBadge :variant="currentScopeCount ? 'info' : 'warning'" compact>
          {{ currentScopeCount }} 件
        </AppStatusBadge>
      </div>

      <div class="field-heading">
        <div>
          <h3>选择导出字段</h3>
          <p>字段会按照下方顺序写入 Excel，共选择 {{ orderedSelectedFields.length }} 项。</p>
        </div>
        <div class="field-actions">
          <AppButton variant="secondary" @click="selectDefaultFields">恢复默认</AppButton>
          <AppButton variant="secondary" :disabled="!orderedSelectedFields.length"
            @click="clearFields">全部清空</AppButton>
        </div>
      </div>

      <div class="field-stage">
        <section v-for="group in visibleFieldGroups" :key="group.label" class="field-group"
          :class="{ 'is-sensitive': group.sensitive }">
          <div class="group-heading">
            <div>
              <h4>{{ group.label }}</h4>
              <p>{{ group.description }}</p>
            </div>
            <AppStatusBadge v-if="group.sensitive" variant="warning" compact>
              已选 {{ sensitiveSelectedCount }} 项
            </AppStatusBadge>
          </div>
          <div class="field-grid">
            <button v-for="field in group.fields" :key="field.code" type="button" class="field-option"
              :class="{ 'is-selected': selectedFieldCodes.has(field.code) }"
              :aria-pressed="selectedFieldCodes.has(field.code)" @click="toggleField(field.code)">
              <span>{{ field.label }}</span>
              <span class="field-check" aria-hidden="true">
                <i v-if="selectedFieldCodes.has(field.code)" class="bi bi-check-lg"></i>
              </span>
            </button>
          </div>
        </section>

        <div v-if="!canViewSensitive" class="permission-note">
          <i class="bi bi-shield-lock" aria-hidden="true"></i>
          <span>当前账号没有查看商品敏感资料的权限，因此不显示采购成本、采购链接等敏感字段。</span>
        </div>
      </div>

      <p v-if="errorMessage" class="export-error" role="alert">{{ errorMessage }}</p>
    </section>

    <template #footer>
      <AppButton variant="secondary" :disabled="isExporting"
        @click="emit('update:modelValue', false)">取消</AppButton>
      <AppButton :loading="isExporting" loading-text="正在导出" :disabled="!canExport"
        @click="submitExport">导出 Excel</AppButton>
    </template>
  </AppModal>
</template>

<style scoped>
.excel-export-dialog {
  display: flex;
  height: min(66dvh, 640px);
  min-height: 480px;
  gap: var(--space-3);
  flex-direction: column;
}

/* 弹窗高度不足时只压缩字段滚动区，避免范围 Tab 和标题被挤成半截。 */
.excel-export-dialog > :not(.field-stage) {
  flex: 0 0 auto;
}

.scope-summary,
.field-heading,
.group-heading,
.field-option,
.field-actions,
.permission-note {
  display: flex;
  align-items: center;
}

.scope-summary {
  gap: var(--space-3);
  padding: var(--space-2) var(--space-3);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  background: var(--color-surface-muted);
}

.scope-summary > div,
.field-heading > div:first-child,
.group-heading > div:first-child {
  min-width: 0;
  flex: 1;
}

.scope-icon {
  display: grid;
  width: 32px;
  height: 32px;
  flex: 0 0 auto;
  border-radius: var(--radius-control);
  color: var(--color-primary);
  background: var(--color-primary-soft);
  place-items: center;
}

.scope-summary p,
.field-heading p,
.group-heading p {
  margin: var(--space-1) 0 0;
  color: var(--color-text-muted);
  font-size: var(--font-size-secondary);
}

.field-heading,
.group-heading {
  justify-content: space-between;
  gap: var(--space-3);
}

.field-heading {
  z-index: 1;
  padding-bottom: var(--space-2);
  border-bottom: 2px solid color-mix(in srgb, var(--color-primary) 12%, var(--color-divider));
  background: var(--color-surface);
}

.field-heading h3,
.group-heading h4 {
  margin: 0;
  color: var(--color-text-strong);
}

.field-heading h3 {
  font-size: var(--font-size-body);
}

.group-heading h4 {
  font-size: var(--font-size-secondary);
}

.field-actions {
  flex: 0 0 auto;
  gap: var(--space-2);
}

.field-stage {
  min-height: 0;
  padding: var(--space-1) var(--space-2) 0 0;
  overflow-y: auto;
  flex: 1 1 auto;
  scrollbar-gutter: stable;
}

.field-group {
  display: grid;
  gap: var(--space-3);
  padding: var(--space-3) 0 var(--space-4);
  border-bottom: 1px solid var(--color-divider);
}

.field-group:first-child {
  padding-top: 0;
}

.field-group.is-sensitive {
  margin-top: var(--space-3);
  padding: var(--space-3);
  border: 1px solid color-mix(in srgb, var(--color-warning) 28%, var(--color-border));
  border-radius: var(--radius-control);
  background: color-mix(in srgb, var(--color-warning-soft) 58%, var(--color-surface));
}

.field-grid {
  display: grid;
  gap: var(--space-2);
  grid-template-columns: repeat(3, minmax(0, 1fr));
}

.field-option {
  min-width: 0;
  min-height: var(--control-height-default);
  justify-content: space-between;
  gap: var(--space-2);
  padding: 0 var(--space-3);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-small);
  color: var(--color-text);
  background: var(--color-surface);
  cursor: pointer;
  font: inherit;
  text-align: left;
  transition: var(--transition-hover);
}

.field-option:hover,
.field-option.is-selected {
  border-color: var(--color-hover-border);
}

.field-option.is-selected {
  color: var(--color-primary);
  background: var(--color-primary-soft);
}

.field-option:focus-visible {
  outline: 0;
  box-shadow: var(--shadow-focus);
}

.field-check {
  display: grid;
  width: 20px;
  height: 20px;
  flex: 0 0 auto;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-small);
  color: #fff;
  background: var(--color-surface);
  place-items: center;
}

.is-selected .field-check {
  border-color: var(--color-primary);
  background: var(--color-primary);
}

.permission-note {
  gap: var(--space-2);
  margin-top: var(--space-3);
  padding: var(--space-3);
  border-radius: var(--radius-small);
  color: var(--color-text-muted);
  background: var(--color-surface-muted);
  font-size: var(--font-size-secondary);
}

.permission-note i {
  color: var(--color-warning);
}

.export-error {
  margin: 0;
  color: var(--color-danger);
  font-size: var(--font-size-secondary);
}

@media (max-width: 760px) {
  .excel-export-dialog {
    height: min(70dvh, 620px);
    min-height: 0;
    gap: var(--space-2);
  }

  .field-heading {
    align-items: center;
  }

  .field-actions {
    width: auto;
  }

  .field-heading p {
    display: none;
  }

}

@media (max-width: 420px) {
  .scope-summary {
    align-items: flex-start;
    padding: var(--space-2);
  }

  .scope-icon {
    display: none;
  }

  .scope-summary p {
    margin-top: 2px;
    font-size: var(--font-size-caption);
    line-height: 1.35;
  }

  .field-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
