// 这个文件负责：获取操作日志列表和详情

import request from '@/api/request'
import type {
  AuditLogBatchRecord,
  AuditLogDetail,
  AuditLogListData,
  AuditLogListParams,
  AuditLogTimelineListData,
} from '@/modules/audit-log/types'
import type { ApiResponse } from '@/types/api'

type CollapsedAuditLogListParams = Omit<AuditLogListParams, 'collapse_batches'>
type AuditLogBatchPageParams = Pick<AuditLogListParams, 'page' | 'page_size'>

export async function getAuditLogList(params?: AuditLogListParams) {
  const response = await request.get<ApiResponse<AuditLogListData>>(
    '/audit/logs/',
    { params },
  )

  return response.data
}

export async function getCollapsedAuditLogList(params: CollapsedAuditLogListParams = {}) {
  const response = await request.get<ApiResponse<AuditLogTimelineListData>>(
    '/audit/logs/',
    {
      params: {
        ...params,
        collapse_batches: true,
      },
    },
  )

  return response.data
}

export function getAuditLogBatchDetailList(
  batch: Pick<
    AuditLogBatchRecord,
    'batch_id' | 'operator_id_snapshot' | 'module' | 'action'
  >,
  params: AuditLogBatchPageParams = {},
) {
  // 明细继续使用普通列表契约，四个分组条件一起传递，避免同一批次编号被误合并。
  return getAuditLogList({
    ...params,
    batch_id: batch.batch_id,
    operator_id: batch.operator_id_snapshot,
    module: batch.module,
    action: batch.action,
  })
}

export async function getAuditLogDetail(logId: number) {
  const response = await request.get<ApiResponse<AuditLogDetail>>(
    `/audit/logs/${logId}/`,
  )

  return response.data
}
