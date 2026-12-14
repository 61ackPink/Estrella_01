<script setup lang="ts">
// 授权弹窗独立管理页面树、操作权限和未保存的修改。
import { computed, onBeforeUnmount, ref } from 'vue'

import { getApiErrorMessage } from '@/api/error'
import { useMessage } from '@/composables/useMessage'
import { getRoleAuthorization, updateRoleAuthorization } from '@/modules/rbac/api'
import type { PageNode, PermissionItem, RoleItem } from '@/modules/rbac/types'
import { usePermissionStore } from '@/stores/permission'

const props = defineProps<{ canAuthorizeRole: (role: RoleItem) => boolean }>()
const message = useMessage()
const permissionStore = usePermissionStore()

interface FlatPage extends PageNode {
  depth: number
}

// ============ 角色授权 ============
const isAuthorizationOpen = ref(false)
const isAuthorizationDiscardOpen = ref(false)
const authorizationTarget = ref<RoleItem | null>(null)
const authorizationPages = ref<PageNode[]>([])
const authorizationPermissions = ref<PermissionItem[]>([])
const selectedPageIds = ref(new Set<number>())
const selectedPermissionIds = ref(new Set<number>())
const initialPageIds = ref<number[]>([])
const initialPermissionIds = ref<number[]>([])
const activePageId = ref<number | null>(null)
const isAuthorizationLoading = ref(false)
const isAuthorizationSaving = ref(false)
const loadError = ref('')
let loadRevision = 0
onBeforeUnmount(() => { loadRevision += 1 })
const pageSearchKeyword = ref('')
const collapsedAuthorizationDirectoryIds = ref(new Set<number>())

/** 把目录和页面按显示顺序铺平，保留层级供左侧缩进使用。 */
function flattenPages(nodes: PageNode[], depth = 0): FlatPage[] {
  return nodes.flatMap((node) => [
    { ...node, depth },
    ...flattenPages(node.children, depth + 1),
  ])
}

const flatPages = computed(() => flattenPages(authorizationPages.value))
const filteredFlatPages = computed(() => {
  const keyword = pageSearchKeyword.value.trim().toLowerCase()
  if (keyword) {
    return flatPages.value.filter((pageItem) => (
      pageItem.name.toLowerCase().includes(keyword) || pageItem.code.toLowerCase().includes(keyword)
    ))
  }

  return flatPages.value.filter((pageItem) => {
    let parentId = pageItem.parent_id

    while (parentId) {
      if (collapsedAuthorizationDirectoryIds.value.has(parentId)) return false
      parentId = flatPages.value.find((item) => item.id === parentId)?.parent_id ?? null
    }

    return true
  })
})
const hasBackendPermissions = computed(() => (
  authorizationPermissions.value.some((permission) => permission.page_id === null)
))
const currentPage = computed(() => (
  flatPages.value.find((item) => item.id === activePageId.value) || null
))
const currentPermissions = computed(() => (
  authorizationPermissions.value.filter((permission) => (
    permission.page_id === activePageId.value && permission.is_active
  ))
))
// 页面保持开放时，锁定的查看权限不计入批量操作范围。
const editableCurrentPermissions = computed(() => (
  currentPermissions.value.filter((permission) => !isRequiredViewPermission(permission))
))
const areAllEditablePermissionsSelected = computed(() => (
  editableCurrentPermissions.value.length > 0 && editableCurrentPermissions.value.every((permission) => (
    selectedPermissionIds.value.has(permission.id)
  ))
))
const permissionGroupNames: Record<string, string> = {
  pages: '页面管理',
  permissions: '操作权限',
  roles: '角色管理',
  users: '用户管理',
}
const permissionGroups = computed(() => {
  const page = currentPage.value
  const permissions = currentPermissions.value

  // 页面内按实际归属分组，即使查看和管理权限的编码前缀不同。
  if (page) return [{ code: `page-${page.id}`, name: page.name, permissions }]

  const groups = new Map<string, PermissionItem[]>()
  permissions.forEach((permission) => {
    const groupCode = permission.code.split('.')[0] || 'other'
    const permissions = groups.get(groupCode) || []
    permissions.push(permission)
    groups.set(groupCode, permissions)
  })
  return [...groups.entries()].map(([code, permissions]) => ({
    code,
    name: permissionGroupNames[code] || '其他权限',
    permissions,
  }))
})
const isCurrentPageSelected = computed(() => (
  activePageId.value !== null && selectedPageIds.value.has(activePageId.value)
))
const selectedPermissionCountByPage = (pageId: number) => (
  authorizationPermissions.value.filter((permission) => (
    permission.page_id === pageId && selectedPermissionIds.value.has(permission.id)
  )).length
)
const permissionCountByPage = (pageId: number) => (
  authorizationPermissions.value.filter((permission) => (
    permission.page_id === pageId && permission.is_active
  )).length
)
const isAuthorizationDirty = computed(() => {
  const pages = [...selectedPageIds.value].sort((a, b) => a - b)
  const permissions = [...selectedPermissionIds.value].sort((a, b) => a - b)
  return pages.join(',') !== [...initialPageIds.value].sort((a, b) => a - b).join(',') ||
    permissions.join(',') !== [...initialPermissionIds.value].sort((a, b) => a - b).join(',')
})

// ============ 关闭授权弹窗前先检查有没有未保存的修改 ============
/** 保存期间禁止关闭，有修改时先让用户确认是否放弃。 */
function requestCloseAuthorization() {
  if (isAuthorizationSaving.value) return

  if (isAuthorizationDirty.value) {
    isAuthorizationDiscardOpen.value = true
    return
  }

  closeAuthorization()
}

/** 关闭按钮和遮罩点击都走同一套未保存检查。 */
function handleAuthorizationModelUpdate(value: boolean) {
  if (value) {
    isAuthorizationOpen.value = true
    return
  }

  requestCloseAuthorization()
}

/** 关闭时作废未完成的读取，避免旧结果或错误提示影响下次打开。 */
function closeAuthorization() {
  loadRevision += 1
  isAuthorizationDiscardOpen.value = false
  isAuthorizationOpen.value = false
}

/** 查出页面上方的全部目录，开放页面时一并勾选。 */
function getAncestorIds(pageId: number) {
  const ids: number[] = []
  let pageItem = flatPages.value.find((item) => item.id === pageId)
  while (pageItem?.parent_id) {
    ids.push(pageItem.parent_id)
    pageItem = flatPages.value.find((item) => item.id === pageItem?.parent_id)
  }
  return ids
}

/** 找齐目录下的所有层级，避免漏掉嵌套页面。 */
function getDescendantIds(pageId: number) {
  const ids: number[] = []
  const walk = (parentId: number) => {
    flatPages.value.filter((item) => item.parent_id === parentId).forEach((item) => {
      ids.push(item.id)
      walk(item.id)
    })
  }
  walk(pageId)
  return ids
}

// ============ 普通页面必须带有查看权限 ============
/** 判断这项操作是不是页面的查看权限。 */
function isViewPermission(permission: PermissionItem) {
  return permission.page_id !== null && permission.code.endsWith('.view')
}

/** 查找当前页面可以分配的查看权限。 */
function getPageViewPermission(pageId: number) {
  return authorizationPermissions.value.find((permission) => (
    permission.page_id === pageId && permission.is_active && isViewPermission(permission)
  ))
}

/** 页面开放期间锁住对应的查看权限，避免能进页面却看不到内容。 */
function isRequiredViewPermission(permission: PermissionItem) {
  return isViewPermission(permission)
    && permission.page_id !== null
    && selectedPageIds.value.has(permission.page_id)
    && selectedPermissionIds.value.has(permission.id)
}

/** 开放页面时一并勾选上级目录和查看权限，缺少查看权限就跳过。 */
function selectPageWithViewPermission(
  pageId: number,
  pages: Set<number>,
  permissions: Set<number>,
  showWarning = true,
) {
  const pageItem = flatPages.value.find((item) => item.id === pageId)
  if (!pageItem || pageItem.page_type !== 'page' || !pageItem.is_active) return false

  const viewPermission = getPageViewPermission(pageId)
  if (!viewPermission) {
    if (showWarning) message.warning(`当前没有“${pageItem.name}”的查看权限，不能开放该页面。`)
    return false
  }

  pages.add(pageId)
  getAncestorIds(pageId).forEach((id) => pages.add(id))
  permissions.add(viewPermission.id)
  return true
}

// ============ 目录权限跟随子页面自动整理 ============
/** 根据普通页面的选中情况补齐上级目录，移除没有选中页面的目录。 */
function normalizeSelectedPages(pageIds: Set<number>) {
  const normalized = new Set(pageIds)

  // 普通页面被选中时，补齐它上面的目录。
  flatPages.value.forEach((pageItem) => {
    if (pageItem.page_type === 'page' && normalized.has(pageItem.id)) {
      getAncestorIds(pageItem.id).forEach((id) => normalized.add(id))
    }
  })

  // 目录下面没有任何已选普通页面时，自动取消这个目录。
  flatPages.value
    .filter((pageItem) => pageItem.page_type === 'directory')
    .sort((a, b) => b.depth - a.depth)
    .forEach((directory) => {
      const hasSelectedChildPage = getDescendantIds(directory.id).some((id) => {
        const child = flatPages.value.find((item) => item.id === id)
        return child?.page_type === 'page' && normalized.has(id)
      })

      if (!hasSelectedChildPage) normalized.delete(directory.id)
    })

  return normalized
}

/** 只收起或展开目录，不改已选权限。 */
function toggleAuthorizationDirectory(pageId: number) {
  const next = new Set(collapsedAuthorizationDirectoryIds.value)
  if (next.has(pageId)) next.delete(pageId)
  else next.add(pageId)
  collapsedAuthorizationDirectoryIds.value = next
}

/** 切换页面访问状态，并同步处理相关页面和操作权限。 */
function togglePage(pageId: number) {
  const next = new Set(selectedPageIds.value)
  const permissions = new Set(selectedPermissionIds.value)
  const targetPage = flatPages.value.find((item) => item.id === pageId)
  if (next.has(pageId)) {
    const removedIds = [pageId, ...getDescendantIds(pageId)]
    removedIds.forEach((id) => next.delete(id))
    authorizationPermissions.value.forEach((permission) => {
      if (permission.page_id !== null && removedIds.includes(permission.page_id)) {
        permissions.delete(permission.id)
      }
    })
  } else {
    if (targetPage?.page_type === 'directory') {
      let hasUnavailablePage = false
      getDescendantIds(pageId).forEach((id) => {
        const child = flatPages.value.find((item) => item.id === id)
        if (child?.page_type === 'page' && child.is_active) {
          if (!selectPageWithViewPermission(id, next, permissions, false)) hasUnavailablePage = true
        }
      })
      if (hasUnavailablePage) message.warning('部分页面缺少可分配的查看权限，已自动跳过。')
    } else {
      if (!selectPageWithViewPermission(pageId, next, permissions)) return
    }
  }
  selectedPageIds.value = normalizeSelectedPages(next)
  selectedPermissionIds.value = permissions
}

/** 勾选操作权限时一起检查所属页面的访问权限。 */
function togglePermission(permission: PermissionItem) {
  const next = new Set(selectedPermissionIds.value)
  if (next.has(permission.id)) {
    if (isRequiredViewPermission(permission)) {
      message.warning('页面保持允许访问时，不能取消它的查看权限。')
      return
    }
    next.delete(permission.id)
  }
  else {
    if (permission.page_id !== null) {
      const pages = new Set(selectedPageIds.value)
      if (!selectPageWithViewPermission(permission.page_id, pages, next)) return
      selectedPageIds.value = pages
    }
    next.add(permission.id)
  }
  selectedPermissionIds.value = next
}

/** 根据当前选中情况全选或清空可编辑的权限。 */
function toggleAllCurrentPermissions() {
  const permissions = editableCurrentPermissions.value
  if (!permissions.length) return

  if (areAllEditablePermissionsSelected.value) clearPermissionGroup(permissions)
  else selectPermissionGroup(permissions)
}

/** 全选本组操作前，先保证对应页面可以访问。 */
function selectPermissionGroup(permissions: PermissionItem[]) {
  const next = new Set(selectedPermissionIds.value)
  if (activePageId.value !== null) {
    const pages = new Set(selectedPageIds.value)
    if (!selectPageWithViewPermission(activePageId.value, pages, next)) return
    selectedPageIds.value = pages
  }
  permissions.forEach((permission) => next.add(permission.id))
  selectedPermissionIds.value = next
}

/** 清空本组时保留页面必须具备的查看权限。 */
function clearPermissionGroup(permissions: PermissionItem[]) {
  const next = new Set(selectedPermissionIds.value)
  permissions.forEach((permission) => {
    if (!isRequiredViewPermission(permission)) next.delete(permission.id)
  })
  selectedPermissionIds.value = next
}

/** 检查操作权限后打开弹窗，读取目标角色可分配和已选的权限。 */
async function openAuthorizationModal(role: RoleItem) {
  if (isAuthorizationSaving.value) return
  if (!props.canAuthorizeRole(role)) {
    message.warning('不能修改自己当前角色的权限。')
    return
  }

  // 即使连续打开同一个角色，也只接收最后一次请求的结果。
  const revision = ++loadRevision
  authorizationTarget.value = role
  authorizationPages.value = []
  authorizationPermissions.value = []
  selectedPageIds.value = new Set()
  selectedPermissionIds.value = new Set()
  initialPageIds.value = []
  initialPermissionIds.value = []
  activePageId.value = null
  isAuthorizationDiscardOpen.value = false
  loadError.value = ''
  pageSearchKeyword.value = ''
  collapsedAuthorizationDirectoryIds.value = new Set()
  isAuthorizationOpen.value = true
  isAuthorizationLoading.value = true

  try {
    const result = await getRoleAuthorization(role.id)
    if (revision !== loadRevision) return
    authorizationPages.value = result.data.available_pages
    authorizationPermissions.value = result.data.available_permissions
    const normalizedPageIds = normalizeSelectedPages(new Set(result.data.page_ids))
    initialPageIds.value = [...normalizedPageIds]
    initialPermissionIds.value = result.data.permission_ids
    const nextPages = new Set(initialPageIds.value)
    const nextPermissions = new Set(initialPermissionIds.value)
    flatPages.value.forEach((pageItem) => {
      if (pageItem.page_type !== 'page' || !nextPages.has(pageItem.id)) return
      const viewPermission = getPageViewPermission(pageItem.id)
      if (viewPermission) nextPermissions.add(viewPermission.id)
      else nextPages.delete(pageItem.id)
    })
    selectedPageIds.value = normalizeSelectedPages(nextPages)
    selectedPermissionIds.value = nextPermissions
    const firstPageWithPermissions = flattenPages(result.data.available_pages).find((pageItem) => (
      result.data.available_permissions.some((permission) => permission.page_id === pageItem.id)
    ))
    activePageId.value = firstPageWithPermissions?.id ?? null
  } catch (error) {
    if (revision !== loadRevision) return
    loadError.value = getApiErrorMessage(error)
    message.error(loadError.value)
  } finally {
    if (revision === loadRevision) isAuthorizationLoading.value = false
  }
}

/** 保存前再检查一次操作权限，改到自己的角色时刷新当前账号权限。 */
async function saveAuthorization() {
  const role = authorizationTarget.value
  // 授权接口会整体替换权限，清单还没读成功时不能提交空集合。
  if (!role || !isAuthorizationOpen.value || isAuthorizationLoading.value || loadError.value || isAuthorizationSaving.value) return
  if (!props.canAuthorizeRole(role)) {
    message.warning('当前账号不能修改这个角色的权限')
    return
  }
  isAuthorizationSaving.value = true

  try {
    const result = await updateRoleAuthorization(role.id, {
      page_ids: [...selectedPageIds.value],
      permission_ids: [...selectedPermissionIds.value],
    })
    initialPageIds.value = result.data.page_ids
    initialPermissionIds.value = result.data.permission_ids
    if (role.id === permissionStore.roleId) {
      try {
        await permissionStore.loadAccess({ force: true })
      } catch {
        // 服务端已经保存成功，刷新失败时不要让用户重复提交。
        closeAuthorization()
        message.warning('授权已保存，当前账号权限刷新失败，请刷新页面。')
        return
      }
    }
    closeAuthorization()
    message.success(result.message)
  } catch (error) {
    // 保存失败只提示原因，保留当前勾选，方便用户修改后重试。
    message.error(getApiErrorMessage(error))
  } finally {
    isAuthorizationSaving.value = false
  }
}

defineExpose({ open: openAuthorizationModal })
</script>

<template>
  <AppModal :model-value="isAuthorizationOpen" title="角色授权" size="wide" :body-scroll="false"
    @update:model-value="handleAuthorizationModelUpdate">
    <template #header>
      <div v-if="authorizationTarget" class="authorization-title"><span>{{ authorizationTarget.name.trim().slice(0,
        1).toUpperCase() }}</span>
        <div>
          <h2>角色授权</h2>
          <p>{{ authorizationTarget.name }} · {{ authorizationTarget.code }}</p>
        </div>
      </div>
    </template>
    <div v-if="authorizationTarget" class="authorization">
      <header class="authorization-summary"><span><strong>为“{{ authorizationTarget.name }}”配置权限</strong></span>
        <div><span>已选页面 <b>{{ selectedPageIds.size }}</b></span><span>操作权限 <b>{{ selectedPermissionIds.size
              }}</b></span>
        </div>
      </header>
      <div v-if="isAuthorizationLoading" class="authorization-state"><i
          class="bi bi-arrow-repeat loading-icon"></i><span>正在加载授权信息...</span></div>
      <div v-else-if="loadError" class="authorization-state is-error"><i
          class="bi bi-exclamation-circle"></i><span>{{ loadError }}</span></div>
      <div v-else class="authorization-layout">
        <nav class="page-tree" aria-label="页面权限">
          <div class="page-search">
            <AppSearchInput v-model="pageSearchKeyword" placeholder="查找页面" aria-label="查找页面" />
          </div>
          <div class="page-tree-scroll">
            <div class="page-tree-heading"><strong>页面访问权限</strong><span>{{ selectedPageIds.size }} / {{ flatPages.length
                }}</span></div>
            <TransitionGroup name="auth-tree" tag="div" class="page-tree-list">
              <button v-for="pageItem in filteredFlatPages" :key="pageItem.id" type="button" class="app-navigation-item"
                :class="{ 'is-active': activePageId === pageItem.id, 'is-directory': pageItem.page_type === 'directory', 'is-granted': selectedPageIds.has(pageItem.id) }"
                :style="{ '--depth': pageItem.depth }" @click="activePageId = pageItem.id">
                <span class="page-type-icon"><i
                    :class="pageItem.page_type === 'directory' ? 'bi bi-folder' : 'bi bi-file-earmark'"></i></span>
                <span><strong>{{ pageItem.name }}</strong>
                  <Transition name="status-text" mode="out-in"><small
                      :key="selectedPageIds.has(pageItem.id) ? 'granted' : 'closed'">{{ selectedPageIds.has(pageItem.id)
                      ?
                      '已允许访问' : '未开放' }}</small></Transition>
                </span>
                <span v-if="pageItem.page_type === 'directory'" class="directory-collapse"
                  :class="{ 'is-collapsed': collapsedAuthorizationDirectoryIds.has(pageItem.id) }" role="button"
                  tabindex="0" :aria-label="collapsedAuthorizationDirectoryIds.has(pageItem.id) ? '展开目录' : '折叠目录'"
                  @click.stop="toggleAuthorizationDirectory(pageItem.id)"
                  @keydown.enter.stop.prevent="toggleAuthorizationDirectory(pageItem.id)">
                  <i class="bi bi-chevron-down" aria-hidden="true"></i>
                </span>
                <span v-else class="page-count"
                  :class="{ 'has-selected': selectedPermissionCountByPage(pageItem.id) > 0 }">
                  {{ selectedPermissionCountByPage(pageItem.id) }}/{{ permissionCountByPage(pageItem.id) }}
                </span>
              </button>
            </TransitionGroup>
            <div v-if="hasBackendPermissions" class="tree-divider"><span>系统级权限</span></div>
            <button v-if="hasBackendPermissions" type="button" :class="{ 'is-active': activePageId === null }"
              @click="activePageId = null"><span class="page-type-icon"><i
                  class="bi bi-shield-check"></i></span><span><strong>通用操作权限</strong><small>不属于具体页面</small></span><span
                class="page-granted is-backend">独立配置</span></button>
          </div>
        </nav>
        <section class="permission-panel">
          <Transition name="app-fade-slide" mode="out-in">
            <div :key="activePageId ?? 'general'" class="permission-panel-content">
              <div class="permission-pane-head"><span class="permission-title-row">
                  <h3>{{ currentPage?.name || '通用操作权限' }}</h3>
                  <div v-if="currentPage" class="access-note is-inline"
                    :class="{ 'is-allowed': isCurrentPageSelected }">
                    <i :class="isCurrentPageSelected ? 'bi bi-check-lg' : 'bi bi-info-lg'"></i>
                    <Transition name="status-text" mode="out-in"><span
                        :key="isCurrentPageSelected ? 'allowed' : 'closed'">{{ isCurrentPageSelected ? '当前页面已允许访问。' :
                        '开启页面访问后才能配置操作权限。' }}</span></Transition>
                  </div>
                </span>
                <div v-if="currentPage" class="compact-page-switch"><strong>允许访问</strong><button type="button"
                    role="switch" :aria-checked="isCurrentPageSelected" :class="{ 'is-on': isCurrentPageSelected }"
                    @click="togglePage(currentPage.id)"><span></span></button></div>
              </div>
              <div class="permission-heading"><span><strong>操作权限</strong></span>
                <div class="permission-quick"><button type="button"
                    :class="{ 'is-clear': areAllEditablePermissionsSelected }" :disabled="!editableCurrentPermissions.length"
                    @click="toggleAllCurrentPermissions"><i
                      :class="areAllEditablePermissionsSelected ? 'bi bi-x-lg' : 'bi bi-check2-all'"
                      aria-hidden="true"></i>{{ areAllEditablePermissionsSelected ? '全部清空' : '全部选择' }}</button></div>
              </div>
              <div v-if="currentPermissions.length" class="permission-groups">
                <section v-for="group in permissionGroups" :key="group.code" class="permission-group">
                  <header><span><strong>{{ group.name }}</strong><small>{{group.permissions.filter((item) =>
                        selectedPermissionIds.has(item.id)).length }} / {{ group.permissions.length }}</small></span>
                    <div><button type="button" @click="selectPermissionGroup(group.permissions)">全选本组</button><button
                        type="button" @click="clearPermissionGroup(group.permissions)">清空</button></div>
                  </header>
                  <div class="permission-grid">
                    <button v-for="permission in group.permissions" :key="permission.id" type="button"
                      :class="{ 'is-selected': selectedPermissionIds.has(permission.id), 'is-required': isRequiredViewPermission(permission) }"
                      :disabled="isRequiredViewPermission(permission)" @click="togglePermission(permission)"><span><i
                          class="bi"
                          :class="isRequiredViewPermission(permission) ? 'bi-lock-fill' : 'bi-check-lg'"></i></span><span><strong>{{
                          permission.name }}</strong><code>{{ permission.code }}</code><small>{{
                            permission.description ||
                          '允许执行此项操作' }}</small></span></button>
                  </div>
                </section>
              </div>
              <div v-else class="permission-empty">当前分组还没有可配置的操作权限。</div>
            </div>
          </Transition>
        </section>
      </div>
    </div>
    <template #footer>
      <span class="authorization-footer-summary">当前已勾选 <strong>{{ selectedPermissionIds.size }}</strong> 个操作权限</span>
      <span v-if="isAuthorizationDirty" class="unsaved-hint">有尚未保存的修改</span>
      <AppButton variant="secondary" :disabled="isAuthorizationSaving" @click="requestCloseAuthorization">
        取消
      </AppButton>
      <AppButton :loading="isAuthorizationSaving" loading-text="正在保存"
        :disabled="isAuthorizationLoading || Boolean(loadError)" @click="saveAuthorization">
        保存授权
      </AppButton>
    </template>
  </AppModal>

  <!-- ============ 放弃未保存的授权修改 ============ -->
  <AppConfirmModal v-model="isAuthorizationDiscardOpen" title="放弃授权修改" heading="确定关闭角色授权？"
    description="当前权限配置还没有保存，关闭后本次修改将会丢失。" variant="danger" icon="bi bi-exclamation-circle" confirm-text="放弃修改"
      cancel-text="继续编辑" @confirm="closeAuthorization" />
</template>

<style scoped>
.loading-icon {
  animation: loading-rotate .8s linear infinite
}

@keyframes loading-rotate {
  to {
    transform: rotate(360deg)
  }
}

.authorization>header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 15px;
  padding: 0 0 17px
}

.authorization>header strong,
.authorization>header code {
  display: block
}

.authorization>header strong {
  color: var(--color-heading);
  font-size: 16px
}

.authorization>header code {
  color: #7d8799;
  font-size: 12px
}

.authorization>header>div {
  display: flex;
  gap: 8px
}

.authorization>header>div span {
  padding: 7px 10px;
  border-radius: 9px;
  color: #555db0;
  background: #eeeeff;
  font-size: 11px;
  font-weight: 700
}

.authorization-state {
  display: flex;
  min-height: 360px;
  align-items: center;
  justify-content: center;
  gap: 8px;
  color: #7f899b
}

.authorization-state.is-error {
  color: var(--color-message-error)
}

.authorization-layout {
  display: grid;
  grid-template-columns: 270px minmax(0, 1fr);
  min-height: 430px;
  margin: 0 -24px -24px;
  border-top: 1px solid var(--color-border)
}

.page-tree-scroll>button {
  display: grid;
  width: 100%;
  grid-template-columns: 28px minmax(0, 1fr) auto;
  align-items: center;
  gap: 9px;
  min-height: 54px;
  padding: 6px 10px 6px calc(10px + var(--depth, 0) * 14px);
  border: 0;
  border-radius: 12px;
  color: #536077;
  background: transparent;
  text-align: left
}

.page-tree-scroll>button.is-active {
  color: var(--color-primary);
  background: #eeeeff;
  box-shadow: inset 3px 0 0 var(--color-primary)
}

.page-tree-scroll>button>span:nth-child(2) {
  min-width: 0
}

.page-tree strong,
.page-tree small {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap
}

.page-tree strong {
  font-size: 13px
}

.page-tree small {
  color: #8993a4;
  font-size: 11px
}

.page-type-icon {
  display: grid;
  width: 28px;
  height: 28px;
  border-radius: 8px;
  color: #68758a;
  background: #edf0f5;
  place-items: center
}

.page-tree-scroll>button.is-active .page-type-icon {
  color: var(--color-primary);
  background: #fff
}

.page-granted {
  padding: 3px 6px;
  border-radius: 6px;
  color: #8b94a5;
  background: #edf0f5;
  font-size: 10px;
  white-space: nowrap
}

.page-granted.is-selected {
  color: #157b62;
  background: #eaf8f3
}

.page-granted.is-backend {
  color: #555bb2;
  background: #eeeeff
}

.permission-panel h3 {
  margin: 0
}

.permission-panel h3 {
  color: var(--color-heading);
  font-size: 19px
}

.permission-heading {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 15px;
  margin: 19px 0 11px
}

.permission-heading strong,
.permission-heading small {
  display: block
}

.permission-heading strong {
  color: var(--color-heading);
  font-size: 13px
}

.permission-heading small {
  margin-top: 2px;
  color: #8993a4;
  font-size: 11px
}

.permission-quick {
  display: flex;
  gap: 7px
}

.permission-quick button {
  min-height: 32px;
  padding: 0 10px;
  border: 0;
  border-radius: 9px;
  color: #555db0;
  background: #eeeeff;
  font-size: 11px;
  font-weight: 700
}

.permission-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 9px
}

.permission-grid>button {
  display: grid;
  grid-template-columns: 23px minmax(0, 1fr);
  align-items: center;
  gap: 10px;
  min-height: 78px;
  padding: 12px;
  border: 1px solid transparent;
  border-radius: 12px;
  color: #596274;
  background: #f7f8fa;
  text-align: left
}

.permission-grid>button.is-selected {
  border-color: rgb(99 102 241 / 16%);
  background: #f0f0ff
}

.permission-grid>button>span:first-child {
  display: grid;
  width: 23px;
  height: 23px;
  border-radius: 7px;
  color: transparent;
  background: #e1e5ec;
  place-items: center
}

.permission-grid>button.is-selected>span:first-child {
  color: #fff;
  background: var(--color-primary)
}

.permission-grid strong,
.permission-grid code,
.permission-grid small {
  display: block
}

.permission-grid strong {
  color: #465368;
  font-size: 13px
}

.permission-grid code {
  margin-top: 1px;
  color: #777fb1;
  font-size: 11px
}

.permission-grid small {
  margin-top: 3px;
  color: #8993a4;
  font-size: 11px
}

.permission-empty {
  padding: 32px 12px;
  color: #8993a4;
  text-align: center
}

.unsaved-hint {
  margin-right: auto;
  color: #a66c13;
  font-size: 12px
}

@media(max-width:700px) {

  .authorization>header {
    align-items: flex-start;
    flex-direction: column
  }

  .authorization-layout {
    display: flex;
    min-height: 0;
    flex-direction: column
  }

  .page-tree-scroll>button {
    width: auto;
    min-width: max-content;
    padding: 5px 10px;
    box-shadow: none
  }

  .page-granted {
    display: none
  }

  .permission-heading {
    align-items: flex-start;
    flex-direction: column
  }

  .permission-grid {
    grid-template-columns: 1fr
  }

  .unsaved-hint {
    display: none
  }
}

/* ============ 授权弹窗重新整理 ============ */
.authorization>header {
  min-height: 58px;
  padding: 0 2px 14px
}

.authorization>header>span {
  display: flex;
  align-items: baseline;
  gap: 10px
}

.authorization>header strong {
  font-size: 16px
}

.authorization>header code {
  font-size: 12px
}

.authorization>header>div span {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 7px 11px
}

.authorization>header>div b {
  font-size: 14px
}

.authorization-layout {
  grid-template-columns: 280px minmax(0, 1fr)
}

.page-tree-scroll>button {
  position: relative;
  min-height: 58px
}

.tree-divider {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 15px 10px 7px;
  color: #9aa3b2;
  font-size: 10px
}

.tree-divider::after {
  height: 1px;
  flex: 1;
  background: #e4e8ef;
  content: ''
}

.permission-panel h3 {
  font-size: 20px
}

.permission-heading {
  margin: 20px 0 12px;
  padding-bottom: 11px;
  border-bottom: 1px solid #edf0f5
}

.permission-quick button {
  padding-inline: 12px
}

.permission-groups {
  display: grid;
  gap: 18px
}

.permission-group {
  min-width: 0
}

.permission-group>header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 9px
}

.permission-group>header>span {
  display: flex;
  align-items: center;
  gap: 8px
}

.permission-group>header strong {
  color: #4b576a;
  font-size: 13px
}

.permission-group>header small {
  padding: 2px 7px;
  border-radius: 999px;
  color: #68758a;
  background: #edf0f5;
  font-size: 10px
}

.permission-group>header>div {
  display: flex;
  gap: 6px
}

.permission-group>header button {
  padding: 4px 8px;
  border: 0;
  border-radius: 7px;
  color: #6c739f;
  background: #f1f1ff;
  font-size: 10px
}

.permission-grid>button {
  border-color: #edf0f5;
  background: #fafbfc;
  transition: border-color .18s, background .18s, box-shadow .18s
}

.permission-grid>button:hover {
  border-color: rgb(99 102 241 / 20%);
  background: #f7f7ff
}

.permission-grid>button.is-selected {
  border-color: rgb(99 102 241 / 35%);
  background: #f0f0ff;
  box-shadow: 0 6px 16px rgb(99 102 241 / 7%)
}

.permission-grid>button>span:first-child {
  border: 1px solid #dce1e9;
  background: #fff
}

.permission-grid>button.is-selected>span:first-child {
  border-color: var(--color-primary)
}

@media(max-width:700px) {
  .authorization>header {
    min-height: 0;
    gap: 10px
  }

  .authorization>header>span {
    align-items: flex-start;
    gap: 2px;
    flex-direction: column
  }

  .authorization>header>div {
    width: 100%
  }

  .authorization>header>div span {
    flex: 1;
    justify-content: center
  }

  .authorization-layout {
    display: flex;
    flex-direction: column
  }

  .page-tree-scroll>button {
    min-height: 48px
  }

  .page-tree-scroll>button::before,
  .page-tree-scroll>button::after {
    display: none
  }

  .tree-divider {
    display: none
  }

  .permission-panel h3 {
    font-size: 18px
  }

  .permission-heading {
    align-items: stretch;
    gap: 10px
  }

  .permission-heading>span small {
    line-height: 1.5
  }

  .permission-quick {
    align-self: flex-end
  }

  .permission-group>header {
    align-items: flex-start
  }

  .permission-group>header>div button:first-child {
    display: none
  }

  .permission-grid {
    grid-template-columns: 1fr
  }

  .permission-grid>button {
    min-height: 72px
  }
}

/* ============ 授权弹窗固定导航和局部滚动 ============ */
.authorization {
  display: flex;
  height: min(650px, calc(100dvh - 238px));
  min-height: 430px;
  font-family: var(--font-family-base);
  flex-direction: column
}

.authorization button,
.authorization code {
  font-family: inherit
}

.authorization>header {
  flex: 0 0 auto
}

.authorization-layout {
  min-height: 0;
  flex: 1;
  margin-bottom: -24px;
  overflow: hidden
}

.page-tree-scroll,
.permission-panel {
  min-height: 0;
  overscroll-behavior: contain;
  scrollbar-gutter: stable;
  overflow-x: hidden;
  overflow-y: auto
}

.page-tree-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin: 0 10px 10px
}

.page-tree-heading>strong {
  color: #818c9e;
  font-size: 12px
}

.page-tree-heading>span {
  display: flex;
  gap: 4px
}

.page-granted {
  cursor: pointer;
  transition: color .18s, background .18s
}

.page-granted:hover {
  color: #555bb2;
  background: #e7e7ff
}

.page-granted.is-selected:hover {
  color: #a14d5e;
  background: #fbeef1
}

@media(max-width:700px) {
  .authorization {
    height: min(680px, calc(100dvh - 190px));
    min-height: 420px
  }

  .authorization-layout {
    overflow: hidden
  }

  .page-tree-heading {
    position: sticky;
    left: 0;
    display: flex;
    min-width: max-content;
    align-items: center;
    margin: 0 5px 0 0;
    padding-right: 5px;
    background: #fafbfc
  }

  .page-tree-heading>strong {
    display: none
  }

  .page-tree-scroll>button {
    flex: 0 0 auto
  }

  .page-granted {
    display: inline-flex
  }
}

/* ============ 按角色授权静态稿重新整理信息层级 ============ */
.authorization-title {
  display: flex;
  align-items: center;
  gap: 12px
}

.authorization-title>span {
  display: grid;
  width: 44px;
  height: 44px;
  border-radius: var(--radius-round);
  color: var(--color-primary);
  background: var(--color-primary-soft);
  font-size: var(--font-size-card-title);
  font-weight: 600;
  box-shadow: var(--shadow-navigation-active);
  place-items: center
}

.authorization-title h2,
.authorization-title p {
  margin: 0
}

.authorization-title h2 {
  color: var(--color-heading);
  font-size: var(--font-size-section-title);
  font-weight: 600;
  line-height: 1.25
}

.authorization-title p {
  margin-top: 2px;
  color: var(--color-text-muted);
  font-size: var(--font-size-caption)
}

.authorization {
  height: min(680px, calc(100dvh - 220px));
  color: var(--color-text);
  font-size: var(--font-size-body);
  line-height: 1.6
}

.authorization-summary {
  display: grid !important;
  min-height: 74px !important;
  grid-template-columns: 1fr auto;
  align-items: center !important;
  padding: 12px 2px 14px !important
}

.authorization-summary>span strong,
.authorization-summary>span small {
  display: block
}

.authorization-summary>span strong {
  color: var(--color-heading);
  font-size: var(--font-size-body);
  font-weight: 600
}

.authorization-summary>span small {
  margin-top: 1px;
  color: var(--color-text-muted);
  font-size: var(--font-size-caption)
}

.authorization-summary>div {
  align-items: center
}

.authorization-summary>div span {
  border-radius: 10px !important;
  font-size: 12px !important
}

.authorization-layout {
  grid-template-columns: 300px minmax(0, 1fr)
}

.page-tree-heading {
  margin: 0 7px 9px
}

.page-tree-heading>strong {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
  font-weight: 500
}

.page-tree-heading>span {
  color: var(--color-text-secondary);
  font-size: var(--font-size-caption);
  font-weight: 700
}

.page-tree-scroll>button {
  min-height: 61px;
  margin-bottom: 7px;
  padding: 9px 11px 9px calc(11px + var(--depth, 0) * 14px);
  border-radius: 16px
}

.page-tree-scroll>button:hover {
  background: #fff
}

.page-tree-scroll>button.is-active {
  color: var(--color-primary);
  background: #fff;
  box-shadow: 0 10px 26px rgb(99 102 241 / 12%)
}

.page-tree-scroll>button.is-active::before {
  display: none
}

.page-tree-scroll>button.is-active::after {
  display: none
}

.page-tree-scroll>button>span:nth-child(2) strong {
  color: #273449;
  font-size: 13px
}

.page-tree-scroll>button.is-active>span:nth-child(2) strong {
  color: var(--color-primary)
}

.page-tree-scroll>button>span:nth-child(2) small {
  font-size: 10px
}

.page-type-icon {
  width: 39px;
  height: 39px;
  border-radius: 12px
}

.page-count {
  display: grid;
  min-width: 27px;
  height: 25px;
  padding: 0 6px;
  border-radius: 8px;
  color: #7b8698;
  background: #edf0f4;
  font-size: 10px;
  font-weight: 700;
  place-items: center
}

.tree-divider {
  margin-top: 16px
}

.permission-pane-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 18px
}

.permission-pane-head h3,
.permission-pane-head p {
  margin: 0
}

.permission-pane-head h3 {
  color: #273449;
  font-size: 21px
}

.permission-pane-head p {
  max-width: 520px;
  margin-top: 3px;
  color: #7b8799;
  font-size: 12px
}

.compact-page-switch {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 9px;
  padding: 9px 11px;
  border-radius: var(--radius-control);
  background: var(--color-surface-muted)
}

.compact-page-switch>strong {
  color: var(--color-text);
  font-size: var(--font-size-secondary)
}

.compact-page-switch>button {
  position: relative;
  width: 46px;
  height: 26px;
  border: 0;
  border-radius: 999px;
  background: #cbd1dc
}

.compact-page-switch>button span {
  position: absolute;
  top: 4px;
  left: 4px;
  width: 18px;
  height: 18px;
  border-radius: 50%;
  background: #fff;
  box-shadow: 0 3px 8px rgb(71 85 105 / 18%);
  transition: transform .22s
}

.compact-page-switch>button.is-on {
  background: var(--color-primary)
}

.compact-page-switch>button.is-on span {
  transform: translateX(20px)
}

.access-note {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 17px;
  padding: 13px 14px;
  border-radius: var(--radius-control);
  color: var(--color-text);
  background: var(--color-surface-muted);
  font-size: var(--font-size-caption)
}

.access-note i {
  display: grid;
  width: 28px;
  height: 28px;
  flex: 0 0 auto;
  border-radius: var(--radius-round);
  color: var(--color-info);
  background: var(--color-info-soft);
  font-size: var(--font-size-caption);
  place-items: center
}

.permission-heading {
  margin-top: 19px
}

.permission-group>header strong {
  color: #273449;
  font-size: 15px
}

.permission-grid>button {
  min-height: 72px;
  border-radius: 16px
}

.permission-grid>button>span:first-child {
  width: 25px;
  height: 25px;
  border-radius: 8px
}

.permission-grid strong {
  font-size: 13px
}

.permission-grid code {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption)
}

@media(max-width:700px) {
  .authorization-title>span {
    width: 40px;
    height: 40px
  }

  .authorization-title h2 {
    font-size: 18px
  }

  .authorization {
    height: min(700px, calc(100dvh - 174px))
  }

  .authorization-summary {
    min-height: 60px !important;
    grid-template-columns: 1fr !important
  }

  .authorization-summary>span {
    display: none
  }

  .authorization-summary>div {
    width: 100%
  }

  .authorization-layout {
    display: flex
  }

  .page-search {
    display: none
  }

  .page-tree-heading {
    position: static;
    margin: 0 3px 8px;
    padding: 0
  }

  .page-tree-heading>strong {
    display: block
  }

  .page-tree-scroll>button {
    display: inline-grid;
    width: auto;
    min-width: max-content;
    min-height: 43px;
    margin: 0 7px 0 0;
    padding: 5px 10px
  }

  .page-tree-scroll>button>span:nth-child(2) small,
  .page-count {
    display: none
  }

  .page-type-icon {
    width: 31px;
    height: 31px
  }

  .tree-divider {
    display: none
  }

  .permission-pane-head {
    align-items: stretch;
    gap: 12px;
    flex-direction: column
  }

  .permission-pane-head h3 {
    font-size: 19px
  }

  .compact-page-switch {
    justify-content: space-between
  }

  .access-note {
    margin-top: 12px
  }

  .permission-group>header strong {
    font-size: 14px
  }
}

/* ============ 授权页面可以直接勾选访问权限 ============ */

@media(max-width:700px) {

  .page-count {
    display: none
  }
}

/* ============ 角色授权清晰版布局 ============ */
.authorization {
  height: min(650px, calc(100dvh - 220px));
  min-height: 520px;
  color: #526178;
  font-family: var(--font-family-base);
  font-size: 14px;
  line-height: 1.5;
}

.authorization-summary {
  min-height: 58px !important;
  margin: -24px -24px 0;
  padding: 10px 24px !important;
  border-bottom: 1px solid var(--color-border);
  background: #f8fafc;
}

.authorization-summary>span strong {
  font-size: 14px
}

.authorization-summary>span small {
  font-size: 12px
}

.authorization-summary>div span {
  padding: 5px 9px !important;
  border: 1px solid var(--color-border);
  border-radius: 999px !important;
  background: #fff !important;
  font-size: 11px !important;
}

.authorization-layout {
  grid-template-columns: 280px minmax(0, 1fr);
  margin: 0 -24px -24px;
  border-top: 0;
}

.page-tree {
  display: flex;
  min-height: 0;
  flex-direction: column;
  padding: 0;
  overflow: hidden;
  border-right: 1px solid var(--color-border);
  background: #fff;
}

.page-tree-scroll {
  flex: 1;
}

.page-search {
  flex: none;
  padding: var(--space-4);
  border-bottom: 1px solid var(--color-border);
}

.page-tree-heading {
  margin: 0;
  padding: 12px 16px 6px;
}

.page-tree-scroll>button {
  min-height: 47px;
  margin: 2px 8px;
  padding: 7px 9px 7px calc(9px + var(--depth, 0) * 20px);
  border-radius: 7px;
}

.page-tree-scroll>button:hover {
  background: #f9fafb;
  box-shadow: none
}

.page-tree-scroll>button.is-active {
  color: var(--color-primary);
  background: #eef2ff;
  box-shadow: none;
}

.page-type-icon {
  width: 31px;
  height: 31px;
  border-radius: 8px;
  font-size: 14px;
}

.page-tree-scroll>button>span:nth-child(2) strong {
  font-size: 13px;
  font-weight: 600
}

.page-tree-scroll>button>span:nth-child(2) small {
  font-size: 10px
}

.page-count {
  height: 22px;
  border-radius: 999px
}

.permission-pane-head {
  align-items: center;
  padding-bottom: 15px;
  border-bottom: 1px solid var(--color-border);
}

.permission-pane-head h3 {
  font-size: 17px
}

.permission-pane-head p {
  margin-top: 2px;
  font-size: 12px
}

.compact-page-switch {
  padding: 7px 9px;
  border-radius: 8px;
  background: #f8fafc;
}

.access-note {
  margin-top: 14px;
  padding: 10px 12px;
  border-radius: 8px;
  background: #f8fafc;
}

.permission-heading {
  margin: 17px 0 12px;
  padding: 0;
  border-bottom: 0;
}

.permission-heading strong {
  font-size: 14px
}

.permission-quick button,
.permission-group>header button {
  min-height: 28px;
  padding: 0 8px;
  border-radius: 6px;
  font-size: 11px;
}

.permission-groups {
  gap: 16px
}

.permission-group>header {
  margin-bottom: 8px
}

.permission-group>header strong {
  font-size: 13px
}

.permission-grid {
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 9px;
  padding: 12px;
  border: 1px solid var(--color-border);
  border-radius: 9px;
  background: #f9fafb;
}

.permission-grid>button {
  min-height: 58px;
  padding: 9px 10px;
  border: 1px solid transparent;
  border-radius: 7px;
  background: #fff;
}

.permission-grid>button:hover {
  border-color: #dfe3ea;
  background: #fff;
  box-shadow: none;
}

.permission-grid>button.is-selected {
  border-color: #cfd2ff;
  background: #f5f5ff;
  box-shadow: none;
}

.permission-grid>button>span:first-child {
  width: 20px;
  height: 20px;
  border-radius: 5px;
}

.permission-grid strong {
  font-size: 13px;
  font-weight: 600
}

.permission-grid code {
  margin-top: 2px;
  font-size: 9px
}

.permission-grid small {
  display: none
}

.authorization-footer-summary {
  margin-right: auto;
  color: var(--color-text-muted);
  font-size: 12px;
}

.authorization-footer-summary strong {
  color: var(--color-primary);
  font-size: 14px
}

.unsaved-hint {
  margin-right: 0
}

@media(max-width:700px) {
  .authorization {
    height: min(700px, calc(100dvh - 174px));
    min-height: 430px
  }

  .authorization-summary {
    margin: -17px -19px 0;
    padding: 10px 14px !important
  }

  .authorization-layout {
    margin: 0 -19px -17px
  }

  .page-tree-heading {
    padding: 0 4px 7px
  }

  .page-tree-scroll>button {
    min-height: 42px;
    margin: 0 5px 0 0;
    padding: 5px 8px
  }

  .page-type-icon {
    width: 29px;
    height: 29px
  }

  .permission-pane-head {
    align-items: stretch;
    padding-bottom: 13px
  }

  .permission-grid {
    grid-template-columns: 1fr;
    padding: 9px
  }

  .permission-grid>button {
    min-height: 54px
  }

  .authorization-footer-summary {
    display: none
  }
}

/* ============ 授权弹窗按参考稿降低信息密度 ============ */
.authorization {
  font-size: 14px;
  -webkit-font-smoothing: auto
}

.authorization-summary {
  min-height: 64px !important;
  padding-block: 12px !important
}

.authorization-summary>span strong {
  font-size: 15px;
  font-weight: 600
}

.authorization-summary>span small {
  margin-top: 3px;
  font-size: 13px
}

.authorization-summary>div span {
  padding: 6px 10px !important;
  font-size: 12px !important;
  font-weight: 500
}

.page-tree-heading {
  padding: 14px 18px 7px;
  font-size: 12px
}

.page-tree-scroll>button {
  min-height: 50px;
  padding-block: 8px
}

.page-tree-scroll>button>span:nth-child(2) strong {
  font-size: 14px;
  font-weight: 600
}

.page-tree-scroll>button>span:nth-child(2) small {
  margin-top: 2px;
  font-size: 12px
}

.page-count {
  min-width: 42px;
  height: 24px;
  padding: 0 8px;
  border: 1px solid var(--color-border);
  color: #8a94a6;
  background: #fff;
  font-size: 11px
}

.page-count.has-selected {
  border-color: #cfd2ff;
  color: var(--color-primary);
  background: #eef2ff
}

.permission-pane-head {
  padding-bottom: 18px
}

.permission-pane-head h3 {
  font-size: 18px;
  font-weight: 600
}

.permission-pane-head p {
  margin-top: 4px;
  font-size: 13px
}

.compact-page-switch>strong {
  font-size: 13px
}

.access-note {
  padding: 12px 14px;
  font-size: 13px
}

.permission-heading {
  margin: 20px 0 14px
}

.permission-heading strong {
  font-size: 15px
}

.permission-heading small {
  margin-top: 3px;
  font-size: 12px
}

.permission-quick button {
  min-height: 32px;
  padding-inline: 11px;
  font-size: 12px
}

.permission-group>header strong {
  font-size: 14px
}

.permission-group>header small {
  font-size: 11px
}

.permission-group>header>div {
  display: none
}

.permission-grid {
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
  padding: 16px
}

.permission-grid>button {
  min-height: 52px;
  padding: 10px 12px;
  gap: 9px
}

.permission-grid strong {
  font-size: 14px;
  font-weight: 500
}

.permission-grid code,
.permission-grid small {
  display: none
}

.authorization-footer-summary {
  font-size: 13px
}

.unsaved-hint {
  font-size: 12px
}

@media(max-width:700px) {
  .authorization-summary>span {
    display: none
  }

  .authorization-summary>div span {
    font-size: 12px !important
  }

  .page-tree-scroll>button>span:nth-child(2) strong {
    font-size: 13px
  }

  .page-tree-scroll>button>span:nth-child(2) small {
    display: none
  }

  .permission-pane-head h3 {
    font-size: 17px
  }

  .permission-grid {
    grid-template-columns: 1fr;
    padding: 12px
  }
}

/* ============ 授权目录折叠和内容切换 ============ */
.page-tree-list {
  display: grid;
  gap: 2px;
  padding: 0 8px
}

.page-tree-list>button {
  position: relative;
  display: grid;
  width: 100%;
  max-height: 64px;
  min-height: 50px;
  grid-template-columns: 31px minmax(0, 1fr) auto;
  align-items: center;
  gap: 9px;
  padding: 8px 9px 8px calc(9px + var(--depth, 0) * 20px);
  border: 0;
  border-radius: 7px;
  color: #536077;
  background: transparent;
  text-align: left;
  overflow: hidden;
  transform-origin: top center;
  transition: color 180ms ease, background-color 180ms ease;
}

.page-tree-list>button:hover {
  background: #f9fafb
}

.page-tree-list>button.is-active {
  color: var(--color-primary);
  background: #eef2ff
}

.page-tree-list>button.is-directory {
  min-height: 42px;
  margin-top: 6px;
  color: #6b7280
}

.page-tree-list>button>span:nth-child(2) {
  min-width: 0
}

.page-tree-list>button strong,
.page-tree-list>button small {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap
}

.page-tree-list>button strong {
  color: #273449;
  font-size: 14px;
  font-weight: 600
}

.page-tree-list>button small {
  margin-top: 2px;
  color: #7b8799;
  font-size: 12px;
  font-weight: 600;
  transition: color 180ms ease
}

.page-tree-list>button.is-granted small {
  color: var(--color-status-success)
}

.page-tree-list>button:not(.is-granted) small {
  color: #8a94a6
}

.page-tree-list>button.is-active strong {
  color: var(--color-primary)
}

.page-tree-list>button.is-directory .page-type-icon {
  color: #f59e0b;
  background: #fff8e8;
}

.directory-collapse {
  display: grid;
  width: 28px;
  height: 28px;
  border: 0;
  border-radius: 7px;
  color: #7b8799;
  background: transparent;
  cursor: pointer;
  place-items: center;
}

.directory-collapse:hover {
  color: var(--color-primary);
  background: #fff
}

.directory-collapse:focus-visible {
  outline: 3px solid rgb(99 102 241 / 14%);
  outline-offset: 1px
}

.directory-collapse i {
  font-size: 11px;
  transition: transform 260ms ease-in-out
}

.directory-collapse.is-collapsed i {
  transform: rotate(-90deg)
}

.auth-tree-enter-active,
.auth-tree-leave-active {
  overflow: hidden;
  transition: max-height 260ms ease-in-out, min-height 260ms ease-in-out, margin 260ms ease-in-out, padding 260ms ease-in-out, opacity 190ms ease-in-out, transform 260ms ease-in-out !important;
}

.auth-tree-move {
  transition: transform 260ms ease-in-out !important
}

.auth-tree-enter-from,
.auth-tree-leave-to {
  max-height: 0 !important;
  min-height: 0 !important;
  margin-block: 0 !important;
  padding-block: 0 !important;
  opacity: 0;
  transform: translateY(-8px) scale(.985);
}

.auth-tree-leave-active {
  pointer-events: none
}

.permission-panel-content {
  min-height: 100%
}

/* ============ 操作权限批量选择按钮 ============ */
.authorization-summary {
  min-height: 58px !important
}

.permission-pane-head {
  padding-bottom: 12px
}

.permission-title-row {
  display: flex;
  min-width: 0;
  flex: 1;
  align-items: center;
  gap: 10px;
  flex-wrap: nowrap
}

.permission-title-row h3 {
  flex: 0 0 auto;
  white-space: nowrap
}

.access-note.is-inline {
  display: inline-flex;
  width: 238px;
  flex: 0 0 238px;
  margin: 0;
  padding: 8px 11px;
  border-radius: 8px;
  font-size: 12px;
  line-height: 1.5;
  white-space: nowrap;
  transition: color 180ms ease, background-color 180ms ease
}

.access-note.is-inline i {
  width: 24px;
  height: 24px;
  font-size: 11px
}

.access-note.is-inline.is-allowed {
  color: var(--color-status-success);
  background: var(--color-status-success-background)
}

.access-note.is-inline.is-allowed i {
  color: var(--color-status-success);
  background: #fff
}

.status-text-enter-active,
.status-text-leave-active {
  transition: opacity 100ms ease-in-out
}

.status-text-enter-from,
.status-text-leave-to {
  opacity: 0
}

.permission-quick button {
  display: inline-flex;
  min-height: 34px;
  align-items: center;
  justify-content: center;
  gap: 6px;
  padding: 0 12px;
  border: 1px solid #dedffd;
  border-radius: 9px;
  color: #555db0;
  background: #f3f3ff;
  cursor: pointer;
  font-size: 12px;
  font-weight: 600;
  transition: border-color 180ms ease, background-color 180ms ease, box-shadow 180ms ease, color 180ms ease;
}

.permission-quick button:hover:not(:disabled) {
  border-color: #c9cbf8;
  color: var(--color-primary);
  background: #fff;
  box-shadow: 0 8px 20px rgb(99 102 241 / 12%), 0 0 0 3px rgb(99 102 241 / 6%);
}

.permission-quick button.is-clear {
  color: var(--color-status-danger);
  background: var(--color-status-danger-background);
  border-color: rgb(196 79 102 / 16%)
}

.permission-quick button.is-clear:hover:not(:disabled) {
  border-color: rgb(196 79 102 / 28%);
  color: var(--color-status-danger);
  box-shadow: 0 8px 20px rgb(196 79 102 / 12%), 0 0 0 3px rgb(196 79 102 / 5%)
}

.permission-quick button:disabled {
  cursor: not-allowed;
  opacity: .48
}

@media(max-width:700px) {
  .page-tree-list {
    display: flex;
    gap: 7px;
    padding: 0;
    overflow-x: auto
  }

  .page-tree-list>button {
    width: auto;
    min-width: max-content;
    min-height: 42px;
    padding: 5px 8px
  }

  .page-tree-list>button.is-directory {
    display: none
  }

  .page-tree-list>button small {
    display: none
  }

  .directory-collapse {
    display: none
  }
}

@media(prefers-reduced-motion:reduce) {

  .directory-collapse i,
  .auth-tree-enter-active,
  .auth-tree-leave-active,
  .auth-tree-move,
  .status-text-enter-active,
  .status-text-leave-active {
    transition-duration: .01ms !important
  }
}

/* ============ 页面开启后锁定基础查看权限 ============ */
.permission-grid>button.is-required:disabled {
  cursor: default;
  opacity: 1;
}

.permission-grid>button.is-required:disabled>span:first-child {
  color: var(--color-primary);
  border-color: rgb(99 102 241 / 20%);
  background: var(--color-tab-active-background);
}

/* 授权弹窗左侧相当于页面内导航，使用统一导航反馈但不做位移。 */
.authorization {
  font-size: var(--font-size-body);
}

.authorization-summary>div span {
  border-radius: var(--radius-small) !important;
  font-size: var(--font-size-caption) !important;
}

.page-tree-list {
  gap: var(--space-1);
}

.page-tree-list>button {
  gap: var(--space-2);
  padding-block: var(--space-2);
  border-radius: var(--radius-control);
  transition: color 180ms ease-in-out, background-color 180ms ease-in-out, box-shadow 180ms ease-in-out;
}

.page-tree-list>button:hover,
.page-tree-list>button.is-active {
  background: var(--color-navigation-active-background);
  transform: none;
}

.page-tree-list>button:hover:not(.is-active) {
  border-color: rgb(99 102 241 / 8%);
  background: var(--color-navigation-hover-background);
  box-shadow: none;
}

.page-tree-list>button.is-active {
  border-color: var(--color-navigation-active-border);
  color: var(--color-primary);
  box-shadow: inset 3px 0 0 var(--color-navigation-active-marker), var(--shadow-navigation-active);
}

.page-tree-list>button.is-active strong {
  color: var(--color-primary);
}

.page-tree-list>button.is-active .page-type-icon {
  color: var(--color-primary);
  background: var(--color-primary-soft);
}

.page-tree-list>button strong {
  font-size: var(--font-size-body);
}

.page-tree-list>button small,
.page-count,
.tree-divider {
  font-size: var(--font-size-caption);
}

.page-type-icon,
.directory-collapse {
  border-radius: var(--radius-small);
}

.permission-panel {
  padding: var(--space-6);
  background: #fff;
}

.permission-pane-head h3 {
  font-size: var(--font-size-section-title);
}

.permission-pane-head p,
.access-note,
.permission-heading small,
.permission-group>header small,
.authorization-footer-summary,
.unsaved-hint {
  font-size: var(--font-size-caption);
}

.permission-heading strong,
.permission-group>header strong,
.permission-grid strong {
  font-size: var(--font-size-body);
}

.permission-quick button,
.permission-group>header button {
  min-height: var(--control-height-small);
  padding: 0 var(--space-3);
  border-radius: var(--radius-small);
  font-size: var(--font-size-caption);
}

.permission-grid {
  gap: var(--space-3);
  padding: var(--space-4);
  border-radius: var(--radius-control);
}

.permission-grid>button {
  gap: var(--space-2);
  padding: var(--space-3);
  border-radius: var(--radius-small);
}

.authorization-state {
  gap: var(--space-3);
  padding: var(--space-6);
  border-radius: var(--radius-control);
  color: var(--color-text-secondary);
  font-size: var(--font-size-body);
}

.authorization-state.is-error {
  color: var(--color-danger);
  background: var(--color-danger-soft);
}

@media (max-width: 700px) {

  .authorization-summary>div span {
    font-size: var(--font-size-caption) !important;
  }

  .authorization {
    height: min(720px, calc(100dvh - 150px));
  }

  .authorization-layout {
    min-height: 0;
  }

  .page-tree {
    display: block;
    max-width: 100%;
    flex: 0 0 auto;
    gap: 7px;
    padding: var(--space-3) var(--space-4);
    overflow-x: auto;
    overflow-y: hidden;
    scrollbar-gutter: auto;
    white-space: nowrap;
    border-right: 0;
    border-bottom: 1px solid var(--color-border);
  }

  .page-tree-heading {
    margin-bottom: var(--space-2);
  }

  .page-tree-scroll {
    display: contents;
  }

  .page-tree-list>button {
    min-height: var(--control-height-large);
    gap: var(--space-2);
    margin-right: var(--space-2);
    padding: 0 var(--space-3);
  }

  .page-tree-list>button.is-active {
    border-color: var(--color-navigation-active-border);
    box-shadow: var(--shadow-navigation-active);
  }

  .permission-panel {
    flex: 1;
    padding: var(--space-4) var(--space-4) calc(var(--space-8) + var(--space-6));
  }

  .permission-pane-head h3 {
    font-size: var(--font-size-card-title);
  }

  .permission-pane-head {
    gap: var(--space-3);
  }

  .access-note {
    min-height: var(--control-height-default);
    margin-top: 0;
    padding: var(--space-2) var(--space-3);
  }

  .compact-page-switch {
    min-height: var(--control-height-large);
    padding: var(--space-2) var(--space-3);
    border-radius: var(--radius-control);
  }

  .permission-heading {
    margin-top: var(--space-4);
  }

  .permission-grid {
    gap: var(--space-2);
    padding: var(--space-3);
  }

  .permission-grid>button {
    min-height: 52px;
    padding: var(--space-3);
  }

}

/* ============ 无行操作权限时移除空操作位 ============ */
</style>
