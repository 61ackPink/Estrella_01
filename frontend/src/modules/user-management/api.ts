// 用户管理页面使用的接口

import request from '@/api/request'
import type {
  ReviewUserParams,
  UpdateManagedUserParams,
  UserListData,
  UserListParams,
} from '@/modules/user-management/types'
import type { ApiResponse } from '@/types/api'

// ============ 获取用户列表 ============
export async function getUserList(params: UserListParams) {
  const response = await request.get<ApiResponse<UserListData>>(
    '/users/manage/',
    {
      params,
    },
  )

  return response.data
}

// ============ 修改用户状态或角色 ============
export async function updateManagedUser(
  userId: number,
  params: UpdateManagedUserParams,
) {
  const response = await request.patch<ApiResponse<unknown>>(
    `/users/manage/${userId}/`,
    params,
  )

  return response.data
}

// ============ 审核用户 ============
export async function reviewUser(
  userId: number,
  params: ReviewUserParams,
) {
  const response = await request.post<ApiResponse<unknown>>(
    `/users/manage/${userId}/review/`,
    params,
  )

  return response.data
}

// ============ 删除待审核或审核拒绝的用户 ============
export async function deleteManagedUser(userId: number) {
  const response = await request.delete<ApiResponse<null>>(
    `/users/manage/${userId}/`,
  )

  return response.data
}
