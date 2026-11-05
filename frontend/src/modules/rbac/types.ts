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
  sort_order: number
  is_visible: boolean
  is_active: boolean
  children: PageNode[]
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
