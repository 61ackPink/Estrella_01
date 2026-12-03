// 这个文件负责：调用海外仓连接管理和账号仓库查询接口。

import request from '@/api/request'
import type {
  BundleSyncResult,
  ConnectionInventoryDefaults,
  ConnectionWarehouseCatalog,
  OverseasWarehouseConnection,
  OverseasWarehouseConnectionCreatePayload,
  OverseasWarehouseConnectionDeleteResult,
  OverseasWarehouseConnectionListData,
  OverseasWarehouseConnectionListParams,
  OverseasWarehouseConnectionTestResult,
  OverseasWarehouseConnectionUpdatePayload,
  WarehouseStatus,
  WarehouseSyncResult,
} from '@/modules/overseas-warehouse/types'
import type { ApiResponse } from '@/types/api'

// ============ 保存网页采集账号 ============
/** 保存或替换当前连接的完整网页账号，密码原样交给后端。 */
export async function saveConnectionWebAccount(connectionId: number, credentials: { username: string; password: string }) {
  const response = await request.put<ApiResponse<{ web_account_configured: boolean; configured_at: string }>>(
    `/overseas-warehouse/connections/${connectionId}/web-account/`,
    credentials,
  )
  return response.data
}

// ============ 测试网页登录 ============
/** 使用已经保存的网页账号测试登录，POST 不带请求体。 */
export async function testConnectionWebAccount(connectionId: number) {
  const response = await request.post<ApiResponse<{ status: 'success'; tested_at: string }>>(
    `/overseas-warehouse/connections/${connectionId}/web-account/test/`,
  )
  return response.data
}

// ============ 同步组合商品 ============
/** 用已保存的网页账号同步组合商品，给后端留出跨日期段分页采集的时间。 */
export async function syncConnectionBundles(connectionId: number) {
  const response = await request.post<ApiResponse<BundleSyncResult>>(
    `/overseas-warehouse/connections/${connectionId}/bundles/sync/`,
    undefined,
    { timeout: 120_000 },
  )
  return response.data
}

// ============ 获取海外仓连接列表 ============
/**
 * 分页读取海外仓连接的普通信息。
 * 接口只返回页面可以展示的字段，不会把已保存的凭据交给浏览器。
 */
export async function getOverseasWarehouseConnectionList(
  params: OverseasWarehouseConnectionListParams = {},
) {
  const response = await request.get<ApiResponse<OverseasWarehouseConnectionListData>>(
    '/overseas-warehouse/connections/',
    { params },
  )

  return response.data
}

// ============ 获取海外仓连接详情 ============
/** 按连接编号读取详情。凭据只返回是否已配置。 */
export async function getOverseasWarehouseConnectionDetail(connectionId: number) {
  const response = await request.get<ApiResponse<OverseasWarehouseConnection>>(
    `/overseas-warehouse/connections/${connectionId}/`,
  )

  return response.data
}

// ============ 新增海外仓连接 ============
/**
 * 新建一条海外仓连接。
 * 创建时必须由调用页面提交完整的服务商和成对凭据。
 */
export async function createOverseasWarehouseConnection(
  payload: OverseasWarehouseConnectionCreatePayload,
) {
  const response = await request.post<ApiResponse<OverseasWarehouseConnection>>(
    '/overseas-warehouse/connections/',
    payload,
  )

  return response.data
}

// ============ 编辑海外仓连接 ============
/**
 * 修改一条已经保存的海外仓连接。
 * 调用页面不传 App Key 和 App Secret 时，后端会保留原来的凭据。
 */
export async function updateOverseasWarehouseConnection(
  connectionId: number,
  payload: OverseasWarehouseConnectionUpdatePayload,
) {
  const response = await request.patch<ApiResponse<OverseasWarehouseConnection>>(
    `/overseas-warehouse/connections/${connectionId}/`,
    payload,
  )

  return response.data
}

// ============ 测试海外仓连接 ============
/**
 * 使用后端已经保存的凭据测试指定连接。
 * 这个接口明确不接收请求体，不能把页面输入的凭据临时带进测试请求。
 */
export async function testOverseasWarehouseConnection(connectionId: number) {
  const response = await request.post<ApiResponse<OverseasWarehouseConnectionTestResult>>(
    `/overseas-warehouse/connections/${connectionId}/test/`,
  )

  return response.data
}

// ============ 删除海外仓连接 ============
/** 按路径里的连接编号删除本地配置，DELETE 请求不发送请求体。 */
export async function deleteOverseasWarehouseConnection(connectionId: number) {
  const response = await request.delete<ApiResponse<OverseasWarehouseConnectionDeleteResult>>(
    `/overseas-warehouse/connections/${connectionId}/`,
  )

  return response.data
}

// ============ 读取本地仓库清单 ============
/** 读取账号上次同步的仓库，仓库编码保持接口返回的文本。 */
export async function getAvailableWarehouses(connectionId: number) {
  const response = await request.get<ApiResponse<ConnectionWarehouseCatalog>>(
    `/overseas-warehouse/connections/${connectionId}/warehouses/`,
  )

  return response.data
}

// ============ 同步仓库 ============
/** 管理员点击同步时才让后端从服务商更新仓库清单，POST 不带请求体。 */
export async function syncConnectionWarehouses(connectionId: number) {
  const response = await request.post<ApiResponse<WarehouseSyncResult>>(
    `/overseas-warehouse/connections/${connectionId}/warehouses/sync/`,
  )

  return response.data
}

// ============ 修改仓库启用状态 ============
/** 按连接保存一座仓库的开关，直接使用 ERP 返回的文本编码。 */
export async function updateWarehouseStatus(connectionId: number, payload: WarehouseStatus) {
  const response = await request.patch<ApiResponse<WarehouseStatus>>(
    `/overseas-warehouse/connections/${connectionId}/warehouses/status/`,
    payload,
  )

  return response.data
}

// ============ 读取账号默认地区和仓库 ============
/** 读取指定账号已保存的默认地区和仓库，两项都可以为空。 */
export async function getConnectionInventoryDefaults(connectionId: number) {
  const response = await request.get<ApiResponse<ConnectionInventoryDefaults>>(
    `/overseas-warehouse/connections/${connectionId}/inventory-defaults/`,
  )
  return response.data
}

// ============ 保存账号默认地区和仓库 ============
/** 成组保存地区和仓库，编码原样提交，留空的值传 null。 */
export async function updateConnectionInventoryDefaults(
  connectionId: number,
  payload: ConnectionInventoryDefaults,
) {
  const response = await request.patch<ApiResponse<ConnectionInventoryDefaults>>(
    `/overseas-warehouse/connections/${connectionId}/inventory-defaults/`,
    payload,
  )
  return response.data
}
