// 操作日志展示配置：后端 action、对象类型或字段变化时，优先在本文件调整文案与颜色。

import type { AuditLogItem } from '@/modules/audit-log/types'

export type AuditActionVariant = 'success' | 'warning' | 'neutral' | 'danger' | 'info'

export interface AuditSummaryParts {
  before: string
  targetType: string
  targetName: string
  after: string
}

export interface AuditChangeSummary {
  label: string
  before: string
  after: string
  more: string
}

interface AuditPresentationContext {
  log: AuditLogItem
  targetType: string
  targetName: string
}

interface AuditActionRule {
  label: string
  variant: AuditActionVariant
  summary?: (context: AuditPresentationContext) => AuditSummaryParts
}

const targetTypeLabels: Record<string, string> = {
  user: '用户',
  role: '角色',
  page: '页面',
  permission: '操作权限',
  image_asset: '图片资源',
}

const targetSummary = (before: string, after = '') =>
  ({ targetType, targetName }: AuditPresentationContext): AuditSummaryParts => ({
    before,
    targetType,
    targetName,
    after,
  })

function profileUpdateSummary({ log }: AuditPresentationContext): AuditSummaryParts {
  const changes = log.presentation?.changes || []
  const avatarChange = changes.length === 1 && changes[0]?.field === 'avatar' ? changes[0] : null
  const operation = avatarChange && typeof avatarChange.extra === 'object' && avatarChange.extra
    ? (avatarChange.extra as { operation?: string }).operation
    : ''

  if (operation === 'uploaded') return { before: '上传了头像', targetType: '', targetName: '', after: '' }
  if (operation === 'replaced') return { before: '更换了头像', targetType: '', targetName: '', after: '' }
  if (operation === 'cleared') return { before: '清除了头像', targetType: '', targetName: '', after: '' }
  return { before: '修改了个人资料', targetType: '', targetName: '', after: '' }
}

/**
 * 精确 action 配置区。
 * key 直接填写后端返回的 action；同一操作需要特殊文案时，在对应项增加或修改 summary。
 */
export const auditActionPresentation: Record<string, AuditActionRule> = {
  'pages.create': { label: '新增', variant: 'success', summary: targetSummary('新增了') },
  'pages.update': { label: '修改', variant: 'info' },
  'pages.delete': { label: '删除', variant: 'danger', summary: targetSummary('删除了') },
  'roles.create': { label: '新增', variant: 'success', summary: targetSummary('新增了') },
  'roles.update': { label: '修改', variant: 'info' },
  'roles.delete': { label: '删除', variant: 'danger', summary: targetSummary('删除了') },
  'permissions.create': { label: '新增', variant: 'success', summary: targetSummary('新增了') },
  'permissions.update': { label: '修改', variant: 'info' },
  'permissions.delete': { label: '删除', variant: 'danger', summary: targetSummary('删除了') },
  'users.update': { label: '修改', variant: 'info' },
  'users.profile_update': { label: '修改', variant: 'info', summary: profileUpdateSummary },
  'users.delete': { label: '删除', variant: 'danger', summary: targetSummary('删除了') },
  'users.logout_all': { label: '登出', variant: 'neutral', summary: targetSummary('', '退出了登录状态') },
  'assets.upload': { label: '上传', variant: 'success', summary: targetSummary('上传了') },
  'assets.delete': { label: '删除', variant: 'danger', summary: targetSummary('删除了') },
}

const genericActionRules: Array<[RegExp, AuditActionRule]> = [
  [/(create|add)/, { label: '新增', variant: 'success', summary: targetSummary('新增了') }],
  [/(delete|remove)/, { label: '删除', variant: 'danger', summary: targetSummary('删除了') }],
  [/(disable|deactivate|suspend)/, { label: '停用', variant: 'warning', summary: targetSummary('停用了') }],
  [/(enable|activate|restore)/, { label: '启用', variant: 'success', summary: targetSummary('启用了') }],
  [/(logout|signout)/, { label: '登出', variant: 'neutral', summary: targetSummary('', '退出了登录状态') }],
  [/(login|signin)/, { label: '登录', variant: 'info', summary: targetSummary('', '完成了登录') }],
  [/(review|approve|reject)/, { label: '审核', variant: 'warning', summary: targetSummary('审核了') }],
  [/(authorize|authorization|assign|grant|revoke)/, { label: '授权', variant: 'info', summary: targetSummary('调整了', '的授权配置') }],
  [/(update|edit|change|reset)/, { label: '修改', variant: 'info' }],
]

function resolveActionRule(log: AuditLogItem): AuditActionRule {
  const exactRule = auditActionPresentation[log.action]
  if (exactRule) return exactRule

  const suffix = log.action.toLowerCase().split('.').pop() || log.action.toLowerCase()
  return genericActionRules.find(([pattern]) => pattern.test(suffix))?.[1]
    || { label: '操作', variant: 'neutral' }
}

function formatValue(value: unknown) {
  if (value === null || value === undefined || value === '') return '空'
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

export function getAuditActionMeta(log: AuditLogItem) {
  const rule = resolveActionRule(log)
  return { label: rule.label, variant: rule.variant }
}

export function getAuditListSummary(log: AuditLogItem): AuditSummaryParts {
  if (log.failure_message) return { before: '', targetType: '', targetName: '', after: log.failure_message }

  const targetName = getAuditTargetName(log)
  const context = {
    log,
    targetType: getAuditTargetTypeLabel(log.target_type),
    targetName: targetName === '—' ? '' : targetName,
  }
  const rule = resolveActionRule(log)
  if (rule.summary) return rule.summary(context)

  return { before: '', targetType: '', targetName: '', after: log.summary || '暂无操作摘要' }
}

export function getAuditChangeSummary(log: AuditLogItem): AuditChangeSummary | null {
  if (resolveActionRule(log).label !== '修改') return null
  const changes = log.presentation?.changes || []
  const change = changes[0]
  if (!change) return null
  if (log.action === 'users.profile_update' && changes.length === 1 && change.field === 'avatar') return null
  return {
    label: change.label,
    before: change.before?.label || formatValue(change.before?.value),
    after: change.after?.label || formatValue(change.after?.value ?? change.value ?? change.extra),
    more: changes.length > 1 ? `，另有 ${changes.length - 1} 项变更` : '',
  }
}

export function getAuditIconChange(log: AuditLogItem) {
  const change = log.presentation?.changes[0]
  if (change?.field !== 'icon') return null
  const before = typeof change.before?.value === 'string' && /^[a-z0-9-]+$/.test(change.before.value) ? change.before.value : ''
  const after = typeof change.after?.value === 'string' && /^[a-z0-9-]+$/.test(change.after.value) ? change.after.value : ''
  return before || after ? { before, after } : null
}

export function getAuditPlainSummary(log: AuditLogItem) {
  const change = getAuditChangeSummary(log)
  if (change) return `将${change.label}【${change.before}】修改为【${change.after}】${change.more}`

  const summary = getAuditListSummary(log)
  const target = summary.targetName ? `${summary.targetType}【${summary.targetName}】` : summary.targetType
  return `${summary.before}${target}${summary.after}` || log.summary || '暂无操作摘要'
}
