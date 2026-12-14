// 这个文件负责管理第三方连接、凭据和本地仓库，包括同步仓库和设置默认仓。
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
/**
 * 分页读取连接的公开资料，pageSize 对应请求参数 page_size。
 *
 * 接口：GET /api/integrations/connections/
 * 权限：integrations.connection.view
 */
export async function listIntegrations(page = 1, pageSize = 20) {
  return (await request.get<ApiResponse<IntegrationPage<IntegrationConnection>>>(connectionsUrl, {
    params: { page, page_size: pageSize },
  })).data
}

/**
 * 按第三方连接 ID 读取公开资料，响应不包含凭据原文。
 *
 * 接口：GET /api/integrations/connections/{connection_id}/
 * 权限：integrations.connection.view
 */
export async function readIntegration(id: number) {
  return (await request.get<ApiResponse<IntegrationConnection>>(`${connectionsUrl}${id}/`)).data
}

// ============ 保存连接和凭据 ============
/**
 * 创建元仓连接，服务商编码固定为 yc，api 传完整的密钥对。
 *
 * 接口：POST /api/integrations/connections/
 * 权限：integrations.connection.create
 */
export async function createIntegration(name: string, api: NonNullable<IntegrationCredentials['api']>) {
  return (await request.post<ApiResponse<IntegrationConnection>>(connectionsUrl, {
    name, provider_code: 'yc', credentials: { api },
  })).data
}

/**
 * 只修改连接名称或启用状态，凭据通过单独的接口更新。
 *
 * 接口：PATCH /api/integrations/connections/{connection_id}/
 * 权限：integrations.connection.update
 */
export async function updateIntegration(id: number, changes: Partial<Pick<IntegrationConnection, 'name' | 'is_active'>>) {
  return (await request.patch<ApiResponse<IntegrationConnection>>(`${connectionsUrl}${id}/`, changes)).data
}

/**
 * 替换连接凭据，api 和 web 分组可以分别更新。
 *
 * 接口：PATCH /api/integrations/connections/{connection_id}/credentials/
 * 权限：integrations.connection.credentials
 *
 * 提交的分组必须完整，省略的分组保留原值。
 */
export async function updateIntegrationCredentials(id: number, credentials: IntegrationCredentials) {
  return (await request.patch<ApiResponse<IntegrationConnection>>(
    `${connectionsUrl}${id}/credentials/`, { credentials },
  )).data
}

// ============ 测试和删除连接 ============
/**
 * 用已保存的 API 凭据测试连接，请求体留空。
 *
 * 接口：POST /api/integrations/connections/{connection_id}/test/
 * 权限：integrations.connection.test
 *
 * connected 表示本次 API 测试结果，不代表网页登录状态。
 */
export async function testIntegration(id: number) {
  return (await request.post<ApiResponse<{ connected: boolean }>>(`${connectionsUrl}${id}/test/`)).data
}

/**
 * 删除第三方连接，成功后从 deleted_connection_id 读取被删除的连接 ID。
 *
 * 接口：DELETE /api/integrations/connections/{connection_id}/
 * 权限：integrations.connection.delete
 */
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
/**
 * 分页读取连接下的本地仓库，包含停用仓。
 *
 * 接口：GET /api/warehouse/connections/{connection_id}/warehouses/
 * 权限：warehouse.catalog.view
 *
 * warehouse_code 用字符串展示，保留前导零，修改仓库时使用本地 id。
 */
export async function listIntegrationWarehouses(id: number, page = 1, pageSize = 20) {
  return (await request.get<ApiResponse<IntegrationPage<IntegrationWarehouse>>>(
    `/warehouse/connections/${id}/warehouses/`, { params: { page, page_size: pageSize } },
  )).data
}

/**
 * 从服务商同步当前连接的仓库，请求体留空。
 *
 * 接口：POST /api/warehouse/connections/{connection_id}/sync/
 * 权限：warehouse.catalog.sync
 *
 * 返回新增数、更新数和缺失的仓库编码，同步后重新读取清单。
 */
export async function syncIntegrationWarehouses(id: number) {
  // 等待服务商返回完整仓库清单，单独延长到两分钟，第二个参数留空。
  return (await request.post<ApiResponse<{ added_count: number; updated_count: number; missing_codes: string[] }>>(
    `/warehouse/connections/${id}/sync/`, undefined, { timeout: 120_000 },
  )).data
}

/**
 * 按本地仓库 ID 启用或停用仓库，enabled 对应 is_enabled。
 *
 * 接口：PATCH /api/warehouse/connections/{connection_id}/warehouses/{warehouse_id}/
 * 权限：warehouse.catalog.change_status
 *
 * 停用默认仓时会返回 409，需要先更换或清除默认仓。
 */
export async function updateIntegrationWarehouse(id: number, warehouseId: number, enabled: boolean) {
  return (await request.patch<ApiResponse<IntegrationWarehouse>>(
    `/warehouse/connections/${id}/warehouses/${warehouseId}/`, { is_enabled: enabled },
  )).data
}

// ============ 连接默认仓库 ============
/**
 * 读取指定连接的默认仓，未设置时 default_warehouse 为 null。
 *
 * 接口：GET /api/warehouse/connections/{connection_id}/defaults/
 * 权限：warehouse.catalog.view
 */
export async function readIntegrationDefaultWarehouse(id: number) {
  return (await request.get<ApiResponse<{ default_warehouse: IntegrationWarehouse | null }>>(
    `/warehouse/connections/${id}/defaults/`,
  )).data
}

/**
 * 设置当前连接的默认仓。warehouseId 传本地仓库 ID，传 null 清除。
 *
 * 接口：PATCH /api/warehouse/connections/{connection_id}/defaults/
 * 权限：warehouse.defaults.change
 */
export async function saveIntegrationDefaultWarehouse(id: number, warehouseId: number | null) {
  return (await request.patch<ApiResponse<{ default_warehouse: IntegrationWarehouse | null }>>(
    `/warehouse/connections/${id}/defaults/`, { default_warehouse_id: warehouseId },
  )).data
}
