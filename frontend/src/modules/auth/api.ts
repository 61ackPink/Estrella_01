// 这个文件负责登录、申请加入和退出登录。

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
/**
 * 提交登录信息，返回当前用户的登录凭证。
 *
 * 接口：POST /api/users/login/
 * 权限：公开接口
 */
export async function login(params: LoginParams) {
  const response = await request.post<ApiResponse<LoginResult>>(
    '/users/login/',
    params,
  )

  return response.data
}

// ============ 申请加入 ============
/**
 * 提交加入申请，请求头同时携带当前设备标识。
 *
 * 接口：POST /api/users/register/
 * 权限：公开接口
 */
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
/**
 * 结束当前登录会话，直接发送请求，无需请求体。
 *
 * 接口：POST /api/users/logout/
 * 权限：需要登录
 */
export async function logout() {
  const response = await request.post<ApiResponse<null>>(
    '/users/logout/',
  )

  return response.data
}