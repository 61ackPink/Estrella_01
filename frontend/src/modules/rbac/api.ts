// 获取当前登录用户的角色、菜单和操作权限

import request from '@/api/request'
import type {
  PageNode,
  PermissionListData,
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

export async function getPermissionList(params?: { page?: number; page_size?: number }) {
  const response = await request.get<ApiResponse<PermissionListData>>(
    '/rbac/permissions/',
    { params },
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
