// 获取和修改当前用户资料

import request from '@/api/request'
import type {
  ChangePasswordParams,
  UpdateProfileParams,
  UserInfo,
} from '@/modules/user/types'
import type { ApiResponse } from '@/types/api'

// ============ 获取当前用户 ============
export async function getCurrentUser() {
  const response = await request.get<ApiResponse<UserInfo>>(
    '/users/me/',
  )

  return response.data
}

// ============ 修改个人资料 ============
export async function updateCurrentUser(
  params: UpdateProfileParams,
) {
  const formData = new FormData()

  formData.append('nickname', params.nickname)
  formData.append('email', params.email)

  if (params.avatar) {
    formData.append('avatar', params.avatar)
  }

  const response = await request.patch<ApiResponse<UserInfo>>(
    '/users/me/',
    formData,
  )

  return response.data
}

// ============ 修改密码 ============
export async function changePassword(
  params: ChangePasswordParams,
) {
  const response = await request.post<ApiResponse<null>>(
    '/users/password/change/',
    params,
  )

  return response.data
}