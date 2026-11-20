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

// 默认接口继续返回原来的单项日志，统计卡片和对象日志都依赖这份稳定契约。
export async function getAuditLogList(params?: AuditLogListParams) {
  const response = await request.get<ApiResponse<AuditLogListData>>(
    '/audit/logs/',
    { params },
  )

  return response.data
}

// 顶层时间线直接使用后端已经折叠和分页的结果，前端不能再对当前页二次分组。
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
  // 明细继续使用普通列表契约，不能传 collapse_batches；四个条件必须一起传，
  // 否则同一批次编号被其他用户或动作复用时，会展开出不属于当前摘要的日志。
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
