// 这个文件负责：定义操作日志列表、详情和筛选参数

export type AuditLogResult = 'success' | 'failed'

export interface AuditLogItem {
  id: number
  operator_id_snapshot: string | null
  operator_username: string
  operator_nickname: string
  operator_role_name: string
  module: string
  action: string
  action_name: string
  target_type: string
  target_id: string
  target_name: string
  summary: string
  result: AuditLogResult
  failure_code: string
  failure_message: string
  created_at: string
}

export interface AuditLogDetail extends AuditLogItem {
  changes: Record<string, unknown> | null
  ip_address: string
  request_method: string
  request_path: string
  request_id: string
}

export interface AuditLogListData {
  count: number
  page: number
  page_size: number
  total_pages: number
  results: AuditLogItem[]
}

export interface AuditLogListParams {
  page?: number
  page_size?: number
  keyword?: string
  module?: string
  action?: string
  result?: AuditLogResult | ''
  operator_id?: number
  target_type?: string
  target_id?: number
  related_user_id?: number
  relation?: 'all' | 'target' | 'operator'
  start_time?: string
  end_time?: string
}
