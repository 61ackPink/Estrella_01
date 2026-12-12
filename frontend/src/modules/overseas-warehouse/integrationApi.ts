// 新版连接和仓库使用本地整数 ID，与旧版连接独立。
import request from '@/api/request'
import type { ApiResponse } from '@/types/api'

export interface IntegrationConnection {
  id: number
  name: string
  provider_code: string
  is_active: boolean
}

export interface IntegrationPage<T> {
  count: number
  page: number
  page_size: number
  total_pages: number
  results: T[]
}

export interface IntegrationCredentials {
  api?: { app_key: string; app_secret: string }
  web?: { username: string; password: string }
}

const connectionsUrl = '/integrations/connections/'

// ============ 连接列表和详情 ============
/** 分页读取新版连接公开信息。 */
export async function listIntegrations(page = 1, pageSize = 20) {
  return (await request.get<ApiResponse<IntegrationPage<IntegrationConnection>>>(connectionsUrl, {
    params: { page, page_size: pageSize },
  })).data
}

/** 读取指定新版连接的公开资料。 */
export async function readIntegration(id: number) {
  return (await request.get<ApiResponse<IntegrationConnection>>(`${connectionsUrl}${id}/`)).data
}

// ============ 保存连接和凭据 ============
/** 创建元仓连接时提交完整 API 凭据，启用状态由后端初始化。 */
export async function createIntegration(name: string, api: NonNullable<IntegrationCredentials['api']>) {
  return (await request.post<ApiResponse<IntegrationConnection>>(connectionsUrl, {
    name, provider_code: 'yc', credentials: { api },
  })).data
}

/** 修改连接公开信息，不在同一次请求里修改凭据。 */
export async function updateIntegration(id: number, changes: Partial<Pick<IntegrationConnection, 'name' | 'is_active'>>) {
  return (await request.patch<ApiResponse<IntegrationConnection>>(`${connectionsUrl}${id}/`, changes)).data
}

/** 只替换用户提交的完整凭据分组。 */
export async function updateIntegrationCredentials(id: number, credentials: IntegrationCredentials) {
  return (await request.patch<ApiResponse<IntegrationConnection>>(
    `${connectionsUrl}${id}/credentials/`, { credentials },
  )).data
}

// ============ 测试和删除连接 ============
/** 用已保存的 API 凭据测试，不提交请求体。 */
export async function testIntegration(id: number) {
  return (await request.post<ApiResponse<{ connected: boolean }>>(`${connectionsUrl}${id}/test/`)).data
}

/** 删除指定新版连接。 */
export async function deleteIntegration(id: number) {
  return (await request.delete<ApiResponse<{ deleted_connection_id: number }>>(`${connectionsUrl}${id}/`)).data
}
