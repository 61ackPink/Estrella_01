// 获取当前登录用户的角色、菜单和操作权限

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

export async function getCurrentAccess() {
  const response = await request.get<ApiResponse<UserAccess>>(
    '/rbac/access/',
  )

  return response.data
}

// ============ 获取角色列表 ============
export async function getRoleList(params?: RoleListParams) {
  const response = await request.get<ApiResponse<RoleListData>>(
    '/rbac/roles/',
    { params },
  )

  return response.data
}

// ============ 创建、修改和删除角色 ============
export async function createRole(params: RolePayload) {
  const response = await request.post<ApiResponse<RoleItem>>(
    '/rbac/roles/',
    params,
  )
  return response.data
}

export async function updateRole(roleId: number, params: Omit<RolePayload, 'code'>) {
  const response = await request.patch<ApiResponse<RoleItem>>(
    `/rbac/roles/${roleId}/`,
    params,
  )
  return response.data
}

export async function deleteRole(roleId: number) {
  const response = await request.delete<ApiResponse<null>>(
    `/rbac/roles/${roleId}/`,
  )
  return response.data
}

// ============ 获取角色授权需要的页面和操作权限 ============
export async function getPageTree() {
  const response = await request.get<ApiResponse<PageNode[]>>(
    '/rbac/pages/tree/',
  )
  return response.data
}

// ============ 页面管理 ============
export async function getPageList(params?: PageListParams) {
  const response = await request.get<ApiResponse<PageListData>>('/rbac/pages/', { params })
  return response.data
}

export async function getPageDetail(pageId: number) {
  const response = await request.get<ApiResponse<PageItem>>(`/rbac/pages/${pageId}/`)
  return response.data
}

export async function createPage(params: PagePayload) {
  const response = await request.post<ApiResponse<PageItem>>('/rbac/pages/', params)
  return response.data
}

export async function updatePage(pageId: number, params: Partial<PagePayload>) {
  const response = await request.patch<ApiResponse<PageItem>>(`/rbac/pages/${pageId}/`, params)
  return response.data
}

export async function deletePage(pageId: number) {
  const response = await request.delete<ApiResponse<null>>(`/rbac/pages/${pageId}/`)
  return response.data
}

export async function getPermissionList(params?: PermissionListParams) {
  const response = await request.get<ApiResponse<PermissionListData>>(
    '/rbac/permissions/',
    { params },
  )
  return response.data
}

export async function getPermissionDetail(permissionId: number) {
  const response = await request.get<ApiResponse<PermissionItem>>(
    `/rbac/permissions/${permissionId}/`,
  )
  return response.data
}

export async function createPermission(params: PermissionPayload) {
  const response = await request.post<ApiResponse<PermissionItem>>(
    '/rbac/permissions/',
    params,
  )
  return response.data
}

export async function updatePermission(permissionId: number, params: Partial<PermissionPayload>) {
  const response = await request.patch<ApiResponse<PermissionItem>>(
    `/rbac/permissions/${permissionId}/`,
    params,
  )
  return response.data
}

export async function deletePermission(permissionId: number) {
  const response = await request.delete<ApiResponse<null>>(
    `/rbac/permissions/${permissionId}/`,
  )
  return response.data
}

export async function getRoleAuthorization(roleId: number) {
  const response = await request.get<ApiResponse<RoleAuthorization>>(
    `/rbac/roles/${roleId}/authorization/`,
  )
  return response.data
}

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
