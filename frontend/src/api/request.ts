/**
 * 这个文件负责：
 * 1. 配置后端请求地址。
 * 2. 给请求自动加上 Access Token。
 * 3. Access Token 过期后自动刷新。
 * 4. 刷新成功后重新发送原来的请求。
 */

import axios from 'axios'
import type {
  AxiosError,
  InternalAxiosRequestConfig,
} from 'axios'

import { appConfig } from '@/config/app'
import { refreshAccessToken } from '@/modules/auth/refresh'
import {
  clearTokens,
  getAccessToken,
  getRefreshToken,
} from '@/modules/auth/token'
import { notifySessionExpired } from '@/modules/auth/session'
import type { ApiErrorResponse } from '@/types/api'

// ============ 可以重新发送的请求 ============
interface RetryRequestConfig extends InternalAxiosRequestConfig {
  _retry?: boolean
}

// ============ 公共请求配置 ============
const request = axios.create({
  baseURL: `${appConfig.apiBaseUrl}/api`,
  timeout: 15_000,
})

// 多个请求同时过期时，共用同一个刷新任务。
let refreshPromise: Promise<string> | null = null

const publicAuthPaths = [
  '/users/login/',
  '/users/register/',
  '/users/token/refresh/',
]

// ============ 判断是否需要刷新登录凭证 ============
/** 判断是否为登录、注册或刷新请求，避免这些请求再次触发刷新。 */
function isPublicAuthRequest(url = '') {
  return publicAuthPaths.some((path) => url.includes(path))
}

/** 检查访问凭证是否将在 15 秒内过期，给发送请求预留时间。 */
function tokenNeedsRefresh(token: string) {
  try {
    const payload = token.split('.')[1]
    if (!payload) return false
    const normalized = payload.replace(/-/g, '+').replace(/_/g, '/')
    const padded = normalized.padEnd(Math.ceil(normalized.length / 4) * 4, '=')
    const decoded = JSON.parse(atob(padded)) as { exp?: number }
    return typeof decoded.exp === 'number' && decoded.exp <= Math.floor(Date.now() / 1000) + 15
  } catch {
    return false
  }
}

// ============ 共用刷新任务 ============
/** 让同时过期的请求共用一次刷新，结束后释放任务供下次使用。 */
function getRefreshPromise() {
  if (!refreshPromise) {
    refreshPromise = refreshAccessToken()
      .catch((refreshError: unknown) => {
        clearTokens()
        notifySessionExpired()
        throw refreshError
      })
      .finally(() => {
        refreshPromise = null
      })
  }

  return refreshPromise
}

// ============ 请求前处理 ============
request.interceptors.request.use(
  async (config) => {
    let accessToken = getAccessToken()

    if (
      accessToken &&
      getRefreshToken() &&
      !isPublicAuthRequest(config.url) &&
      tokenNeedsRefresh(accessToken)
    ) {
      accessToken = await getRefreshPromise()
    }

    if (accessToken) {
      config.headers.Authorization = `Bearer ${accessToken}`
    }

    return config
  },
  (error: unknown) => {
    return Promise.reject(error)
  },
)

// ============ 响应后处理 ============
request.interceptors.response.use(
  (response) => {
    return response
  },

  async (error: AxiosError<ApiErrorResponse>) => {
    const originalRequest = error.config as
      | RetryRequestConfig
      | undefined

    const isUnauthorized = error.response?.status === 401
    const requestUrl = originalRequest?.url ?? ''
    const isPublicRequest = isPublicAuthRequest(requestUrl)

    // 只有普通请求第一次收到 401 才尝试刷新，避免反复重试。
    if (
      !isUnauthorized ||
      !originalRequest ||
      originalRequest._retry ||
      isPublicRequest
    ) {
      return Promise.reject(error)
    }

    // 没有 Refresh Token 时不能继续刷新，统一结束当前登录会话。
    if (!getRefreshToken()) {
      clearTokens()
      notifySessionExpired()
      return Promise.reject(error)
    }

    originalRequest._retry = true

    try {
      // 多个请求同时返回 401 时，只发送一次刷新请求。
      const accessToken = await getRefreshPromise()

      originalRequest.headers.Authorization =
        `Bearer ${accessToken}`

      return request(originalRequest)
    } catch (refreshError) {
      return Promise.reject(refreshError)
    }
  },
)

export default request
