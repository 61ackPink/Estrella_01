// RBAC 权限接口使用的数据类型

export type PageType = 'directory' | 'page'

export interface PageNode {
  id: number
  name: string
  code: string
  page_type: PageType
  page_type_label: string
  parent_id: number | null
  route_path: string
  icon: string
  component_key: string | null
  sort_order: number
  is_visible: boolean
  is_active: boolean
  children: PageNode[]
}

export interface PageItem extends Omit<PageNode, 'children'> {
  parent_name: string | null
  children_count: number
  created_at: string
  updated_at: string
}

export interface PageListData {
  count: number
  page: number
  page_size: number
  total_pages: number
  results: PageItem[]
}

export interface PageListParams {
  keyword?: string
  page_type?: PageType
  is_active?: boolean
  page?: number
  page_size?: number
}

export interface PagePayload {
  name: string
  code: string
  page_type: PageType
  parent_id: number | null
  route_path: string
  icon: string
  component_key: string | null
  sort_order: number
  is_visible: boolean
  is_active: boolean
}

export interface UserAccess {
  is_root: boolean
  role_id: number | null
  role_name: string | null
  role_code: string | null
  role_is_active: boolean | null
  pages: PageNode[]
  permission_codes: string[]
}

export interface RoleItem {
  id: number
  name: string
  code: string
  description: string
  is_system: boolean
  is_active: boolean
  user_count: number
  created_at: string
  updated_at: string
}

export interface RoleListData {
  count: number
  page: number
  page_size: number
  total_pages: number
  results: RoleItem[]
}

export interface RoleListParams {
  keyword?: string
  is_active?: boolean
  page?: number
  page_size?: number
}

export interface RolePayload {
  name: string
  code?: string
  description: string
  is_active: boolean
}

export interface PermissionItem {
  id: number
  name: string
  code: string
  page_id: number | null
  page_name: string | null
  description: string
  is_system: boolean
  is_active: boolean
  role_count: number
  created_at: string
  updated_at: string
}

export interface PermissionListData {
  count: number
  page: number
  page_size: number
  total_pages: number
  results: PermissionItem[]
}

export interface PermissionListParams {
  keyword?: string
  page_id?: number
  is_active?: boolean
  page?: number
  page_size?: number
}

export interface PermissionPayload {
  name: string
  code: string
  page_id: number | null
  description: string
  is_active: boolean
}

export interface RoleAuthorization {
  role_id: number
  role_name: string
  role_code: string
  page_ids: number[]
  permission_ids: number[]
  available_pages: PageNode[]
  available_permissions: PermissionItem[]
}

export interface RoleAuthorizationPayload {
  page_ids: number[]
  permission_ids: number[]
}
