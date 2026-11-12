// 保存、读取和删除 JWT

import type { AuthTokens } from '@/modules/auth/types'
import { resetSessionExpiredState } from '@/modules/auth/session'

// ============ JWT 保存名称 ============
const ACCESS_TOKEN_KEY = 'estrella_access_token'
const REFRESH_TOKEN_KEY = 'estrella_refresh_token'

// ============ 保存 JWT ============
export function saveTokens(tokens: AuthTokens) {
  localStorage.setItem(ACCESS_TOKEN_KEY, tokens.access_token)
  localStorage.setItem(REFRESH_TOKEN_KEY, tokens.refresh_token)
  resetSessionExpiredState()
}

// ============ 获取 Access Token ============
export function getAccessToken() {
  return localStorage.getItem(ACCESS_TOKEN_KEY)
}

// ============ 获取 Refresh Token ============
export function getRefreshToken() {
  return localStorage.getItem(REFRESH_TOKEN_KEY)
}

// ============ 更新 Access Token ============
export function saveAccessToken(accessToken: string) {
  localStorage.setItem(ACCESS_TOKEN_KEY, accessToken)
}

// ============ 删除 JWT ============
export function clearTokens() {
  localStorage.removeItem(ACCESS_TOKEN_KEY)
  localStorage.removeItem(REFRESH_TOKEN_KEY)
}

// ============ 判断是否已经登录 ============
export function hasTokens() {
  return Boolean(getAccessToken() && getRefreshToken())
}
