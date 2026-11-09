// 这个文件负责：仪表盘汇总接口使用的数据类型

export interface DashboardUserStats {
  total: number
  active: number
  pending: number
  rejected: number
  disabled: number
}

export interface DashboardRoleStats {
  total: number
  active: number
  disabled: number
}

export interface DashboardPageStats {
  total: number
  directories: number
  pages: number
  active: number
  disabled: number
}

export interface DashboardPermissionStats {
  total: number
  active: number
  disabled: number
}

export interface DashboardSummary {
  users: DashboardUserStats | null
  roles: DashboardRoleStats | null
  pages: DashboardPageStats | null
  permissions: DashboardPermissionStats | null
}
