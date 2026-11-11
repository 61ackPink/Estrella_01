<script setup lang="ts">
// 页面管理页面，负责维护后台目录、页面路由、显示状态和层级关系

import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue'

import { getApiErrorMessage, getApiFieldErrors } from '@/api/error'
import AppModal from '@/components/common/AppModal.vue'
import AppConfirmModal from '@/components/common/AppConfirmModal.vue'
import AppIconPicker from '@/components/common/AppIconPicker.vue'
import AppRefreshButton from '@/components/common/AppRefreshButton.vue'
import AppSelect from '@/components/common/AppSelect.vue'
import AppStatCard from '@/components/common/AppStatCard.vue'
import AppStatusBadge from '@/components/common/AppStatusBadge.vue'
import AppTabs from '@/components/common/AppTabs.vue'
import { useMessage } from '@/composables/useMessage'
import { useFormModalGuard } from '@/composables/useFormModalGuard'
import { useStoredViewMode } from '@/composables/useStoredViewMode'
import { createPage, deletePage, getPageDetail, getPageList, getPageTree, updatePage } from '@/modules/rbac/api'
import type { PageItem, PageNode, PagePayload, PageType } from '@/modules/rbac/types'
import { pageComponentOptions } from '@/router/pageComponents'
import { usePermissionStore } from '@/stores/permission'

type TypeFilter = 'all' | PageType
type StatusFilter = 'all' | 'active' | 'disabled'
type FormMode = 'create' | 'edit'

const pages = ref<PageItem[]>([])
const pageTree = ref<PageNode[]>([])
const isLoading = ref(false)
const isUpdating = ref(false)
const hasLoaded = ref(false)
const errorMessage = ref('')
const searchKeyword = ref('')
const typeFilter = ref<TypeFilter>('all')
const statusFilter = ref<StatusFilter>('all')
const viewMode = useStoredViewMode('estrella.page-management.view-mode')
const currentPage = ref(1)
const pageSize = ref(12)
const count = ref(0)
const totalPages = ref(1)
const contentVersion = ref(0)
const stats = reactive({ total: 0, directories: 0, pages: 0 })

const message = useMessage()
const permissionStore = usePermissionStore()
let searchTimer: ReturnType<typeof setTimeout> | null = null
let latestRequestId = 0

const canCreate = computed(() => permissionStore.hasPermission('pages.create'))
const canUpdate = computed(() => permissionStore.hasPermission('pages.update'))
const canDelete = computed(() => permissionStore.hasPermission('pages.delete'))

const typeTabs: Array<{ label: string; value: TypeFilter }> = [
  { label: '全部', value: 'all' },
  { label: '目录', value: 'directory' },
  { label: '页面', value: 'page' },
]
const pageSizeOptions = [
  { label: '每页 8 条', value: '8' },
  { label: '每页 12 条', value: '12' },
  { label: '每页 20 条', value: '20' },
]
const statusOptions = [
  { label: '全部状态', value: 'all' },
  { label: '正常', value: 'active' },
  { label: '已停用', value: 'disabled' },
]
const pageDescription = computed(() => {
  if (!count.value) return '共 0 个页面'
  const start = (currentPage.value - 1) * pageSize.value + 1
  const end = Math.min(currentPage.value * pageSize.value, count.value)
  return `显示 ${start}-${end}，共 ${count.value} 个页面`
})

function flattenTree(nodes: PageNode[], depth = 0): Array<PageNode & { depth: number }> {
  return nodes.flatMap((node) => [{ ...node, depth }, ...flattenTree(node.children, depth + 1)])
}

const parentOptions = computed(() => [
  { label: '不选择上级目录', value: '' },
  ...flattenTree(pageTree.value)
    .filter((item) => item.page_type === 'directory' && item.id !== editingPage.value?.id)
    .map((item) => ({ label: `${'　'.repeat(item.depth)}${item.name}`, value: String(item.id) })),
])

const hierarchyMap = computed(() => {
  const result = new Map<number, { depth: number; path: string[]; order: number; rootId: number }>()
  let order = 0
  const walk = (nodes: PageNode[], parentPath: string[] = [], depth = 0, rootId?: number) => {
    nodes.forEach((node) => {
      const path = [...parentPath, node.name]
      const currentRootId = rootId ?? node.id
      result.set(node.id, { depth, path, order: order++, rootId: currentRootId })
      walk(node.children, path, depth + 1, currentRootId)
    })
  }
  walk(pageTree.value)
  return result
})

const orderedPages = computed(() => [...pages.value].sort((first, second) => {
  const firstOrder = hierarchyMap.value.get(first.id)?.order ?? Number.MAX_SAFE_INTEGER
  const secondOrder = hierarchyMap.value.get(second.id)?.order ?? Number.MAX_SAFE_INTEGER
  return firstOrder - secondOrder || first.sort_order - second.sort_order || first.id - second.id
}))

function getHierarchy(pageItem: PageItem) {
  return hierarchyMap.value.get(pageItem.id) || {
    depth: pageItem.parent_id === null ? 0 : 1,
    path: pageItem.parent_name ? [pageItem.parent_name, pageItem.name] : [pageItem.name],
    order: Number.MAX_SAFE_INTEGER,
    rootId: pageItem.id,
  }
}

const pageGroups = computed(() => {
  const visibleIds = new Set(orderedPages.value.map((item) => item.id))
  const assignedIds = new Set<number>()
  const groups: Array<{ root: PageItem; children: PageItem[] }> = []

  orderedPages.value
    .filter((item) => item.parent_id === null)
    .forEach((root) => {
      const children = orderedPages.value.filter((item) => (
        item.id !== root.id && getHierarchy(item).rootId === root.id
      ))
      groups.push({ root, children })
      assignedIds.add(root.id)
      children.forEach((item) => assignedIds.add(item.id))
    })

  orderedPages.value
    .filter((item) => visibleIds.has(item.id) && !assignedIds.has(item.id))
    .forEach((item) => groups.push({ root: item, children: [] }))

  return groups
})

const collapsedGroupIds = ref(new Set<number>())
function toggleGroup(pageId: number) {
  const next = new Set(collapsedGroupIds.value)
  if (next.has(pageId)) next.delete(pageId)
  else next.add(pageId)
  collapsedGroupIds.value = next
}

async function loadStats() {
  try {
    const [all, directories, ordinaryPages] = await Promise.all([
      getPageList({ page: 1, page_size: 1 }),
      getPageList({ page_type: 'directory', page: 1, page_size: 1 }),
      getPageList({ page_type: 'page', page: 1, page_size: 1 }),
    ])
    stats.total = all.data.count
    stats.directories = directories.data.count
    stats.pages = ordinaryPages.data.count
  } catch {
    // 统计加载失败不影响页面列表继续使用。
  }
}

async function loadPages() {
  const requestId = ++latestRequestId
  const firstLoad = !hasLoaded.value
  if (firstLoad) isLoading.value = true
  else isUpdating.value = true
  errorMessage.value = ''
  try {
    const result = await getPageList({
      keyword: searchKeyword.value.trim() || undefined,
      page_type: typeFilter.value === 'all' ? undefined : typeFilter.value,
      is_active: statusFilter.value === 'all' ? undefined : statusFilter.value === 'active',
      page: currentPage.value,
      page_size: pageSize.value,
    })
    if (requestId !== latestRequestId) return
    pages.value = result.data.results
    count.value = result.data.count
    currentPage.value = result.data.page
    totalPages.value = Math.max(result.data.total_pages, 1)
    if (!firstLoad) contentVersion.value += 1
  } catch (error) {
    if (requestId !== latestRequestId) return
    pages.value = []
    errorMessage.value = getApiErrorMessage(error)
  } finally {
    if (requestId === latestRequestId) {
      isLoading.value = false
      isUpdating.value = false
      hasLoaded.value = true
    }
  }
}

async function loadTree() {
  try {
    const result = await getPageTree()
    pageTree.value = result.data
  } catch {
    pageTree.value = []
  }
}

function refreshData() {
  void Promise.all([loadPages(), loadStats(), loadTree()])
}
function changeType(value: TypeFilter) {
  if (typeFilter.value === value) return
  typeFilter.value = value
  currentPage.value = 1
}
function changePageSize(value: string | number) {
  pageSize.value = Number(value)
  currentPage.value = 1
}
function changeStatus(value: string | number) {
  statusFilter.value = String(value) as StatusFilter
  currentPage.value = 1
}
function changePage(value: number) {
  if (value < 1 || value > totalPages.value || value === currentPage.value) return
  currentPage.value = value
}

watch([typeFilter, statusFilter, pageSize, currentPage], () => void loadPages())
watch(searchKeyword, () => {
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(() => {
    currentPage.value = 1
    void loadPages()
  }, 260)
})

// ============ 查看页面详情 ============
const isDetailOpen = ref(false)
const isDetailLoading = ref(false)
const detailError = ref('')
const selectedPage = ref<PageItem | null>(null)

async function openPageDetail(pageItem: PageItem) {
  selectedPage.value = pageItem
  detailError.value = ''
  isDetailOpen.value = true
  isDetailLoading.value = true
  try {
    const result = await getPageDetail(pageItem.id)
    selectedPage.value = result.data
  } catch (error) {
    detailError.value = getApiErrorMessage(error)
  } finally {
    isDetailLoading.value = false
  }
}

// ============ 新建和编辑页面 ============
const isFormOpen = ref(false)
const formMode = ref<FormMode>('create')
const editingPage = ref<PageItem | null>(null)
const isFormSubmitting = ref(false)
const formErrors = ref<Record<string, string>>({})
const pageForm = reactive<PagePayload>({
  name: '', code: '', page_type: 'page', parent_id: null, route_path: '', icon: '', component_key: '', sort_order: 0, is_visible: true, is_active: true,
})
const pageFormElement = ref<HTMLFormElement | null>(null)
const {
  isDiscardOpen: isFormDiscardOpen,
  captureInitialState: captureFormInitialState,
  requestClose: requestCloseForm,
  handleModelUpdate: handleFormModelUpdate,
  discardChanges: discardFormChanges,
  closeAfterSave: closeFormAfterSave,
  focusFirstInvalidField,
} = useFormModalGuard({
  isOpen: isFormOpen,
  isSubmitting: isFormSubmitting,
  getSnapshot: () => ({ ...pageForm }),
})

function resetForm() {
  Object.assign(pageForm, { name: '', code: '', page_type: 'page', parent_id: null, route_path: '', icon: '', component_key: '', sort_order: 0, is_visible: true, is_active: true })
  formErrors.value = {}
}

function clearPageFieldError(field: string) {
  if (!formErrors.value[field]) return
  const nextErrors = { ...formErrors.value }
  delete nextErrors[field]
  formErrors.value = nextErrors
}

function updatePageType(value: string | number) {
  pageForm.page_type = String(value) as PageType

  if (pageForm.page_type === 'directory') {
    pageForm.component_key = null
    clearPageFieldError('component_key')
  }
}

function updatePageComponent(value: string | number) {
  pageForm.component_key = String(value) || null
  clearPageFieldError('component_key')
}
function openCreateModal() {
  formMode.value = 'create'
  editingPage.value = null
  resetForm()
  captureFormInitialState()
  isFormOpen.value = true
}
function openEditModal(pageItem: PageItem) {
  formMode.value = 'edit'
  editingPage.value = pageItem
  Object.assign(pageForm, {
    name: pageItem.name,
    code: pageItem.code,
    page_type: pageItem.page_type,
    parent_id: pageItem.parent_id,
    route_path: pageItem.route_path,
    icon: pageItem.icon,
    component_key: pageItem.component_key,
    sort_order: pageItem.sort_order,
    is_visible: pageItem.is_visible,
    is_active: pageItem.is_active,
  })
  formErrors.value = {}
  captureFormInitialState()
  isFormOpen.value = true
}
async function submitPageForm() {
  formErrors.value = {}
  if (!pageForm.name.trim() || !pageForm.code.trim() || (pageForm.page_type === 'page' && !pageForm.component_key)) {
    if (!pageForm.name.trim()) formErrors.value.name = '请填写页面名称'
    if (!pageForm.code.trim()) formErrors.value.code = '请填写页面编码'
    if (pageForm.page_type === 'page' && !pageForm.component_key) formErrors.value.component_key = '请选择前端组件'
    await focusFirstInvalidField(pageFormElement.value)
    return
  }
  isFormSubmitting.value = true
  try {
    const payload = { ...pageForm, name: pageForm.name.trim(), code: pageForm.code.trim(), route_path: pageForm.route_path.trim(), icon: pageForm.icon.trim(), component_key: pageForm.page_type === 'directory' ? null : pageForm.component_key }
    if (formMode.value === 'create') await createPage(payload)
    else if (editingPage.value) await updatePage(editingPage.value.id, payload)
    message.success(formMode.value === 'create' ? '页面创建成功' : '页面修改成功')
    closeFormAfterSave()
    await Promise.all([loadPages(), loadStats(), loadTree()])
  } catch (error) {
    const fieldErrors = getApiFieldErrors(error)
    formErrors.value = fieldErrors

    // 有具体字段错误时直接标记输入框，不再重复弹出笼统的 error。
    if (!Object.keys(fieldErrors).length) {
      message.error(getApiErrorMessage(error))
    } else {
      await focusFirstInvalidField(pageFormElement.value)
    }
  } finally {
    isFormSubmitting.value = false
  }
}

// ============ 状态和删除 ============
const statusTarget = ref<PageItem | null>(null)
const isStatusOpen = ref(false)
const isStatusSubmitting = ref(false)
const deleteTarget = ref<PageItem | null>(null)
const isDeleteOpen = ref(false)
const isDeleteSubmitting = ref(false)

function getPageActions(pageItem: PageItem) {
  const options: Array<{ label: string; value: string; icon?: string; danger?: boolean; disabled?: boolean }> = []
  if (canUpdate.value) {
    options.push({ label: '编辑页面', value: 'edit', icon: 'bi bi-pencil' })
    options.push({ label: pageItem.is_active ? '停用页面' : '启用页面', value: 'status', icon: pageItem.is_active ? 'bi bi-pause-circle' : 'bi bi-check-circle' })
  }
  if (canDelete.value) {
    options.push({
      label: pageItem.children_count ? '包含下级页面，暂不可删除' : '删除页面',
      value: 'delete',
      icon: 'bi bi-trash',
      danger: !pageItem.children_count,
      disabled: Boolean(pageItem.children_count),
    })
  }
  return options
}
function handlePageAction(action: string | number, pageItem: PageItem) {
  if (action === 'edit' && canUpdate.value) openEditModal(pageItem)
  if (action === 'status' && canUpdate.value) {
    statusTarget.value = pageItem
    isStatusOpen.value = true
  }
  if (action === 'delete' && canDelete.value && !pageItem.children_count) {
    deleteTarget.value = pageItem
    isDeleteOpen.value = true
  }
}
async function submitStatusChange() {
  if (!statusTarget.value || !canUpdate.value || isStatusSubmitting.value) return
  isStatusSubmitting.value = true
  try {
    await updatePage(statusTarget.value.id, { is_active: !statusTarget.value.is_active })
    message.success(statusTarget.value.is_active ? '页面已停用' : '页面已启用')
    isStatusOpen.value = false
    await Promise.all([loadPages(), loadStats(), loadTree()])
  } catch (error) {
    message.error(getApiErrorMessage(error))
  } finally {
    isStatusSubmitting.value = false
  }
}
async function submitDelete() {
  if (!deleteTarget.value || !canDelete.value || deleteTarget.value.children_count || isDeleteSubmitting.value) return
  isDeleteSubmitting.value = true
  try {
    await deletePage(deleteTarget.value.id)
    message.success('页面删除成功')
    isDeleteOpen.value = false
    await Promise.all([loadPages(), loadStats(), loadTree()])
  } catch (error) {
    message.error(getApiErrorMessage(error))
  } finally {
    isDeleteSubmitting.value = false
  }
}

function formatDate(value: string) {
  return new Intl.DateTimeFormat('zh-CN', { year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date(value))
}

onMounted(() => refreshData())
onUnmounted(() => {
  if (searchTimer) clearTimeout(searchTimer)
})
</script>

<template>
  <section class="page-management">
    <!-- ============ 页面统计、搜索和新建 ============ -->
    <header class="page-header">
      <div class="stats">
        <AppStatCard label="页面总数" :value="stats.total" icon="bi bi-window-stack" />
        <AppStatCard label="目录" :value="stats.directories" icon="bi bi-folder" variant="warning" />
        <AppStatCard label="普通页面" :value="stats.pages" icon="bi bi-file-earmark" variant="success" />
      </div>
      <div class="header-actions">
        <label class="search"><i class="bi bi-search"></i><input v-model="searchKeyword" type="search"
            placeholder="搜索页面名称或编码" /><button v-if="searchKeyword" type="button" @click="searchKeyword = ''"><i
              class="bi bi-x-lg"></i></button></label>
        <button v-if="canCreate" class="primary-button" type="button" @click="openCreateModal"><i
            class="bi bi-plus-lg"></i>新建页面</button>
      </div>
    </header>

    <!-- ============ 类型、状态和视图切换 ============ -->
    <div class="toolbar">
      <AppTabs :model-value="typeFilter" :options="typeTabs" aria-label="页面类型"
        @update:model-value="changeType($event as TypeFilter)" />
      <div class="toolbar-right">
        <AppSelect :model-value="statusFilter" :options="statusOptions" aria-label="页面状态"
          @update:model-value="changeStatus" />
        <AppSelect :model-value="String(pageSize)" :options="pageSizeOptions" aria-label="每页数量"
          @update:model-value="changePageSize" />
        <AppRefreshButton label="刷新页面数据" :disabled="isLoading" :loading="isUpdating"
          @refresh="refreshData" />
        <div class="view-switch" aria-label="页面显示方式"><button type="button" aria-label="卡片视图"
            :aria-pressed="viewMode === 'grid'" :class="{ 'is-active': viewMode === 'grid' }"
            @click="viewMode = 'grid'"><i class="bi bi-grid"></i></button><button type="button"
            aria-label="列表视图" :aria-pressed="viewMode === 'list'"
            :class="{ 'is-active': viewMode === 'list' }" @click="viewMode = 'list'"><i
              class="bi bi-list-ul"></i></button></div>
      </div>
    </div>

    <!-- ============ 页面卡片和列表 ============ -->
    <Transition name="app-fade-slide" mode="out-in">
      <div :key="`${contentVersion}-${viewMode}`" class="content">
        <div v-if="!isLoading && !errorMessage && pages.length">
          <!-- ============ 卡片式：一个目录是一组页面 ============ -->
          <div v-if="viewMode === 'grid'" class="tree-card-grid">
            <article v-for="group in pageGroups" :key="group.root.id" class="tree-card"
              :class="{ 'is-disabled': !group.root.is_active }" tabindex="0" @click="openPageDetail(group.root)"
              @keydown.enter="openPageDetail(group.root)">
              <header>
                <span class="tree-card-icon" :class="{ 'is-directory': group.root.page_type === 'directory' }"><i
                    :class="group.root.page_type === 'directory' ? 'bi bi-folder' : 'bi bi-file-earmark'"></i></span>
                <span class="tree-card-title"><strong>{{ group.root.name
                    }}</strong><code>{{ group.root.route_path || group.root.code }}</code></span>
                <AppSelect v-if="getPageActions(group.root).length" model-value="" variant="icon"
                  :options="getPageActions(group.root)" aria-label="页面快捷操作" @click.stop
                  @update:model-value="handlePageAction($event, group.root)"><template #trigger><i
                      class="bi bi-three-dots"></i></template>
                </AppSelect>
              </header>
              <div v-if="group.children.length" class="tree-children">
                <div v-for="child in group.children" :key="child.id" class="tree-child" tabindex="0"
                  @click.stop="openPageDetail(child)" @keydown.enter.stop="openPageDetail(child)">
                  <span><i class="bi bi-file-earmark"></i><strong>{{ child.name }}</strong><code>{{ child.route_path || child.code
        }}</code></span>
                  <AppStatusBadge class="status-label" :variant="child.is_active ? 'success' : 'warning'">{{
                    child.is_active ? '正常' :
                    '停用' }}</AppStatusBadge>
                  <AppSelect v-if="getPageActions(child).length" model-value="" variant="icon"
                    :options="getPageActions(child)" aria-label="子页面快捷操作" @click.stop
                    @update:model-value="handlePageAction($event, child)"><template #trigger><i
                        class="bi bi-three-dots"></i></template></AppSelect>
                </div>
              </div>
              <div v-else-if="group.root.page_type === 'directory' && typeFilter === 'all'" class="tree-empty">
                当前目录还没有下级页面</div>
            </article>
          </div>

          <!-- ============ 列表式：带表头的可折叠页面树 ============ -->
          <div v-else class="tree-table" :class="{ 'is-flat': typeFilter !== 'all' }">
            <header><span>页面名称</span><span>路由路径</span><span>类型</span><span>状态</span><span>操作</span></header>
            <section v-for="group in pageGroups" :key="group.root.id">
              <div class="tree-row is-root" tabindex="0" @click="openPageDetail(group.root)"
                @keydown.enter="openPageDetail(group.root)">
                <div class="tree-name">
                  <button v-if="group.children.length" type="button"
                    :aria-label="collapsedGroupIds.has(group.root.id) ? `展开${group.root.name}` : `折叠${group.root.name}`"
                    :aria-expanded="!collapsedGroupIds.has(group.root.id)"
                    :class="{ 'is-collapsed': collapsedGroupIds.has(group.root.id) }"
                    @click.stop="toggleGroup(group.root.id)"><i class="bi bi-chevron-down"></i></button><span
                    v-else-if="typeFilter === 'all'" class="tree-spacer"></span>
                  <span class="row-icon" :class="group.root.page_type === 'directory' ? 'is-directory' : 'is-page'"><i
                      :class="group.root.page_type === 'directory' ? 'bi bi-folder' : 'bi bi-file-earmark'"></i></span>
                  <span><strong>{{ group.root.name }}</strong><code>{{ group.root.code }}</code></span>
                </div>
                <code>{{ group.root.route_path || '—' }}</code>
                <AppStatusBadge class="type-label"
                  :variant="group.root.page_type === 'directory' ? 'directory' : 'info'">{{
                    group.root.page_type_label }}</AppStatusBadge>
                <AppStatusBadge class="status-label" :variant="group.root.is_active ? 'success' : 'warning'">{{
                  group.root.is_active ? '正常' : '已停用' }}</AppStatusBadge>
                <AppSelect v-if="getPageActions(group.root).length" model-value="" variant="icon"
                  :options="getPageActions(group.root)" aria-label="页面快捷操作" @click.stop
                  @update:model-value="handlePageAction($event, group.root)"><template #trigger><i
                      class="bi bi-three-dots"></i></template></AppSelect>
              </div>
              <div class="tree-collapse" :class="{ 'is-collapsed': collapsedGroupIds.has(group.root.id) }">
                <div>
                  <div v-for="child in group.children" :key="child.id" class="tree-row is-child" tabindex="0"
                    @click="openPageDetail(child)" @keydown.enter="openPageDetail(child)">
                    <div class="tree-name"><span class="child-branch"></span><span class="row-icon is-page"><i
                          class="bi bi-file-earmark"></i></span><span><strong>{{ child.name }}</strong><code>{{ child.code
                }}</code></span></div>
                    <code>{{ child.route_path || '—' }}</code>
                    <AppStatusBadge class="type-label" variant="info">{{ child.page_type_label }}</AppStatusBadge>
                    <AppStatusBadge class="status-label" :variant="child.is_active ? 'success' : 'warning'">{{
                      child.is_active ?
                      '正常' : '已停用' }}</AppStatusBadge>
                    <AppSelect v-if="getPageActions(child).length" model-value="" variant="icon"
                      :options="getPageActions(child)" aria-label="子页面快捷操作" @click.stop
                      @update:model-value="handlePageAction($event, child)"><template #trigger><i
                          class="bi bi-three-dots"></i></template></AppSelect>
                  </div>
                </div>
              </div>
            </section>
          </div>
        </div>
        <div v-else class="list-state">
          <template v-if="isLoading"><i
              class="bi bi-arrow-repeat loading-icon"></i><strong>正在加载页面</strong><span>正在获取最新页面信息。</span></template>
          <template v-else-if="errorMessage"><i
              class="bi bi-exclamation-circle error-icon"></i><strong>页面列表加载失败</strong><span>{{ errorMessage
              }}</span><button type="button" @click="loadPages">重新加载</button></template>
          <template v-else><i
              class="bi bi-window-x"></i><strong>没有符合条件的页面</strong><span>可以调整筛选或创建新的页面。</span></template>
        </div>
      </div>
    </Transition>

    <footer class="pagination"><span>{{ pageDescription }}</span>
      <div><button type="button" :disabled="currentPage <= 1" @click="changePage(currentPage - 1)"><i
            class="bi bi-chevron-left"></i></button><strong>{{ currentPage }} / {{ totalPages }}</strong><button
          type="button" :disabled="currentPage >= totalPages" @click="changePage(currentPage + 1)"><i
            class="bi bi-chevron-right"></i></button></div>
    </footer>

    <!-- ============ 页面详情 ============ -->
    <AppModal v-model="isDetailOpen" title="页面详情" size="medium">
      <div v-if="isDetailLoading" class="detail-state"><i
          class="bi bi-arrow-repeat loading-icon"></i><strong>正在加载页面详情</strong></div>
      <div v-else-if="detailError" class="detail-state is-error"><i
          class="bi bi-exclamation-circle"></i><strong>页面详情加载失败</strong><span>{{ detailError }}</span></div>
      <div v-else-if="selectedPage" class="page-detail">
        <header>
          <span :class="{ 'is-directory': selectedPage.page_type === 'directory' }"><i
              :class="selectedPage.page_type === 'directory' ? 'bi bi-folder' : 'bi bi-file-earmark'"></i></span>
          <div>
            <h3>{{ selectedPage.name }}</h3><code>{{ selectedPage.code }}</code>
          </div>
        </header>
        <dl>
          <div>
            <dt>页面类型</dt>
            <dd>{{ selectedPage.page_type_label }}</dd>
          </div>
          <div>
            <dt>上级目录</dt>
            <dd>{{ selectedPage.parent_name || '无' }}</dd>
          </div>
          <div class="full">
            <dt>路由路径</dt>
            <dd>{{ selectedPage.route_path || '未设置' }}</dd>
          </div>
          <div>
            <dt>图标名称</dt>
            <dd>{{ selectedPage.icon || '未设置' }}</dd>
          </div>
          <div>
            <dt>前端组件</dt>
            <dd>{{ selectedPage.component_key || '无' }}</dd>
          </div>
          <div>
            <dt>排序数字</dt>
            <dd>{{ selectedPage.sort_order }}</dd>
          </div>
          <div>
            <dt>菜单显示</dt>
            <dd>{{ selectedPage.is_visible ? '显示' : '隐藏' }}</dd>
          </div>
          <div>
            <dt>下级数量</dt>
            <dd>{{ selectedPage.children_count }}</dd>
          </div>
          <div>
            <dt>创建时间</dt>
            <dd>{{ formatDate(selectedPage.created_at) }}</dd>
          </div>
          <div>
            <dt>最近更新</dt>
            <dd>{{ formatDate(selectedPage.updated_at) }}</dd>
          </div>
        </dl>
      </div>
      <template #footer><button class="secondary-button" type="button"
          @click="isDetailOpen = false">关闭</button></template>
    </AppModal>

    <!-- ============ 新建和编辑页面弹窗 ============ -->
    <AppModal :model-value="isFormOpen" :title="formMode === 'create' ? '新建页面' : '编辑页面'" size="large"
      initial-focus="[data-modal-initial-focus]" :close-disabled="isFormSubmitting"
      @update:model-value="handleFormModelUpdate">
      <form ref="pageFormElement" class="app-entity-form" @submit.prevent="submitPageForm">
        <div class="app-form-grid"><label class="app-form-field"><span>页面名称 <em>*</em></span><small v-if="formErrors.name"
              class="app-field-error-inline"><i class="bi bi-exclamation-circle" aria-hidden="true"></i>{{
              formErrors.name
              }}</small><input v-model="pageForm.name" class="app-field-control" maxlength="50" placeholder="例如：页面管理"
              :class="{ 'is-error': formErrors.name }" :aria-invalid="Boolean(formErrors.name)"
              data-modal-initial-focus @input="clearPageFieldError('name')" /></label><label class="app-form-field"><span>页面编码
              <em>*</em></span><small v-if="formErrors.code" class="app-field-error-inline"><i
                class="bi bi-exclamation-circle" aria-hidden="true"></i>{{ formErrors.code }}</small><input
              v-model="pageForm.code" class="app-field-control" maxlength="100" placeholder="例如：system_page"
              :class="{ 'is-error': formErrors.code }" :aria-invalid="Boolean(formErrors.code)"
              @input="clearPageFieldError('code')" /></label></div>
        <div class="app-form-grid"><label><span>页面类型</span>
            <AppSelect :model-value="pageForm.page_type"
              :options="[{ label: '目录', value: 'directory' }, { label: '普通页面', value: 'page' }]"
              @update:model-value="updatePageType" />
          </label><label><span>上级目录</span>
            <AppSelect :model-value="pageForm.parent_id === null ? '' : String(pageForm.parent_id)"
              :options="parentOptions"
              @update:model-value="pageForm.parent_id = $event === '' ? null : Number($event)" />
          </label></div>
        <div class="app-form-grid"><label><span>路由路径</span><input v-model="pageForm.route_path" maxlength="255"
              placeholder="/admin/pages" /></label><label class="app-form-field"><span>前端组件 <em
                v-if="pageForm.page_type === 'page'">*</em></span><small v-if="formErrors.component_key"
              class="app-field-error-inline"><i class="bi bi-exclamation-circle" aria-hidden="true"></i>{{
                formErrors.component_key }}</small>
            <AppSelect class="app-field-control" :class="{ 'is-error': formErrors.component_key }"
              :disabled="pageForm.page_type === 'directory'" :model-value="pageForm.component_key || ''"
              :aria-invalid="Boolean(formErrors.component_key)"
              :options="pageComponentOptions" :placeholder="pageForm.page_type === 'directory' ? '目录不需要组件' : '选择前端组件'"
              @update:model-value="updatePageComponent" />
          </label></div>
        <div class="app-form-grid"><label><span>页面图标</span>
            <AppIconPicker v-model="pageForm.icon" />
          </label><label><span>排序数字</span><input v-model.number="pageForm.sort_order" type="number" min="0" /><small
              class="app-field-helper">数字越小越靠前。</small></label></div>
        <div class="app-switch-grid">
          <div class="app-switch-row"><span><strong>菜单中显示</strong><small class="app-form-caption">关闭后页面仍可存在，但不会出现在菜单。</small></span><button
              type="button" role="switch" :class="{ 'is-on': pageForm.is_visible }"
              @click="pageForm.is_visible = !pageForm.is_visible"><span></span></button></div>
          <div class="app-switch-row"><span><strong>立即启用</strong><small class="app-form-caption">停用后页面不能继续授权或访问。</small></span><button
              type="button" role="switch" :class="{ 'is-on': pageForm.is_active }"
              @click="pageForm.is_active = !pageForm.is_active"><span></span></button></div>
        </div>
      </form>
      <template #footer><button class="secondary-button" type="button" :disabled="isFormSubmitting"
          @click="requestCloseForm">取消</button><button class="primary-button" type="button"
          :disabled="isFormSubmitting" @click="submitPageForm">{{ isFormSubmitting ? '正在保存' : '保存页面'
          }}</button></template>
    </AppModal>

    <AppConfirmModal v-model="isFormDiscardOpen" title="放弃页面修改" heading="确定关闭页面表单？"
      description="当前填写的内容还没有保存，关闭后本次修改将会丢失。" variant="danger"
      icon="bi bi-exclamation-circle" confirm-text="放弃修改" cancel-text="继续编辑"
      @confirm="discardFormChanges" />

    <AppConfirmModal v-if="statusTarget" v-model="isStatusOpen" :title="statusTarget.is_active ? '停用页面' : '启用页面'"
      :heading="statusTarget.is_active ? '确认停用这个页面？' : '确认启用这个页面？'" :subject="statusTarget.name"
      :description="statusTarget.is_active ? '停用后该页面将不能继续访问或参与角色授权。' : '启用后该页面可以重新访问并参与角色授权。'"
      :variant="statusTarget.is_active ? 'danger' : 'success'"
      :icon="statusTarget.is_active ? 'bi bi-pause-circle' : 'bi bi-check-circle'"
      :confirm-text="statusTarget.is_active ? '确认停用' : '确认启用'" :loading="isStatusSubmitting"
      @confirm="submitStatusChange" />
    <AppConfirmModal v-if="deleteTarget" v-model="isDeleteOpen" title="删除页面" heading="确认删除这个页面？"
      :subject="deleteTarget.name"
      :description="deleteTarget.children_count ? `当前包含 ${deleteTarget.children_count} 个下级页面，需要先处理下级页面。` : '删除后页面资料和相关配置将被移除，此操作不可撤销。'"
      variant="danger" confirm-text="确认删除" loading-text="正在删除" :loading="isDeleteSubmitting"
      :confirm-disabled="Boolean(deleteTarget.children_count)" @confirm="submitDelete" />
  </section>
</template>

<style scoped>
.page-management {
  display: flex;
  min-height: calc(100dvh - 112px);
  font-family: inherit;
  font-size: 15px;
  flex-direction: column
}

.page-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 24px;
  margin-bottom: 22px;
  padding-top: 6px
}

.stats {
  display: flex;
  flex-wrap: wrap;
  gap: 12px
}

.stats article {
  display: flex;
  min-width: 150px;
  min-height: 64px;
  align-items: center;
  gap: 12px;
  padding: 10px 18px 10px 10px;
  border: 1px solid rgb(226 232 240 / 65%);
  border-radius: 17px;
  background: #fff;
  box-shadow: 0 9px 25px rgb(71 85 105 / 6%)
}

.stat-icon {
  display: grid;
  width: 42px;
  height: 42px;
  border-radius: 50%;
  font-size: 18px;
  place-items: center
}

.stat-icon.is-total {
  color: #6366f1;
  background: #eeeeff
}

.stat-icon.is-directory {
  color: #a66c13;
  background: #fff5df
}

.stat-icon.is-page {
  color: #168667;
  background: #eaf8f3
}

.stats small,
.stats strong {
  display: block
}

.stats small {
  color: #778399;
  font-size: 13px
}

.stats strong {
  margin-top: 2px;
  color: #273449;
  font-size: 20px
}

.header-actions {
  display: flex;
  align-items: center;
  gap: 10px
}

.search {
  display: flex;
  width: min(330px, 32vw);
  align-items: center;
  gap: 8px;
  padding: 0 12px;
  border-radius: 999px;
  background: #fff
}

.search>i {
  color: #8a94a6
}

.search input {
  min-width: 0;
  min-height: 44px;
  flex: 1;
  border: 0;
  outline: 0;
  background: transparent
}

.search button {
  border: 0;
  color: #8a94a6;
  background: transparent
}

.primary-button,
.secondary-button {
  display: inline-flex;
  min-height: 42px;
  align-items: center;
  justify-content: center;
  gap: 7px;
  padding: 0 16px;
  border: 0;
  border-radius: 11px;
  font-weight: 600
}

.primary-button {
  color: #fff;
  background: #6366f1;
  box-shadow: 0 8px 20px rgb(99 102 241 / 20%)
}

.secondary-button {
  color: #596274;
  background: #edf0f5
}

.danger-button {
  background: #c44f66
}

.toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 18px;
  margin-bottom: 18px
}

.type-tabs {
  position: relative;
  display: grid;
  grid-template-columns: repeat(3, minmax(88px, 1fr));
  gap: 5px;
  padding: 5px;
  border-radius: 15px;
  background: #fff
}

.tab-indicator {
  position: absolute;
  top: 5px;
  left: 5px;
  width: calc((100% - 20px)/3);
  height: 36px;
  border-radius: 11px;
  background: #eeeeff;
  transform: translateX(calc(var(--tab-index)*(100% + 5px)));
  transition: transform .3s
}

.type-tabs button {
  position: relative;
  z-index: 1;
  min-height: 36px;
  padding: 0 14px;
  border: 0;
  color: #7a8597;
  background: transparent;
  font-size: 13px;
  font-weight: 600
}

.type-tabs button.is-active {
  color: #6366f1
}

.toolbar-right,
.view-switch {
  display: flex;
  align-items: center;
  gap: 7px
}

.view-switch button {
  display: grid;
  width: 40px;
  height: 40px;
  border: 0;
  border-radius: 11px;
  color: #8a94a6;
  background: transparent;
  place-items: center
}

.view-switch button.is-active {
  color: #6366f1;
  background: #fff;
  box-shadow: 0 7px 18px rgb(71 85 105 / 7%)
}

.loading-icon {
  animation: spin .8s linear infinite
}

@keyframes spin {
  to {
    transform: rotate(360deg)
  }
}

.page-collection.is-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 18px
}

.page-card {
  position: relative;
  min-width: 0;
  padding: 20px;
  border: 1px solid transparent;
  border-radius: 20px;
  background: #fff;
  box-shadow: inset 0 3px 0 #7d83c7, 0 12px 32px rgb(71 85 105 / 7%)
}

.page-card.is-directory {
  box-shadow: inset 0 3px 0 #d39a37, 0 12px 32px rgb(71 85 105 / 7%)
}

.page-card.is-disabled {
  opacity: .72
}

.page-main {
  display: flex;
  align-items: center;
  gap: 11px;
  padding-right: 38px
}

.page-mark {
  position: relative;
  display: grid;
  width: 54px;
  height: 54px;
  flex: 0 0 auto;
  border-radius: 50%;
  color: #6366f1;
  background: #eeeeff;
  font-size: 18px;
  place-items: center
}

.is-directory .page-mark {
  color: #a66c13;
  background: #fff5df
}

.status-dot {
  position: absolute;
  right: -1px;
  bottom: -1px;
  width: 15px;
  height: 15px;
  border: 3px solid #fff;
  border-radius: 50%;
  background: #16a37b;
  box-shadow: 0 0 0 2px rgb(22 163 123 / 13%)
}

.is-disabled .status-dot {
  background: #9b7a84
}

.page-identity {
  min-width: 0
}

.page-identity h2 {
  margin: 0;
  overflow: hidden;
  color: #273449;
  font-size: 17px;
  text-overflow: ellipsis;
  white-space: nowrap
}

.page-identity code {
  display: block;
  margin-top: 2px;
  overflow: hidden;
  color: #7b8798;
  font: 12px inherit;
  text-overflow: ellipsis;
  white-space: nowrap
}

.page-route {
  margin: 16px 0 0;
  padding-top: 14px;
  border-top: 1px solid #edf0f5
}

.page-route small,
.page-route strong,
.page-relation small,
.page-relation strong {
  display: block
}

.page-route small,
.page-relation small,
.page-card footer small {
  color: #7f8a9d;
  font-size: 12px
}

.page-route strong,
.page-relation strong {
  margin-top: 3px;
  overflow: hidden;
  color: #465368;
  font-size: 13px;
  text-overflow: ellipsis;
  white-space: nowrap
}

.page-relation {
  margin-top: 12px
}

.page-badges {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 13px
}

.page-badges span {
  display: inline-flex;
  min-height: 23px;
  align-items: center;
  padding: 0 8px;
  border-radius: 7px;
  font-size: 11px;
  font-weight: 700
}

.type-directory {
  color: #94671e;
  background: #fff4df
}

.type-page {
  color: #555bb2;
  background: #eeeeff
}

.is-visible,
.is-active {
  color: #157b62;
  background: #eaf8f3
}

.is-hidden,
.is-off {
  color: #a14d5e;
  background: #fbeef1
}

.page-card footer {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 12px;
  margin-top: 15px;
  padding-top: 13px;
  border-top: 1px solid #edf0f5
}

.page-card footer span:last-child {
  text-align: right
}

.page-card footer small,
.page-card footer strong {
  display: block
}

.page-card footer strong {
  margin-top: 2px;
  color: #59677b;
  font-size: 13px
}

.page-actions {
  position: absolute;
  top: 20px;
  right: 20px
}

.page-collection.is-list {
  display: grid;
  gap: 10px
}

.is-list .page-card {
  display: grid;
  grid-template-columns: 60px minmax(180px, 1fr) minmax(180px, 1fr) minmax(140px, .7fr) minmax(230px, 1.1fr) 34px;
  align-items: center;
  gap: 14px;
  padding: 13px 16px;
  box-shadow: inset 3px 0 0 #7d83c7, 0 9px 24px rgb(71 85 105 / 6%)
}

.is-list .page-card.is-directory {
  box-shadow: inset 3px 0 0 #d39a37, 0 9px 24px rgb(71 85 105 / 6%)
}

.is-list .page-main {
  display: contents
}

.is-list .page-mark {
  grid-column: 1;
  width: 46px;
  height: 46px
}

.is-list .page-identity {
  grid-column: 2
}

.is-list .page-route {
  grid-column: 3;
  margin: 0;
  padding: 0;
  border: 0
}

.is-list .page-relation {
  grid-column: 4;
  margin: 0
}

.is-list .page-badges {
  grid-column: 5;
  margin: 0
}

.is-list .page-card footer {
  display: none
}

.is-list .page-actions {
  position: static;
  grid-column: 6
}

.pagination {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: auto;
  padding-top: 20px;
  color: #7b8495;
  font-size: 13px
}

.pagination>div {
  display: flex;
  align-items: center;
  gap: 8px
}

.pagination button {
  display: grid;
  width: 36px;
  height: 36px;
  border: 1px solid #dfe4ee;
  border-radius: 10px;
  color: #596274;
  background: #fff;
  place-items: center
}

.pagination button:disabled {
  opacity: .4
}

.pagination strong {
  min-width: 54px;
  text-align: center
}

.page-form {
  display: grid;
  gap: 17px
}

.form-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 14px
}

.page-form label>span {
  display: block;
  margin-bottom: 7px;
  color: #273449;
  font-size: 13px;
  font-weight: 600
}

.page-form em {
  color: #c44f66;
  font-style: normal
}

.page-form input {
  width: 100%;
  min-height: 44px;
  padding: 0 12px;
  border: 1px solid #dfe4ee;
  border-radius: 11px;
  outline: 0;
  background: #fafbfe
}

.page-form input:focus {
  border-color: rgb(99 102 241 / 45%);
  background: #fff;
  box-shadow: 0 0 0 4px rgb(99 102 241 / 10%)
}

.page-form label>small {
  display: block;
  margin-top: 5px;
  color: #8992a2;
  font-size: 11px
}

.field-error {
  color: #c44f66 !important
}

.switch-list {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px
}

.switch-list>div {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 13px;
  border-radius: 12px;
  background: #f7f8fa
}

.switch-list strong,
.switch-list small {
  display: block
}

.switch-list strong {
  color: #273449;
  font-size: 13px
}

.switch-list small {
  color: #8490a3;
  font-size: 11px
}

.switch-list button {
  position: relative;
  width: 46px;
  height: 27px;
  border: 0;
  border-radius: 999px;
  background: #c9d0dc
}

.switch-list button>span {
  position: absolute;
  top: 4px;
  left: 4px;
  width: 19px;
  height: 19px;
  border-radius: 50%;
  background: #fff;
  transition: transform .2s
}

.switch-list button.is-on {
  background: #6366f1
}

.switch-list button.is-on>span {
  transform: translateX(19px)
}

.form-error {
  margin: 0;
  padding: 10px;
  border-radius: 9px;
  color: #c44f66;
  background: #fff0f3;
  font-size: 12px
}

.confirm-box {
  text-align: center
}

.confirm-box>i {
  color: #6366f1;
  font-size: 38px
}

.confirm-box.is-danger>i {
  color: #c44f66
}

.confirm-box h3 {
  margin: 10px 0 5px;
  color: #273449
}

.confirm-box p {
  margin: 0;
  color: #778399;
  font-size: 13px
}

@media(max-width:1300px) {
  .page-collection.is-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr))
  }

  .is-list .page-card {
    grid-template-columns: 60px minmax(170px, 1fr) minmax(160px, 1fr) minmax(210px, 1.1fr) 34px
  }

  .is-list .page-relation {
    display: none
  }

  .is-list .page-badges {
    grid-column: 4
  }

  .is-list .page-actions {
    grid-column: 5
  }
}

@media(max-width:900px) {
  .page-header {
    align-items: stretch;
    flex-direction: column
  }

  .header-actions {
    justify-content: space-between
  }

  .search {
    width: 100%
  }

  .toolbar {
    align-items: stretch;
    flex-direction: column
  }

  .toolbar-right {
    justify-content: space-between
  }

  .page-collection.is-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr))
  }
}

@media(max-width:620px) {
  .stats {
    display: grid;
    grid-template-columns: 1fr 1fr
  }

  .stats article {
    min-width: 0
  }

  .stats article:first-child {
    grid-column: 1/-1
  }

  .header-actions {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto
  }

  .primary-button {
    padding-inline: 13px
  }

  .toolbar-right {
    display: grid;
    grid-template-columns: 1fr 1fr 40px auto
  }

  .page-collection.is-grid {
    grid-template-columns: 1fr
  }

  .page-collection.is-list {
    gap: 8px
  }

  .is-list .page-card {
    grid-template-columns: 48px minmax(0, 1fr) 34px;
    grid-template-rows: auto auto;
    padding: 12px 13px;
    border-radius: 14px
  }

  .is-list .page-mark {
    grid-column: 1;
    grid-row: 1/span 2;
    width: 44px;
    height: 44px
  }

  .is-list .page-identity {
    grid-column: 2;
    grid-row: 1
  }

  .is-list .page-badges {
    display: flex;
    grid-column: 2;
    grid-row: 2;
    gap: 5px
  }

  .is-list .page-badges span {
    min-height: 20px;
    padding-inline: 6px;
    font-size: 10px
  }

  .is-list .page-route,
  .is-list .page-relation {
    display: none
  }

  .is-list .page-actions {
    grid-column: 3;
    grid-row: 1/span 2
  }

  .pagination {
    gap: 10px
  }

  .pagination>span {
    min-width: 0
  }

  .form-grid,
  .switch-list {
    grid-template-columns: 1fr
  }
}

/* ============ 与用户、角色页面统一基础排版 ============ */
.page-management {
  width: 100%;
  margin: 0 auto;
  font-family: var(--font-family-base)
}

.page-management button,
.page-management input,
.page-management code {
  font-family: inherit
}

.page-header {
  gap: 26px
}

.stats article {
  height: 64px;
  min-height: 64px;
  box-sizing: border-box
}

.stats strong {
  line-height: 1.2
}

.search {
  width: min(330px, 100%);
  min-height: 44px;
  padding: 0 13px;
  border: 1px solid rgb(226 232 240 / 80%);
  border-radius: 22px;
  box-shadow: 0 9px 24px rgb(71 85 105 / 6%)
}

.search input {
  min-height: auto;
  padding: 9px 11px
}

.search button {
  display: grid;
  width: 30px;
  height: 30px;
  border-radius: 50%;
  place-items: center
}

.type-tabs {
  border: 1px solid rgb(226 232 240 / 65%);
  box-shadow: 0 8px 22px rgb(71 85 105 / 5%)
}

.page-card {
  font-family: inherit
}

.page-identity code {
  font-family: inherit;
  font-size: 12px
}

.page-relation {
  padding: 10px 11px;
  border-radius: 11px;
  background: #f7f8fa
}

.page-relation strong {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: 4px
}

.page-relation strong span {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap
}

.page-relation strong span:last-child {
  color: #555bb2;
  font-weight: 700
}

.page-relation strong i {
  flex: 0 0 auto;
  color: #a0a8b6;
  font-size: 9px
}

/* ============ 列表中直接展示页面树层级 ============ */
.is-list .page-card {
  grid-template-columns: minmax(260px, 1.15fr) minmax(250px, 1.2fr) minmax(170px, .8fr) minmax(230px, 1fr) 34px
}

.is-list .page-main {
  position: relative;
  display: grid;
  grid-template-columns: 60px minmax(0, 1fr);
  grid-column: 1;
  align-items: center;
  padding: 0 0 0 calc(var(--page-depth) * 18px)
}

.is-list .page-mark {
  grid-column: 1
}

.is-list .page-identity {
  grid-column: 2
}

.is-list .has-parent .page-main::before {
  position: absolute;
  top: 50%;
  left: calc((var(--page-depth) - 1) * 18px);
  width: 14px;
  height: 19px;
  border-bottom: 1px solid #cfd6e2;
  border-left: 1px solid #cfd6e2;
  border-radius: 0 0 0 6px;
  content: '';
  transform: translateY(-18px)
}

.is-list .page-relation {
  display: block;
  grid-column: 2;
  margin: 0;
  padding: 8px 10px
}

.is-list .page-route {
  grid-column: 3
}

.is-list .page-badges {
  grid-column: 4
}

.is-list .page-actions {
  grid-column: 5
}

@media(max-width:1300px) {
  .is-list .page-card {
    grid-template-columns: minmax(250px, 1.1fr) minmax(230px, 1fr) minmax(210px, .9fr) 34px
  }

  .is-list .page-route {
    display: none
  }

  .is-list .page-relation {
    display: block;
    grid-column: 2
  }

  .is-list .page-badges {
    grid-column: 3
  }

  .is-list .page-actions {
    grid-column: 4
  }
}

@media(max-width:620px) {
  .is-list .page-card {
    grid-template-columns: 48px minmax(0, 1fr) 34px;
    grid-template-rows: auto auto
  }

  .is-list .page-main {
    display: contents;
    padding: 0
  }

  .is-list .has-parent .page-main::before {
    display: none
  }

  .is-list .page-mark {
    grid-column: 1;
    grid-row: 1/span 2
  }

  .is-list .page-identity {
    grid-column: 2;
    grid-row: 1
  }

  .is-list .page-relation {
    display: none
  }

  .is-list .page-badges {
    grid-column: 2;
    grid-row: 2
  }

  .is-list .page-actions {
    grid-column: 3;
    grid-row: 1/span 2
  }
}

/* ============ 修正整体字体和顶部尺寸 ============ */
.page-management {
  font-family: inherit
}

.page-management button,
.page-management input,
.page-management code {
  font-family: inherit
}

.header-actions>.primary-button {
  flex: 0 0 auto;
  white-space: nowrap
}

.stats article {
  width: 150px;
  min-width: 150px;
  height: 64px;
  min-height: 64px
}

.stats article>span:last-child {
  line-height: 1.2
}

.stat-icon {
  flex: 0 0 42px
}

.header-actions {
  min-width: 0
}

.search {
  flex: 1 1 330px
}

/* ============ 卡片视图用目录行给子页面分组 ============ */
.page-collection.is-grid>.page-card.is-directory {
  display: grid;
  grid-column: 1/-1;
  grid-template-columns: minmax(260px, 1fr) minmax(190px, .8fr) minmax(230px, .9fr) minmax(180px, .7fr);
  align-items: center;
  gap: 18px;
  padding: 14px 18px;
  box-shadow: inset 4px 0 0 #d39a37, 0 10px 28px rgb(71 85 105 / 7%)
}

.is-grid>.page-card.is-directory .page-main {
  grid-column: 1
}

.is-grid>.page-card.is-directory .page-mark {
  width: 48px;
  height: 48px
}

.is-grid>.page-card.is-directory .page-relation {
  display: none
}

.is-grid>.page-card.is-directory .page-route {
  grid-column: 2;
  margin: 0;
  padding: 0;
  border: 0
}

.is-grid>.page-card.is-directory .page-badges {
  grid-column: 3;
  margin: 0
}

.is-grid>.page-card.is-directory footer {
  grid-column: 4;
  margin: 0;
  padding: 0;
  border: 0
}

.is-grid>.page-card.is-directory .page-actions {
  top: 50%;
  right: 16px;
  transform: translateY(-50%)
}

.is-grid>.page-card.has-parent {
  border-color: rgb(99 102 241 / 8%)
}

.is-grid>.page-card.has-parent .page-relation {
  box-shadow: inset 3px 0 0 #d9dcff
}

@media(max-width:1100px) {
  .page-collection.is-grid>.page-card.is-directory {
    grid-template-columns: minmax(240px, 1fr) minmax(180px, .8fr) minmax(220px, .9fr)
  }

  .is-grid>.page-card.is-directory footer {
    display: none
  }
}

@media(max-width:620px) {
  .stats article {
    width: auto;
    min-width: 0
  }

  .page-collection.is-grid>.page-card.is-directory {
    display: block;
    grid-column: auto;
    padding: 17px;
    box-shadow: inset 0 3px 0 #d39a37, 0 12px 32px rgb(71 85 105 / 7%)
  }

  .is-grid>.page-card.is-directory .page-mark {
    width: 54px;
    height: 54px
  }

  .is-grid>.page-card.is-directory .page-relation {
    display: block
  }

  .is-grid>.page-card.is-directory .page-route {
    margin: 16px 0 0;
    padding-top: 14px;
    border-top: 1px solid #edf0f5
  }

  .is-grid>.page-card.is-directory .page-badges {
    margin-top: 13px
  }

  .is-grid>.page-card.is-directory footer {
    display: flex;
    margin-top: 15px;
    padding-top: 13px;
    border-top: 1px solid #edf0f5
  }

  .is-grid>.page-card.is-directory .page-actions {
    top: 17px;
    right: 17px;
    transform: none
  }
}

/* ============ 手机端单独排版，不继承桌面树形结构 ============ */
@media(max-width:620px) {
  .page-management {
    min-width: 0;
    font-size: 14px
  }

  .page-header {
    gap: 14px;
    margin-bottom: 18px
  }

  .stats {
    width: 100%;
    grid-template-columns: minmax(0, 1fr) minmax(0, 1fr)
  }

  .stats article {
    width: 100%;
    min-width: 0;
    height: 64px;
    padding-right: 12px
  }

  .stats article:first-child {
    grid-column: 1/-1
  }

  .header-actions {
    width: 100%;
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 8px
  }

  .search {
    width: 100%;
    min-width: 0
  }

  .header-actions>.primary-button {
    min-width: 104px;
    padding-inline: 12px
  }

  .toolbar {
    gap: 12px
  }

  .type-tabs {
    width: 100%;
    grid-template-columns: repeat(3, minmax(0, 1fr))
  }

  .type-tabs button {
    min-width: 0;
    padding-inline: 8px
  }

  .toolbar-right {
    display: grid;
    width: 100%;
    grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
    gap: 9px
  }

  .toolbar-right>.app-select {
    width: 100%;
    min-width: 0
  }

  .toolbar-right > :deep(.app-refresh-button) {
    grid-column: 1;
    grid-row: 2;
    justify-self: start
  }

  .toolbar-right>.view-switch {
    grid-column: 2;
    grid-row: 2;
    justify-self: end
  }

  .content {
    min-width: 0
  }

  .page-collection.is-grid,
  .page-collection.is-list {
    width: 100%;
    min-width: 0;
    gap: 10px
  }

  .page-card,
  .page-collection.is-grid>.page-card.is-directory {
    display: block;
    width: 100%;
    min-width: 0;
    padding: 16px;
    border-radius: 17px
  }

  .page-main {
    display: flex;
    min-width: 0;
    padding: 0 38px 0 0
  }

  .page-identity {
    min-width: 0
  }

  .page-identity h2,
  .page-identity code {
    max-width: 100%
  }

  .page-relation {
    display: block;
    margin-top: 13px;
    padding: 9px 10px
  }

  .page-relation strong {
    overflow: hidden
  }

  .page-route,
  .is-grid>.page-card.is-directory .page-route {
    display: block;
    margin: 13px 0 0;
    padding: 12px 0 0;
    border-top: 1px solid #edf0f5
  }

  .page-badges,
  .is-grid>.page-card.is-directory .page-badges {
    display: flex;
    margin-top: 12px
  }

  .page-card footer,
  .is-grid>.page-card.is-directory footer {
    display: flex;
    margin-top: 13px;
    padding-top: 12px;
    border-top: 1px solid #edf0f5
  }

  .page-actions,
  .is-grid>.page-card.is-directory .page-actions {
    position: absolute;
    top: 16px;
    right: 16px;
    transform: none
  }

  .page-collection.is-list .page-card {
    display: grid;
    grid-template-columns: 46px minmax(0, 1fr) 34px;
    grid-template-rows: auto auto;
    gap: 3px 10px;
    padding: 12px 13px;
    border-radius: 14px
  }

  .is-list .page-main {
    display: contents
  }

  .is-list .page-mark {
    grid-column: 1;
    grid-row: 1/span 2;
    width: 42px;
    height: 42px
  }

  .is-list .page-identity {
    grid-column: 2;
    grid-row: 1
  }

  .is-list .page-identity h2 {
    font-size: 15px
  }

  .is-list .page-identity code {
    margin-top: 1px;
    font-size: 12px
  }

  .is-list .page-badges {
    display: flex;
    grid-column: 2;
    grid-row: 2;
    min-width: 0;
    margin: 2px 0 0;
    overflow: hidden;
    flex-wrap: nowrap
  }

  .is-list .page-badges span {
    min-height: 20px;
    padding-inline: 6px;
    font-size: 10px;
    white-space: nowrap
  }

  .is-list .page-relation,
  .is-list .page-route,
  .is-list .page-card footer {
    display: none
  }

  .is-list .page-actions {
    position: static;
    grid-column: 3;
    grid-row: 1/span 2;
    align-self: center
  }

  .pagination {
    width: 100%;
    align-items: center;
    justify-content: space-between;
    gap: 8px
  }

  .pagination>span {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap
  }

  .pagination>div {
    flex: 0 0 auto
  }
}

/* ============ Tab 悬浮状态 ============ */
.type-tabs button {
  cursor: pointer;
  transition: color 180ms ease-in-out, background-color 180ms ease-in-out
}

.type-tabs button:hover:not(.is-active) {
  color: #555bb2;
  background: rgb(99 102 241 / 6%)
}

/* ============ 卡片式页面树 ============ */
.tree-card-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 18px
}

.tree-card {
  min-width: 0;
  padding: 19px;
  border: 1px solid rgb(226 232 240 / 70%);
  border-radius: 20px;
  background: #fff;
  box-shadow: 0 12px 32px rgb(71 85 105 / 7%);
  transition: border-color .22s, box-shadow .22s
}

.tree-card:hover {
  border-color: rgb(99 102 241 / 22%);
  box-shadow: 0 15px 36px rgb(99 102 241 / 10%)
}

.tree-card.is-disabled {
  opacity: .72
}

.tree-card>header {
  display: grid;
  grid-template-columns: 46px minmax(0, 1fr) 34px;
  align-items: center;
  gap: 11px
}

.tree-card-icon {
  position: relative;
  display: grid;
  width: 46px;
  height: 46px;
  border-radius: 14px;
  color: #a66c13;
  background: #fff4df;
  font-size: 18px;
  place-items: center
}

.tree-card-title {
  min-width: 0
}

.tree-card-title strong,
.tree-card-title code {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap
}

.tree-card-title strong {
  color: #273449;
  font-size: 16px
}

.tree-card-title code {
  margin-top: 1px;
  color: #8490a3;
  font-size: 11px
}

.tree-card-meta {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 70px auto;
  align-items: end;
  gap: 10px;
  margin-top: 15px;
  padding: 11px 12px;
  border-radius: 12px;
  background: #f7f8fa
}

.tree-card-meta small,
.tree-card-meta strong {
  display: block
}

.tree-card-meta small {
  color: #8993a4;
  font-size: 10px
}

.tree-card-meta strong {
  margin-top: 2px;
  overflow: hidden;
  color: #526178;
  font-size: 12px;
  text-overflow: ellipsis;
  white-space: nowrap
}

.tree-card-meta>span:last-child,
.tree-child>span:nth-child(2),
.status-label {
  display: inline-flex;
  min-height: 22px;
  align-items: center;
  justify-content: center;
  padding: 0 7px;
  border-radius: 7px;
  font-size: 10px;
  font-weight: 700
}

.tree-card-meta .is-on,
.tree-child .is-on,
.status-label.is-on {
  color: #157b62;
  background: #eaf8f3
}

.tree-card-meta .is-off,
.tree-child .is-off,
.status-label.is-off {
  color: #a14d5e;
  background: #fbeef1
}

.tree-children {
  margin: 17px 0 0 18px;
  padding-left: 18px;
  border-left: 2px solid #e6eaf1
}

.tree-child {
  position: relative;
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto 30px;
  align-items: center;
  gap: 8px;
  min-height: 45px
}

.tree-child::before {
  position: absolute;
  top: 50%;
  left: -20px;
  width: 15px;
  height: 1px;
  background: #d8dee8;
  content: ''
}

.tree-child>span:first-child {
  display: grid;
  min-width: 0;
  grid-template-columns: 18px minmax(0, 1fr);
  align-items: center;
  gap: 7px
}

.tree-child>span:first-child>i {
  grid-row: 1/span 2;
  color: #8993a4
}

.tree-child strong,
.tree-child code {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap
}

.tree-child strong {
  color: #526178;
  font-size: 13px
}

.tree-child code {
  color: #929bab;
  font-size: 10px
}

.tree-empty {
  margin-top: 16px;
  padding: 18px;
  border-radius: 12px;
  color: #929bab;
  background: #f8f9fb;
  font-size: 12px;
  text-align: center
}

/* ============ 列表式折叠页面树 ============ */
.tree-table {
  overflow: hidden;
  border: 1px solid rgb(226 232 240 / 75%);
  border-radius: 18px;
  background: #fff;
  box-shadow: 0 12px 32px rgb(71 85 105 / 6%)
}

.tree-table>header,
.tree-row {
  display: grid;
  grid-template-columns: minmax(280px, 2fr) minmax(180px, 1.2fr) 100px 100px 42px;
  align-items: center;
  gap: 14px
}

.tree-table>header {
  min-height: 43px;
  padding: 0 20px;
  color: #7f899b;
  background: #f7f8fa;
  font-size: 11px;
  font-weight: 700
}

.tree-table>header span:last-child {
  text-align: center
}

.tree-table>section+section {
  border-top: 1px solid #edf0f5
}

.tree-row {
  min-height: 64px;
  padding: 9px 20px;
  transition: background-color .18s
}

.tree-row:hover {
  background: #fafbff
}

.tree-row.is-child {
  min-height: 55px;
  border-top: 1px solid #f0f2f6
}

.tree-name {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: 10px
}

.tree-name>button,
.tree-spacer {
  display: grid;
  width: 24px;
  height: 24px;
  flex: 0 0 auto;
  border: 0;
  border-radius: 7px;
  color: #8993a4;
  background: transparent;
  place-items: center
}

.tree-name>button i {
  transition: transform .22s
}

.tree-name>button.is-collapsed i {
  transform: rotate(-90deg)
}

.row-icon {
  display: grid;
  width: 36px;
  height: 36px;
  flex: 0 0 auto;
  border-radius: 10px;
  color: #6366f1;
  background: #eeeeff;
  place-items: center
}

.is-root .row-icon {
  color: #a66c13;
  background: #fff4df
}

.tree-name>span:last-child {
  min-width: 0
}

.tree-name strong,
.tree-name code {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap
}

.tree-name strong {
  color: #273449;
  font-size: 13px
}

.tree-name code,
.tree-row>code {
  color: #8993a4;
  font-size: 11px
}

.is-child .tree-name {
  padding-left: 34px
}

.child-branch {
  position: relative;
  width: 20px;
  height: 30px;
  flex: 0 0 auto;
  border-bottom: 1px solid #d8dee8;
  border-left: 1px solid #d8dee8;
  border-radius: 0 0 0 6px;
  transform: translateY(-15px)
}

.type-label {
  display: inline-flex;
  width: max-content;
  min-height: 23px;
  align-items: center;
  padding: 0 8px;
  border-radius: 7px;
  color: #555bb2;
  background: #eeeeff;
  font-size: 11px;
  font-weight: 700
}

.tree-collapse {
  display: grid;
  grid-template-rows: 1fr;
  transition: grid-template-rows .25s ease
}

.tree-collapse.is-collapsed {
  grid-template-rows: 0fr
}

.tree-collapse>div {
  overflow: hidden
}

@media(max-width:1200px) {
  .tree-card-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr))
  }

  .tree-table>header,
  .tree-row {
    grid-template-columns: minmax(250px, 1.8fr) minmax(160px, 1fr) 90px 42px
  }

  .tree-table>header span:nth-child(3),
  .tree-row>.type-label {
    display: none
  }
}

@media(max-width:620px) {
  .tree-card-grid {
    grid-template-columns: 1fr;
    gap: 11px
  }

  .tree-card {
    padding: 16px;
    border-radius: 17px
  }

  .tree-card-meta {
    grid-template-columns: minmax(0, 1fr) 62px auto
  }

  .tree-children {
    margin-left: 14px;
    padding-left: 15px
  }

  .tree-table {
    border-radius: 15px
  }

  .tree-table>header {
    display: none
  }

  .tree-table>section+section {
    border-top: 8px solid #eef2f7
  }

  .tree-row {
    grid-template-columns: minmax(0, 1fr) auto 34px;
    min-height: 61px;
    padding: 9px 11px;
    gap: 8px
  }

  .tree-row>code,
  .tree-row>.type-label {
    display: none
  }

  .tree-name {
    gap: 7px
  }

  .tree-name>button,
  .tree-spacer {
    width: 20px
  }

  .row-icon {
    width: 34px;
    height: 34px
  }

  .tree-row>.status-label {
    grid-column: 2
  }

  .tree-row>.app-select {
    grid-column: 3
  }

  .is-child .tree-name {
    padding-left: 18px
  }

  .child-branch {
    width: 14px
  }

  .is-child .row-icon {
    display: none
  }

  .is-child .tree-name {
    gap: 5px
  }

  .tree-name strong {
    font-size: 12px
  }

  .tree-name code {
    font-size: 10px
  }
}

/* ============ 使用全站状态色，并收紧目录卡片细节 ============ */
.tree-card>header {
  padding-bottom: 14px;
  border-bottom: 1px solid #edf0f5
}

.tree-card-icon {
  width: 42px;
  height: 42px;
  border-radius: 12px
}

.tree-card-title strong {
  font-size: 15px
}

.tree-card-title code {
  margin-top: 3px;
  color: #94a3b8;
  font-size: 11px
}

.tree-children {
  margin-top: 14px
}

.tree-child {
  min-height: 48px
}

.tree-child:last-child::after {
  position: absolute;
  left: -20px;
  bottom: -24px;
  width: 2px;
  height: 24px;
  background: #fff;
  content: ''
}

.tree-child>span:nth-child(2),
.status-label {
  min-width: 42px
}

.tree-child .is-on,
.status-label.is-on {
  color: var(--color-status-success);
  background: var(--color-status-success-background)
}

.tree-child .is-off,
.status-label.is-off {
  color: var(--color-status-warning);
  background: var(--color-status-warning-background)
}

.tree-card .status-dot {
  background: var(--color-status-success);
  box-shadow: 0 0 0 2px rgb(22 163 74 / 12%)
}

.tree-card.is-disabled .status-dot {
  background: var(--color-status-warning);
  box-shadow: 0 0 0 2px rgb(217 119 6 / 12%)
}

.tree-row .type-label {
  color: #555bb2;
  background: #f1f1ff
}

/* ============ 收紧目录树中名称与路径的间距 ============ */
.tree-child strong {
  line-height: 1.25
}

.tree-child code {
  margin-top: 1px;
  line-height: 1.25
}

/* ============ 全站统一 Tab 和列表字段 ============ */
.type-tabs button {
  color: var(--color-tab-text);
  font-family: inherit;
  font-size: var(--font-size-tab);
  font-weight: var(--font-weight-tab)
}

.type-tabs button:hover:not(.is-active) {
  color: var(--color-tab-hover);
  background: var(--color-tab-hover-background)
}

.tree-table>header,
.tree-row {
  gap: var(--list-field-gap)
}

.tree-table>header {
  color: var(--list-label-color);
  font-size: var(--list-label-size)
}

.tree-name strong,
.tree-row>code {
  font-size: var(--list-value-size)
}

/* ============ 页面列表统一等分字段 ============ */
.tree-card {
  border-color: rgb(226 232 240 / 75%);
  box-shadow: var(--shadow-card);
  transform: none;
  transition: var(--transition-hover);
}

.tree-card:hover {
  border-color: var(--color-hover-border);
  box-shadow: var(--shadow-card-hover);
  transform: none;
}

.tree-row {
  transition: background-color 180ms ease;
}

.tree-row:hover {
  background: var(--color-hover-background);
  box-shadow: inset 3px 0 0 rgb(99 102 241 / 42%);
}

.tree-card-icon,
.is-root .row-icon {
  border-radius: 10px;
  color: #f59e0b;
  background: #fff8e8;
  font-size: 18px;
}

.tree-card-icon {
  width: 40px;
  height: 40px
}

.is-root .row-icon {
  width: 36px;
  height: 36px
}

.tree-child>span:first-child>i,
.is-child .row-icon {
  color: #94a3b8;
  background: transparent;
  font-size: 14px;
}

.is-child .row-icon {
  width: 18px;
  height: 24px;
  border-radius: 0
}

.tree-row>.type-label,
.tree-row>.status-label {
  width: max-content;
  min-width: 0;
  justify-self: start;
}

.tree-row>.type-label.is-directory {
  color: #b66b08;
  background: #fff5df;
}

.tree-row>.type-label.is-info {
  color: #5b61b5;
  background: #f0f0ff;
}

@media (min-width:1201px) {

  .tree-table>header,
  .tree-row {
    grid-template-columns: repeat(4, minmax(0, 1fr)) 42px
  }
}

@media (min-width:621px) and (max-width:1200px) {

  .tree-table>header,
  .tree-row {
    grid-template-columns: repeat(3, minmax(0, 1fr)) 42px
  }
}

@media (max-width:620px) {
  .stats>:first-child {
    grid-column: 1/-1
  }
}

/* ============ 页面详情头部网格 ============ */
.page-detail>header {
  grid-template-columns: 52px minmax(0, 1fr)
}

@media(max-width:620px) {
  .page-detail>header {
    grid-template-columns: 46px minmax(0, 1fr)
  }
}

.tree-card,
.tree-row,
.tree-child {
  cursor: pointer
}

.tree-card:focus-visible,
.tree-row:focus-visible,
.tree-child:focus-visible {
  border-color: var(--color-hover-border);
  outline: 0;
  box-shadow: var(--shadow-card-hover)
}

/* 卡片式里每个子页面都要有独立的可点击提示 */
.tree-card-grid .tree-child {
  margin-right: 8px;
  padding: 0 8px;
  border-radius: 10px;
  box-shadow: inset 0 0 0 1px transparent;
  transition: background-color 180ms ease, border-color 180ms ease, box-shadow 180ms ease;
}

.tree-card-grid .tree-card:has(.tree-child:hover),
.tree-card-grid .tree-card:has(.tree-child:focus-visible) {
  border-color: rgb(226 232 240 / 70%);
  box-shadow: 0 12px 32px rgb(71 85 105 / 7%);
}

.tree-card-grid .tree-card>header>.app-select {
  transform: translateX(-12px)
}

.tree-card-grid .tree-child:hover,
.tree-card-grid .tree-child:focus-visible {
  background: var(--color-hover-background);
  box-shadow: inset 3px 0 0 rgb(99 102 241 / 48%), inset 0 0 0 1px var(--color-hover-border), 0 7px 18px rgb(99 102 241 / 7%);
}

.tree-card-grid .tree-child:hover strong,
.tree-card-grid .tree-child:focus-visible strong {
  color: #526178
}

/* 树枝从竖线开始，不再向左突出 */
.tree-card-grid .tree-child::before {
  left: -18px;
  width: 18px
}

.tree-card-grid .tree-child:last-child::after {
  left: -18px
}

@media(max-width:620px) {
  .tree-card-grid .tree-child::before {
    left: -15px;
    width: 15px
  }

  .tree-card-grid .tree-child:last-child::after {
    left: -15px
  }
}

.page-detail {
  font-family: var(--font-family-base)
}

.page-detail>header {
  display: grid;
  grid-template-columns: 52px minmax(0, 1fr) auto;
  align-items: center;
  gap: 13px;
  padding-bottom: 17px;
  border-bottom: 1px solid var(--color-border)
}

.page-detail>header>span {
  display: grid;
  width: 52px;
  height: 52px;
  border-radius: 14px;
  color: var(--color-primary);
  background: #eeeeff;
  font-size: 18px;
  place-items: center
}

.page-detail>header>span.is-directory {
  color: #f59e0b;
  background: #fff8e8
}

.page-detail h3,
.page-detail code {
  display: block;
  margin: 0
}

.page-detail h3 {
  color: var(--color-heading);
  font-size: var(--font-size-base);
  font-weight: 700;
  line-height: 1.35
}

.page-detail code {
  margin-top: 3px;
  color: var(--color-text-muted);
  font: var(--font-size-sm) var(--font-family-base);
  line-height: 1.35
}

.page-detail dl {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 0 22px;
  margin: 8px 0 0
}

.page-detail dl>div {
  min-width: 0;
  padding: 13px 0;
  border-bottom: 1px solid #edf0f5
}

.page-detail dl .full {
  grid-column: 1/-1
}

.page-detail dt {
  color: var(--list-label-color);
  font-size: var(--list-label-size)
}

.page-detail dd {
  margin: 4px 0 0;
  overflow-wrap: anywhere;
  color: var(--color-text);
  font-size: var(--list-value-size);
  font-weight: 500
}

@media(max-width:620px) {
  .page-detail>header {
    grid-template-columns: 46px minmax(0, 1fr) auto;
    gap: 10px
  }

  .page-detail>header>span {
    width: 46px;
    height: 46px
  }

  .page-detail dl {
    grid-template-columns: 1fr
  }

  .page-detail dl .full {
    grid-column: auto
  }
}

/* ============ 目录和普通页面使用不同的图标颜色 ============ */
.tree-card-icon:not(.is-directory),
.row-icon.is-page {
  color: var(--color-primary);
  background: #eeeeff;
}

.tree-card-icon.is-directory,
.row-icon.is-directory {
  color: #f59e0b;
  background: #fff8e8;
}

.is-child .row-icon.is-page {
  width: 30px;
  height: 30px;
  border-radius: 9px;
  color: var(--color-primary);
  background: #eeeeff;
  font-size: 13px;
}

/* ============ 切换树形与平铺列表时使用轻微过渡 ============ */
.tree-table:not(.is-flat) .tree-name {
  animation: tree-name-in 220ms ease both;
}

.tree-table.is-flat .tree-name {
  animation: flat-name-in 220ms ease both;
}

@keyframes tree-name-in {
  from {
    opacity: .84;
    transform: translateX(-6px);
  }

  to {
    opacity: 1;
    transform: none;
  }
}

@keyframes flat-name-in {
  from {
    opacity: .84;
    transform: translateX(6px);
  }

  to {
    opacity: 1;
    transform: none;
  }
}

/* ============ 独立分支线与目录图标中心对齐 ============ */
.tree-table .child-branch {
  position: relative;
  border: 0;
}

.tree-table .child-branch::after {
  position: absolute;
  bottom: 0;
  left: 18px;
  width: 10px;
  height: 30px;
  border-bottom: 1px solid #d8dee8;
  border-left: 1px solid #d8dee8;
  border-radius: 0 0 0 6px;
  content: '';
}

@media (max-width:620px) {
  .tree-table .child-branch::after {
    left: 12px;
    width: 7px;
  }
}

/* ============ 卡片式页面树重新整理间距和列对齐 ============ */
.tree-card-grid .tree-children {
  margin-top: 16px;
}

.tree-card-grid .tree-child {
  grid-template-columns: minmax(0, 1fr) 46px 34px;
  min-height: 56px;
  gap: 10px;
  margin-right: 0;
  padding: 4px 6px 4px 8px;
}

.tree-card-grid .tree-child>span:first-child {
  grid-template-columns: 30px minmax(0, 1fr);
  gap: 8px;
}

.tree-card-grid .tree-child>span:first-child>i {
  display: grid;
  width: 28px;
  height: 28px;
  border-radius: 8px;
  color: var(--color-primary);
  background: #eeeeff;
  font-size: 13px;
  place-items: center;
}

/* ============ 表单错误直接显示在输入框上 ============ */
.page-form input.is-error,
.page-form input.is-error:focus {
  border-color: var(--color-status-danger);
  background: var(--color-status-danger-background);
  box-shadow: 0 0 0 3px rgb(220 76 100 / 10%);
}

.page-form .form-field {
  position: relative;
}

.page-form .field-error-floating {
  position: absolute;
  z-index: 2;
  right: 4px;
  bottom: -16px;
  left: 4px;
  margin: 0;
  overflow: hidden;
  color: var(--color-status-danger) !important;
  font-size: 12px;
  font-weight: 600;
  line-height: 16px;
  text-overflow: ellipsis;
  white-space: nowrap;
  pointer-events: none;
  animation: field-error-in 160ms ease both;
}

@keyframes field-error-in {
  from {
    opacity: 0;
    transform: translateY(-3px);
  }

  to {
    opacity: 1;
    transform: none;
  }
}

.tree-card-grid .tree-child strong {
  line-height: 1.35;
}

.tree-card-grid .tree-child code {
  margin-top: 3px;
}

.tree-card-grid .tree-child>.status-label {
  justify-self: end;
}

.tree-card-grid .tree-child>.app-select {
  justify-self: end;
}

@media (max-width:620px) {
  .tree-card-grid .tree-child {
    grid-template-columns: minmax(0, 1fr) 44px 34px;
    min-height: 53px;
    gap: 8px;
    padding-inline: 5px;
  }
}

/* ============ 本阶段统一页面管理视觉规范 ============ */
.page-management {
  font-size: var(--font-size-body);
}

.page-header {
  gap: var(--space-6);
  margin-bottom: var(--space-5);
  padding-top: 0;
}

.stats {
  gap: var(--space-3);
}

.stats article {
  gap: var(--space-3);
  padding: var(--space-2) var(--space-4) var(--space-2) var(--space-2);
  border-color: var(--color-border);
  border-radius: var(--radius-card);
  background: var(--color-surface);
  box-shadow: var(--shadow-card);
}

.stats small {
  color: var(--color-text-muted);
  font-size: var(--font-size-secondary);
}

.stats strong {
  font-size: var(--font-size-metric);
}

.header-actions {
  gap: var(--space-3);
}

.search {
  min-height: var(--control-height-default);
  gap: var(--space-2);
  padding: 0 var(--space-3);
  border-color: var(--color-border);
  border-radius: var(--radius-control);
  background: var(--color-surface);
  box-shadow: var(--shadow-card);
}

.search input {
  min-height: calc(var(--control-height-default) - 2px);
  padding: var(--space-2) var(--space-3);
  font-size: var(--font-size-body);
}

.primary-button,
.secondary-button {
  min-height: var(--control-height-default);
  gap: var(--space-2);
  padding: 0 var(--space-4);
  border-radius: var(--radius-control);
  font-size: var(--font-size-body);
}

.toolbar {
  gap: var(--space-4);
  margin-bottom: var(--space-5);
}

.type-tabs {
  gap: var(--space-1);
  padding: var(--space-1);
  border-color: var(--color-border);
  border-radius: var(--radius-control);
  background: var(--color-surface);
  box-shadow: var(--shadow-card);
}

.tab-indicator {
  top: var(--space-1);
  left: var(--space-1);
  border-radius: var(--radius-small);
  background: var(--color-primary-soft);
  box-shadow: var(--shadow-navigation-active);
}

.type-tabs button {
  border-radius: var(--radius-small);
  font-size: var(--font-size-secondary);
}

.toolbar-right,
.view-switch {
  gap: var(--space-2);
}

.view-switch button {
  border-radius: var(--radius-control);
}

.view-switch button:hover,
.view-switch button.is-active {
  box-shadow: var(--shadow-card);
}

.page-collection.is-grid,
.tree-card-grid {
  gap: var(--space-4);
}

.page-card,
.is-list .page-card,
.tree-card {
  border-color: var(--color-border);
  border-radius: var(--radius-card);
  background: var(--color-surface);
  box-shadow: var(--shadow-card);
  transition: border-color 180ms ease-in-out, box-shadow 180ms ease-in-out;
}

.page-card,
.tree-card {
  padding: var(--space-5);
}

.page-card:hover,
.page-card:focus-visible,
.is-list .page-card:hover,
.tree-card:hover,
.tree-card:focus-visible {
  border-color: var(--color-hover-border);
  box-shadow: var(--shadow-card-hover);
}

.page-main,
.tree-card>header {
  gap: var(--space-3);
}

.page-identity h2,
.is-list .page-identity h2,
.tree-card-title strong {
  font-size: var(--font-size-body);
  font-weight: 600;
}

.page-identity code,
.is-list .page-identity code,
.tree-card-title code,
.tree-child code,
.tree-name code,
.tree-row>code,
.page-detail code {
  font-size: var(--font-size-caption);
}

.page-badges {
  gap: var(--space-2);
  margin-top: var(--space-3);
}

.page-badges span,
.tree-child>span:nth-child(2),
.status-label,
.type-label,
.page-management :deep(.app-status-badge.status-label),
.page-management :deep(.app-status-badge.type-label) {
  min-height: 24px;
  padding: 0 var(--space-2);
  border-radius: var(--radius-round);
  font-size: var(--font-size-caption);
  line-height: 24px;
}

.page-collection.is-list {
  gap: var(--space-3);
}

.is-list .page-card {
  gap: var(--space-4);
  padding: var(--space-3) var(--space-4);
}

.tree-table {
  border-color: var(--color-border);
  border-radius: var(--radius-card);
  box-shadow: var(--shadow-card);
}

.tree-table>header {
  min-height: var(--control-height-large);
  padding: 0 var(--space-5);
  font-size: var(--font-size-caption);
}

.tree-row {
  gap: var(--space-4);
  padding: var(--space-2) var(--space-5);
}

.tree-name {
  gap: var(--space-2);
}

.tree-name strong,
.tree-child strong {
  font-size: var(--font-size-body);
  font-weight: 600;
}

.tree-name>button,
.tree-spacer,
.row-icon,
.tree-card-icon {
  border-radius: var(--radius-small);
}

.tree-card-meta {
  gap: var(--space-3);
  margin-top: var(--space-4);
  padding: var(--space-3);
  border-radius: var(--radius-control);
}

.tree-card-meta small {
  font-size: var(--font-size-caption);
}

.tree-card-meta strong {
  font-size: var(--font-size-secondary);
}

.tree-children {
  margin-top: var(--space-4);
}

.tree-card-grid .tree-child {
  gap: var(--space-2);
  border-radius: var(--radius-small);
}

.tree-card-grid .tree-child:hover,
.tree-card-grid .tree-child:focus-visible {
  background: var(--color-hover-background);
  box-shadow: inset 3px 0 0 var(--color-primary), inset 0 0 0 1px var(--color-hover-border);
}

.tree-empty {
  padding: var(--space-4);
  border-radius: var(--radius-control);
  font-size: var(--font-size-caption);
}

.list-state,
.detail-state {
  gap: var(--space-2);
}

.list-state {
  display: flex;
  min-height: 280px;
  align-items: center;
  justify-content: center;
  padding: var(--space-6);
  border: 1px dashed var(--color-border);
  border-radius: var(--radius-card);
  color: var(--color-text-muted);
  background: color-mix(in srgb, var(--color-surface) 72%, transparent);
  flex-direction: column;
  text-align: center;
}

.list-state>i,
.detail-state>i {
  display: grid;
  width: 48px;
  height: 48px;
  margin-bottom: var(--space-1);
  border-radius: var(--radius-round);
  color: var(--color-primary);
  background: var(--color-primary-soft);
  font-size: var(--font-size-section-title);
  place-items: center;
}

.list-state>i.error-icon,
.detail-state.is-error>i {
  color: var(--color-danger);
  background: var(--color-danger-soft);
}

.list-state>strong,
.detail-state>strong {
  color: var(--color-heading);
  font-size: var(--font-size-card-title);
  font-weight: 600;
}

.list-state>span,
.detail-state>span {
  max-width: 420px;
  font-size: var(--font-size-secondary);
  line-height: 1.6;
}

.list-state>button {
  min-height: var(--control-height-default);
  margin-top: var(--space-2);
  padding: 0 var(--space-4);
  border: 1px solid var(--color-primary);
  border-radius: var(--radius-control);
  color: var(--color-primary);
  background: var(--color-surface);
  font-size: var(--font-size-body);
  font-weight: 600;
  transition: var(--transition-hover);
}

.list-state>button:hover {
  border-color: var(--color-primary-hover);
  background: var(--color-primary-soft);
  box-shadow: var(--shadow-card);
}

.pagination button {
  border-radius: var(--radius-control);
}

.pagination {
  gap: var(--space-4);
  font-size: var(--font-size-secondary);
}

.page-form {
  gap: var(--space-4);
  font-size: var(--font-size-body);
}

.form-grid {
  gap: var(--space-4);
}

.page-form label>span,
.switch-list strong {
  margin-bottom: var(--space-2);
  color: var(--color-heading);
  font-size: var(--font-size-secondary);
  font-weight: 600;
}

.page-form input {
  min-height: var(--control-height-large);
  padding: 0 var(--space-3);
  border-color: var(--color-border);
  border-radius: var(--radius-control);
  color: var(--color-text);
  background: var(--color-surface-muted);
  font-size: var(--font-size-body);
}

.page-form input:focus {
  border-color: var(--color-primary);
  background: var(--color-surface);
  box-shadow: var(--shadow-focus);
}

.page-form label>small,
.switch-list small {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

.switch-list {
  gap: var(--space-3);
}

.switch-list>div {
  gap: var(--space-3);
  padding: var(--space-3) var(--space-4);
  border-radius: var(--radius-control);
  background: var(--color-surface-muted);
}

.switch-list strong {
  margin-bottom: 0;
}

.page-detail>header {
  gap: var(--space-3);
  padding-bottom: var(--space-4);
}

.page-detail>header>span {
  border-radius: var(--radius-control);
}

.page-detail h3 {
  font-size: var(--font-size-card-title);
  font-weight: 600;
}

.page-detail>header>span {
  color: var(--color-primary);
  background: var(--color-primary-soft);
}

.page-detail>header>span.is-directory {
  color: var(--color-warning);
  background: var(--color-warning-soft);
}

.page-detail dl {
  gap: 0 var(--space-5);
  margin-top: var(--space-2);
}

.page-detail dl>div {
  padding: var(--space-3) 0;
  border-bottom-color: var(--color-divider);
}

.page-detail dt {
  color: var(--color-text-muted);
  font-size: var(--font-size-secondary);
}

.page-detail dd {
  margin-top: var(--space-1);
  color: var(--color-text);
  font-size: var(--font-size-body);
}

@media (max-width: 620px) {
  .search {
    min-height: var(--control-height-large);
  }

  .view-switch button,
  .pagination button {
    width: var(--control-height-large);
    height: var(--control-height-large);
  }

  .is-list .page-card {
    gap: var(--space-1) var(--space-3);
    padding: var(--space-3);
    border-radius: var(--radius-card);
  }

  .is-list .page-badges {
    gap: var(--space-2);
  }

  .is-list .page-badges span {
    min-height: 24px;
    padding-inline: var(--space-2);
    font-size: var(--font-size-caption);
  }

  .tree-card,
  .page-card {
    padding: var(--space-4);
  }

  .tree-row {
    padding-inline: var(--space-3);
  }

  .list-state {
    min-height: 220px;
    padding: var(--space-5) var(--space-4);
  }

  .form-grid,
  .switch-list {
    grid-template-columns: 1fr;
    gap: var(--space-3);
  }
}
</style>
