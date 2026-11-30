// 这个文件负责：调用库存实时查询、按页导出、ERP 商品详情和库存配置接口。

import { getDownloadFilename, normalizeBlobApiError } from '@/api/file'
import request from '@/api/request'
import type { ApiResponse } from '@/types/api'
import type {
  InventoryConnection,
  InventoryConnectionPayload,
  InventoryErpProductDetail,
  InventoryLiveStockPage,
  InventoryLiveStockParams,
  InventoryPageData,
  InventoryProvider,
  InventoryProviderPayload,
  InventorySite,
  InventorySitePayload,
  InventoryStockNavigation,
  InventoryStockSourcePayload,
  InventoryStockSourceSetting,
  InventoryWarehouseSyncPayload,
  InventoryWarehouseSyncPreview,
  InventoryWarehouseSyncResult,
} from './types'

type QueryValue = string | number | boolean | undefined
export type InventoryQuery = Record<string, QueryValue>

function compactParams(params: InventoryQuery) {
  return Object.fromEntries(
    Object.entries(params).filter(([, value]) => value !== '' && value !== undefined),
  )
}

// ============ 逐级选仓与仓库同步 ============
export async function getInventoryStockNavigation(params?: {
  provider_id: number
  site_id?: number
}) {
  const response = await request.get<ApiResponse<InventoryStockNavigation>>(
    '/inventory/stock-sources/navigation/',
    params ? { params } : undefined,
  )
  return response.data
}

export async function previewInventoryWarehouseSync(connectionId: number) {
  const response = await request.post<ApiResponse<InventoryWarehouseSyncPreview>>(
    `/inventory/connections/${connectionId}/warehouse-sync/preview/`,
  )
  return response.data
}

export async function confirmInventoryWarehouseSync(
  connectionId: number,
  payload: InventoryWarehouseSyncPayload,
) {
  const response = await request.post<ApiResponse<InventoryWarehouseSyncResult>>(
    `/inventory/connections/${connectionId}/warehouse-sync/confirm/`,
    payload,
  )
  return response.data
}

// ============ 服务商、站点、ERP 连接和仓库来源配置 ============
export async function listInventoryProviders(params: InventoryQuery = {}) {
  const response = await request.get<ApiResponse<InventoryPageData<InventoryProvider>>>(
    '/inventory/providers/',
    { params: compactParams(params) },
  )
  return response.data
}

export async function createInventoryProvider(payload: InventoryProviderPayload) {
  const response = await request.post<ApiResponse<InventoryProvider>>(
    '/inventory/providers/',
    payload,
  )
  return response.data
}

export async function updateInventoryProvider(
  id: number,
  payload: Partial<Pick<InventoryProviderPayload, 'name' | 'is_active'>>,
) {
  const response = await request.patch<ApiResponse<InventoryProvider>>(
    `/inventory/providers/${id}/`,
    payload,
  )
  return response.data
}

export async function listInventorySites(params: InventoryQuery = {}) {
  const response = await request.get<ApiResponse<InventoryPageData<InventorySite>>>(
    '/inventory/sites/',
    { params: compactParams(params) },
  )
  return response.data
}

export async function createInventorySite(payload: InventorySitePayload) {
  const response = await request.post<ApiResponse<InventorySite>>('/inventory/sites/', payload)
  return response.data
}

export async function updateInventorySite(
  id: number,
  payload: Partial<Pick<InventorySitePayload, 'name' | 'country_code' | 'is_active'>>,
) {
  const response = await request.patch<ApiResponse<InventorySite>>(
    `/inventory/sites/${id}/`,
    payload,
  )
  return response.data
}

export async function listInventoryConnections(params: InventoryQuery = {}) {
  const response = await request.get<ApiResponse<InventoryPageData<InventoryConnection>>>(
    '/inventory/connections/',
    { params: compactParams(params) },
  )
  return response.data
}

export async function createInventoryConnection(payload: InventoryConnectionPayload) {
  const response = await request.post<ApiResponse<InventoryConnection>>(
    '/inventory/connections/',
    payload,
  )
  return response.data
}

export async function updateInventoryConnection(
  id: number,
  payload: Partial<Pick<InventoryConnectionPayload, 'name' | 'credential_profile' | 'is_active'>>,
) {
  const response = await request.patch<ApiResponse<InventoryConnection>>(
    `/inventory/connections/${id}/`,
    payload,
  )
  return response.data
}

export async function testInventoryConnection(id: number) {
  const response = await request.post<ApiResponse<{ warehouse_count: number }>>(
    `/inventory/connections/${id}/test/`,
  )
  return response.data
}

export async function listInventoryStockSourceSettings(params: InventoryQuery = {}) {
  const response = await request.get<ApiResponse<InventoryPageData<InventoryStockSourceSetting>>>(
    '/inventory/stock-source-settings/',
    { params: compactParams(params) },
  )
  return response.data
}

export async function createInventoryStockSource(payload: InventoryStockSourcePayload) {
  const response = await request.post<ApiResponse<InventoryStockSourceSetting>>(
    '/inventory/stock-source-settings/',
    payload,
  )
  return response.data
}

export async function updateInventoryStockSource(
  id: number,
  payload: Pick<InventoryStockSourcePayload, 'site_id' | 'external_site_code'>,
) {
  const response = await request.patch<ApiResponse<InventoryStockSourceSetting>>(
    `/inventory/stock-source-settings/${id}/`,
    payload,
  )
  return response.data
}

// ============ 实时库存和 ERP 商品详情 ============
export async function getInventoryLiveStock(
  sourceId: number,
  params: InventoryLiveStockParams,
  signal?: AbortSignal,
) {
  const response = await request.get<ApiResponse<InventoryLiveStockPage>>('/inventory/stock/', {
    params: compactParams({ source_id: sourceId, ...params }),
    signal,
    // 容纳 ERP 登录、重试以及主图补查。
    timeout: 65_000,
  })
  return response.data
}

export async function getInventoryErpProductDetail(
  sourceId: number,
  externalSku: string,
  signal?: AbortSignal,
) {
  const response = await request.get<ApiResponse<InventoryErpProductDetail>>(
    '/inventory/products/detail/',
    { params: { source_id: sourceId, external_sku: externalSku }, signal, timeout: 95_000 },
  )
  return response.data
}

export async function exportInventoryStockPage(
  sourceId: number,
  params: InventoryLiveStockParams,
  signal?: AbortSignal,
) {
  try {
    const response = await request.post<Blob>(
      '/inventory/stock/export/',
      compactParams({ source_id: sourceId, ...params }),
      { responseType: 'blob', signal, timeout: 65_000 },
    )
    return {
      blob: response.data,
      filename: getDownloadFilename(
        response.headers['content-disposition'],
        'inventory-stock.xlsx',
      ),
    }
  } catch (error) {
    return normalizeBlobApiError(error)
  }
}
