// 这个文件负责：获取操作日志列表和详情

import request from '@/api/request'
import type {
  AuditLogDetail,
  AuditLogListData,
  AuditLogListParams,
} from '@/modules/audit-log/types'
import type { ApiResponse } from '@/types/api'

export async function getAuditLogList(params?: AuditLogListParams) {
  const response = await request.get<ApiResponse<AuditLogListData>>(
    '/audit/logs/',
    { params },
  )

  return response.data
}

export async function getAuditLogDetail(logId: number) {
  const response = await request.get<ApiResponse<AuditLogDetail>>(
    `/audit/logs/${logId}/`,
  )

  return response.data
}
