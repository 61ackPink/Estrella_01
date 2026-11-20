// 操作日志前端展示配置：普通摘要直接使用后端 summary，仅在这里声明需要特殊展示的字段。

import type { AuditLogItem } from '@/modules/audit-log/types'

export type AuditActionVariant = 'success' | 'warning' | 'neutral' | 'danger' | 'info'
export type AuditSpecialFieldKind = 'icon' | 'value'

interface AuditActionRule {
  label: string
  variant: AuditActionVariant
}

export interface AuditSpecialFieldRule {
  kind: AuditSpecialFieldKind
  label?: string
}

export interface AuditSpecialChange {
  field: string
  label: string
  kind: AuditSpecialFieldKind
  before: string
  after: string
}

const targetTypeLabels: Record<string, string> = {
  user: '用户',
  role: '角色',
  page: '页面',
  permission: '操作权限',
  image_asset: '图片资源',
}

/** 后端 action 对应的徽章名称和颜色；这里只控制视觉，不生成摘要。 */
export const auditActionPresentation: Record<string, AuditActionRule> = {
  'pages.create': { label: '新增', variant: 'success' },
  'pages.update': { label: '修改', variant: 'info' },
  'pages.delete': { label: '删除', variant: 'danger' },
  'roles.create': { label: '新增', variant: 'success' },
  'roles.update': { label: '修改', variant: 'info' },
  'roles.delete': { label: '删除', variant: 'danger' },
  'permissions.create': { label: '新增', variant: 'success' },
  'permissions.update': { label: '修改', variant: 'info' },
  'permissions.delete': { label: '删除', variant: 'danger' },
  'users.update': { label: '修改', variant: 'info' },
  'users.profile_update': { label: '修改', variant: 'info' },
  'users.delete': { label: '删除', variant: 'danger' },
  'users.logout_all': { label: '登出', variant: 'neutral' },
  'assets.upload': { label: '上传', variant: 'success' },
  'assets.delete': { label: '删除', variant: 'danger' },
}

/**
 * 特殊字段配置区。
 * 未配置的字段一律直接展示后端 summary；需要突出变化时，在这里增加字段即可。
 * kind=icon 展示实际图标，kind=value 展示前后文本值。
 */
export const auditSpecialFieldPresentation: Record<string, AuditSpecialFieldRule> = {
  icon: { kind: 'icon', label: '图标' },
}

const genericActionRules: Array<[RegExp, AuditActionRule]> = [
  [/(create|add)/, { label: '新增', variant: 'success' }],
  [/(upload)/, { label: '上传', variant: 'success' }],
  [/(delete|remove)/, { label: '删除', variant: 'danger' }],
  [/(disable|deactivate|suspend)/, { label: '停用', variant: 'warning' }],
  [/(enable|activate|restore)/, { label: '启用', variant: 'success' }],
  [/(logout|signout)/, { label: '登出', variant: 'neutral' }],
  [/(login|signin)/, { label: '登录', variant: 'info' }],
  [/(review|approve|reject)/, { label: '审核', variant: 'warning' }],
  [/(authorize|authorization|assign|grant|revoke)/, { label: '授权', variant: 'info' }],
  [/(update|edit|change|reset)/, { label: '修改', variant: 'info' }],
]

function resolveActionRule(log: Pick<AuditLogItem, 'action'>): AuditActionRule {
  const exactRule = auditActionPresentation[log.action]
  if (exactRule) return exactRule

  const suffix = log.action.toLowerCase().split('.').pop() || log.action.toLowerCase()
  return genericActionRules.find(([pattern]) => pattern.test(suffix))?.[1]
    || { label: '操作', variant: 'neutral' }
}

function formatValue(value: unknown) {
  if (value === null || value === undefined || value === '') return '无'
  if (typeof value === 'boolean') return value ? '是' : '否'
  if (typeof value === 'string' || typeof value === 'number') return String(value)
  return '已更新'
}

export function getAuditTargetTypeLabel(value: string) {
  return targetTypeLabels[value] || value || '其他对象'
}

export function getAuditTargetName(log: AuditLogItem) {
  return log.target_name || (log.target_id ? `${getAuditTargetTypeLabel(log.target_type)} #${log.target_id}` : '—')
}

export function getAuditActionMeta(log: Pick<AuditLogItem, 'action'>) {
  const rule = resolveActionRule(log)
  return { label: rule.label, variant: rule.variant }
}

export function getAuditSpecialChange(log: AuditLogItem): AuditSpecialChange | null {
  const changes = log.presentation?.changes || []
  const change = changes.find((item) => auditSpecialFieldPresentation[item.field])
  if (!change) return null

  const rule = auditSpecialFieldPresentation[change.field]
  if (!rule) return null

  const rawBefore = change.before?.value
  const rawAfter = change.after?.value ?? change.value ?? change.extra
  const before = rule.kind === 'icon' && typeof rawBefore === 'string' && /^[a-z0-9-]+$/.test(rawBefore)
    ? rawBefore
    : formatValue(rawBefore)
  const after = rule.kind === 'icon' && typeof rawAfter === 'string' && /^[a-z0-9-]+$/.test(rawAfter)
    ? rawAfter
    : formatValue(rawAfter)

  return {
    field: change.field,
    label: rule.label || change.label,
    kind: rule.kind,
    before,
    after,
  }
}

export function getAuditPlainSummary(log: AuditLogItem) {
  return log.summary || log.failure_message || '暂无操作摘要'
}
