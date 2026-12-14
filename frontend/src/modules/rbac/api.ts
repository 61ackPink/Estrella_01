// 这个文件负责获取当前用户权限，以及维护角色、页面、操作权限和角色授权。

import request from '@/api/request'
import type {
  PageNode,
  PageItem,
  PageListData,
  PageListParams,
  PagePayload,
  PermissionListData,
  PermissionListParams,
  PermissionItem,
  PermissionPayload,
  RoleAuthorization,
  RoleAuthorizationPayload,
  RoleItem,
  RoleListData,
  RoleListParams,
  RolePayload,
  UserAccess,
} from '@/modules/rbac/types'
import type { ApiResponse } from '@/types/api'

// ============ 当前用户的菜单和权限 ============
/**
 * 读取当前用户的角色、页面树和操作权限，供动态路由和按钮判断使用。
 *
 * 接口：GET /api/rbac/access/
 * 权限：需要登录
 */
export async function getCurrentAccess() {
  const response = await request.get<ApiResponse<UserAccess>>(
    '/rbac/access/',
  )

  return response.data
}

// ============ 获取角色列表 ============
/**
 * 分页查询角色，供角色管理和角色选择使用。
 *
 * 接口：GET /api/rbac/roles/
 * 权限：roles.view
 */
export async function getRoleList(params?: RoleListParams) {
  const response = await request.get<ApiResponse<RoleListData>>(
    '/rbac/roles/',
    { params },
  )

  return response.data
}

// ============ 创建、修改和删除角色 ============
/**
 * 提交角色资料，返回新建的角色。
 *
 * 接口：POST /api/rbac/roles/
 * 权限：roles.create
 */
export async function createRole(params: RolePayload) {
  const response = await request.post<ApiResponse<RoleItem>>(
    '/rbac/roles/',
    params,
  )
  return response.data
}

/**
 * 修改指定角色的资料，保留创建时的角色编码。
 *
 * 接口：PATCH /api/rbac/roles/{role_id}/
 * 权限：roles.update
 */
export async function updateRole(roleId: number, params: Omit<RolePayload, 'code'>) {
  const response = await request.patch<ApiResponse<RoleItem>>(
    `/rbac/roles/${roleId}/`,
    params,
  )
  return response.data
}

/**
 * 按角色 ID 删除角色，删除限制由后端校验。
 *
 * 接口：DELETE /api/rbac/roles/{role_id}/
 * 权限：roles.delete
 */
export async function deleteRole(roleId: number) {
  const response = await request.delete<ApiResponse<null>>(
    `/rbac/roles/${roleId}/`,
  )
  return response.data
}

// ============ 页面目录树 ============
/**
 * 读取完整的页面目录树，保留目录与子页面的层级。
 *
 * 接口：GET /api/rbac/pages/tree/
 * 权限：pages.view
 */
export async function getPageTree() {
  const response = await request.get<ApiResponse<PageNode[]>>(
    '/rbac/pages/tree/',
  )
  return response.data
}

// ============ 页面管理 ============
/**
 * 按条件分页读取页面管理记录，包含目录和普通页面。
 *
 * 接口：GET /api/rbac/pages/
 * 权限：pages.view
 */
export async function getPageList(params?: PageListParams) {
  const response = await request.get<ApiResponse<PageListData>>('/rbac/pages/', { params })
  return response.data
}

/**
 * 按页面记录 ID 查询详情，路径参数使用数字 ID。
 *
 * 接口：GET /api/rbac/pages/{page_id}/
 * 权限：pages.view
 */
export async function getPageDetail(pageId: number) {
  const response = await request.get<ApiResponse<PageItem>>(`/rbac/pages/${pageId}/`)
  return response.data
}

/**
 * 提交页面或目录配置，返回新建的记录。
 *
 * 接口：POST /api/rbac/pages/
 * 权限：pages.create
 */
export async function createPage(params: PagePayload) {
  const response = await request.post<ApiResponse<PageItem>>('/rbac/pages/', params)
  return response.data
}

/**
 * 按页面 ID 更新配置，只提交需要修改的字段。
 *
 * 接口：PATCH /api/rbac/pages/{page_id}/
 * 权限：pages.update
 */
export async function updatePage(pageId: number, params: Partial<PagePayload>) {
  const response = await request.patch<ApiResponse<PageItem>>(`/rbac/pages/${pageId}/`, params)
  return response.data
}

/**
 * 按记录 ID 删除目录或页面，存在关联时由后端给出提示。
 *
 * 接口：DELETE /api/rbac/pages/{page_id}/
 * 权限：pages.delete
 */
export async function deletePage(pageId: number) {
  const response = await request.delete<ApiResponse<null>>(`/rbac/pages/${pageId}/`)
  return response.data
}

// ============ 操作权限管理 ============
/**
 * 分页查询操作权限，详情弹窗直接使用选中的列表记录。
 *
 * 接口：GET /api/rbac/permissions/
 * 权限：permissions.view
 */
export async function getPermissionList(params?: PermissionListParams) {
  const response = await request.get<ApiResponse<PermissionListData>>(
    '/rbac/permissions/',
    { params },
  )
  return response.data
}

/**
 * 创建操作权限，返回保存后的权限资料。
 *
 * 接口：POST /api/rbac/permissions/
 * 权限：permissions.create
 */
export async function createPermission(params: PermissionPayload) {
  const response = await request.post<ApiResponse<PermissionItem>>(
    '/rbac/permissions/',
    params,
  )
  return response.data
}

/**
 * 按权限 ID 保存修改，只提交发生变化的字段。
 *
 * 接口：PATCH /api/rbac/permissions/{permission_id}/
 * 权限：permissions.update
 */
export async function updatePermission(permissionId: number, params: Partial<PermissionPayload>) {
  const response = await request.patch<ApiResponse<PermissionItem>>(
    `/rbac/permissions/${permissionId}/`,
    params,
  )
  return response.data
}

/**
 * 按权限 ID 删除操作权限，受保护的权限由后端拦截。
 *
 * 接口：DELETE /api/rbac/permissions/{permission_id}/
 * 权限：permissions.delete
 */
export async function deletePermission(permissionId: number) {
  const response = await request.delete<ApiResponse<null>>(
    `/rbac/permissions/${permissionId}/`,
  )
  return response.data
}

// ============ 角色授权 ============
/**
 * 读取指定角色的授权信息，用来回显已勾选的页面和操作权限。
 *
 * 接口：GET /api/rbac/roles/{role_id}/authorization/
 * 权限：roles.authorize
 */
export async function getRoleAuthorization(roleId: number) {
  const response = await request.get<ApiResponse<RoleAuthorization>>(
    `/rbac/roles/${roleId}/authorization/`,
  )
  return response.data
}

/**
 * 保存指定角色的全部授权。
 *
 * 接口：PUT /api/rbac/roles/{role_id}/authorization/
 * 权限：roles.authorize
 *
 * page_ids 和 permission_ids 分别传完整的页面和操作权限 ID 列表，不能只传新增项。
 */
export async function updateRoleAuthorization(
  roleId: number,
  params: RoleAuthorizationPayload,
) {
  const response = await request.put<ApiResponse<RoleAuthorization>>(
    `/rbac/roles/${roleId}/authorization/`,
    params,
  )
  return response.data
}
