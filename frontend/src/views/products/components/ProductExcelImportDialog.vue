<script setup lang="ts">
// 这个弹窗负责：下载商品 Excel 模板、校验上传文件，并在用户明确确认后执行原子导入。

import { computed, ref } from 'vue'

import { getApiErrorMessage } from '@/api/error'
import AppButton from '@/components/actions/AppButton.vue'
import AppDataState from '@/components/data-display/AppDataState.vue'
import AppStatusBadge from '@/components/data-display/AppStatusBadge.vue'
import AppTabs from '@/components/navigation/AppTabs.vue'
import AppModal from '@/components/overlays/AppModal.vue'
import { useMessage } from '@/composables/useMessage'
import {
  downloadProductExcelTemplate,
  importProductExcel,
  previewProductExcel,
} from '@/modules/products/api'
import type {
  ProductExcelPreviewRow,
  ProductExcelTemplateType,
} from '@/modules/products/types'

defineProps<{
  modelValue: boolean
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  imported: []
}>()

const message = useMessage()
const fileInput = ref<HTMLInputElement | null>(null)
const templateType = ref<ProductExcelTemplateType>('create')
const selectedFile = ref<File | null>(null)
const preview = ref<Awaited<ReturnType<typeof previewProductExcel>>['data'] | null>(null)
const errorMessage = ref('')
const isDownloading = ref(false)
const isPreviewing = ref(false)
const isImporting = ref(false)
let latestPreviewRequestId = 0

const templateOptions = [
  { label: '新增商品', value: 'create' },
  { label: '更新商品', value: 'update' },
]

const fieldLabels: Record<string, string> = {
  sku: 'SKU',
  name_zh: '中文名称',
  name_en: '英文名称',
  description_zh: '中文描述',
  description_en: '英文描述',
  length_cm: '长度',
  width_cm: '宽度',
  height_cm: '高度',
  weight_g: '重量',
  category_names: '商品分类',
  tag_names: '商品标签',
  image_asset_ids: '商品图片',
  purchase_cost: '采购成本',
  purchase_currency: '采购币种',
  reference_price: '参考售价',
  reference_currency: '售价币种',
  purchase_url: '采购链接',
  contact_phone: '联系电话',
  purchase_notes: '采购备注',
  row: '整行数据',
}

const isBusy = computed(() => isPreviewing.value || isImporting.value)
const canImport = computed(() => Boolean(
  selectedFile.value
  && preview.value?.can_import
  && preview.value.template_type === templateType.value
  && !isBusy.value,
))
const templateLabel = computed(() => templateType.value === 'create' ? '新增' : '更新')
const invalidRows = computed(() => preview.value?.rows.filter((row) => row.result === 'invalid') ?? [])
const visibleRows = computed(() => {
  if (!preview.value) return []
  // 文件有错误时集中展示全部错误行；全部通过时只展示前 100 行摘要，避免千行文件造成弹窗卡顿。
  return invalidRows.value.length
    ? invalidRows.value
    : preview.value.rows.slice(0, 100)
})
const hiddenValidRowCount = computed(() => (
  preview.value && !invalidRows.value.length
    ? Math.max(preview.value.rows.length - visibleRows.value.length, 0)
    : 0
))

function resetFileState() {
  latestPreviewRequestId += 1
  selectedFile.value = null
  preview.value = null
  errorMessage.value = ''
  if (fileInput.value) fileInput.value.value = ''
}

function resetDialog() {
  templateType.value = 'create'
  resetFileState()
  isDownloading.value = false
  isPreviewing.value = false
  isImporting.value = false
}

function setTemplateType(value: string) {
  if (isBusy.value || value === templateType.value) return
  templateType.value = value as ProductExcelTemplateType
  resetFileState()
}

function saveBlob(blob: Blob, filename: string) {
  const objectUrl = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = objectUrl
  anchor.download = filename
  anchor.click()
  URL.revokeObjectURL(objectUrl)
}

async function downloadTemplate() {
  if (isDownloading.value) return
  isDownloading.value = true
  errorMessage.value = ''

  try {
    const result = await downloadProductExcelTemplate(templateType.value)
    saveBlob(result.blob, result.filename)
  } catch (error) {
    errorMessage.value = getApiErrorMessage(error)
  } finally {
    isDownloading.value = false
  }
}

async function loadPreview(file: File) {
  const requestId = ++latestPreviewRequestId
  isPreviewing.value = true
  preview.value = null
  errorMessage.value = ''

  try {
    const result = await previewProductExcel(file)
    if (requestId !== latestPreviewRequestId) return
    if (result.data.template_type !== templateType.value) {
      errorMessage.value = `当前是${templateLabel.value}导入，请上传${templateLabel.value}商品模板。`
      return
    }
    preview.value = result.data
  } catch (error) {
    if (requestId !== latestPreviewRequestId) return
    errorMessage.value = getApiErrorMessage(error)
  } finally {
    if (requestId === latestPreviewRequestId) isPreviewing.value = false
  }
}

function handleFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0] ?? null
  resetFileState()
  if (!file) return

  if (!file.name.toLowerCase().endsWith('.xlsx')) {
    errorMessage.value = '只支持 .xlsx 格式的商品 Excel 文件。'
    return
  }
  if (file.size > 5 * 1024 * 1024) {
    errorMessage.value = '商品 Excel 文件不能超过 5 MB。'
    return
  }

  selectedFile.value = file
  void loadPreview(file)
}

async function submitImport() {
  if (!selectedFile.value || !canImport.value) return
  isImporting.value = true
  errorMessage.value = ''

  try {
    const result = await importProductExcel(templateType.value, selectedFile.value)
    const count = result.data.imported_count ?? result.data.updated_count ?? result.data.results.length
    message.success(`已${templateLabel.value} ${count} 件商品`)
    emit('imported')
    emit('update:modelValue', false)
  } catch (error) {
    errorMessage.value = getApiErrorMessage(error)
  } finally {
    isImporting.value = false
  }
}

function getRowTitle(row: ProductExcelPreviewRow) {
  const sku = typeof row.data.sku === 'string' ? row.data.sku : ''
  const name = typeof row.data.name_zh === 'string' ? row.data.name_zh : ''
  return [sku, name].filter(Boolean).join(' · ') || `Excel 第 ${row.row_number} 行`
}

function getChangedFieldLabels(row: ProductExcelPreviewRow) {
  return (row.changed_fields ?? []).map((field) => fieldLabels[field] || field)
}
</script>

<template>
  <AppModal :model-value="modelValue" title="导入商品 Excel" size="wide" :body-scroll="false"
    :close-disabled="isImporting" @update:model-value="emit('update:modelValue', $event)"
    @after-leave="resetDialog">
    <section class="excel-import-dialog">
      <AppTabs :model-value="templateType" :options="templateOptions" aria-label="商品 Excel 导入方式"
        @update:model-value="setTemplateType" />

      <div class="template-guide">
        <div>
          <strong>{{ templateLabel }}商品模板</strong>
          <p>{{ templateType === 'create'
            ? '整批创建为草稿；填写分类、标签、图片或敏感资料前请先确认对应数据和权限。'
            : '通过 SKU 定位已有商品；空白单元格保留原值，商品原状态不会改变。' }}</p>
        </div>
        <AppButton variant="secondary" :loading="isDownloading" loading-text="正在下载"
          :disabled="isBusy" @click="downloadTemplate">
          <template #icon><i class="bi bi-download" aria-hidden="true"></i></template>
          下载{{ templateLabel }}模板
        </AppButton>
      </div>

      <label class="excel-file-picker" :class="{ 'has-file': selectedFile }" for="product-excel-file">
        <input id="product-excel-file" ref="fileInput" type="file" accept=".xlsx"
          :disabled="isBusy" @change="handleFileChange" />
        <i :class="selectedFile ? 'bi bi-file-earmark-check' : 'bi bi-cloud-arrow-up'" aria-hidden="true"></i>
        <span>
          <strong>{{ selectedFile?.name || `选择${templateLabel}商品 Excel` }}</strong>
          <small>{{ selectedFile ? '重新选择文件会重新执行完整预览校验' : '仅支持 .xlsx，文件最大 5 MB' }}</small>
        </span>
      </label>

      <p v-if="errorMessage" class="excel-error" role="alert">{{ errorMessage }}</p>

      <div class="preview-stage" aria-live="polite">
        <AppDataState v-if="isPreviewing" title="正在校验商品 Excel"
          description="正在检查模板版本、逐行字段、业务关系和权限。" icon="bi bi-arrow-repeat"
          variant="loading" embedded />

        <template v-else-if="preview">
          <div class="preview-summary" aria-label="Excel 预览统计">
            <div><span>数据行</span><strong>{{ preview.total_count }}</strong></div>
            <div class="is-success"><span>可导入</span><strong>{{ preview.valid_count }}</strong></div>
            <div :class="{ 'is-danger': preview.invalid_count }"><span>有错误</span><strong>{{ preview.invalid_count }}</strong></div>
          </div>

          <div class="preview-heading">
            <div>
              <h3>{{ preview.can_import ? '校验通过' : '需要修正 Excel' }}</h3>
              <p>{{ preview.can_import
                ? '确认后后端会重新校验，并以一个事务完成整批处理。'
                : '请按下方错误修改原文件，然后重新选择。' }}</p>
            </div>
            <AppStatusBadge :variant="preview.can_import ? 'success' : 'danger'">
              {{ preview.can_import ? '可以导入' : '禁止导入' }}
            </AppStatusBadge>
          </div>

          <ul class="preview-rows">
            <li v-for="row in visibleRows" :key="row.row_number" :class="`is-${row.result}`">
              <div class="row-index">{{ row.row_number }}</div>
              <div class="row-content">
                <strong>{{ getRowTitle(row) }}</strong>
                <template v-if="row.errors.length">
                  <p v-for="error in row.errors" :key="`${error.field}-${error.code}`">
                    {{ fieldLabels[error.field] || error.field }}：{{ error.message }}
                  </p>
                </template>
                <small v-else-if="getChangedFieldLabels(row).length">
                  将更新：{{ getChangedFieldLabels(row).join('、') }}
                </small>
                <small v-else>这一行已通过校验</small>
              </div>
              <AppStatusBadge :variant="row.result === 'valid' ? 'success' : 'danger'" compact>
                {{ row.result === 'valid' ? '通过' : '错误' }}
              </AppStatusBadge>
            </li>
          </ul>
          <p v-if="hiddenValidRowCount" class="preview-limit-note">
            其余 {{ hiddenValidRowCount }} 行已通过校验，确认导入时会一并处理。
          </p>
        </template>

        <AppDataState v-else title="等待选择商品 Excel"
          :description="`请先下载并填写${templateLabel}模板，再选择文件进行只读预览；预览不会写入商品数据。`"
          icon="bi bi-file-earmark-spreadsheet" embedded />
      </div>
    </section>

    <template #footer>
      <AppButton variant="secondary" :disabled="isImporting"
        @click="emit('update:modelValue', false)">取消</AppButton>
      <AppButton :loading="isImporting" loading-text="正在导入" :disabled="!canImport"
        @click="submitImport">确认{{ templateLabel }}商品</AppButton>
    </template>
  </AppModal>
</template>

<style scoped>
.excel-import-dialog,
.template-guide,
.preview-stage,
.preview-heading,
.row-content {
  display: grid;
}

.excel-import-dialog {
  height: min(68dvh, 660px);
  min-height: 480px;
  gap: var(--space-4);
  grid-template-rows: auto auto auto minmax(0, 1fr);
}

.template-guide {
  align-items: center;
  gap: var(--space-4);
  grid-template-columns: minmax(0, 1fr) auto;
}

.template-guide strong,
.template-guide p,
.preview-heading h3,
.preview-heading p,
.excel-error,
.preview-limit-note,
.row-content p,
.row-content small {
  margin: 0;
}

.template-guide strong,
.preview-heading h3,
.row-content strong {
  color: var(--color-heading);
}

.template-guide p,
.preview-heading p,
.row-content p,
.row-content small,
.preview-limit-note {
  margin-top: var(--space-1);
  color: var(--color-text-muted);
  font-size: var(--font-size-secondary);
  line-height: 1.5;
}

.excel-file-picker {
  display: grid;
  min-height: 72px;
  align-items: center;
  gap: var(--space-3);
  padding: var(--space-3) var(--space-4);
  border: 1px dashed var(--color-border-strong);
  border-radius: var(--radius-control);
  background: var(--color-surface-muted);
  cursor: pointer;
  grid-template-columns: 32px minmax(0, 1fr);
  transition: border-color 180ms ease, background-color 180ms ease;
}

.excel-file-picker:hover,
.excel-file-picker.has-file {
  border-color: var(--color-primary);
  background: var(--color-primary-soft);
}

.excel-file-picker input {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  opacity: 0;
}

.excel-file-picker > i {
  color: var(--color-primary);
  font-size: 24px;
  text-align: center;
}

.excel-file-picker span {
  display: grid;
  min-width: 0;
  gap: var(--space-1);
}

.excel-file-picker strong,
.excel-file-picker small {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.excel-file-picker small {
  color: var(--color-text-muted);
}

.excel-error {
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius-control);
  color: var(--color-danger);
  background: var(--color-danger-soft);
}

.preview-stage {
  min-height: 0;
  padding: var(--space-3);
  overflow: hidden;
  gap: var(--space-3);
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-card);
  background: var(--color-surface-muted);
  grid-template-rows: auto auto minmax(0, 1fr) auto;
}

.preview-summary {
  display: grid;
  overflow: hidden;
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-control);
  background: var(--color-surface);
  grid-template-columns: repeat(3, minmax(0, 1fr));
}

.preview-summary > div {
  display: grid;
  gap: var(--space-1);
  padding: var(--space-2) var(--space-3);
}

.preview-summary > div + div {
  border-left: 1px solid var(--color-divider);
}

.preview-summary span {
  color: var(--color-text-muted);
  font-size: var(--font-size-secondary);
}

.preview-summary strong {
  color: var(--color-heading);
  font-size: var(--font-size-card-title);
}

.preview-summary .is-success strong {
  color: var(--color-success);
}

.preview-summary .is-danger strong {
  color: var(--color-danger);
}

.preview-heading {
  align-items: center;
  gap: var(--space-3);
  grid-template-columns: minmax(0, 1fr) auto;
}

.preview-heading h3 {
  font-size: var(--font-size-body);
}

.preview-rows {
  display: grid;
  min-height: 0;
  align-content: start;
  margin: 0;
  padding: 0;
  overflow-y: auto;
  gap: var(--space-2);
  list-style: none;
}

.preview-rows li {
  display: grid;
  align-items: start;
  gap: var(--space-3);
  padding: var(--space-3);
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-control);
  background: var(--color-surface);
  grid-template-columns: 30px minmax(0, 1fr) auto;
}

.preview-rows li.is-invalid {
  border-color: color-mix(in srgb, var(--color-danger) 32%, var(--color-divider));
}

.row-index {
  display: grid;
  width: 30px;
  height: 30px;
  border-radius: var(--radius-small);
  color: var(--color-primary);
  background: var(--color-primary-soft);
  font-weight: 700;
  place-items: center;
}

.row-content {
  min-width: 0;
}

.row-content strong {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.row-content p {
  color: var(--color-danger);
}

.preview-limit-note {
  text-align: center;
}

@media (max-width: 640px) {
  .excel-import-dialog {
    height: auto;
    min-height: min(66dvh, 560px);
    gap: var(--space-3);
    grid-template-rows: auto auto auto minmax(260px, 1fr);
  }

  .template-guide {
    align-items: stretch;
    grid-template-columns: 1fr;
  }

  .template-guide :deep(.app-button) {
    width: 100%;
  }

  .preview-stage {
    padding: var(--space-2);
  }

  .preview-rows li {
    gap: var(--space-2);
    padding: var(--space-2);
  }
}
</style>
