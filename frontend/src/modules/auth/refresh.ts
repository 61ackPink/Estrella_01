// 使用 Refresh Token 获取新的 Access Token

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
export async function refreshAccessToken() {
  const refreshToken = getRefreshToken()

  if (!refreshToken) {
    throw new Error('没有 Refresh Token')
  }

  const params: RefreshTokenParams = {
    refresh_token: refreshToken,
  }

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