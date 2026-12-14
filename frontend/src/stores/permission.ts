// 保存当前用户的角色、菜单和操作权限，给全站统一使用

import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import { getCurrentAccess } from '@/modules/rbac/api'
import type {
  PageNode,
  UserAccess,
} from '@/modules/rbac/types'
import { hasTokens } from '@/modules/auth/token'

export const usePermissionStore = defineStore('permission', () => {
  const isRoot = ref(false)
  const roleId = ref<number | null>(null)
  const roleName = ref<string | null>(null)
  const roleCode = ref<string | null>(null)
  const roleIsActive = ref<boolean | null>(null)
  const pages = ref<PageNode[]>([])
  const permissionCodes = ref<string[]>([])
  const isLoading = ref(false)
  const isLoaded = ref(false)

  let loadPromise: Promise<UserAccess | null> | null = null
  let accessRevision = 0

  const hasActiveRole = computed(() => {
    return isRoot.value || roleIsActive.value === true
  })

  function setAccess(access: UserAccess) {
    isRoot.value = access.is_root
    roleId.value = access.role_id
    roleName.value = access.role_name
    roleCode.value = access.role_code
    roleIsActive.value = access.role_is_active
    pages.value = access.pages
    permissionCodes.value = access.permission_codes
    isLoaded.value = true
  }

  /** 退出或切换账号时作废之前的请求，防止旧菜单在新账号里重新出现。 */
  function clearAccess() {
    accessRevision += 1
    loadPromise = null
    isLoading.value = false
    isRoot.value = false
    roleId.value = null
    roleName.value = null
    roleCode.value = null
    roleIsActive.value = null
    pages.value = []
    permissionCodes.value = []
    isLoaded.value = false
  }

  function hasPermission(code: string) {
    return isRoot.value || permissionCodes.value.includes(code)
  }

  function hasPage(code: string) {
    const findPage = (items: PageNode[]): boolean => {
      return items.some((item) => {
        return item.code === code || findPage(item.children)
      })
    }

    return isRoot.value || findPage(pages.value)
  }

  /** 同一账号共用正在读取的权限请求，旧账号的结果和错误不能影响新账号。 */
  async function loadAccess(options?: { force?: boolean }) {
    if (!hasTokens()) {
      clearAccess()
      return null
    }

    if (isLoaded.value && !options?.force) {
      return null
    }

    if (loadPromise) return loadPromise

    const revision = accessRevision
    isLoading.value = true
    loadPromise = getCurrentAccess()
      .then((result) => {
        if (revision !== accessRevision) return null
        setAccess(result.data)
        return result.data
      })
      .catch((error: unknown) => {
        if (revision !== accessRevision) return null
        clearAccess()
        throw error
      })
      .finally(() => {
        if (revision !== accessRevision) return
        isLoading.value = false
        loadPromise = null
      })

    return loadPromise
  }

  return {
    isRoot,
    roleId,
    roleName,
    roleCode,
    roleIsActive,
    pages,
    permissionCodes,
    isLoading,
    isLoaded,
    hasActiveRole,
    setAccess,
    clearAccess,
    hasPermission,
    hasPage,
    loadAccess,
  }
})
