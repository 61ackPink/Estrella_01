// 获取和修改当前用户资料

import request from '@/api/request'
import type { UserInfo } from '@/modules/user/types'
import type { ApiResponse } from '@/types/api'

// ============ 获取当前用户 ============
export async function getCurrentUser() {
  const response = await request.get<ApiResponse<UserInfo>>(
    '/users/me/',
  )

  return response.data
}