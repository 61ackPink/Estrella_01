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

export interface IntegrationWarehouse {
  id: number
  warehouse_code: string
  name: string | null
  site_code: string | null
  is_enabled: boolean
}

// ============ 仓库清单和同步 ============
/** 分页读取当前连接的仓库，保留停用仓和原始仓库编码。 */
export async function listIntegrationWarehouses(id: number, page = 1, pageSize = 20) {
  return (await request.get<ApiResponse<IntegrationPage<IntegrationWarehouse>>>(
    `/warehouse/connections/${id}/warehouses/`, { params: { page, page_size: pageSize } },
  )).data
}

/** 手动同步仓库，用更长的超时等待服务商返回完整清单。 */
export async function syncIntegrationWarehouses(id: number) {
  return (await request.post<ApiResponse<{ added_count: number; updated_count: number; missing_codes: string[] }>>(
    `/warehouse/connections/${id}/sync/`, undefined, { timeout: 120_000 },
  )).data
}

/** 按本地仓库 ID 保存启停状态，默认仓冲突由后端返回。 */
export async function updateIntegrationWarehouse(id: number, warehouseId: number, enabled: boolean) {
  return (await request.patch<ApiResponse<IntegrationWarehouse>>(
    `/warehouse/connections/${id}/warehouses/${warehouseId}/`, { is_enabled: enabled },
  )).data
}

// ============ 连接默认仓库 ============
/** 读取当前连接的默认仓库，没有配置时返回 null。 */
export async function readIntegrationDefaultWarehouse(id: number) {
  return (await request.get<ApiResponse<{ default_warehouse: IntegrationWarehouse | null }>>(
    `/warehouse/connections/${id}/defaults/`,
  )).data
}

/** 保存当前连接的默认仓，传 null 清除。 */
export async function saveIntegrationDefaultWarehouse(id: number, warehouseId: number | null) {
  return (await request.patch<ApiResponse<{ default_warehouse: IntegrationWarehouse | null }>>(
    `/warehouse/connections/${id}/defaults/`, { default_warehouse_id: warehouseId },
  )).data
}
