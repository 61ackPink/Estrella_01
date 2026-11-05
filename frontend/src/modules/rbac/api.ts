// 获取当前登录用户的角色、菜单和操作权限

import request from '@/api/request'
import type {
  RoleListData,
  UserAccess,
} from '@/modules/rbac/types'
import type { ApiResponse } from '@/types/api'

export async function getCurrentAccess() {
  const response = await request.get<ApiResponse<UserAccess>>(
    '/rbac/access/',
  )

  return response.data
}

// ============ 获取角色列表 ============
export async function getRoleList(params?: { page?: number; page_size?: number }) {
  const response = await request.get<ApiResponse<RoleListData>>(
    '/rbac/roles/',
    { params },
  )

  return response.data
}
