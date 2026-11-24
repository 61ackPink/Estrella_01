<script setup lang="ts">
// 这个弹窗负责：从公共图片资源中选择商品图片、调整顺序并把第一张保存为主图

import { computed, ref, watch } from 'vue'

import { getApiErrorMessage, getApiErrorStatus, getApiFieldErrors } from '@/api/error'
import AppButton from '@/components/actions/AppButton.vue'
import AppIconButton from '@/components/actions/AppIconButton.vue'
import AppDataState from '@/components/data-display/AppDataState.vue'
import AppStatusBadge from '@/components/data-display/AppStatusBadge.vue'
import AppConfirmModal from '@/components/overlays/AppConfirmModal.vue'
import AppModal from '@/components/overlays/AppModal.vue'
import { useFormModalGuard } from '@/composables/useFormModalGuard'
import { useMessage } from '@/composables/useMessage'
import { getImageThumbnailUrl } from '@/modules/assets/image'
import type { ImageAsset } from '@/modules/assets/types'
import { updateProductImages } from '@/modules/products/api'
import type { ProductDetail, ProductImageSummary } from '@/modules/products/types'
import { usePermissionStore } from '@/stores/permission'
import ImageAssetPicker from '@/views/assets/components/ImageAssetPicker.vue'

interface ProductImageCandidate {
  id: number
  url: string
  thumbnail_url: string | null
  original_filename: string
}

const props = defineProps<{
  modelValue: boolean
  product: ProductDetail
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
const selectedImages = ref<ProductImageCandidate[]>([])
const selectionError = ref('')
const isSubmitting = ref(false)
const hasOpenedPicker = ref(false)
const loadedSelectedImageIds = ref(new Set<number>())
const failedSelectedImageIds = ref(new Set<number>())
const selectedImageIds = computed(() => selectedImages.value.map((image) => image.id))
const canBrowseAssets = computed(() => permissionStore.hasPermission('assets.view'))

const {
  isDirty,
  isDiscardOpen,
  captureInitialState,
  requestClose,
  handleModelUpdate,
  discardChanges,
  closeAfterSave,
} = useFormModalGuard({
  isOpen,
  isSubmitting,
  getSnapshot: () => selectedImages.value.map((image) => image.id),
})

function toCandidate(image: ProductImageSummary | ImageAsset): ProductImageCandidate {
  return {
    id: image.id,
    url: image.url,
    thumbnail_url: image.thumbnail_url,
    original_filename: image.original_filename,
  }
}

function initializeSelection() {
  selectedImages.value = [...props.product.images]
    .sort((first, second) => first.sort_order - second.sort_order)
    .map(toCandidate)
  selectionError.value = ''
  loadedSelectedImageIds.value = new Set()
  failedSelectedImageIds.value = new Set()
  captureInitialState()
}

function markSelectedImageLoaded(imageId: number) {
  loadedSelectedImageIds.value = new Set(loadedSelectedImageIds.value).add(imageId)
}

function markSelectedImageFailed(imageId: number) {
  failedSelectedImageIds.value = new Set(failedSelectedImageIds.value).add(imageId)
}

watch(
  [() => props.modelValue, () => props.product.id],
  ([isVisible]) => {
    if (!isVisible) return
    hasOpenedPicker.value = true
    initializeSelection()
  },
  { immediate: true },
)

// ============ 已选图片顺序和主图 ============
function removeSelectedImage(index: number) {
  if (props.product.status === 'active' && selectedImages.value.length === 1) {
    selectionError.value = '正常商品必须至少保留一张图片'
    message.warning(selectionError.value)
    return
  }

  selectedImages.value = selectedImages.value.filter((_, currentIndex) => currentIndex !== index)
  selectionError.value = ''
}

function toggleAssetSelection(image: ImageAsset) {
  const selectedIndex = selectedImages.value.findIndex((item) => item.id === image.id)
  if (selectedIndex >= 0) {
    removeSelectedImage(selectedIndex)
    return
  }

  selectedImages.value = [...selectedImages.value, toCandidate(image)]
  selectionError.value = ''
}

function moveSelectedImage(index: number, direction: -1 | 1) {
  const targetIndex = index + direction
  if (targetIndex < 0 || targetIndex >= selectedImages.value.length) return

  const nextImages = [...selectedImages.value]
  const currentImage = nextImages[index]
  const targetImage = nextImages[targetIndex]
  if (!currentImage || !targetImage) return

  nextImages[index] = targetImage
  nextImages[targetIndex] = currentImage
  selectedImages.value = nextImages
  selectionError.value = ''
}

function setPrimaryImage(index: number) {
  if (index <= 0) return
  const nextImages = [...selectedImages.value]
  const [targetImage] = nextImages.splice(index, 1)
  if (!targetImage) return

  nextImages.unshift(targetImage)
  selectedImages.value = nextImages
  selectionError.value = ''
}

// ============ 保存商品图片关系 ============
async function submitImages() {
  if (isSubmitting.value || !isDirty.value) return
  selectionError.value = ''

  if (props.product.status === 'active' && !selectedImages.value.length) {
    selectionError.value = '正常商品必须至少保留一张图片'
    return
  }

  isSubmitting.value = true
  try {
    const result = await updateProductImages(props.product.id, {
      image_ids: selectedImages.value.map((image) => image.id),
    })
    closeAfterSave()
    message.success(result.message)
    emit('saved', result.data)
  } catch (error) {
    if (getApiErrorStatus(error) === 404) {
      closeAfterSave()
      emit('not-found', props.product.id)
      return
    }

    const fieldErrors = getApiFieldErrors(error)
    selectionError.value = fieldErrors.image_ids || getApiErrorMessage(error)
  } finally {
    isSubmitting.value = false
  }
}
</script>

<template>
  <AppModal :model-value="modelValue" title="管理商品图片" size="wide" :close-disabled="isSubmitting" keep-mounted
    initial-focus=".image-picker-search input" @update:model-value="handleModelUpdate">
    <form class="product-image-form" @submit.prevent="submitImages">
      <section class="selected-section" aria-labelledby="selected-product-images">
        <div class="section-heading">
          <div>
            <h3 id="selected-product-images">已选图片（{{ selectedImages.length }}）</h3>
            <p>图片顺序就是商品展示顺序，第一张自动作为主图。</p>
          </div>
          <AppStatusBadge v-if="product.status === 'active'" variant="success">正常商品至少保留一张</AppStatusBadge>
        </div>

        <div v-if="selectedImages.length" class="selected-image-grid">
          <article v-for="(image, index) in selectedImages" :key="image.id" class="selected-image-card">
            <div class="selected-image-preview">
              <span v-if="!loadedSelectedImageIds.has(image.id) && !failedSelectedImageIds.has(image.id)"
                class="image-skeleton" aria-hidden="true"></span>
              <img v-if="!failedSelectedImageIds.has(image.id)" :src="getImageThumbnailUrl(image)"
                :alt="image.original_filename || `商品图片 ${index + 1}`"
                :class="{ 'is-loaded': loadedSelectedImageIds.has(image.id) }" loading="lazy" decoding="async"
                fetchpriority="low" @load="markSelectedImageLoaded(image.id)"
                @error="markSelectedImageFailed(image.id)" />
              <span v-else class="image-fallback" role="img"
                :aria-label="`${image.original_filename || `商品图片 ${index + 1}`} 加载失败`">
                <i class="bi bi-image" aria-hidden="true"></i>
              </span>
              <span class="image-order">{{ index + 1 }}</span>
              <AppStatusBadge v-if="index === 0" class="primary-badge" variant="info">主图</AppStatusBadge>
            </div>
            <div class="selected-image-actions" role="group" :aria-label="`${image.original_filename || `图片 ${index + 1}`} 排序操作`">
              <AppIconButton label="向前移动" size="small" :disabled="isSubmitting || index === 0"
                @click="moveSelectedImage(index, -1)">
                <i class="bi bi-arrow-left" aria-hidden="true"></i>
              </AppIconButton>
              <AppIconButton label="向后移动" size="small"
                :disabled="isSubmitting || index === selectedImages.length - 1" @click="moveSelectedImage(index, 1)">
                <i class="bi bi-arrow-right" aria-hidden="true"></i>
              </AppIconButton>
              <AppIconButton label="设为主图" size="small" :active="index === 0"
                :disabled="isSubmitting || index === 0" @click="setPrimaryImage(index)">
                <i class="bi bi-star" aria-hidden="true"></i>
              </AppIconButton>
              <AppIconButton label="移除商品图片" size="small" variant="danger"
                :disabled="isSubmitting || (product.status === 'active' && selectedImages.length === 1)"
                @click="removeSelectedImage(index)">
                <i class="bi bi-x-lg" aria-hidden="true"></i>
              </AppIconButton>
            </div>
          </article>
        </div>
        <AppDataState v-else title="尚未选择商品图片" description="从下方公共图片资源中选择；草稿和停用商品允许保存为空。"
          icon="bi bi-images" compact embedded />
        <p v-if="selectionError" class="selection-error" role="alert">{{ selectionError }}</p>
      </section>

      <ImageAssetPicker v-if="hasOpenedPicker && canBrowseAssets" :selected-ids="selectedImageIds"
        :disabled="isSubmitting"
        @toggle="toggleAssetSelection" />
      <AppDataState v-else-if="hasOpenedPicker" title="没有图片资源查看权限"
        description="仍可调整或移除当前商品图片；添加公共图片需要 assets.view 权限。" icon="bi bi-shield-lock"
        compact embedded />
    </form>

    <template #footer>
      <AppButton variant="secondary" :disabled="isSubmitting" @click="requestClose">取消</AppButton>
      <AppButton :loading="isSubmitting" loading-text="正在保存" :disabled="!isDirty" @click="submitImages">保存商品图片</AppButton>
    </template>
  </AppModal>

  <AppConfirmModal v-model="isDiscardOpen" title="放弃图片修改" heading="确定关闭图片管理？"
    description="尚未保存的商品图片顺序和选择将会丢失。" confirm-text="放弃修改" variant="warning"
    @confirm="discardChanges" />
</template>

<style scoped>
.product-image-form,
.selected-section,
.selected-image-card {
  display: grid;
}

.product-image-form {
  gap: var(--space-6);
}

.selected-section {
  gap: var(--space-3);
}

.section-heading,
.selected-image-actions {
  display: flex;
  align-items: center;
}

.section-heading {
  min-width: 0;
  justify-content: space-between;
  gap: var(--space-3);
}

.section-heading h3,
.section-heading p,
.selection-error {
  margin: 0;
}

.section-heading h3 {
  color: var(--color-heading);
  font-size: var(--font-size-body);
}

.section-heading p {
  color: var(--color-text-muted);
  font-size: var(--font-size-secondary);
}

.selected-image-grid {
  display: grid;
  gap: var(--space-2);
  grid-template-columns: repeat(auto-fill, minmax(156px, 1fr));
}

.selected-image-card {
  min-width: 0;
  gap: var(--space-2);
  padding: var(--space-2);
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-card);
  background: var(--color-surface);
}

.selected-image-preview {
  position: relative;
  display: grid;
  overflow: hidden;
  aspect-ratio: 1;
  border-radius: var(--radius-control);
  background: var(--color-surface-muted);
  place-items: center;
}

.selected-image-preview img {
  position: relative;
  z-index: 1;
  display: block;
  width: 100%;
  height: 100%;
  object-fit: contain;
  opacity: 0;
  transition: opacity 120ms ease;
}

.selected-image-preview img.is-loaded {
  opacity: 1;
}

.image-skeleton {
  position: absolute;
  inset: 0;
  background: linear-gradient(100deg,
      var(--color-surface-muted) 30%,
      var(--color-surface) 50%,
      var(--color-surface-muted) 70%);
  background-size: 220% 100%;
  animation: product-image-skeleton 1.4s ease infinite;
}

.image-fallback {
  display: grid;
  width: 100%;
  height: 100%;
  color: var(--color-text-muted);
  background: var(--color-surface-muted);
  place-items: center;
}

@keyframes product-image-skeleton {
  to {
    background-position: -220% 0;
  }
}

.image-order,
.primary-badge {
  position: absolute;
  z-index: 2;
}

.image-order {
  top: var(--space-2);
  left: var(--space-2);
  display: grid;
  width: 26px;
  height: 26px;
  border-radius: var(--radius-round);
  color: var(--color-heading);
  background: var(--color-surface);
  box-shadow: var(--shadow-card);
  font-size: var(--font-size-caption);
  font-weight: 700;
  place-items: center;
}

.primary-badge {
  top: var(--space-2);
  right: var(--space-2);
}

.selected-image-actions {
  justify-content: space-between;
  gap: var(--space-1);
  margin-top: var(--space-1);
  padding-top: var(--space-1);
  border-top: 1px solid var(--color-divider);
}

.selection-error {
  color: var(--color-danger);
  font-size: var(--font-size-secondary);
}

@media (max-width: 760px) {
  .selected-image-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 640px) {
  .section-heading {
    align-items: stretch;
    flex-direction: column;
  }
}

@media (prefers-reduced-motion: reduce) {
  .selected-image-preview img {
    transition-duration: .01ms !important;
  }

  .image-skeleton {
    animation: none;
  }
}
</style>
