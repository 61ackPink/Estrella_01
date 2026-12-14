// 这个文件负责获取操作日志列表和详情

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

// ============ 日志列表和时间线 ============
/**
 * 分页读取操作日志，默认逐条返回，供统计和对象操作记录使用。
 *
 * 接口：GET /api/audit/logs/
 * 权限：audit_logs.view
 */
export async function getAuditLogList(params?: AuditLogListParams) {
  const response = await request.get<ApiResponse<AuditLogListData>>(
    '/audit/logs/',
    { params },
  )

  return response.data
}

/**
 * 读取按批次合并的日志时间线。
 *
 * 接口：GET /api/audit/logs/
 * 权限：audit_logs.view
 *
 * 后端先合并再分页，前端直接展示返回的时间线。
 */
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

// ============ 批次明细 ============
/**
 * 按批次摘要的四个条件查询原始日志，支持在明细里单独翻页。
 *
 * 接口：GET /api/audit/logs/
 * 权限：audit_logs.view
 */
export function getAuditLogBatchDetailList(
  batch: Pick<
    AuditLogBatchRecord,
    'batch_id' | 'operator_id_snapshot' | 'module' | 'action'
  >,
  params: AuditLogBatchPageParams = {},
) {
  // 不传 collapse_batches 才能看到逐条明细。四个条件一起传，避免混入其他人或其他操作的同号批次。
  return getAuditLogList({
    ...params,
    batch_id: batch.batch_id,
    operator_id: batch.operator_id_snapshot,
    module: batch.module,
    action: batch.action,
  })
}

// ============ 单条日志详情 ============
/**
 * 用单条日志的 ID 查询操作详情，不能传批次编号。
 *
 * 接口：GET /api/audit/logs/{log_id}/
 * 权限：audit_logs.view
 */
export async function getAuditLogDetail(logId: number) {
  const response = await request.get<ApiResponse<AuditLogDetail>>(
    `/audit/logs/${logId}/`,
  )

  return response.data
}
