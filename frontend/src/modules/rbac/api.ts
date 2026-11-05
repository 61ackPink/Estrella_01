// 获取当前登录用户的角色、菜单和操作权限

import request from '@/api/request'
import type { UserAccess } from '@/modules/rbac/types'
import type { ApiResponse } from '@/types/api'

export async function getCurrentAccess() {
  const response = await request.get<ApiResponse<UserAccess>>(
    '/rbac/access/',
  )

  return response.data
}
