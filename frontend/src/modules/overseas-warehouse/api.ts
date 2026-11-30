// 这个文件负责：调用海外仓连接列表、新增、编辑、测试和删除接口。

import request from '@/api/request'
import type {
  OverseasWarehouseConnection,
  OverseasWarehouseConnectionCreatePayload,
  OverseasWarehouseConnectionDeleteResult,
  OverseasWarehouseConnectionListData,
  OverseasWarehouseConnectionListParams,
  OverseasWarehouseConnectionTestResult,
  OverseasWarehouseConnectionUpdatePayload,
} from '@/modules/overseas-warehouse/types'
import type { ApiResponse } from '@/types/api'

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
