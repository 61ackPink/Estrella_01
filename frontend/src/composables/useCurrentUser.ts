// 保存当前用户，并在刷新页面后恢复登录状态

import {
  computed,
  readonly,
  ref,
} from 'vue'

import { appConfig } from '@/config/app'
import { getCurrentUser } from '@/modules/user/api'
import type { UserInfo } from '@/modules/user/types'
import { hasTokens } from '@/modules/auth/token'

// ============ 当前用户状态 ============
const currentUser = ref<UserInfo | null>(null)
const isLoading = ref(false)
const isLoaded = ref(false)

let loadPromise: Promise<UserInfo | null> | null = null

const isAuthenticated = computed(() => {
  return Boolean(currentUser.value)
})

// ============ 补全头像地址 ============
function getFullAvatarUrl(avatar: string | null) {
  if (!avatar) return null

  if (
    avatar.startsWith('http://') ||
    avatar.startsWith('https://') ||
    avatar.startsWith('blob:') ||
    avatar.startsWith('data:')
  ) {
    return avatar
  }

  const avatarPath = avatar.startsWith('/')
    ? avatar
    : `/${avatar}`

  return `${appConfig.apiBaseUrl}${avatarPath}`
}

// ============ 保存当前用户 ============
function setCurrentUser(user: UserInfo) {
  currentUser.value = {
    ...user,
    avatar: getFullAvatarUrl(user.avatar),
  }
  isLoaded.value = true
}

// ============ 清除当前用户 ============
function clearCurrentUser() {
  currentUser.value = null
  isLoaded.value = true
}

// ============ 从后端恢复当前用户 ============
async function loadCurrentUser() {
  if (!hasTokens()) {
    clearCurrentUser()
    return null
  }

  if (loadPromise) {
    return loadPromise
  }

  isLoading.value = true

  loadPromise = getCurrentUser()
    .then((result) => {
      setCurrentUser(result.data)
      return result.data
    })
    .catch(() => {
      currentUser.value = null
      return null
    })
    .finally(() => {
      isLoading.value = false
      isLoaded.value = true
      loadPromise = null
    })

  return loadPromise
}

// ============ 页面使用的方法 ============
export function useCurrentUser() {
  return {
    currentUser: readonly(currentUser),
    isAuthenticated,
    isLoading: readonly(isLoading),
    isLoaded: readonly(isLoaded),
    setCurrentUser,
    clearCurrentUser,
    loadCurrentUser,
  }
}
