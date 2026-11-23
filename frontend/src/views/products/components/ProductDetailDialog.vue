<script setup lang="ts">
// 这个组件负责：展示商品普通详情、商品图片和对象操作记录

import { computed, onUnmounted, ref, watch } from 'vue'

import { getApiErrorMessage, getApiErrorStatus } from '@/api/error'
import AppButton from '@/components/actions/AppButton.vue'
import AppDetailFields from '@/components/data-display/AppDetailFields.vue'
import AppDataState from '@/components/data-display/AppDataState.vue'
import AppStatusBadge from '@/components/data-display/AppStatusBadge.vue'
import AppTabs from '@/components/navigation/AppTabs.vue'
import AppImageViewer from '@/components/overlays/AppImageViewer.vue'
import AppModal from '@/components/overlays/AppModal.vue'
import { getProductDetail } from '@/modules/products/api'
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

const props = defineProps<{
  modelValue: boolean
  productId: number | null
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  'not-found': [productId: number]
  'request-edit': [product: ProductDetail]
  'images-saved': [product: ProductDetail]
}>()

const permissionStore = usePermissionStore()
const product = ref<ProductDetail | null>(null)
const isLoading = ref(false)
const errorMessage = ref('')
const detailTab = ref<DetailTab>('profile')
const isImageViewerOpen = ref(false)
const isImageManagerOpen = ref(false)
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
            :src="product.primary_image.url"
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
                <img :src="image.url" :alt="image.original_filename || product.name_zh" loading="lazy" />
                <span>
                  <strong>{{ image.original_filename || '商品图片' }}</strong>
                  <small>{{ image.width }} × {{ image.height }}</small>
                </span>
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
  grid-template-columns: repeat(4, minmax(0, 1fr));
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

.image-card > span {
  display: grid;
  min-width: 0;
  gap: 2px;
  padding: var(--space-2);
}

.image-card strong,
.image-card small {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.image-card strong {
  font-size: var(--font-size-caption);
}

.image-card small {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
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
