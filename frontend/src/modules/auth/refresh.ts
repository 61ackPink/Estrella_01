// 这个文件负责用 Refresh Token 换取并保存新的 Access Token。

import axios from 'axios'

import { appConfig } from '@/config/app'
import {
  getRefreshToken,
  saveAccessToken,
} from '@/modules/auth/token'
import type {
  RefreshTokenParams,
  RefreshTokenResult,
} from '@/modules/auth/types'
import type { ApiResponse } from '@/types/api'

// ============ 刷新 Access Token ============
/**
 * 用刷新凭证换取新的 Access Token，保存后返回给等待中的请求。
 *
 * 接口：POST /api/users/token/refresh/
 * 权限：需要有效的 Refresh Token
 */
export async function refreshAccessToken() {
  const refreshToken = getRefreshToken()

  if (!refreshToken) {
    throw new Error('没有 Refresh Token')
  }

  const params: RefreshTokenParams = {
    refresh_token: refreshToken,
  }

  // 直接用 axios，避免刷新请求再次进入公共拦截器等待自己。
  const response = await axios.post<ApiResponse<RefreshTokenResult>>(
    `${appConfig.apiBaseUrl}/api/users/token/refresh/`,
    params,
    {
      timeout: 15_000,
      headers: {
        'Content-Type': 'application/json',
      },
    },
  )

  const accessToken = response.data.data.access_token

  saveAccessToken(accessToken)

  return accessToken
}