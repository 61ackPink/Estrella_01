<script setup lang="ts">
// 这个组件负责：稳定展示商品附件，并按独立权限提供访问、新增、编辑和删除操作。

import { computed, onUnmounted, reactive, ref, watch } from 'vue'

import { getApiErrorMessage, getApiErrorStatus } from '@/api/error'
import AppButton from '@/components/actions/AppButton.vue'
import AppIconButton from '@/components/actions/AppIconButton.vue'
import AppDataRegion from '@/components/data-display/AppDataRegion.vue'
import AppDataState from '@/components/data-display/AppDataState.vue'
import AppPagination from '@/components/data-display/AppPagination.vue'
import AppStatusBadge from '@/components/data-display/AppStatusBadge.vue'
import AppConfirmModal from '@/components/overlays/AppConfirmModal.vue'
import AppModal from '@/components/overlays/AppModal.vue'
import { useMessage } from '@/composables/useMessage'
import {
  accessProductAttachment,
  deleteProductAttachment,
  getProductAttachmentList,
} from '@/modules/products/api'
import type { ProductAttachment, ProductListItem } from '@/modules/products/types'
import { usePermissionStore } from '@/stores/permission'
import ProductAttachmentFormDialog from './ProductAttachmentFormDialog.vue'

const props = defineProps<{
  modelValue: boolean
  product: ProductListItem
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  changed: []
  'not-found': [productId: number]
}>()

const message = useMessage()
const permissionStore = usePermissionStore()
// 三项附件权限彼此独立，不能用“管理”推导“查看”或“访问”。
const canView = computed(() => permissionStore.hasPermission('products.view_attachments'))
const canAccess = computed(() => permissionStore.hasPermission('products.access_attachments'))
const canManage = computed(() => permissionStore.hasPermission('products.manage_attachments'))
const attachments = ref<ProductAttachment[]>([])
const isLoading = ref(false)
const isUpdating = ref(false)
const hasLoaded = ref(false)
const errorMessage = ref('')
const contentVersion = ref(0)
const pagination = reactive({
  count: 0,
  page: 1,
  pageSize: 20,
  totalPages: 1,
})
const isFormOpen = ref(false)
const isFormMounted = ref(false)
const formMode = ref<'create' | 'edit'>('create')
const formAttachment = ref<ProductAttachment | null>(null)
const deleteTarget = ref<ProductAttachment | null>(null)
const isDeleteOpen = ref(false)
const isDeleteSubmitting = ref(false)
const deleteErrorMessage = ref('')
const accessingAttachmentId = ref<number | null>(null)
const isParentSuspended = ref(false)
const pendingChild = ref<'form' | 'delete' | null>(null)
let latestRequestId = 0

const productLabel = computed(() => (
  props.product.name_zh || props.product.sku || `商品 #${props.product.id}`
))

async function loadAttachments(options: { background?: boolean } = {}) {
  if (!props.modelValue || !canView.value) return

  const requestId = ++latestRequestId
  const background = options.background === true && hasLoaded.value
  if (background) isUpdating.value = true
  else isLoading.value = true
  errorMessage.value = ''

  try {
    const response = await getProductAttachmentList(props.product.id, {
      page: pagination.page,
      page_size: pagination.pageSize,
    })
    if (requestId !== latestRequestId) return

    attachments.value = response.data.results
    pagination.count = response.data.count
    pagination.page = response.data.page
    pagination.pageSize = response.data.page_size
    pagination.totalPages = response.data.total_pages
    hasLoaded.value = true
    contentVersion.value += 1
  } catch (error) {
    if (requestId !== latestRequestId) return
    if (getApiErrorStatus(error) === 404) {
      emit('update:modelValue', false)
      emit('not-found', props.product.id)
      return
    }

    if (background) message.error(getApiErrorMessage(error))
    else errorMessage.value = getApiErrorMessage(error)
  } finally {
    if (requestId === latestRequestId) {
      isLoading.value = false
      isUpdating.value = false
    }
  }
}

function resetDialog() {
  latestRequestId += 1
  attachments.value = []
  hasLoaded.value = false
  errorMessage.value = ''
  isLoading.value = false
  isUpdating.value = false
  Object.assign(pagination, { count: 0, page: 1, pageSize: 20, totalPages: 1 })
  isFormOpen.value = false
  isFormMounted.value = false
  formAttachment.value = null
  deleteTarget.value = null
  isDeleteOpen.value = false
  deleteErrorMessage.value = ''
  accessingAttachmentId.value = null
  isParentSuspended.value = false
  pendingChild.value = null
}

watch(
  [() => props.modelValue, () => props.product.id, canView],
  ([isOpen]) => {
    if (!isOpen) {
      resetDialog()
      return
    }

    resetDialog()
    if (canView.value) void loadAttachments()
  },
  { immediate: true },
)

function changePage(page: number) {
  if (page === pagination.page || isLoading.value || isUpdating.value) return
  pagination.page = page
  void loadAttachments()
}

function beginChildHandoff(child: 'form' | 'delete') {
  pendingChild.value = child
  isParentSuspended.value = true
}

function handleParentSuspended() {
  // 父级面板完成统一 180ms 退场后再打开子级，遮罩和滚动锁始终保留。
  if (pendingChild.value === 'form') {
    isFormMounted.value = true
    isFormOpen.value = true
  } else if (pendingChild.value === 'delete') {
    isDeleteOpen.value = true
  }
  pendingChild.value = null
}

function handleFormModelUpdate(value: boolean) {
  isFormOpen.value = value
}

function handleFormAfterLeave() {
  isFormMounted.value = false
  formAttachment.value = null
  if (props.modelValue) isParentSuspended.value = false
}

function handleDeleteModelUpdate(value: boolean) {
  isDeleteOpen.value = value
}

function handleDeleteAfterLeave() {
  deleteTarget.value = null
  if (props.modelValue) isParentSuspended.value = false
}

function openCreateForm() {
  if (!canManage.value) return
  formMode.value = 'create'
  formAttachment.value = null
  beginChildHandoff('form')
}

function openEditForm(attachment: ProductAttachment) {
  if (!canManage.value) return
  formMode.value = 'edit'
  formAttachment.value = attachment
  beginChildHandoff('form')
}

async function handleAttachmentSaved() {
  isFormOpen.value = false
  message.success(formMode.value === 'create' ? '商品附件已新增' : '商品附件信息已更新')
  emit('changed')

  if (canView.value) {
    if (formMode.value === 'create') pagination.page = 1
    await loadAttachments({ background: hasLoaded.value })
  }
}

function openDeleteConfirm(attachment: ProductAttachment) {
  if (!canManage.value) return
  deleteTarget.value = attachment
  deleteErrorMessage.value = ''
  beginChildHandoff('delete')
}

async function submitDelete() {
  const attachment = deleteTarget.value
  if (!attachment || isDeleteSubmitting.value || !canManage.value) return

  isDeleteSubmitting.value = true
  deleteErrorMessage.value = ''
  try {
    const response = await deleteProductAttachment(props.product.id, attachment.id)
    isDeleteOpen.value = false
    message.success(response.message)
    emit('changed')
    if (attachments.value.length === 1 && pagination.page > 1) pagination.page -= 1
    await loadAttachments({ background: hasLoaded.value })
  } catch (error) {
    if (getApiErrorStatus(error) === 404) {
      isDeleteOpen.value = false
      message.warning('附件不存在或已经被删除')
      await loadAttachments({ background: hasLoaded.value })
      return
    }
    deleteErrorMessage.value = getApiErrorMessage(error)
  } finally {
    isDeleteSubmitting.value = false
  }
}

function triggerBlobDownload(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  window.setTimeout(() => URL.revokeObjectURL(url), 30_000)
}

function openAuthorizedUrl(url: string, preparedWindow: Window | null) {
  if (preparedWindow) {
    preparedWindow.location.replace(url)
    return
  }

  const link = document.createElement('a')
  link.href = url
  link.target = '_blank'
  link.rel = 'noopener noreferrer'
  document.body.appendChild(link)
  link.click()
  link.remove()
}

async function accessAttachment(attachment: ProductAttachment) {
  if (!canAccess.value || accessingAttachmentId.value !== null) return

  // 异步拿到签名地址后再 window.open 容易被浏览器拦截，先同步准备空窗口；
  // 如果后端直接返回本地文件流，则关闭空窗口并改用 Blob 下载。
  const preparedWindow = window.open('about:blank', '_blank')
  if (preparedWindow) {
    preparedWindow.opener = null
    preparedWindow.document.title = '正在准备附件'
  }

  accessingAttachmentId.value = attachment.id
  try {
    const delivery = await accessProductAttachment(props.product.id, attachment.id)
    if (delivery.kind === 'url') {
      openAuthorizedUrl(delivery.data.url, preparedWindow)
    } else {
      preparedWindow?.close()
      triggerBlobDownload(delivery.blob, delivery.filename || attachment.original_filename)
    }
  } catch (error) {
    preparedWindow?.close()
    if (getApiErrorStatus(error) === 404) {
      message.warning('附件不存在、已被删除或私有文件已失效')
      if (canView.value) await loadAttachments({ background: hasLoaded.value })
    } else {
      message.error(getApiErrorMessage(error))
    }
  } finally {
    accessingAttachmentId.value = null
  }
}

function formatFileSize(size: number | null) {
  if (size === null) return '外部链接'
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`
  return `${(size / (1024 * 1024)).toFixed(1)} MB`
}

function formatDate(value: string) {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(date)
}

function getUpdatedBy(attachment: ProductAttachment) {
  return attachment.updated_by_nickname || attachment.updated_by_username || '未记录'
}

function handleNestedNotFound() {
  isFormOpen.value = false
  emit('update:modelValue', false)
  emit('not-found', props.product.id)
}

onUnmounted(() => {
  latestRequestId += 1
})
</script>

<template>
  <AppModal :model-value="modelValue" title="商品附件" size="large" :body-scroll="false"
    :suspended="isParentSuspended"
    :close-disabled="isDeleteSubmitting" @update:model-value="emit('update:modelValue', $event)"
    @after-suspend="handleParentSuspended">
    <div class="attachment-manager">
      <header class="attachment-toolbar">
        <div>
          <strong>{{ productLabel }}</strong>
          <span>{{ product.sku || '暂无 SKU' }}</span>
        </div>
        <AppButton v-if="canManage" @click="openCreateForm">
          <template #icon><i class="bi bi-plus-lg" aria-hidden="true"></i></template>
          新增附件
        </AppButton>
      </header>

      <AppDataState v-if="!canView" title="当前账号不能查看附件列表"
        :description="canManage ? '你仍可以新增附件，但无法读取或管理已有附件。' : '请联系管理员授予商品附件查看权限。'"
        icon="bi bi-shield-lock" fill />

      <AppDataRegion v-else :loading="isLoading && !hasLoaded" :updating="isUpdating"
        :error="errorMessage" :empty="hasLoaded && attachments.length === 0"
        :content-key="contentVersion" loading-title="正在加载商品附件"
        loading-description="正在获取附件安全元数据，不会提前请求私有访问地址。"
        error-title="商品附件加载失败" empty-title="暂无商品附件"
        empty-description="可以上传私有文件，或保存一个外部附件链接。" empty-icon="bi bi-paperclip"
        aria-label="商品附件列表" scrollable @retry="loadAttachments">
        <div class="attachment-list">
          <article v-for="attachment in attachments" :key="attachment.id" class="attachment-card">
            <div class="attachment-icon" aria-hidden="true">
              <i :class="attachment.source_type === 'file' ? 'bi bi-file-earmark-lock' : 'bi bi-link-45deg'"></i>
            </div>

            <div class="attachment-main">
              <div class="attachment-title-row">
                <strong :title="attachment.name">{{ attachment.name }}</strong>
                <AppStatusBadge variant="neutral">{{ attachment.attachment_type_label }}</AppStatusBadge>
              </div>
              <div class="attachment-meta">
                <span>{{ attachment.source_type_label }}</span>
                <span>{{ formatFileSize(attachment.file_size) }}</span>
                <span v-if="attachment.original_filename" :title="attachment.original_filename">
                  {{ attachment.original_filename }}
                </span>
              </div>
              <p v-if="attachment.notes">{{ attachment.notes }}</p>
              <small>更新于 {{ formatDate(attachment.updated_at) }} · {{ getUpdatedBy(attachment) }}</small>
            </div>

            <div v-if="canAccess || canManage" class="attachment-actions">
              <AppIconButton v-if="canAccess" :label="`访问附件：${attachment.name}`"
                :loading="accessingAttachmentId === attachment.id"
                :disabled="accessingAttachmentId !== null && accessingAttachmentId !== attachment.id"
                @click="accessAttachment(attachment)">
                <i class="bi bi-box-arrow-up-right" aria-hidden="true"></i>
              </AppIconButton>
              <AppIconButton v-if="canManage" :label="`编辑附件：${attachment.name}`"
                @click="openEditForm(attachment)">
                <i class="bi bi-pencil" aria-hidden="true"></i>
              </AppIconButton>
              <AppIconButton v-if="canManage" :label="`删除附件：${attachment.name}`" variant="danger"
                @click="openDeleteConfirm(attachment)">
                <i class="bi bi-trash" aria-hidden="true"></i>
              </AppIconButton>
            </div>
          </article>
        </div>

        <template #footer>
          <AppPagination :current-page="pagination.page" :total-pages="pagination.totalPages"
            :total-items="pagination.count" :page-size="pagination.pageSize" item-label="个附件"
            :disabled="isUpdating" variant="integrated" @change="changePage" />
        </template>
      </AppDataRegion>
    </div>
  </AppModal>

  <ProductAttachmentFormDialog v-if="isFormMounted" :model-value="isFormOpen" :mode="formMode"
    :product="product" :attachment="formAttachment" @saved="handleAttachmentSaved"
    handoff @update:model-value="handleFormModelUpdate" @after-leave="handleFormAfterLeave"
    @not-found="handleNestedNotFound" />

  <AppConfirmModal v-if="deleteTarget" :model-value="isDeleteOpen" title="删除商品附件"
    heading="确认永久删除这个附件？" :subject="deleteTarget.name"
    :description="deleteTarget.source_type === 'file'
      ? '删除后附件记录和私有文件都会被清理，且无法恢复。'
      : '删除后外部链接附件记录将被移除，且无法恢复。'"
    icon="bi bi-trash" variant="danger" confirm-text="确认删除" :loading="isDeleteSubmitting"
    loading-text="正在删除" handoff keep-mounted @update:model-value="handleDeleteModelUpdate"
    @after-leave="handleDeleteAfterLeave" @confirm="submitDelete">
    <p v-if="deleteErrorMessage" class="delete-error" role="alert">{{ deleteErrorMessage }}</p>
  </AppConfirmModal>
</template>

<style scoped>
.attachment-manager {
  display: flex;
  width: 100%;
  height: min(66vh, 620px);
  min-height: 0;
  flex: 1 1 auto;
  flex-direction: column;
}

.attachment-toolbar,
.attachment-title-row,
.attachment-meta,
.attachment-actions {
  display: flex;
  align-items: center;
}

.attachment-toolbar {
  justify-content: space-between;
  gap: var(--space-4);
  padding-bottom: var(--space-4);
  border-bottom: 1px solid var(--color-divider);
}

.attachment-toolbar > div {
  display: grid;
  min-width: 0;
  gap: 3px;
}

.attachment-toolbar strong,
.attachment-toolbar span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.attachment-toolbar span {
  color: var(--color-text-muted);
  font-size: var(--font-size-secondary);
}

.attachment-list {
  display: grid;
  gap: var(--space-3);
  padding: var(--space-4) 2px;
}

.attachment-card {
  display: grid;
  min-width: 0;
  grid-template-columns: 44px minmax(0, 1fr) auto;
  align-items: center;
  gap: var(--space-3);
  padding: var(--space-4);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-card);
  background: var(--color-surface);
  transition: var(--transition-hover);
}

.attachment-card:hover {
  border-color: var(--color-hover-border);
  box-shadow: var(--shadow-card-hover);
}

.attachment-icon {
  display: grid;
  width: 44px;
  height: 44px;
  border-radius: var(--radius-control);
  color: var(--color-primary);
  background: var(--color-primary-soft);
  font-size: 20px;
  place-items: center;
}

.attachment-main {
  display: grid;
  min-width: 0;
  gap: 6px;
}

.attachment-title-row {
  min-width: 0;
  gap: var(--space-2);
}

.attachment-title-row strong {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.attachment-meta {
  min-width: 0;
  flex-wrap: wrap;
  gap: 5px var(--space-3);
  color: var(--color-text-secondary);
  font-size: var(--font-size-secondary);
}

.attachment-meta span {
  max-width: 280px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.attachment-main p,
.attachment-main small {
  margin: 0;
}

.attachment-main p {
  color: var(--color-text-secondary);
  line-height: 1.55;
  white-space: pre-wrap;
}

.attachment-main small {
  color: var(--color-text-muted);
}

.attachment-actions {
  gap: var(--space-1);
}

.delete-error {
  margin: 0;
  color: var(--color-danger);
}

@media (max-width: 640px) {
  .attachment-manager {
    height: calc(100dvh - 184px);
  }

  .attachment-toolbar {
    align-items: stretch;
    flex-direction: column;
  }

  .attachment-card {
    grid-template-columns: 40px minmax(0, 1fr);
    align-items: start;
    padding: var(--space-3);
  }

  .attachment-icon {
    width: 40px;
    height: 40px;
  }

  .attachment-actions {
    grid-column: 1 / -1;
    justify-content: flex-end;
    border-top: 1px solid var(--color-divider);
    padding-top: var(--space-2);
  }

  .attachment-title-row {
    align-items: flex-start;
    flex-direction: column;
  }

}
</style>
