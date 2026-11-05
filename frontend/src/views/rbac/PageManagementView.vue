<script setup lang="ts">
// 页面管理页面，负责维护后台目录、页面路由、显示状态和层级关系

import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue'

import { getApiErrorMessage, getApiFieldErrors } from '@/api/error'
import AppModal from '@/components/common/AppModal.vue'
import AppSelect from '@/components/common/AppSelect.vue'
import { useMessage } from '@/composables/useMessage'
import { createPage, deletePage, getPageList, getPageTree, updatePage } from '@/modules/rbac/api'
import type { PageItem, PageNode, PagePayload, PageType } from '@/modules/rbac/types'
import { usePermissionStore } from '@/stores/permission'

type TypeFilter = 'all' | PageType
type StatusFilter = 'all' | 'active' | 'disabled'
type ViewMode = 'grid' | 'list'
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
const viewMode = ref<ViewMode>('grid')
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
const activeTypeIndex = computed(() => Math.max(typeTabs.findIndex((item) => item.value === typeFilter.value), 0))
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

// ============ 新建和编辑页面 ============
const isFormOpen = ref(false)
const formMode = ref<FormMode>('create')
const editingPage = ref<PageItem | null>(null)
const isFormSubmitting = ref(false)
const formError = ref('')
const formErrors = ref<Record<string, string>>({})
const pageForm = reactive<PagePayload>({
  name: '', code: '', page_type: 'page', parent_id: null, route_path: '', icon: '', sort_order: 0, is_visible: true, is_active: true,
})

function resetForm() {
  Object.assign(pageForm, { name: '', code: '', page_type: 'page', parent_id: null, route_path: '', icon: '', sort_order: 0, is_visible: true, is_active: true })
  formError.value = ''
  formErrors.value = {}
}
function openCreateModal() {
  formMode.value = 'create'
  editingPage.value = null
  resetForm()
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
    sort_order: pageItem.sort_order,
    is_visible: pageItem.is_visible,
    is_active: pageItem.is_active,
  })
  formError.value = ''
  formErrors.value = {}
  isFormOpen.value = true
}
async function submitPageForm() {
  formError.value = ''
  formErrors.value = {}
  if (!pageForm.name.trim() || !pageForm.code.trim()) {
    if (!pageForm.name.trim()) formErrors.value.name = '请填写页面名称'
    if (!pageForm.code.trim()) formErrors.value.code = '请填写页面编码'
    return
  }
  isFormSubmitting.value = true
  try {
    const payload = { ...pageForm, name: pageForm.name.trim(), code: pageForm.code.trim(), route_path: pageForm.route_path.trim(), icon: pageForm.icon.trim() }
    if (formMode.value === 'create') await createPage(payload)
    else if (editingPage.value) await updatePage(editingPage.value.id, payload)
    message.success(formMode.value === 'create' ? '页面创建成功' : '页面修改成功')
    isFormOpen.value = false
    await Promise.all([loadPages(), loadStats(), loadTree()])
  } catch (error) {
    formErrors.value = getApiFieldErrors(error)
    formError.value = getApiErrorMessage(error)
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
  const options: Array<{ label: string; value: string; icon?: string; danger?: boolean }> = []
  if (canUpdate.value) {
    options.push({ label: '编辑页面', value: 'edit', icon: 'bi bi-pencil' })
    options.push({ label: pageItem.is_active ? '停用页面' : '启用页面', value: 'status', icon: pageItem.is_active ? 'bi bi-pause-circle' : 'bi bi-check-circle' })
  }
  if (canDelete.value) options.push({ label: '删除页面', value: 'delete', icon: 'bi bi-trash', danger: true })
  return options
}
function handlePageAction(action: string | number, pageItem: PageItem) {
  if (action === 'edit') openEditModal(pageItem)
  if (action === 'status') {
    statusTarget.value = pageItem
    isStatusOpen.value = true
  }
  if (action === 'delete') {
    deleteTarget.value = pageItem
    isDeleteOpen.value = true
  }
}
async function submitStatusChange() {
  if (!statusTarget.value) return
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
  if (!deleteTarget.value) return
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
        <article><span class="stat-icon is-total"><i class="bi bi-window-stack"></i></span><span><small>页面总数</small><strong>{{ stats.total }}</strong></span></article>
        <article><span class="stat-icon is-directory"><i class="bi bi-folder"></i></span><span><small>目录</small><strong>{{ stats.directories }}</strong></span></article>
        <article><span class="stat-icon is-page"><i class="bi bi-file-earmark"></i></span><span><small>普通页面</small><strong>{{ stats.pages }}</strong></span></article>
      </div>
      <div class="header-actions">
        <label class="search"><i class="bi bi-search"></i><input v-model="searchKeyword" type="search" placeholder="搜索页面名称或编码" /><button v-if="searchKeyword" type="button" @click="searchKeyword = ''"><i class="bi bi-x-lg"></i></button></label>
        <button v-if="canCreate" class="primary-button" type="button" @click="openCreateModal"><i class="bi bi-plus-lg"></i>新建页面</button>
      </div>
    </header>

    <!-- ============ 类型、状态和视图切换 ============ -->
    <div class="toolbar">
      <div class="type-tabs" :style="{ '--tab-index': activeTypeIndex }"><span class="tab-indicator"></span><button v-for="tab in typeTabs" :key="tab.value" type="button" :class="{ 'is-active': typeFilter === tab.value }" @click="changeType(tab.value)">{{ tab.label }}</button></div>
      <div class="toolbar-right">
        <AppSelect :model-value="statusFilter" :options="statusOptions" aria-label="页面状态" @update:model-value="changeStatus" />
        <AppSelect :model-value="String(pageSize)" :options="pageSizeOptions" aria-label="每页数量" @update:model-value="changePageSize" />
        <button class="refresh-button" type="button" :disabled="isLoading || isUpdating" @click="refreshData"><i class="bi bi-arrow-clockwise" :class="{ 'is-spinning': isUpdating }"></i></button>
        <div class="view-switch"><button type="button" :class="{ 'is-active': viewMode === 'grid' }" @click="viewMode = 'grid'"><i class="bi bi-grid"></i></button><button type="button" :class="{ 'is-active': viewMode === 'list' }" @click="viewMode = 'list'"><i class="bi bi-list-ul"></i></button></div>
      </div>
    </div>

    <!-- ============ 页面卡片和列表 ============ -->
    <Transition name="app-fade-slide" mode="out-in">
      <div :key="`${contentVersion}-${viewMode}`" class="content">
        <div v-if="!isLoading && !errorMessage && pages.length" class="page-collection" :class="`is-${viewMode}`">
          <article v-for="pageItem in pages" :key="pageItem.id" class="page-card" :class="{ 'is-disabled': !pageItem.is_active, 'is-directory': pageItem.page_type === 'directory' }">
            <div class="page-main">
              <span class="page-mark"><i :class="pageItem.page_type === 'directory' ? 'bi bi-folder' : 'bi bi-file-earmark'"></i><i class="status-dot"></i></span>
              <div class="page-identity"><h2>{{ pageItem.name }}</h2><code>{{ pageItem.code }}</code></div>
            </div>
            <p class="page-route"><small>路由路径</small><strong>{{ pageItem.route_path || '未设置路由' }}</strong></p>
            <div class="page-relation"><small>上级目录</small><strong>{{ pageItem.parent_name || '顶级页面' }}</strong></div>
            <div class="page-badges"><span :class="pageItem.page_type === 'directory' ? 'type-directory' : 'type-page'">{{ pageItem.page_type_label }}</span><span :class="pageItem.is_visible ? 'is-visible' : 'is-hidden'">{{ pageItem.is_visible ? '菜单可见' : '菜单隐藏' }}</span><span :class="pageItem.is_active ? 'is-active' : 'is-off'">{{ pageItem.is_active ? '正常' : '已停用' }}</span></div>
            <footer><span><small>排序</small><strong>{{ pageItem.sort_order }}</strong></span><span><small>{{ pageItem.page_type === 'directory' ? '下级数量' : '最近更新' }}</small><strong>{{ pageItem.page_type === 'directory' ? pageItem.children_count : formatDate(pageItem.updated_at) }}</strong></span></footer>
            <AppSelect v-if="getPageActions(pageItem).length" class="page-actions" model-value="" variant="icon" :options="getPageActions(pageItem)" aria-label="页面快捷操作" @update:model-value="handlePageAction($event, pageItem)"><template #trigger><i class="bi bi-three-dots"></i></template></AppSelect>
          </article>
        </div>
        <div v-else class="list-state">
          <template v-if="isLoading"><i class="bi bi-arrow-repeat loading-icon"></i><strong>正在加载页面</strong></template>
          <template v-else-if="errorMessage"><i class="bi bi-exclamation-circle error-icon"></i><strong>页面列表加载失败</strong><span>{{ errorMessage }}</span><button type="button" @click="loadPages">重新加载</button></template>
          <template v-else><i class="bi bi-window-x"></i><strong>没有符合条件的页面</strong><span>可以调整筛选或创建新的页面。</span></template>
        </div>
      </div>
    </Transition>

    <footer class="pagination"><span>{{ pageDescription }}</span><div><button type="button" :disabled="currentPage <= 1" @click="changePage(currentPage - 1)"><i class="bi bi-chevron-left"></i></button><strong>{{ currentPage }} / {{ totalPages }}</strong><button type="button" :disabled="currentPage >= totalPages" @click="changePage(currentPage + 1)"><i class="bi bi-chevron-right"></i></button></div></footer>

    <!-- ============ 新建和编辑页面弹窗 ============ -->
    <AppModal v-model="isFormOpen" :title="formMode === 'create' ? '新建页面' : '编辑页面'" size="large">
      <form class="page-form" @submit.prevent="submitPageForm">
        <div class="form-grid"><label><span>页面名称 <em>*</em></span><input v-model="pageForm.name" maxlength="50" placeholder="例如：页面管理" /><small v-if="formErrors.name" class="field-error">{{ formErrors.name }}</small></label><label><span>页面编码 <em>*</em></span><input v-model="pageForm.code" maxlength="100" placeholder="例如：system_page" /><small v-if="formErrors.code" class="field-error">{{ formErrors.code }}</small></label></div>
        <div class="form-grid"><label><span>页面类型</span><AppSelect :model-value="pageForm.page_type" :options="[{ label: '目录', value: 'directory' }, { label: '普通页面', value: 'page' }]" @update:model-value="pageForm.page_type = String($event) as PageType" /></label><label><span>上级目录</span><AppSelect :model-value="pageForm.parent_id === null ? '' : String(pageForm.parent_id)" :options="parentOptions" @update:model-value="pageForm.parent_id = $event === '' ? null : Number($event)" /></label></div>
        <div class="form-grid"><label><span>路由路径</span><input v-model="pageForm.route_path" maxlength="255" placeholder="/admin/pages" /></label><label><span>图标名称</span><input v-model="pageForm.icon" maxlength="100" placeholder="例如：window" /></label></div>
        <label><span>排序数字</span><input v-model.number="pageForm.sort_order" type="number" min="0" /><small>数字越小越靠前。</small></label>
        <div class="switch-list"><div><span><strong>菜单中显示</strong><small>关闭后页面仍可存在，但不会出现在菜单。</small></span><button type="button" role="switch" :class="{ 'is-on': pageForm.is_visible }" @click="pageForm.is_visible = !pageForm.is_visible"><span></span></button></div><div><span><strong>立即启用</strong><small>停用后页面不能继续授权或访问。</small></span><button type="button" role="switch" :class="{ 'is-on': pageForm.is_active }" @click="pageForm.is_active = !pageForm.is_active"><span></span></button></div></div>
        <p v-if="formError" class="form-error">{{ formError }}</p>
      </form>
      <template #footer><button class="secondary-button" type="button" :disabled="isFormSubmitting" @click="isFormOpen = false">取消</button><button class="primary-button" type="button" :disabled="isFormSubmitting" @click="submitPageForm">{{ isFormSubmitting ? '正在保存' : '保存页面' }}</button></template>
    </AppModal>

    <AppModal v-model="isStatusOpen" :title="statusTarget?.is_active ? '停用页面' : '启用页面'" size="small"><div v-if="statusTarget" class="confirm-box"><i :class="statusTarget.is_active ? 'bi bi-pause-circle' : 'bi bi-check-circle'"></i><h3>{{ statusTarget.is_active ? '确认停用这个页面？' : '确认启用这个页面？' }}</h3><p>{{ statusTarget.name }}</p></div><template #footer><button class="secondary-button" type="button" @click="isStatusOpen = false">取消</button><button class="primary-button" type="button" :disabled="isStatusSubmitting" @click="submitStatusChange">确认</button></template></AppModal>
    <AppModal v-model="isDeleteOpen" title="删除页面" size="small"><div v-if="deleteTarget" class="confirm-box is-danger"><i class="bi bi-trash"></i><h3>确认删除这个页面？</h3><p>{{ deleteTarget.name }}{{ deleteTarget.children_count ? `包含 ${deleteTarget.children_count} 个下级页面，当前不能直接删除。` : '，删除后无法恢复。' }}</p></div><template #footer><button class="secondary-button" type="button" @click="isDeleteOpen = false">取消</button><button class="primary-button danger-button" type="button" :disabled="isDeleteSubmitting || Boolean(deleteTarget?.children_count)" @click="submitDelete">确认删除</button></template></AppModal>
  </section>
</template>

<style scoped>
.page-management{display:flex;min-height:calc(100dvh - 112px);font-family:inherit;font-size:15px;flex-direction:column}.page-header{display:flex;align-items:center;justify-content:space-between;gap:24px;margin-bottom:22px;padding-top:6px}.stats{display:flex;flex-wrap:wrap;gap:12px}.stats article{display:flex;min-width:150px;min-height:64px;align-items:center;gap:12px;padding:10px 18px 10px 10px;border:1px solid rgb(226 232 240 / 65%);border-radius:17px;background:#fff;box-shadow:0 9px 25px rgb(71 85 105 / 6%)}.stat-icon{display:grid;width:42px;height:42px;border-radius:50%;font-size:18px;place-items:center}.stat-icon.is-total{color:#6366f1;background:#eeeeff}.stat-icon.is-directory{color:#a66c13;background:#fff5df}.stat-icon.is-page{color:#168667;background:#eaf8f3}.stats small,.stats strong{display:block}.stats small{color:#778399;font-size:13px}.stats strong{margin-top:2px;color:#273449;font-size:20px}.header-actions{display:flex;align-items:center;gap:10px}.search{display:flex;width:min(330px,32vw);align-items:center;gap:8px;padding:0 12px;border-radius:999px;background:#fff}.search>i{color:#8a94a6}.search input{min-width:0;min-height:44px;flex:1;border:0;outline:0;background:transparent}.search button{border:0;color:#8a94a6;background:transparent}.primary-button,.secondary-button{display:inline-flex;min-height:42px;align-items:center;justify-content:center;gap:7px;padding:0 16px;border:0;border-radius:11px;font-weight:600}.primary-button{color:#fff;background:#6366f1;box-shadow:0 8px 20px rgb(99 102 241 / 20%)}.secondary-button{color:#596274;background:#edf0f5}.danger-button{background:#c44f66}.toolbar{display:flex;align-items:center;justify-content:space-between;gap:18px;margin-bottom:18px}.type-tabs{position:relative;display:grid;grid-template-columns:repeat(3,minmax(88px,1fr));gap:5px;padding:5px;border-radius:15px;background:#fff}.tab-indicator{position:absolute;top:5px;left:5px;width:calc((100% - 20px)/3);height:36px;border-radius:11px;background:#eeeeff;transform:translateX(calc(var(--tab-index)*(100% + 5px)));transition:transform .3s}.type-tabs button{position:relative;z-index:1;min-height:36px;padding:0 14px;border:0;color:#7a8597;background:transparent;font-size:13px;font-weight:600}.type-tabs button.is-active{color:#6366f1}.toolbar-right,.view-switch{display:flex;align-items:center;gap:7px}.refresh-button,.view-switch button{display:grid;width:40px;height:40px;border:0;border-radius:11px;color:#8a94a6;background:transparent;place-items:center}.refresh-button:hover,.view-switch button.is-active{color:#6366f1;background:#fff;box-shadow:0 7px 18px rgb(71 85 105 / 7%)}.is-spinning,.loading-icon{animation:spin .8s linear infinite}@keyframes spin{to{transform:rotate(360deg)}}.page-collection.is-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:18px}.page-card{position:relative;min-width:0;padding:20px;border:1px solid transparent;border-radius:20px;background:#fff;box-shadow:inset 0 3px 0 #7d83c7,0 12px 32px rgb(71 85 105 / 7%)}.page-card.is-directory{box-shadow:inset 0 3px 0 #d39a37,0 12px 32px rgb(71 85 105 / 7%)}.page-card.is-disabled{opacity:.72}.page-main{display:flex;align-items:center;gap:11px;padding-right:38px}.page-mark{position:relative;display:grid;width:54px;height:54px;flex:0 0 auto;border-radius:50%;color:#6366f1;background:#eeeeff;font-size:18px;place-items:center}.is-directory .page-mark{color:#a66c13;background:#fff5df}.status-dot{position:absolute;right:-1px;bottom:-1px;width:15px;height:15px;border:3px solid #fff;border-radius:50%;background:#16a37b;box-shadow:0 0 0 2px rgb(22 163 123 / 13%)}.is-disabled .status-dot{background:#9b7a84}.page-identity{min-width:0}.page-identity h2{margin:0;overflow:hidden;color:#273449;font-size:17px;text-overflow:ellipsis;white-space:nowrap}.page-identity code{display:block;margin-top:2px;overflow:hidden;color:#7b8798;font:12px inherit;text-overflow:ellipsis;white-space:nowrap}.page-route{margin:16px 0 0;padding-top:14px;border-top:1px solid #edf0f5}.page-route small,.page-route strong,.page-relation small,.page-relation strong{display:block}.page-route small,.page-relation small,.page-card footer small{color:#7f8a9d;font-size:12px}.page-route strong,.page-relation strong{margin-top:3px;overflow:hidden;color:#465368;font-size:13px;text-overflow:ellipsis;white-space:nowrap}.page-relation{margin-top:12px}.page-badges{display:flex;flex-wrap:wrap;gap:6px;margin-top:13px}.page-badges span{display:inline-flex;min-height:23px;align-items:center;padding:0 8px;border-radius:7px;font-size:11px;font-weight:700}.type-directory{color:#94671e;background:#fff4df}.type-page{color:#555bb2;background:#eeeeff}.is-visible,.is-active{color:#157b62;background:#eaf8f3}.is-hidden,.is-off{color:#a14d5e;background:#fbeef1}.page-card footer{display:flex;align-items:flex-end;justify-content:space-between;gap:12px;margin-top:15px;padding-top:13px;border-top:1px solid #edf0f5}.page-card footer span:last-child{text-align:right}.page-card footer small,.page-card footer strong{display:block}.page-card footer strong{margin-top:2px;color:#59677b;font-size:13px}.page-actions{position:absolute;top:20px;right:20px}.page-collection.is-list{display:grid;gap:10px}.is-list .page-card{display:grid;grid-template-columns:60px minmax(180px,1fr) minmax(180px,1fr) minmax(140px,.7fr) minmax(230px,1.1fr) 34px;align-items:center;gap:14px;padding:13px 16px;box-shadow:inset 3px 0 0 #7d83c7,0 9px 24px rgb(71 85 105 / 6%)}.is-list .page-card.is-directory{box-shadow:inset 3px 0 0 #d39a37,0 9px 24px rgb(71 85 105 / 6%)}.is-list .page-main{display:contents}.is-list .page-mark{grid-column:1;width:46px;height:46px}.is-list .page-identity{grid-column:2}.is-list .page-route{grid-column:3;margin:0;padding:0;border:0}.is-list .page-relation{grid-column:4;margin:0}.is-list .page-badges{grid-column:5;margin:0}.is-list .page-card footer{display:none}.is-list .page-actions{position:static;grid-column:6}.list-state{display:flex;min-height:280px;align-items:center;justify-content:center;gap:8px;color:#7b8799;flex-direction:column;text-align:center}.list-state>i{color:#6366f1;font-size:28px}.list-state button{padding:8px 14px;border:0;border-radius:9px;color:#fff;background:#6366f1}.pagination{display:flex;align-items:center;justify-content:space-between;margin-top:auto;padding-top:20px;color:#7b8495;font-size:13px}.pagination>div{display:flex;align-items:center;gap:8px}.pagination button{display:grid;width:36px;height:36px;border:1px solid #dfe4ee;border-radius:10px;color:#596274;background:#fff;place-items:center}.pagination button:disabled{opacity:.4}.pagination strong{min-width:54px;text-align:center}.page-form{display:grid;gap:17px}.form-grid{display:grid;grid-template-columns:1fr 1fr;gap:14px}.page-form label>span{display:block;margin-bottom:7px;color:#273449;font-size:13px;font-weight:600}.page-form em{color:#c44f66;font-style:normal}.page-form input{width:100%;min-height:44px;padding:0 12px;border:1px solid #dfe4ee;border-radius:11px;outline:0;background:#fafbfe}.page-form input:focus{border-color:rgb(99 102 241 / 45%);background:#fff;box-shadow:0 0 0 4px rgb(99 102 241 / 10%)}.page-form label>small{display:block;margin-top:5px;color:#8992a2;font-size:11px}.field-error{color:#c44f66!important}.switch-list{display:grid;grid-template-columns:1fr 1fr;gap:12px}.switch-list>div{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:13px;border-radius:12px;background:#f7f8fa}.switch-list strong,.switch-list small{display:block}.switch-list strong{color:#273449;font-size:13px}.switch-list small{color:#8490a3;font-size:11px}.switch-list button{position:relative;width:46px;height:27px;border:0;border-radius:999px;background:#c9d0dc}.switch-list button>span{position:absolute;top:4px;left:4px;width:19px;height:19px;border-radius:50%;background:#fff;transition:transform .2s}.switch-list button.is-on{background:#6366f1}.switch-list button.is-on>span{transform:translateX(19px)}.form-error{margin:0;padding:10px;border-radius:9px;color:#c44f66;background:#fff0f3;font-size:12px}.confirm-box{text-align:center}.confirm-box>i{color:#6366f1;font-size:38px}.confirm-box.is-danger>i{color:#c44f66}.confirm-box h3{margin:10px 0 5px;color:#273449}.confirm-box p{margin:0;color:#778399;font-size:13px}
@media(max-width:1300px){.page-collection.is-grid{grid-template-columns:repeat(3,minmax(0,1fr))}.is-list .page-card{grid-template-columns:60px minmax(170px,1fr) minmax(160px,1fr) minmax(210px,1.1fr) 34px}.is-list .page-relation{display:none}.is-list .page-badges{grid-column:4}.is-list .page-actions{grid-column:5}}
@media(max-width:900px){.page-header{align-items:stretch;flex-direction:column}.header-actions{justify-content:space-between}.search{width:100%}.toolbar{align-items:stretch;flex-direction:column}.toolbar-right{justify-content:space-between}.page-collection.is-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:620px){.stats{display:grid;grid-template-columns:1fr 1fr}.stats article{min-width:0}.stats article:first-child{grid-column:1/-1}.header-actions{display:grid;grid-template-columns:minmax(0,1fr) auto}.primary-button{padding-inline:13px}.toolbar-right{display:grid;grid-template-columns:1fr 1fr 40px auto}.page-collection.is-grid{grid-template-columns:1fr}.page-collection.is-list{gap:8px}.is-list .page-card{grid-template-columns:48px minmax(0,1fr) 34px;grid-template-rows:auto auto;padding:12px 13px;border-radius:14px}.is-list .page-mark{grid-column:1;grid-row:1/span 2;width:44px;height:44px}.is-list .page-identity{grid-column:2;grid-row:1}.is-list .page-badges{display:flex;grid-column:2;grid-row:2;gap:5px}.is-list .page-badges span{min-height:20px;padding-inline:6px;font-size:10px}.is-list .page-route,.is-list .page-relation{display:none}.is-list .page-actions{grid-column:3;grid-row:1/span 2}.pagination{gap:10px}.pagination>span{min-width:0}.form-grid,.switch-list{grid-template-columns:1fr}}
</style>
