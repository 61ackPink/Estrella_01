// 发送登录和申请加入请求

import request from '@/api/request'
import { getDeviceId } from '@/modules/auth/device'
import type {
  LoginParams,
  LoginResult,
  RegisterParams,
  RegisterResult,
} from '@/modules/auth/types'
import type { ApiResponse } from '@/types/api'

// ============ 用户登录 ============
export async function login(params: LoginParams) {
  const response = await request.post<ApiResponse<LoginResult>>(
    '/users/login/',
    params,
  )

  return response.data
}

// ============ 申请加入 ============
export async function register(params: RegisterParams) {
  const response = await request.post<ApiResponse<RegisterResult>>(
    '/users/register/',
    params,
    {
      headers: {
        'X-Device-ID': getDeviceId(),
      },
    },
  )

  return response.data
}

// ============ 退出登录 ============
export async function logout() {
  const response = await request.post<ApiResponse<null>>(
    '/users/logout/',
  )

  return response.data
}