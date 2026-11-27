// 这个文件负责：各个仪表盘接口使用的数据类型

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

interface DashboardProductStats {
  total: number
  draft: number
  active: number
  disabled: number
}

interface DashboardTaxonomyStats {
  total: number
  active: number
  disabled: number
}

interface DashboardImageStats {
  total: number
  jpeg: number
  png: number
  webp: number
}

export interface ProductDashboardSummary {
  products: DashboardProductStats | null
  categories: DashboardTaxonomyStats | null
  tags: DashboardTaxonomyStats | null
  images: DashboardImageStats | null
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

export interface SystemDashboardSummary {
  users: DashboardUserStats | null
  roles: DashboardRoleStats | null
  pages: DashboardPageStats | null
  permissions: DashboardPermissionStats | null
}

export interface OverviewSystemStats {
  user_total: number | null
  pending_user_count: number | null
  role_total: number | null
  page_total: number | null
  permission_total: number | null
}

export interface OverviewDashboardSummary {
  system: OverviewSystemStats | null
  products: Record<string, unknown> | null
  inventory: Record<string, unknown> | null
  orders: Record<string, unknown> | null
  finance: Record<string, unknown> | null
}
