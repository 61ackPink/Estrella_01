// 这个文件负责：获取仪表盘需要的系统汇总数据

import request from '@/api/request'
import type { DashboardSummary } from '@/modules/dashboard/types'
import type { ApiResponse } from '@/types/api'

export async function getDashboardSummary() {
  const response = await request.get<ApiResponse<DashboardSummary>>(
    '/dashboard/summary/',
  )

  return response.data
}
