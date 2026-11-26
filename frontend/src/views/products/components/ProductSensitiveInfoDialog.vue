<script setup lang="ts">
// 这个组件负责：在独立权限边界内查看和修改商品采购成本、售价及采购联系资料。

import { computed, nextTick, onUnmounted, reactive, ref, watch } from 'vue'

import { getApiErrorMessage, getApiErrorStatus, getApiFieldErrors } from '@/api/error'
import AppButton from '@/components/actions/AppButton.vue'
import AppDataState from '@/components/data-display/AppDataState.vue'
import AppDetailFields from '@/components/data-display/AppDetailFields.vue'
import AppFormField from '@/components/forms/AppFormField.vue'
import AppConfirmModal from '@/components/overlays/AppConfirmModal.vue'
import AppModal from '@/components/overlays/AppModal.vue'
import { useFormModalGuard } from '@/composables/useFormModalGuard'
import { useMessage } from '@/composables/useMessage'
import {
  getProductSensitiveInfo,
  updateProductSensitiveInfo,
} from '@/modules/products/api'
import type {
  ProductListItem,
  ProductSensitiveInfo,
  ProductSensitiveInfoUpdatePayload,
} from '@/modules/products/types'
import { usePermissionStore } from '@/stores/permission'

const props = defineProps<{
  modelValue: boolean
  product: ProductListItem
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  saved: [value: ProductSensitiveInfo]
  'not-found': [productId: number]
}>()

const message = useMessage()
const permissionStore = usePermissionStore()
const canView = computed(() => permissionStore.hasPermission('products.view_sensitive'))
const canUpdate = computed(() => permissionStore.hasPermission('products.update_sensitive'))
const isOpen = computed({
  get: () => props.modelValue,
  set: (value: boolean) => emit('update:modelValue', value),
})
const isLoading = ref(false)
const isSubmitting = ref(false)
const loadError = ref('')
const formElement = ref<HTMLFormElement | null>(null)
const sensitiveInfo = ref<ProductSensitiveInfo | null>(null)
const formErrors = reactive<Record<string, string>>({})
let latestRequestId = 0

const form = reactive({
  purchaseCost: '',
  purchaseCurrency: '',
  referencePrice: '',
  referenceCurrency: '',
  purchaseUrl: '',
  contactPhone: '',
  purchaseNotes: '',
})

const {
  isDirty,
  isDiscardOpen,
  captureInitialState,
  requestClose,
  handleModelUpdate,
  discardChanges,
  closeAfterSave,
  focusFirstInvalidField,
} = useFormModalGuard({
  isOpen,
  isSubmitting,
  getSnapshot: () => ({ ...form }),
})

const productLabel = computed(() => (
  props.product.name_zh || props.product.sku || `商品 #${props.product.id}`
))

function resetErrors() {
  Object.keys(formErrors).forEach((key) => delete formErrors[key])
  loadError.value = ''
}

function clearFieldError(field: string) {
  delete formErrors[field]
}

function assignForm(value?: ProductSensitiveInfo | null) {
  Object.assign(form, {
    purchaseCost: value?.purchase_cost ?? '',
    purchaseCurrency: value?.purchase_currency ?? '',
    referencePrice: value?.reference_price ?? '',
    referenceCurrency: value?.reference_currency ?? '',
    purchaseUrl: value?.purchase_url ?? '',
    contactPhone: value?.contact_phone ?? '',
    purchaseNotes: value?.purchase_notes ?? '',
  })
}

async function loadSensitiveInfo() {
  const requestId = ++latestRequestId
  resetErrors()
  sensitiveInfo.value = null
  assignForm()
  // 请求期间先把空表单记为初始态，避免用户立即关闭时误报未保存修改。
  captureInitialState()

  // 修改权限与查看权限相互独立；只有具备查看权限时才读取已有敏感值。
  if (!canView.value) {
    isLoading.value = false
    await nextTick()
    captureInitialState()
    return
  }

  isLoading.value = true
  try {
    const result = await getProductSensitiveInfo(props.product.id)
    if (requestId !== latestRequestId || !props.modelValue) return
    sensitiveInfo.value = result.data
    assignForm(result.data)
    await nextTick()
    captureInitialState()
  } catch (error) {
    if (requestId !== latestRequestId) return
    if (getApiErrorStatus(error) === 404) {
      emit('update:modelValue', false)
      emit('not-found', props.product.id)
      return
    }
    loadError.value = getApiErrorMessage(error)
  } finally {
    if (requestId === latestRequestId) isLoading.value = false
  }
}

watch(
  [() => props.modelValue, () => props.product.id],
  ([isVisible]) => {
    if (isVisible) {
      void loadSensitiveInfo()
      return
    }
    latestRequestId += 1
  },
  { immediate: true },
)

function normalizeMoney(value: string) {
  return value.trim() || null
}

function normalizeCurrency(value: string) {
  return value.trim().toUpperCase()
}

function validateMoney(field: string, value: string, label: string) {
  if (!value) return
  if (!/^(?:0|[1-9]\d{0,9})(?:\.\d{1,4})?$/.test(value) || Number(value) <= 0) {
    formErrors[field] = `${label}必须是大于 0、最多四位小数的数字`
  }
}

function validateForm() {
  resetErrors()
  const purchaseCost = form.purchaseCost.trim()
  const purchaseCurrency = normalizeCurrency(form.purchaseCurrency)
  const referencePrice = form.referencePrice.trim()
  const referenceCurrency = normalizeCurrency(form.referenceCurrency)

  validateMoney('purchase_cost', purchaseCost, '采购成本')
  validateMoney('reference_price', referencePrice, '参考售价')
  if (purchaseCurrency && !/^[A-Z]{3}$/.test(purchaseCurrency)) {
    formErrors.purchase_currency = '币种必须是三个英文字母'
  }
  if (referenceCurrency && !/^[A-Z]{3}$/.test(referenceCurrency)) {
    formErrors.reference_currency = '币种必须是三个英文字母'
  }
  if (Boolean(purchaseCost) !== Boolean(purchaseCurrency)) {
    formErrors.purchase_currency = '采购成本和币种必须同时填写或同时清空'
  }
  if (Boolean(referencePrice) !== Boolean(referenceCurrency)) {
    formErrors.reference_currency = '参考售价和币种必须同时填写或同时清空'
  }

  const purchaseUrl = form.purchaseUrl.trim()
  if (purchaseUrl) {
    try {
      const url = new URL(purchaseUrl)
      if (!['http:', 'https:'].includes(url.protocol)) throw new Error('invalid protocol')
    } catch {
      formErrors.purchase_url = '请输入有效的 HTTP 或 HTTPS 地址'
    }
  }
  if (form.contactPhone.trim().length > 50) {
    formErrors.contact_phone = '联系电话不能超过 50 个字符'
  }

  return !Object.keys(formErrors).length
}

function buildUpdatePayload(): ProductSensitiveInfoUpdatePayload {
  const initial = sensitiveInfo.value
  const payload: ProductSensitiveInfoUpdatePayload = {}
  const purchaseCost = normalizeMoney(form.purchaseCost)
  const purchaseCurrency = normalizeCurrency(form.purchaseCurrency)
  const referencePrice = normalizeMoney(form.referencePrice)
  const referenceCurrency = normalizeCurrency(form.referenceCurrency)
  const purchasePairChanged = purchaseCost !== (initial?.purchase_cost ?? null)
    || purchaseCurrency !== (initial?.purchase_currency ?? '')
  const referencePairChanged = referencePrice !== (initial?.reference_price ?? null)
    || referenceCurrency !== (initial?.reference_currency ?? '')

  // 金额和币种是成对字段；任意一项变化时一起提交，避免产生中间非法状态。
  if (purchasePairChanged) {
    payload.purchase_cost = purchaseCost
    payload.purchase_currency = purchaseCurrency
  }
  if (referencePairChanged) {
    payload.reference_price = referencePrice
    payload.reference_currency = referenceCurrency
  }

  const textFields = [
    ['purchase_url', form.purchaseUrl.trim(), initial?.purchase_url ?? ''],
    ['contact_phone', form.contactPhone.trim(), initial?.contact_phone ?? ''],
    ['purchase_notes', form.purchaseNotes.trim(), initial?.purchase_notes ?? ''],
  ] as const
  textFields.forEach(([field, value, initialValue]) => {
    if (value !== initialValue) payload[field] = value
  })

  return payload
}

async function submitForm() {
  if (!canUpdate.value || isSubmitting.value || isLoading.value) return
  if (!validateForm()) {
    await focusFirstInvalidField(formElement.value)
    return
  }

  const payload = buildUpdatePayload()
  if (!Object.keys(payload).length) {
    message.info('敏感资料没有变化')
    return
  }

  isSubmitting.value = true
  try {
    const result = await updateProductSensitiveInfo(props.product.id, payload)
    sensitiveInfo.value = result.data
    assignForm(result.data)
    closeAfterSave()
    emit('saved', result.data)
    message.success(result.message)
  } catch (error) {
    if (getApiErrorStatus(error) === 404) {
      emit('update:modelValue', false)
      emit('not-found', props.product.id)
      return
    }

    const supportedFields = new Set([
      'purchase_cost',
      'purchase_currency',
      'reference_price',
      'reference_currency',
      'purchase_url',
      'contact_phone',
      'purchase_notes',
    ])
    const fieldErrors = Object.fromEntries(
      Object.entries(getApiFieldErrors(error)).filter(([field]) => supportedFields.has(field)),
    )
    Object.assign(formErrors, fieldErrors)
    if (Object.keys(fieldErrors).length) {
      await focusFirstInvalidField(formElement.value)
    } else {
      message.error(getApiErrorMessage(error))
    }
  } finally {
    isSubmitting.value = false
  }
}

function formatMoney(value: string | null, currency: string) {
  if (!value) return '未填写'
  const amount = Number(value).toLocaleString('zh-CN', {
    minimumFractionDigits: 0,
    maximumFractionDigits: 4,
  })
  return currency ? `${amount} ${currency}` : amount
}

function formatDateTime(value: string | null) {
  if (!value) return '暂无记录'
  return new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(new Date(value))
}

onUnmounted(() => {
  latestRequestId += 1
})
</script>

<template>
  <AppModal
    :model-value="modelValue"
    title="商品敏感资料"
    size="large"
    initial-focus="[data-modal-initial-focus]"
    :close-disabled="isSubmitting"
    @update:model-value="handleModelUpdate"
  >
    <div class="sensitive-dialog-content">
      <div class="product-context">
        <span class="context-icon"><i class="bi bi-shield-lock" aria-hidden="true"></i></span>
        <span><strong>{{ productLabel }}</strong><small>{{ product.sku || '暂未设置 SKU' }}</small></span>
      </div>

      <div class="sensitive-content-region">
        <AppDataState
          v-if="isLoading"
          title="正在加载敏感资料"
          description="正在通过独立权限接口获取采购和联系信息。"
          icon="bi bi-arrow-repeat"
          variant="loading"
          embedded
          fill
        />
        <AppDataState
          v-else-if="loadError"
          title="敏感资料加载失败"
          :description="loadError"
          icon="bi bi-exclamation-triangle"
          variant="error"
          action-text="重新加载"
          embedded
          fill
          @action="loadSensitiveInfo"
        />

        <form
          v-else-if="canUpdate"
          ref="formElement"
          class="app-entity-form sensitive-form"
          @submit.prevent="submitForm"
        >
          <p v-if="!canView" class="permission-notice">
            <i class="bi bi-eye-slash" aria-hidden="true"></i>
            当前账号只有修改权限，系统不会显示已有敏感值；请只填写确实需要修改的字段。
          </p>

          <section class="form-section">
            <header><h3>金额信息</h3><small>金额与三位币种代码成对维护</small></header>
            <div class="money-grid">
              <AppFormField v-slot="{ invalid, describedBy }" control-id="sensitive-purchase-cost" label="采购成本" optional :error="formErrors.purchase_cost">
                <input id="sensitive-purchase-cost" v-model="form.purchaseCost" class="app-field-control" inputmode="decimal" placeholder="0.0000" :class="{ 'is-error': invalid }" :aria-invalid="invalid" :aria-describedby="describedBy" data-modal-initial-focus @input="clearFieldError('purchase_cost')" />
              </AppFormField>
              <AppFormField v-slot="{ invalid, describedBy }" control-id="sensitive-purchase-currency" label="采购币种" optional :error="formErrors.purchase_currency">
                <input id="sensitive-purchase-currency" v-model="form.purchaseCurrency" class="app-field-control" maxlength="3" placeholder="例如：CNY" :class="{ 'is-error': invalid }" :aria-invalid="invalid" :aria-describedby="describedBy" @input="clearFieldError('purchase_currency')" />
              </AppFormField>
              <AppFormField v-slot="{ invalid, describedBy }" control-id="sensitive-reference-price" label="参考售价" optional :error="formErrors.reference_price">
                <input id="sensitive-reference-price" v-model="form.referencePrice" class="app-field-control" inputmode="decimal" placeholder="0.0000" :class="{ 'is-error': invalid }" :aria-invalid="invalid" :aria-describedby="describedBy" @input="clearFieldError('reference_price')" />
              </AppFormField>
              <AppFormField v-slot="{ invalid, describedBy }" control-id="sensitive-reference-currency" label="售价币种" optional :error="formErrors.reference_currency">
                <input id="sensitive-reference-currency" v-model="form.referenceCurrency" class="app-field-control" maxlength="3" placeholder="例如：USD" :class="{ 'is-error': invalid }" :aria-invalid="invalid" :aria-describedby="describedBy" @input="clearFieldError('reference_currency')" />
              </AppFormField>
            </div>
          </section>

          <section class="form-section">
            <header><h3>采购信息</h3><small>只在授权范围内展示和修改</small></header>
            <div class="app-form-grid">
              <AppFormField v-slot="{ invalid, describedBy }" control-id="sensitive-purchase-url" label="采购链接" optional :error="formErrors.purchase_url">
                <input id="sensitive-purchase-url" v-model="form.purchaseUrl" class="app-field-control" type="url" maxlength="500" placeholder="https://example.com/product" :class="{ 'is-error': invalid }" :aria-invalid="invalid" :aria-describedby="describedBy" @input="clearFieldError('purchase_url')" />
              </AppFormField>
              <AppFormField v-slot="{ invalid, describedBy }" control-id="sensitive-contact-phone" label="联系电话" optional :error="formErrors.contact_phone">
                <input id="sensitive-contact-phone" v-model="form.contactPhone" class="app-field-control" maxlength="50" placeholder="请输入供应商联系电话" :class="{ 'is-error': invalid }" :aria-invalid="invalid" :aria-describedby="describedBy" @input="clearFieldError('contact_phone')" />
              </AppFormField>
            </div>
            <AppFormField v-slot="{ invalid, describedBy }" control-id="sensitive-purchase-notes" label="采购备注" optional :error="formErrors.purchase_notes">
              <textarea id="sensitive-purchase-notes" v-model="form.purchaseNotes" class="app-field-control" rows="4" placeholder="填写供应商、采购条件或内部说明" :class="{ 'is-error': invalid }" :aria-invalid="invalid" :aria-describedby="describedBy" @input="clearFieldError('purchase_notes')"></textarea>
            </AppFormField>
          </section>
        </form>

        <div v-else class="sensitive-readonly">
          <section>
            <header><h3>金额信息</h3></header>
            <AppDetailFields :columns="2">
              <div><dt>采购成本</dt><dd>{{ formatMoney(sensitiveInfo?.purchase_cost ?? null, sensitiveInfo?.purchase_currency ?? '') }}</dd></div>
              <div><dt>参考售价</dt><dd>{{ formatMoney(sensitiveInfo?.reference_price ?? null, sensitiveInfo?.reference_currency ?? '') }}</dd></div>
            </AppDetailFields>
          </section>
          <section>
            <header><h3>采购信息</h3></header>
            <AppDetailFields :columns="2">
              <div class="is-full"><dt>采购链接</dt><dd><a v-if="sensitiveInfo?.purchase_url" :href="sensitiveInfo.purchase_url" target="_blank" rel="noopener noreferrer">{{ sensitiveInfo.purchase_url }}</a><span v-else>未填写</span></dd></div>
              <div><dt>联系电话</dt><dd>{{ sensitiveInfo?.contact_phone || '未填写' }}</dd></div>
              <div><dt>最近更新</dt><dd>{{ formatDateTime(sensitiveInfo?.updated_at ?? null) }}</dd></div>
              <div class="is-full"><dt>采购备注</dt><dd class="preserve-lines">{{ sensitiveInfo?.purchase_notes || '未填写' }}</dd></div>
            </AppDetailFields>
          </section>
        </div>
      </div>
    </div>

    <template #footer>
      <AppButton variant="secondary" :disabled="isSubmitting" @click="requestClose">
        {{ canUpdate ? '取消' : '关闭' }}
      </AppButton>
      <AppButton v-if="canUpdate" :loading="isSubmitting" loading-text="正在保存" :disabled="isLoading || Boolean(loadError) || !isDirty" @click="submitForm">
        保存敏感资料
      </AppButton>
    </template>
  </AppModal>

  <AppConfirmModal v-model="isDiscardOpen" title="放弃敏感资料修改" heading="确定关闭敏感资料表单？" description="尚未保存的采购和联系资料将会丢失。" confirm-text="放弃修改" variant="warning" @confirm="discardChanges" />
</template>

<style scoped>
.sensitive-dialog-content,
.sensitive-form,
.form-section,
.sensitive-readonly,
.sensitive-readonly section {
  display: grid;
}

.sensitive-dialog-content,
.sensitive-form,
.sensitive-readonly {
  gap: var(--space-5);
}

.product-context {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  padding: var(--space-3) var(--space-4);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  background: var(--color-surface-muted);
}

.context-icon {
  display: grid;
  width: 36px;
  height: 36px;
  border-radius: var(--radius-control);
  color: var(--color-primary);
  background: var(--color-primary-soft);
  place-items: center;
}

.product-context > span:last-child {
  display: grid;
  gap: 2px;
}

.product-context strong {
  color: var(--color-heading);
}

.product-context small {
  color: var(--color-text-muted);
}

.sensitive-content-region {
  display: flex;
  min-height: 430px;
}

.sensitive-content-region > * {
  width: 100%;
}

.permission-notice {
  display: flex;
  align-items: flex-start;
  gap: var(--space-2);
  margin: 0;
  padding: var(--space-3) var(--space-4);
  border-radius: var(--radius-control);
  color: var(--color-warning);
  background: var(--color-warning-soft);
  font-size: var(--font-size-secondary);
  line-height: 1.6;
}

.form-section,
.sensitive-readonly section {
  gap: var(--space-4);
}

.form-section > header,
.sensitive-readonly section > header {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--space-3);
  padding-bottom: var(--space-2);
  border-bottom: 1px solid var(--color-divider);
}

.form-section h3,
.sensitive-readonly h3 {
  margin: 0;
  color: var(--color-heading);
  font-size: var(--font-size-body);
}

.form-section header small {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

.money-grid {
  display: grid;
  grid-template-columns: minmax(0, 2fr) minmax(110px, 1fr) minmax(0, 2fr) minmax(110px, 1fr);
  gap: var(--space-4);
}

.sensitive-readonly a {
  color: var(--color-primary);
  text-decoration: none;
}

.sensitive-readonly a:hover {
  text-decoration: underline;
}

.preserve-lines {
  white-space: pre-wrap;
}

@media (max-width: 760px) {
  .sensitive-content-region {
    min-height: 500px;
  }

  .money-grid,
  .app-form-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: var(--space-3);
  }

  .form-section > header {
    display: grid;
    gap: var(--space-1);
  }
}
</style>
