// 这个文件负责：定义操作日志列表、详情和筛选参数

export type AuditLogResult = 'success' | 'failed'

export type AuditPresentationTemplate =
  | 'audit.operation.created'
  | 'audit.operation.changed'
  | 'audit.operation.deleted'
  | 'audit.operation.succeeded'
  | 'audit.operation.failed'

export interface AuditPresentationValue {
  value: unknown
  label: string
}

export interface AuditPresentationChange {
  field: string
  label: string
  before?: AuditPresentationValue
  after?: AuditPresentationValue
  value?: unknown
  extra?: unknown
}

export interface AuditPresentation {
  template: AuditPresentationTemplate | string
  operator: {
    id: string
    username: string
    nickname: string
    display_name: string
    role_name: string
  }
  action: {
    code: string
    name: string
  }
  target: {
    type: string
    id: string
    name: string
  }
  changes: AuditPresentationChange[]
  result: AuditLogResult
  failure: {
    code: string
    message: string
  } | null
}

export interface AuditLogItem {
  id: number
  operator_id_snapshot: string | null
  operator_username: string
  operator_nickname: string
  operator_role_name: string
  operator_avatar: string | null
  module: string
  module_name: string
  action: string
  action_name: string
  target_type: string
  target_id: string
  target_name: string
  summary: string
  presentation: AuditPresentation | null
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
