// 用户管理页面使用的接口

import request from '@/api/request'
import type {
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
