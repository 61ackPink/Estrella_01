// 全项目共用的图标解析，把旧图标名称和 Bootstrap 图标名称统一处理

const iconAliasMap: Record<string, string> = {
  setting: 'bi-gear',
  user: 'bi-people',
  users: 'bi-people',
  page: 'bi-file-earmark',
  permission: 'bi-shield-check',
  'shield-lock': 'bi-shield-lock',
  role: 'bi-person-badge',
}

export function resolveBootstrapIcon(icon?: string | null, fallback = 'bi-circle') {
  if (!icon) return fallback
  if (icon.startsWith('bi-')) return icon
  return iconAliasMap[icon] || `bi-${icon}`
}
