// 这个文件负责查询用户、审核加入申请、分配角色、启停和删除账号。

import request from '@/api/request'
import type {
  ReviewUserParams,
  UpdateManagedUserParams,
  UserListData,
  UserListParams,
} from '@/modules/user-management/types'
import type { ApiResponse } from '@/types/api'

// ============ 获取用户列表 ============
/**
 * 按筛选条件分页查询用户，供用户管理页展示。
 *
 * 接口：GET /api/users/manage/
 * 权限：users.view
 */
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
/**
 * 启停用户或分配角色，只提交本次修改的字段。
 *
 * 接口：PATCH /api/users/manage/{user_id}/
 * 权限：users.update
 *
 * 省略 role_id 会保留原角色，传 null 会解除角色关联。
 */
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
/**
 * 审核加入申请，result 传 approved 或 rejected，reason 填写审核原因。
 *
 * 接口：POST /api/users/manage/{user_id}/review/
 * 权限：users.review
 */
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
/**
 * 按用户 ID 删除待审核或审核被拒绝的账号。
 *
 * 接口：DELETE /api/users/manage/{user_id}/
 * 权限：users.delete
 */
export async function deleteManagedUser(userId: number) {
  const response = await request.delete<ApiResponse<null>>(
    `/users/manage/${userId}/`,
  )

  return response.data
}
