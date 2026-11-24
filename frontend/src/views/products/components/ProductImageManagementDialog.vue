<script setup lang="ts">
// 这个弹窗负责：从公共图片资源中选择商品图片、调整顺序并把第一张保存为主图

import { computed, ref, watch } from 'vue'

import { getApiErrorMessage, getApiErrorStatus, getApiFieldErrors } from '@/api/error'
import AppButton from '@/components/actions/AppButton.vue'
import AppIconButton from '@/components/actions/AppIconButton.vue'
import AppDataState from '@/components/data-display/AppDataState.vue'
import AppStatusBadge from '@/components/data-display/AppStatusBadge.vue'
import AppSortableStrip from '@/components/forms/AppSortableStrip.vue'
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
  const nextSelectedImages = [...props.product.images]
    .sort((first, second) => first.sort_order - second.sort_order)
    .map(toCandidate)
  const nextSelectedIds = new Set(nextSelectedImages.map((image) => image.id))

  selectedImages.value = nextSelectedImages
  selectionError.value = ''
  // 弹窗 keep-mounted 时浏览器可能直接复用已完成的图片，不会再次触发 load。
  // 保留仍在当前商品中的成功状态，避免图片已缓存但因透明度为 0 而显示为空白。
  loadedSelectedImageIds.value = new Set(
    [...loadedSelectedImageIds.value].filter((imageId) => nextSelectedIds.has(imageId)),
  )
  // 失败状态在每次打开时清空，让网络恢复后的资源可以重新尝试加载。
  failedSelectedImageIds.value = new Set()
  captureInitialState()
}

function markSelectedImageLoaded(imageId: number) {
  loadedSelectedImageIds.value = new Set(loadedSelectedImageIds.value).add(imageId)
  if (failedSelectedImageIds.value.has(imageId)) {
    const nextFailedIds = new Set(failedSelectedImageIds.value)
    nextFailedIds.delete(imageId)
    failedSelectedImageIds.value = nextFailedIds
  }
}

function markSelectedImageFailed(imageId: number) {
  if (loadedSelectedImageIds.value.has(imageId)) {
    const nextLoadedIds = new Set(loadedSelectedImageIds.value)
    nextLoadedIds.delete(imageId)
    loadedSelectedImageIds.value = nextLoadedIds
  }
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

function reorderSelectedImage(index: number, targetIndex: number) {
  if (index === targetIndex) return
  const nextImages = [...selectedImages.value]
  const [currentImage] = nextImages.splice(index, 1)
  if (!currentImage) return
  nextImages.splice(targetIndex, 0, currentImage)
  selectedImages.value = nextImages
  selectionError.value = ''
}

function getSelectedImage(index: number) {
  return selectedImages.value[index] as ProductImageCandidate
}

function getSelectedImageLabel(_imageId: string | number, index: number) {
  const image = selectedImages.value[index]
  return image?.original_filename || `商品图片 ${index + 1}`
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
            <p>直接拖动图片调整展示顺序，第一张自动作为主图。</p>
          </div>
          <AppStatusBadge v-if="product.status === 'active'" variant="success">正常商品至少保留一张</AppStatusBadge>
        </div>

        <div class="selected-images-stage">
          <AppSortableStrip v-if="selectedImages.length" class="selected-sortable-strip"
            :item-keys="selectedImageIds" label="已选商品图片顺序" item-width="120px"
            :item-label="getSelectedImageLabel" :disabled="isSubmitting" @reorder="reorderSelectedImage">
            <template #item="{ index }">
              <div class="selected-image-preview">
                <span v-if="!loadedSelectedImageIds.has(getSelectedImage(index).id)
                  && !failedSelectedImageIds.has(getSelectedImage(index).id)"
                  class="image-skeleton" aria-hidden="true"></span>
                <img v-if="!failedSelectedImageIds.has(getSelectedImage(index).id)"
                  :src="getImageThumbnailUrl(getSelectedImage(index))"
                  :alt="getSelectedImage(index).original_filename || `商品图片 ${index + 1}`"
                  :class="{ 'is-loaded': loadedSelectedImageIds.has(getSelectedImage(index).id) }" loading="eager"
                  decoding="async" draggable="false" @load="markSelectedImageLoaded(getSelectedImage(index).id)"
                  @error="markSelectedImageFailed(getSelectedImage(index).id)" />
                <span v-else class="image-fallback" role="img"
                  :aria-label="`${getSelectedImage(index).original_filename || `商品图片 ${index + 1}`} 加载失败`">
                  <i class="bi bi-image" aria-hidden="true"></i>
                </span>
                <span class="image-order">{{ index + 1 }}</span>
                <AppStatusBadge v-if="index === 0" class="primary-badge" variant="info">主图</AppStatusBadge>
                <AppIconButton class="remove-image-button" label="移除商品图片" size="compact" variant="floating"
                  :disabled="isSubmitting || (product.status === 'active' && selectedImages.length === 1)"
                  data-sortable-ignore @pointerdown.stop @click="removeSelectedImage(index)">
                  <i class="bi bi-x-lg" aria-hidden="true"></i>
                </AppIconButton>
              </div>
            </template>
          </AppSortableStrip>
          <AppDataState v-else class="selected-empty-state" title="尚未选择商品图片"
            description="从下方公共图片资源中选择；草稿和停用商品允许保存为空。" icon="bi bi-images" compact embedded />
        </div>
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
.selected-section {
  display: grid;
}

.product-image-form {
  gap: var(--space-6);
}

.selected-section {
  gap: var(--space-2);
}

.selected-images-stage {
  width: 100%;
  height: 126px;
  min-width: 0;
}

.selected-sortable-strip,
.selected-empty-state {
  height: 100%;
}

.selected-empty-state {
  gap: var(--space-1);
  padding: var(--space-2);
}

.selected-empty-state :deep(.state-icon) {
  width: 36px;
  height: 36px;
  margin-bottom: 0;
  font-size: var(--font-size-body);
}

.selected-empty-state :deep(p) {
  line-height: 1.4;
}

.section-heading {
  display: flex;
  align-items: center;
}

.section-heading {
  min-width: 0;
  justify-content: space-between;
  gap: var(--space-3);
}

.section-heading > div {
  display: flex;
  min-width: 0;
  align-items: baseline;
  gap: var(--space-2);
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

.selected-image-preview {
  position: relative;
  display: grid;
  aspect-ratio: 1;
  overflow: hidden;
  border: 1px solid var(--color-divider);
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
  bottom: var(--space-1);
  left: var(--space-1);
}

.remove-image-button {
  position: absolute;
  z-index: 2;
  right: var(--space-1);
  top: var(--space-1);
}

.selection-error {
  color: var(--color-danger);
  font-size: var(--font-size-secondary);
}

@media (max-width: 640px) {
  .section-heading {
    align-items: stretch;
    flex-direction: column;
  }

  .section-heading > div {
    align-items: flex-start;
    flex-direction: column;
    gap: 0;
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
