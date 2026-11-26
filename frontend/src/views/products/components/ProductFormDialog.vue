<script setup lang="ts">
// 这个组件负责：创建商品草稿，或在同一编辑弹窗内分别维护普通资料与敏感资料。

import { computed, onUnmounted, reactive, ref, watch } from 'vue'

import { getApiErrorMessage, getApiErrorStatus, getApiFieldErrors } from '@/api/error'
import AppButton from '@/components/actions/AppButton.vue'
import AppFormField from '@/components/forms/AppFormField.vue'
import AppConfirmModal from '@/components/overlays/AppConfirmModal.vue'
import AppModal from '@/components/overlays/AppModal.vue'
import { useFormModalGuard } from '@/composables/useFormModalGuard'
import { useMessage } from '@/composables/useMessage'
import { createProduct, getProductSkuSuggestion, updateProduct } from '@/modules/products/api'
import type {
  ProductDetail,
  ProductRelationOption,
  ProductUpdatePayload,
  ProductWritePayload,
} from '@/modules/products/types'
import { usePermissionStore } from '@/stores/permission'
import ProductRelationSelector from './ProductRelationSelector.vue'
import ProductSensitiveInfoPanel from './ProductSensitiveInfoPanel.vue'

type ProductFormMode = 'create' | 'edit'
type MeasurementField = 'length_cm' | 'width_cm' | 'height_cm' | 'weight_g'

const props = defineProps<{
  modelValue: boolean
  mode: ProductFormMode
  product?: ProductDetail | null
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  saved: [product: ProductDetail]
  'not-found': [productId: number]
}>()

const message = useMessage()
const permissionStore = usePermissionStore()
const isOpen = computed({
  get: () => props.modelValue,
  set: (value: boolean) => emit('update:modelValue', value),
})
const isSubmitting = ref(false)
const isSensitiveSubmitting = ref(false)
const isAnySubmitting = computed(() => isSubmitting.value || isSensitiveSubmitting.value)
const isSensitiveDirty = ref(false)
const sensitivePanel = ref<InstanceType<typeof ProductSensitiveInfoPanel> | null>(null)
const isSuggestingSku = ref(false)
const skuPrefix = ref('SKU')
const skuPrefixError = ref('')
const formErrors = reactive<Record<string, string>>({})
const productFormElement = ref<HTMLFormElement | null>(null)
const selectedCategories = ref<ProductRelationOption[]>([])
const selectedTags = ref<ProductRelationOption[]>([])
const initialPayload = ref<ProductWritePayload | null>(null)
let latestSkuRequestId = 0

const productForm = reactive({
  sku: '',
  nameZh: '',
  nameEn: '',
  descriptionZh: '',
  descriptionEn: '',
  lengthCm: '',
  widthCm: '',
  heightCm: '',
  weightG: '',
})

const {
  isDirty: isFormDirty,
  isDiscardOpen,
  captureInitialState,
  requestClose,
  handleModelUpdate,
  discardChanges,
  closeAfterSave,
  focusFirstInvalidField,
} = useFormModalGuard({
  isOpen,
  isSubmitting: isAnySubmitting,
  getSnapshot: () => ({
    ...productForm,
    categoryIds: selectedCategories.value.map((item) => item.id),
    tagIds: selectedTags.value.map((item) => item.id),
    sensitiveDirty: isSensitiveDirty.value,
  }),
})

const title = computed(() => props.mode === 'create' ? '新建商品草稿' : '编辑商品资料')
const isActiveProduct = computed(() => props.mode === 'edit' && props.product?.status === 'active')
const canEditSensitive = computed(() => (
  props.mode === 'edit'
  && permissionStore.hasPermission('products.update_sensitive')
))

function resetErrors() {
  Object.keys(formErrors).forEach((key) => delete formErrors[key])
  skuPrefixError.value = ''
}

function clearFieldError(field: string) {
  delete formErrors[field]
}

function getCategoryIds() {
  return selectedCategories.value
    .filter((item) => !item.is_system)
    .map((item) => item.id)
}

function getTagIds() {
  return selectedTags.value.map((item) => item.id)
}

function normalizeNullableDecimal(value: string) {
  return value.trim() || null
}

function getCurrentPayload(): ProductWritePayload {
  return {
    sku: productForm.sku.trim() || null,
    name_zh: productForm.nameZh.trim(),
    name_en: productForm.nameEn.trim(),
    description_zh: productForm.descriptionZh.trim(),
    description_en: productForm.descriptionEn.trim(),
    length_cm: normalizeNullableDecimal(productForm.lengthCm),
    width_cm: normalizeNullableDecimal(productForm.widthCm),
    height_cm: normalizeNullableDecimal(productForm.heightCm),
    weight_g: normalizeNullableDecimal(productForm.weightG),
    category_ids: getCategoryIds(),
    tag_ids: getTagIds(),
  }
}

function arraysEqual(left: number[], right: number[], ignoreOrder = false) {
  const normalizedLeft = ignoreOrder ? [...left].sort((a, b) => a - b) : left
  const normalizedRight = ignoreOrder ? [...right].sort((a, b) => a - b) : right
  return normalizedLeft.length === normalizedRight.length
    && normalizedLeft.every((value, index) => value === normalizedRight[index])
}

function initializeForm() {
  latestSkuRequestId += 1
  isSuggestingSku.value = false
  isSensitiveDirty.value = false
  isSensitiveSubmitting.value = false
  const product = props.mode === 'edit' ? props.product : null
  Object.assign(productForm, {
    sku: product?.sku ?? '',
    nameZh: product?.name_zh ?? '',
    nameEn: product?.name_en ?? '',
    descriptionZh: product?.description_zh ?? '',
    descriptionEn: product?.description_en ?? '',
    lengthCm: product?.length_cm ?? '',
    widthCm: product?.width_cm ?? '',
    heightCm: product?.height_cm ?? '',
    weightG: product?.weight_g ?? '',
  })
  selectedCategories.value = (product?.categories ?? []).map((item) => ({
    id: item.id,
    name: item.name,
    is_active: item.is_active,
    is_system: item.code === 'uncategorized',
  }))
  selectedTags.value = (product?.tags ?? []).map((item) => ({
    id: item.id,
    name: item.name,
    is_active: item.is_active,
  }))
  skuPrefix.value = 'SKU'
  resetErrors()
  initialPayload.value = getCurrentPayload()
  captureInitialState()
}

watch(
  [() => props.modelValue, () => props.mode, () => props.product],
  ([isVisible]) => {
    if (isVisible) {
      initializeForm()
      return
    }

    latestSkuRequestId += 1
    isSuggestingSku.value = false
  },
  { immediate: true },
)

// ============ SKU 推荐 ============
async function suggestSku() {
  if (isSuggestingSku.value) return
  const prefix = skuPrefix.value.trim()
  skuPrefixError.value = ''

  if (!prefix) {
    skuPrefixError.value = '请填写 SKU 前缀'
    return
  }
  if (prefix.length > 90) {
    skuPrefixError.value = 'SKU 前缀不能超过 90 个字符'
    return
  }
  if (!/^[A-Za-z0-9](?:[A-Za-z0-9_-]*[A-Za-z0-9])?$/.test(prefix)) {
    skuPrefixError.value = '只能使用字母、数字、短横线和下划线，并以字母或数字开头结尾'
    return
  }

  const requestId = ++latestSkuRequestId
  isSuggestingSku.value = true
  try {
    const result = await getProductSkuSuggestion(prefix)
    if (requestId !== latestSkuRequestId || !props.modelValue || props.mode !== 'create') return
    productForm.sku = result.data.suggested_sku
    clearFieldError('sku')
    message.success('已填入 SKU 建议，保存时仍会检查唯一性')
  } catch (error) {
    if (requestId !== latestSkuRequestId) return
    skuPrefixError.value = getApiErrorMessage(error)
  } finally {
    if (requestId === latestSkuRequestId) isSuggestingSku.value = false
  }
}

// ============ 表单校验和提交 ============
function validateMeasurement(
  field: MeasurementField,
  value: string,
  label: string,
  maximumIntegerDigits: number,
) {
  const normalizedValue = value.trim()
  if (!normalizedValue) return

  const match = /^(\d+)(?:\.(\d{1,2}))?$/.exec(normalizedValue)
  if (!match || Number(normalizedValue) <= 0) {
    formErrors[field] = `${label}必须是大于 0、最多两位小数的数字`
    return
  }
  if ((match[1]?.length ?? 0) > maximumIntegerDigits) {
    formErrors[field] = `${label}整数部分不能超过 ${maximumIntegerDigits} 位`
  }
}

function validateForm() {
  resetErrors()
  if (productForm.sku.trim().length > 100) formErrors.sku = 'SKU 不能超过 100 个字符'
  if (productForm.nameZh.trim().length > 200) formErrors.name_zh = '中文名称不能超过 200 个字符'
  if (productForm.nameEn.trim().length > 200) formErrors.name_en = '英文名称不能超过 200 个字符'

  if (isActiveProduct.value && !productForm.sku.trim()) formErrors.sku = '正常商品必须填写 SKU'
  if (isActiveProduct.value && !productForm.nameZh.trim()) formErrors.name_zh = '正常商品必须填写中文名称'

  validateMeasurement('length_cm', productForm.lengthCm, '长度', 8)
  validateMeasurement('width_cm', productForm.widthCm, '宽度', 8)
  validateMeasurement('height_cm', productForm.heightCm, '高度', 8)
  validateMeasurement('weight_g', productForm.weightG, '重量', 10)

  const currentPayload = getCurrentPayload()
  const initial = initialPayload.value
  const categoryChanged = !initial
    || !arraysEqual(currentPayload.category_ids, initial.category_ids)
  const tagsChanged = !initial
    || !arraysEqual(currentPayload.tag_ids, initial.tag_ids, true)

  if (categoryChanged && selectedCategories.value.some((item) => !item.is_active && !item.is_system)) {
    formErrors.category_ids = '修改分类关系前，请移除已经停用的分类'
  }
  if (tagsChanged && selectedTags.value.some((item) => !item.is_active)) {
    formErrors.tag_ids = '修改标签关系前，请移除已经停用的标签'
  }

  return !Object.keys(formErrors).length
}

function buildUpdatePayload(current: ProductWritePayload) {
  const initial = initialPayload.value
  const payload: ProductUpdatePayload = {}
  if (!initial) return current

  if (current.sku !== initial.sku) payload.sku = current.sku
  if (current.name_zh !== initial.name_zh) payload.name_zh = current.name_zh
  if (current.name_en !== initial.name_en) payload.name_en = current.name_en
  if (current.description_zh !== initial.description_zh) payload.description_zh = current.description_zh
  if (current.description_en !== initial.description_en) payload.description_en = current.description_en
  if (current.length_cm !== initial.length_cm) payload.length_cm = current.length_cm
  if (current.width_cm !== initial.width_cm) payload.width_cm = current.width_cm
  if (current.height_cm !== initial.height_cm) payload.height_cm = current.height_cm
  if (current.weight_g !== initial.weight_g) payload.weight_g = current.weight_g
  if (!arraysEqual(current.category_ids, initial.category_ids)) payload.category_ids = current.category_ids
  if (!arraysEqual(current.tag_ids, initial.tag_ids, true)) payload.tag_ids = current.tag_ids
  return payload
}

async function submitForm() {
  if (isSubmitting.value) return
  const requiredPermission = props.mode === 'create' ? 'products.create' : 'products.update'
  if (!permissionStore.hasPermission(requiredPermission)) {
    message.warning(props.mode === 'create' ? '当前账号没有创建商品的权限' : '当前账号没有修改商品的权限')
    return
  }
  const currentPayload = getCurrentPayload()
  const updatePayload = props.mode === 'edit' ? buildUpdatePayload(currentPayload) : null
  const hasProductChanges = props.mode === 'create'
    || Boolean(updatePayload && Object.keys(updatePayload).length)
  if (!hasProductChanges && !isSensitiveDirty.value) {
    message.warning('商品资料没有发生变化')
    return
  }
  if (hasProductChanges && !validateForm()) {
    await focusFirstInvalidField(productFormElement.value)
    return
  }

  let sensitiveSaved = false
  if (props.mode === 'edit' && isSensitiveDirty.value) {
    sensitiveSaved = await sensitivePanel.value?.submitForm() ?? false
    if (!sensitiveSaved) return
  }

  if (!hasProductChanges && props.product) {
    closeAfterSave()
    message.success('商品敏感资料修改成功')
    emit('saved', props.product)
    return
  }

  isSubmitting.value = true
  try {
    const result = props.mode === 'create'
      ? await createProduct(currentPayload)
      : await updateProduct(props.product!.id, updatePayload!)
    closeAfterSave()
    message.success(sensitiveSaved ? '商品资料与敏感资料修改成功' : result.message)
    emit('saved', result.data)
  } catch (error) {
    if (props.mode === 'edit' && props.product && getApiErrorStatus(error) === 404) {
      closeAfterSave()
      emit('not-found', props.product.id)
      return
    }

    const supportedFields = new Set([
      'sku',
      'name_zh',
      'name_en',
      'description_zh',
      'description_en',
      'length_cm',
      'width_cm',
      'height_cm',
      'weight_g',
      'category_ids',
      'tag_ids',
    ])
    const fieldErrors = Object.fromEntries(
      Object.entries(getApiFieldErrors(error)).filter(([field]) => supportedFields.has(field)),
    )
    Object.assign(formErrors, fieldErrors)
    if (Object.keys(fieldErrors).length) {
      await focusFirstInvalidField(productFormElement.value)
    } else {
      message.error(getApiErrorMessage(error))
    }
    if (sensitiveSaved) message.warning('敏感资料已保存，普通商品资料保存失败')
  } finally {
    isSubmitting.value = false
  }
}

function updateCategories(value: ProductRelationOption[]) {
  selectedCategories.value = value
  clearFieldError('category_ids')
}

function updateTags(value: ProductRelationOption[]) {
  selectedTags.value = value
  clearFieldError('tag_ids')
}

function handleSensitiveProductNotFound(productId: number) {
  closeAfterSave()
  emit('not-found', productId)
}

onUnmounted(() => {
  latestSkuRequestId += 1
})
</script>

<template>
  <AppModal
    :model-value="modelValue"
    :title="title"
    size="wide"
    initial-focus="[data-modal-initial-focus]"
    :close-disabled="isAnySubmitting"
    @update:model-value="handleModelUpdate"
  >
    <form ref="productFormElement" class="app-entity-form product-form" @submit.prevent="submitForm">
      <p class="form-notice">
        <i class="bi bi-info-circle" aria-hidden="true"></i>
        {{ mode === 'create'
          ? '新商品固定保存为草稿；图片、状态和敏感资料将在对应功能中单独维护。'
          : `当前商品状态为“${product?.status_label || '未知'}”；本页只显示当前账号有权修改的资料。` }}
      </p>

      <section class="form-section">
        <header><h3>基本资料</h3><small>草稿阶段允许暂时留空</small></header>
        <div class="app-form-grid">
          <AppFormField v-slot="{ invalid, describedBy }" control-id="product-sku" label="SKU" optional :error="formErrors.sku" :helper="mode === 'create' ? '可以手动填写，也可以使用下方前缀生成建议。' : '非空 SKU 在系统内不区分大小写保持唯一。'">
            <input id="product-sku" v-model="productForm.sku" class="app-field-control" maxlength="100" placeholder="例如：MUG-001" :class="{ 'is-error': invalid }" :aria-invalid="invalid" :aria-describedby="describedBy" data-modal-initial-focus @input="clearFieldError('sku')" />
          </AppFormField>

          <AppFormField v-if="mode === 'create'" v-slot="{ invalid, describedBy }" control-id="product-sku-prefix" label="SKU 推荐前缀" optional :error="skuPrefixError" helper="建议值不会预占编号，保存时仍以创建接口校验为准。">
            <div class="sku-suggestion-control">
              <input id="product-sku-prefix" v-model="skuPrefix" class="app-field-control" maxlength="90" placeholder="例如：MUG" :class="{ 'is-error': invalid }" :aria-invalid="invalid" :aria-describedby="describedBy" @input="skuPrefixError = ''" />
              <AppButton variant="secondary" :loading="isSuggestingSku" loading-text="获取中" @click="suggestSku">获取建议</AppButton>
            </div>
          </AppFormField>

          <AppFormField v-slot="{ invalid, describedBy }" control-id="product-name-zh" label="中文名称" optional :error="formErrors.name_zh">
            <input id="product-name-zh" v-model="productForm.nameZh" class="app-field-control" maxlength="200" placeholder="请输入商品中文名称" :class="{ 'is-error': invalid }" :aria-invalid="invalid" :aria-describedby="describedBy" @input="clearFieldError('name_zh')" />
          </AppFormField>

          <AppFormField v-slot="{ invalid, describedBy }" control-id="product-name-en" label="英文名称" optional :error="formErrors.name_en">
            <input id="product-name-en" v-model="productForm.nameEn" class="app-field-control" maxlength="200" placeholder="请输入商品英文名称" :class="{ 'is-error': invalid }" :aria-invalid="invalid" :aria-describedby="describedBy" @input="clearFieldError('name_en')" />
          </AppFormField>
        </div>

        <div class="app-form-grid">
          <AppFormField v-slot="{ invalid, describedBy }" control-id="product-description-zh" label="中文描述" optional :error="formErrors.description_zh">
            <textarea id="product-description-zh" v-model="productForm.descriptionZh" class="app-field-control" rows="4" placeholder="请输入中文描述" :class="{ 'is-error': invalid }" :aria-invalid="invalid" :aria-describedby="describedBy" @input="clearFieldError('description_zh')"></textarea>
          </AppFormField>

          <AppFormField v-slot="{ invalid, describedBy }" control-id="product-description-en" label="英文描述" optional :error="formErrors.description_en">
            <textarea id="product-description-en" v-model="productForm.descriptionEn" class="app-field-control" rows="4" placeholder="请输入英文描述" :class="{ 'is-error': invalid }" :aria-invalid="invalid" :aria-describedby="describedBy" @input="clearFieldError('description_en')"></textarea>
          </AppFormField>
        </div>
      </section>

      <section class="form-section">
        <header><h3>规格信息</h3><small>尺寸单位为 cm，重量单位为 g</small></header>
        <div class="measurement-grid">
          <AppFormField v-slot="{ invalid, describedBy }" control-id="product-length" label="长度" optional :error="formErrors.length_cm">
            <input id="product-length" v-model="productForm.lengthCm" class="app-field-control" inputmode="decimal" placeholder="0.00" :class="{ 'is-error': invalid }" :aria-invalid="invalid" :aria-describedby="describedBy" @input="clearFieldError('length_cm')" />
          </AppFormField>
          <AppFormField v-slot="{ invalid, describedBy }" control-id="product-width" label="宽度" optional :error="formErrors.width_cm">
            <input id="product-width" v-model="productForm.widthCm" class="app-field-control" inputmode="decimal" placeholder="0.00" :class="{ 'is-error': invalid }" :aria-invalid="invalid" :aria-describedby="describedBy" @input="clearFieldError('width_cm')" />
          </AppFormField>
          <AppFormField v-slot="{ invalid, describedBy }" control-id="product-height" label="高度" optional :error="formErrors.height_cm">
            <input id="product-height" v-model="productForm.heightCm" class="app-field-control" inputmode="decimal" placeholder="0.00" :class="{ 'is-error': invalid }" :aria-invalid="invalid" :aria-describedby="describedBy" @input="clearFieldError('height_cm')" />
          </AppFormField>
          <AppFormField v-slot="{ invalid, describedBy }" control-id="product-weight" label="重量" optional :error="formErrors.weight_g">
            <input id="product-weight" v-model="productForm.weightG" class="app-field-control" inputmode="decimal" placeholder="0.00" :class="{ 'is-error': invalid }" :aria-invalid="invalid" :aria-describedby="describedBy" @input="clearFieldError('weight_g')" />
          </AppFormField>
        </div>
      </section>

      <section class="form-section">
        <header><h3>分类与标签</h3><small>分类第一项为主分类，标签不区分顺序</small></header>
        <div class="relation-grid">
          <AppFormField v-slot="{ invalid, describedBy }" control-id="product-categories" label="商品分类" optional :error="formErrors.category_ids" helper="未选普通分类时，后端自动使用系统“未分类”。">
            <ProductRelationSelector :model-value="selectedCategories" kind="category" control-id="product-categories" :aria-invalid="invalid" :aria-describedby="describedBy" :disabled="isSubmitting" @update:model-value="updateCategories" />
          </AppFormField>
          <AppFormField v-slot="{ invalid, describedBy }" control-id="product-tags" label="商品标签" optional :error="formErrors.tag_ids">
            <ProductRelationSelector :model-value="selectedTags" kind="tag" control-id="product-tags" :aria-invalid="invalid" :aria-describedby="describedBy" :disabled="isSubmitting" @update:model-value="updateTags" />
          </AppFormField>
        </div>
      </section>

      <section v-if="canEditSensitive && product" class="form-section sensitive-form-section">
        <header class="sensitive-section-divider"><h3>敏感资料</h3></header>
        <ProductSensitiveInfoPanel
          ref="sensitivePanel"
          :product="product"
          editable
          :show-actions="false"
          :show-success-message="false"
          @dirty-change="isSensitiveDirty = $event"
          @submitting-change="isSensitiveSubmitting = $event"
          @not-found="handleSensitiveProductNotFound"
        />
      </section>
    </form>

    <template #footer>
      <AppButton variant="secondary" :disabled="isAnySubmitting" @click="requestClose">取消</AppButton>
      <AppButton :loading="isAnySubmitting" loading-text="正在保存" :disabled="mode === 'edit' && !isFormDirty" @click="submitForm">
        {{ mode === 'create' ? '创建草稿' : '保存修改' }}
      </AppButton>
    </template>
  </AppModal>

  <AppConfirmModal v-model="isDiscardOpen" title="放弃商品修改" heading="确定关闭商品表单？" description="尚未保存的商品资料将会丢失。" confirm-text="放弃修改" variant="warning" @confirm="discardChanges" />
</template>

<style scoped>
.product-form,
.form-section {
  display: grid;
}

.product-form {
  gap: var(--space-6);
}

.sensitive-form-section {
  margin-top: var(--space-2);
  padding-top: var(--space-3);
}

.form-section > .sensitive-section-divider {
  align-items: center;
  padding: 0;
  border: 0;
}

.sensitive-section-divider::before,
.sensitive-section-divider::after {
  height: 2px;
  background: var(--color-border);
  content: '';
  flex: 1 1 auto;
}

.sensitive-section-divider h3 {
  flex: 0 0 auto;
}

.form-notice {
  display: flex;
  align-items: flex-start;
  gap: var(--space-2);
  margin: 0;
  padding: var(--space-3) var(--space-4);
  border-radius: var(--radius-control);
  color: var(--color-info);
  background: var(--color-info-soft);
  font-size: var(--font-size-secondary);
  line-height: 1.6;
}

.form-notice i {
  margin-top: 3px;
  flex: 0 0 auto;
}

.form-section {
  gap: var(--space-4);
}

.form-section > header {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--space-3);
  padding-bottom: var(--space-2);
  border-bottom: 1px solid var(--color-divider);
}

.form-section h3 {
  margin: 0;
  color: var(--color-heading);
  font-size: var(--font-size-body);
}

.form-section header small {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

.measurement-grid {
  display: grid;
  gap: var(--space-3);
  grid-template-columns: repeat(4, minmax(0, 1fr));
}

.relation-grid {
  display: grid;
  align-items: start;
  gap: var(--space-4);
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

.sku-suggestion-control {
  display: grid;
  gap: var(--space-2);
  grid-template-columns: minmax(0, 1fr) auto;
}

@media (max-width: 760px) {
  .measurement-grid,
  .relation-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .relation-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 520px) {
  .product-form {
    gap: var(--space-5);
  }

  .measurement-grid {
    grid-template-columns: 1fr;
  }

  .form-section > header {
    align-items: flex-start;
    flex-direction: column;
    gap: var(--space-1);
  }

  .sku-suggestion-control {
    grid-template-columns: 1fr;
  }
}
</style>
