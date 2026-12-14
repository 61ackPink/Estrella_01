// 这个文件负责读取当前用户、更新个人资料和修改密码。

import request from '@/api/request'
import type {
  ChangePasswordParams,
  UpdateProfileParams,
  UserInfo,
} from '@/modules/user/types'
import type { ApiResponse } from '@/types/api'

// ============ 获取当前用户 ============
/**
 * 读取当前登录用户的个人资料。
 *
 * 接口：GET /api/users/me/
 * 权限：需要登录
 */
export async function getCurrentUser() {
  const response = await request.get<ApiResponse<UserInfo>>(
    '/users/me/',
  )

  return response.data
}

// ============ 修改个人资料 ============
/**
 * 用表单提交昵称和邮箱，选了新头像才上传图片。
 *
 * 接口：PATCH /api/users/me/
 * 权限：需要登录
 */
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
/**
 * 提交当前用户的密码修改信息，成功时无需读取额外数据。
 *
 * 接口：POST /api/users/password/change/
 * 权限：需要登录
 */
export async function changePassword(
  params: ChangePasswordParams,
) {
  const response = await request.post<ApiResponse<null>>(
    '/users/password/change/',
    params,
  )

  return response.data
}