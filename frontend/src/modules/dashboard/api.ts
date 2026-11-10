// 这个文件负责：获取综合总览和系统仪表盘数据

import request from '@/api/request'
import type {
  OverviewDashboardSummary,
  SystemDashboardSummary,
} from '@/modules/dashboard/types'
import type { ApiResponse } from '@/types/api'

export async function getOverviewDashboard() {
  const response = await request.get<ApiResponse<OverviewDashboardSummary>>(
    '/dashboard/overview/',
  )

  return response.data
}

export async function getSystemDashboard() {
  const response = await request.get<ApiResponse<SystemDashboardSummary>>(
    '/dashboard/system/',
  )

  return response.data
}
