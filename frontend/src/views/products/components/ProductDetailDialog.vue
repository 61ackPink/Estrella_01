<script setup lang="ts">
// 这个组件负责：展示商品普通详情、商品图片和对象操作记录

import { computed, onUnmounted, ref, watch } from 'vue'

import {
  getApiErrorCode,
  getApiErrorMessage,
  getApiErrorStatus,
  getApiErrorStringList,
} from '@/api/error'
import AppButton from '@/components/actions/AppButton.vue'
import AppDetailFields from '@/components/data-display/AppDetailFields.vue'
import AppDataState from '@/components/data-display/AppDataState.vue'
import AppStatusBadge from '@/components/data-display/AppStatusBadge.vue'
import AppTabs from '@/components/navigation/AppTabs.vue'
import AppImageViewer from '@/components/overlays/AppImageViewer.vue'
import AppConfirmModal from '@/components/overlays/AppConfirmModal.vue'
import AppModal from '@/components/overlays/AppModal.vue'
import { useMessage } from '@/composables/useMessage'
import { getImageThumbnailUrl } from '@/modules/assets/image'
import { deleteProduct, getProductDetail, updateProductStatus } from '@/modules/products/api'
import type {
  ProductDetail,
  ProductImageSummary,
  ProductStatus,
  ProductUserSummary,
} from '@/modules/products/types'
import { usePermissionStore } from '@/stores/permission'
import ObjectAuditLogList from '@/views/audit-log/components/ObjectAuditLogList.vue'
import ProductImageManagementDialog from '@/views/products/components/ProductImageManagementDialog.vue'

type DetailTab = 'profile' | 'audit'
type ProductStatusTarget = Exclude<ProductStatus, 'draft'>

const activeRequirementLabels: Record<string, string> = {
  name_zh: '中文名称',
  sku: 'SKU',
  categories: '商品分类',
  images: '商品图片',
}

const props = defineProps<{
  modelValue: boolean
  productId: number | null
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  'not-found': [productId: number]
  'request-edit': [product: ProductDetail]
  'images-saved': [product: ProductDetail]
  'status-updated': [product: ProductDetail]
  'deleted': [productId: number]
}>()

const message = useMessage()
const permissionStore = usePermissionStore()
const product = ref<ProductDetail | null>(null)
const isLoading = ref(false)
const errorMessage = ref('')
const detailTab = ref<DetailTab>('profile')
const isImageViewerOpen = ref(false)
const isImageManagerOpen = ref(false)
const isStatusOpen = ref(false)
const isStatusSubmitting = ref(false)
const statusErrorMessage = ref('')
const statusMissingFields = ref<string[]>([])
const isDeleteOpen = ref(false)
const isDeleteSubmitting = ref(false)
const deleteErrorMessage = ref('')
const activeImageIndex = ref(0)
let latestRequestId = 0

const detailTabOptions = computed(() => [
  { label: '商品资料', value: 'profile' },
  ...(permissionStore.hasPermission('audit_logs.view')
    ? [{ label: '操作记录', value: 'audit' }]
    : []),
])
const canEdit = computed(() => permissionStore.hasPermission('products.update'))
const canManageImages = computed(() => permissionStore.hasPermission('products.update'))
const canChangeStatus = computed(() => permissionStore.hasPermission('products.change_status'))
const canDelete = computed(() => permissionStore.hasPermission('products.delete'))
const deleteSubject = computed(() => {
  if (!product.value) return ''

  const name = product.value.name_zh || product.value.name_en || `商品 #${product.value.id}`
  return `${name} · ${product.value.sku ? `SKU ${product.value.sku}` : '暂无 SKU'}`
})
const targetStatus = computed<ProductStatusTarget | null>(() => {
  if (!product.value) return null
  return product.value.status === 'active' ? 'disabled' : 'active'
})
const statusAction = computed(() => {
  const isDisable = targetStatus.value === 'disabled'
  const isReactivate = product.value?.status === 'disabled'

  return {
    title: isDisable ? '停用商品' : isReactivate ? '重新启用商品' : '启用商品',
    heading: isDisable ? '确认停用这个商品？' : isReactivate ? '确认重新启用这个商品？' : '确认启用这个商品？',
    description: isDisable
      ? '停用后商品资料和关系会保留，后续可以重新启用。'
      : '启用时会检查中文名称、SKU、商品分类和商品图片是否完整。',
    confirmText: isDisable ? '确认停用' : isReactivate ? '确认重新启用' : '确认启用',
    variant: isDisable ? 'warning' as const : 'success' as const,
    icon: isDisable ? 'bi bi-pause-circle' : 'bi bi-check-circle',
  }
})

const viewerImages = computed(() => (product.value?.images ?? []).map((image) => ({
  key: image.id,
  src: image.url,
  alt: image.original_filename || product.value?.name_zh || product.value?.sku || '商品图片',
  meta: `${image.image_format.toUpperCase()} · ${image.width} × ${image.height}`,
})))

// ============ 查询详情 ============
async function loadDetail() {
  const productId = props.productId
  if (!props.modelValue || productId === null) return

  const requestId = ++latestRequestId
  product.value = null
  errorMessage.value = ''
  isLoading.value = true

  try {
    const result = await getProductDetail(productId)
    if (requestId !== latestRequestId) return

    product.value = result.data
  } catch (error) {
    if (requestId !== latestRequestId) return

    if (getApiErrorStatus(error) === 404) {
      emit('update:modelValue', false)
      emit('not-found', productId)
      return
    }

    errorMessage.value = getApiErrorMessage(error)
  } finally {
    if (requestId === latestRequestId) isLoading.value = false
  }
}

watch([() => props.modelValue, () => props.productId], ([isOpen, productId]) => {
  if (isOpen && productId !== null) {
    detailTab.value = 'profile'
    isImageViewerOpen.value = false
    isImageManagerOpen.value = false
    isStatusOpen.value = false
    isStatusSubmitting.value = false
    statusErrorMessage.value = ''
    statusMissingFields.value = []
    isDeleteOpen.value = false
    isDeleteSubmitting.value = false
    deleteErrorMessage.value = ''
    activeImageIndex.value = 0
    void loadDetail()
    return
  }

  latestRequestId += 1
  product.value = null
  errorMessage.value = ''
  isLoading.value = false
  isImageViewerOpen.value = false
  isImageManagerOpen.value = false
  isStatusOpen.value = false
  isStatusSubmitting.value = false
  statusErrorMessage.value = ''
  statusMissingFields.value = []
  isDeleteOpen.value = false
  isDeleteSubmitting.value = false
  deleteErrorMessage.value = ''
})

// ============ 展示辅助 ============
function getStatusVariant(status: ProductStatus) {
  if (status === 'active') return 'success'
  if (status === 'draft') return 'warning'
  return 'neutral'
}

function formatDateTime(value: string) {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'

  return new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  }).format(date)
}

function getUserName(user: ProductUserSummary | null) {
  if (!user) return '未记录或用户已删除'
  return user.nickname || user.username
}

function formatMeasurement(value: string | null, unit: string) {
  return value === null ? '未填写' : `${value} ${unit}`
}

function openImage(image: ProductImageSummary) {
  const index = product.value?.images.findIndex((item) => item.id === image.id) ?? -1
  if (index < 0) return

  activeImageIndex.value = index
  isImageViewerOpen.value = true
}

function handleImagesSaved(updatedProduct: ProductDetail) {
  product.value = updatedProduct
  isImageManagerOpen.value = false
  isImageViewerOpen.value = false
  activeImageIndex.value = 0
  emit('images-saved', updatedProduct)
}

function handleImageProductNotFound(productId: number) {
  isImageManagerOpen.value = false
  emit('update:modelValue', false)
  emit('not-found', productId)
}

// ============ 商品状态流转 ============
function openStatusConfirm() {
  if (!product.value || !canChangeStatus.value || !targetStatus.value) return

  statusErrorMessage.value = ''
  statusMissingFields.value = []
  isStatusOpen.value = true
}

async function submitStatusChange() {
  const currentProduct = product.value
  const nextStatus = targetStatus.value
  if (!currentProduct || !nextStatus || isStatusSubmitting.value) return

  if (!canChangeStatus.value) {
    message.warning('当前账号没有修改商品状态的权限')
    return
  }

  statusErrorMessage.value = ''
  statusMissingFields.value = []
  isStatusSubmitting.value = true

  try {
    const result = await updateProductStatus(currentProduct.id, { status: nextStatus })
    product.value = result.data
    isStatusOpen.value = false
    message.success(result.message)
    emit('status-updated', result.data)
  } catch (error) {
    const responseStatus = getApiErrorStatus(error)
    const responseCode = getApiErrorCode(error)

    if (responseStatus === 404) {
      isStatusOpen.value = false
      emit('update:modelValue', false)
      emit('not-found', currentProduct.id)
      return
    }

    if (responseCode === 'product_active_requirements_missing') {
      statusMissingFields.value = getApiErrorStringList(error, 'missing_fields')
        .map((field) => activeRequirementLabels[field] || field)
    }

    if (
      responseCode === 'product_status_not_changed'
      || responseCode === 'product_status_transition_invalid'
    ) {
      isStatusOpen.value = false
      message.warning(getApiErrorMessage(error))
      await loadDetail()
      if (product.value) emit('status-updated', product.value)
      return
    }

    statusErrorMessage.value = getApiErrorMessage(error)
  } finally {
    isStatusSubmitting.value = false
  }
}

// ============ 商品安全删除 ============
function openDeleteConfirm() {
  if (!product.value || !canDelete.value) return

  deleteErrorMessage.value = ''
  isDeleteOpen.value = true
}

async function submitDelete() {
  const currentProduct = product.value
  if (!currentProduct || isDeleteSubmitting.value) return

  if (!canDelete.value) {
    message.warning('当前账号没有删除商品的权限')
    return
  }

  deleteErrorMessage.value = ''
  isDeleteSubmitting.value = true

  try {
    const result = await deleteProduct(currentProduct.id)
    isDeleteOpen.value = false
    emit('update:modelValue', false)
    message.success(result.message)
    emit('deleted', result.data.deleted_product_id)
  } catch (error) {
    if (getApiErrorStatus(error) === 404) {
      isDeleteOpen.value = false
      emit('update:modelValue', false)
      emit('not-found', currentProduct.id)
      return
    }

    deleteErrorMessage.value = getApiErrorMessage(error)
  } finally {
    isDeleteSubmitting.value = false
  }
}

onUnmounted(() => {
  latestRequestId += 1
})
</script>

<template>
  <AppModal
    :model-value="modelValue"
    title="商品详情"
    size="wide"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <AppDataState
      v-if="isLoading"
      title="正在加载商品详情"
      description="正在获取商品资料和关系信息。"
      icon="bi bi-arrow-repeat"
      variant="loading"
      embedded
    />
    <AppDataState
      v-else-if="errorMessage"
      title="商品详情加载失败"
      :description="errorMessage"
      icon="bi bi-exclamation-circle"
      variant="error"
      action-text="重新加载"
      embedded
      @action="loadDetail"
    />
    <div v-else-if="product" class="product-detail app-tabbed-detail">
      <header class="detail-heading">
        <div class="detail-image">
          <img
            v-if="product.primary_image"
            :src="getImageThumbnailUrl(product.primary_image)"
            :alt="product.primary_image.original_filename || product.name_zh || '商品主图'"
          />
          <i v-else class="bi bi-image" aria-hidden="true"></i>
        </div>
        <div class="detail-title">
          <small>{{ product.sku || '暂无 SKU' }}</small>
          <h3>{{ product.name_zh || '未填写中文名称' }}</h3>
          <p v-if="product.name_en">{{ product.name_en }}</p>
        </div>
        <div class="detail-heading-actions">
          <AppStatusBadge :variant="getStatusVariant(product.status)">
            {{ product.status_label }}
          </AppStatusBadge>
          <AppButton v-if="canEdit" variant="secondary" @click="emit('request-edit', product)">
            <template #icon><i class="bi bi-pencil" aria-hidden="true"></i></template>
            编辑资料
          </AppButton>
          <AppButton
            v-if="canChangeStatus"
            :variant="targetStatus === 'disabled' ? 'warning' : 'success'"
            @click="openStatusConfirm"
          >
            <template #icon>
              <i :class="targetStatus === 'disabled' ? 'bi bi-pause-circle' : 'bi bi-check-circle'" aria-hidden="true"></i>
            </template>
            {{ statusAction.title }}
          </AppButton>
          <AppButton v-if="canDelete" variant="danger" @click="openDeleteConfirm">
            <template #icon><i class="bi bi-trash" aria-hidden="true"></i></template>
            删除商品
          </AppButton>
        </div>
      </header>

      <AppTabs
        v-model="detailTab"
        :options="detailTabOptions"
        variant="underline"
        aria-label="商品详情切换"
      />

      <Transition name="app-fade-slide" mode="out-in">
        <div v-if="detailTab === 'profile'" key="profile" class="detail-content">
          <section class="detail-section">
            <h4>基本资料</h4>
            <AppDetailFields :columns="3">
              <div>
                <dt>SKU</dt>
                <dd>{{ product.sku || '未分配' }}</dd>
              </div>
              <div>
                <dt>商品状态</dt>
                <dd>{{ product.status_label }}</dd>
              </div>
              <div>
                <dt>主分类</dt>
                <dd>{{ product.primary_category?.name || '未分类' }}</dd>
              </div>
              <div class="is-full">
                <dt>中文描述</dt>
                <dd class="multiline-value">{{ product.description_zh || '未填写' }}</dd>
              </div>
              <div class="is-full">
                <dt>英文描述</dt>
                <dd class="multiline-value">{{ product.description_en || '未填写' }}</dd>
              </div>
            </AppDetailFields>
          </section>

          <section class="detail-section">
            <h4>规格信息</h4>
            <AppDetailFields :columns="4">
              <div>
                <dt>长度</dt>
                <dd>{{ formatMeasurement(product.length_cm, 'cm') }}</dd>
              </div>
              <div>
                <dt>宽度</dt>
                <dd>{{ formatMeasurement(product.width_cm, 'cm') }}</dd>
              </div>
              <div>
                <dt>高度</dt>
                <dd>{{ formatMeasurement(product.height_cm, 'cm') }}</dd>
              </div>
              <div>
                <dt>重量</dt>
                <dd>{{ formatMeasurement(product.weight_g, 'g') }}</dd>
              </div>
            </AppDetailFields>
          </section>

          <section class="detail-section">
            <h4>分类与标签</h4>
            <div class="relation-groups">
              <div>
                <span>商品分类</span>
                <div v-if="product.categories.length" class="relation-list">
                  <span
                    v-for="category in product.categories"
                    :key="category.id"
                    class="relation-chip"
                  >
                    {{ category.name }}
                    <small v-if="category.is_primary">主分类</small>
                  </span>
                </div>
                <p v-else>暂无分类</p>
              </div>
              <div>
                <span>商品标签</span>
                <div v-if="product.tags.length" class="relation-list">
                  <span v-for="tag in product.tags" :key="tag.id" class="relation-chip is-tag">
                    {{ tag.name }}
                  </span>
                </div>
                <p v-else>暂无标签</p>
              </div>
            </div>
          </section>

          <section class="detail-section">
            <div class="section-title-row">
              <h4>商品图片</h4>
              <AppButton v-if="canManageImages" variant="secondary" @click="isImageManagerOpen = true">
                <template #icon><i class="bi bi-images" aria-hidden="true"></i></template>
                管理图片
              </AppButton>
            </div>
            <div v-if="product.images.length" class="image-list">
              <button
                v-for="image in product.images"
                :key="image.id"
                type="button"
                class="image-card"
                :aria-label="`预览图片：${image.original_filename || product.name_zh}`"
                @click="openImage(image)"
              >
                <img :src="getImageThumbnailUrl(image)" :alt="image.original_filename || product.name_zh" loading="lazy"
                  decoding="async" fetchpriority="low" />
                <em v-if="image.is_primary">主图</em>
              </button>
            </div>
            <AppDataState
              v-else
              title="暂无商品图片"
              description="当前商品还没有关联图片。"
              icon="bi bi-images"
              compact
              embedded
            />
          </section>

          <section class="detail-section">
            <h4>记录信息</h4>
            <AppDetailFields :columns="2">
              <div>
                <dt>创建人</dt>
                <dd>{{ getUserName(product.created_by) }}</dd>
              </div>
              <div>
                <dt>创建时间</dt>
                <dd><time :datetime="product.created_at">{{ formatDateTime(product.created_at) }}</time></dd>
              </div>
              <div>
                <dt>最后修改人</dt>
                <dd>{{ getUserName(product.updated_by) }}</dd>
              </div>
              <div>
                <dt>最后更新时间</dt>
                <dd><time :datetime="product.updated_at">{{ formatDateTime(product.updated_at) }}</time></dd>
              </div>
            </AppDetailFields>
          </section>
        </div>

        <ObjectAuditLogList
          v-else
          key="audit"
          target-type="product"
          :target-id="product.id"
          :target-name="product.name_zh || product.sku || `商品 #${product.id}`"
        />
      </Transition>
    </div>
  </AppModal>

  <AppImageViewer
    v-if="product"
    v-model="isImageViewerOpen"
    :images="viewerImages"
    :active-index="activeImageIndex"
    title="商品图片预览"
    @change="activeImageIndex = $event"
  />

  <ProductImageManagementDialog v-if="product" v-model="isImageManagerOpen" :product="product"
    @saved="handleImagesSaved" @not-found="handleImageProductNotFound" />

  <AppConfirmModal
    v-if="product && targetStatus"
    v-model="isStatusOpen"
    :title="statusAction.title"
    :heading="statusAction.heading"
    :subject="product.name_zh || product.sku || `商品 #${product.id}`"
    :description="statusAction.description"
    :variant="statusAction.variant"
    :icon="statusAction.icon"
    :confirm-text="statusAction.confirmText"
    :loading="isStatusSubmitting"
    loading-text="正在处理"
    @confirm="submitStatusChange"
  >
    <div v-if="statusErrorMessage" class="confirm-error" role="alert">
      <p>{{ statusErrorMessage }}</p>
      <p v-if="statusMissingFields.length">请先补充：{{ statusMissingFields.join('、') }}</p>
    </div>
  </AppConfirmModal>

  <AppConfirmModal
    v-if="product"
    v-model="isDeleteOpen"
    title="删除商品"
    heading="确认永久删除这个商品？"
    :subject="deleteSubject"
    description="删除后，商品主档及其分类、标签、图片、敏感资料和附件关系都会移除，附件文件也会清理；分类、标签和公共图片资源本身保留。若商品已有库存、订单等受保护业务关联，后端会拒绝删除，请改为停用。此操作不可撤销。"
    variant="danger"
    icon="bi bi-trash"
    confirm-text="确认删除"
    :loading="isDeleteSubmitting"
    loading-text="正在删除"
    @confirm="submitDelete"
  >
    <div v-if="deleteErrorMessage" class="confirm-error" role="alert">
      <p>{{ deleteErrorMessage }}</p>
    </div>
  </AppConfirmModal>
</template>

<style scoped>
.product-detail,
.detail-content,
.detail-section,
.relation-groups {
  display: grid;
}

.product-detail {
  gap: var(--space-4);
}

.detail-heading {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: var(--space-4);
}

.detail-heading-actions {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  gap: var(--space-2);
}

.detail-image {
  display: grid;
  width: 80px;
  height: 80px;
  overflow: hidden;
  flex: 0 0 auto;
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-card);
  color: var(--color-text-muted);
  background: var(--color-surface-muted);
  place-items: center;
}

.detail-image img {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: contain;
}

.detail-image i {
  font-size: var(--font-size-section-title);
}

.detail-title {
  min-width: 0;
  flex: 1 1 auto;
}

.detail-title small,
.detail-title p {
  color: var(--color-text-muted);
  font-size: var(--font-size-secondary);
}

.detail-title h3,
.detail-title p {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.detail-title h3 {
  margin: var(--space-1) 0 0;
  color: var(--color-heading);
  font-size: var(--font-size-section-title);
}

.detail-title p {
  margin: var(--space-1) 0 0;
}

.detail-content {
  gap: var(--space-5);
}

.detail-section {
  gap: var(--space-2);
}

.detail-section h4 {
  margin: 0;
  color: var(--color-heading);
  font-size: var(--font-size-body);
}

.section-title-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
}

.multiline-value {
  font-weight: 400 !important;
  line-height: 1.7;
  white-space: pre-wrap;
}

.relation-groups {
  gap: var(--space-4);
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

.relation-groups > div {
  display: grid;
  align-content: start;
  gap: var(--space-2);
  padding: var(--space-3);
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-control);
}

.relation-groups > div > span,
.relation-groups p {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

.relation-groups p {
  margin: 0;
}

.relation-list {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.relation-chip {
  display: inline-flex;
  min-height: 28px;
  align-items: center;
  gap: var(--space-2);
  padding: 3px var(--space-2);
  border-radius: var(--radius-round);
  color: var(--color-primary);
  background: var(--color-primary-soft);
  font-size: var(--font-size-caption);
}

.relation-chip.is-tag {
  color: var(--color-info);
  background: var(--color-info-soft);
}

.relation-chip small {
  color: inherit;
  font-size: inherit;
  font-weight: 600;
}

.image-list {
  display: grid;
  gap: var(--space-2);
  grid-template-columns: repeat(auto-fill, minmax(128px, 1fr));
}

.image-card {
  position: relative;
  display: grid;
  min-width: 0;
  overflow: hidden;
  padding: 0;
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-card);
  color: var(--color-text);
  background: var(--color-surface);
  cursor: pointer;
  font: inherit;
  text-align: left;
  transition: var(--transition-hover);
}

.image-card:hover,
.image-card:focus-visible {
  border-color: var(--color-hover-border);
  box-shadow: var(--shadow-card);
  outline: none;
}

.image-card img {
  display: block;
  width: 100%;
  aspect-ratio: 1;
  object-fit: contain;
  background: var(--color-surface-muted);
}

.image-card em {
  position: absolute;
  top: var(--space-2);
  right: var(--space-2);
  padding: 3px var(--space-2);
  border-radius: var(--radius-round);
  color: var(--color-primary);
  background: var(--color-surface);
  box-shadow: var(--shadow-card);
  font-size: var(--font-size-caption);
  font-style: normal;
  font-weight: 600;
}

.confirm-error {
  width: 100%;
  margin-top: var(--space-3);
  padding: var(--space-3);
  border: 1px solid var(--color-danger);
  border-radius: var(--radius-control);
  color: var(--color-danger);
  background: var(--color-danger-soft);
  font-size: var(--font-size-secondary);
  text-align: left;
}

.confirm-error p {
  margin: 0;
  line-height: 1.6;
}

.confirm-error p + p {
  margin-top: var(--space-1);
  font-weight: 600;
}

@media (max-width: 760px) {
  .image-list {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .relation-groups {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 520px) {
  .detail-heading {
    align-items: flex-start;
    flex-wrap: wrap;
    gap: var(--space-3);
  }

  .detail-heading-actions {
    width: 100%;
    flex-wrap: wrap;
    justify-content: space-between;
  }

  .detail-image {
    width: 64px;
    height: 64px;
  }

}

@media (prefers-reduced-motion: reduce) {
  .image-card {
    transition-duration: .01ms !important;
  }
}
</style>
