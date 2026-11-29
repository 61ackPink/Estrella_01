// 这个文件负责：调用库存查询、映射、设置、刷新计划和 Excel 下载接口。

import axios from 'axios'

import { getDownloadFilename } from '@/api/file'
import request from '@/api/request'
import type { ApiResponse } from '@/types/api'
import type {
  InventoryAvailabilityStatus,
  InventoryConnection,
  InventoryConnectionPayload,
  InventoryErpProductDetail,
  InventoryLiveStockPage,
  InventoryLiveStockParams,
  InventoryPageData,
  InventoryProductMapping,
  InventoryProductMappingCreatePayload,
  InventoryProvider,
  InventoryProviderPayload,
  InventoryRefreshResult,
  InventoryRefreshSchedule,
  InventorySite,
  InventorySitePayload,
  InventoryStockExportPayload,
  InventoryStockListData,
  InventoryStockListParams,
  InventoryStockNavigation,
  InventoryStockSource,
  InventoryStockSourcePayload,
  InventoryStockSourceSetting,
  InventorySummaryDataset,
  InventorySummaryDatasetPage,
  InventorySummaryExportField,
  InventorySummaryFilters,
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

export async function listInventoryStockSources(params: InventoryQuery = {}) {
  const response = await request.get<ApiResponse<InventoryPageData<InventoryStockSource>>>(
    '/inventory/stock-sources/',
    { params: compactParams(params) },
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

// ============ 已保存快照、刷新与商品映射 ============
export async function getInventoryStock(sourceId: number, params: InventoryStockListParams = {}) {
  const response = await request.get<ApiResponse<InventoryStockListData>>(
    `/inventory/stock-sources/${sourceId}/stock/`,
    { params: compactParams(params as InventoryQuery) },
  )
  return response.data
}

export async function refreshInventoryStock(sourceId: number) {
  const response = await request.post<ApiResponse<InventoryRefreshResult>>(
    `/inventory/stock-sources/${sourceId}/refresh/`,
  )
  return response.data
}

export async function listInventoryProductMappings(params: InventoryQuery = {}) {
  const response = await request.get<ApiResponse<InventoryPageData<InventoryProductMapping>>>(
    '/inventory/product-mappings/',
    { params: compactParams(params) },
  )
  return response.data
}

export async function createInventoryProductMapping(payload: InventoryProductMappingCreatePayload) {
  const response = await request.post<ApiResponse<InventoryProductMapping>>(
    '/inventory/product-mappings/',
    payload,
  )
  return response.data
}

export async function updateInventoryProductMapping(id: number, productId: number) {
  const response = await request.patch<ApiResponse<InventoryProductMapping>>(
    `/inventory/product-mappings/${id}/`,
    { product_id: productId },
  )
  return response.data
}

export async function deleteInventoryProductMapping(id: number) {
  const response = await request.delete<ApiResponse<{ id: number }>>(
    `/inventory/product-mappings/${id}/`,
  )
  return response.data
}

// ============ 跨仓汇总和刷新计划 ============
export async function createInventorySummaryDataset(filters: InventorySummaryFilters) {
  const response = await request.post<ApiResponse<InventorySummaryDataset>>(
    '/inventory/stock-summary/datasets/',
    filters,
  )
  return response.data
}

export async function getInventorySummaryDataset(datasetId: string, page = 1, pageSize = 20) {
  const response = await request.get<ApiResponse<InventorySummaryDatasetPage>>(
    `/inventory/stock-summary/datasets/${datasetId}/`,
    { params: { page, page_size: pageSize } },
  )
  return response.data
}

export async function getInventoryRefreshSchedule(sourceId: number) {
  const response = await request.get<ApiResponse<InventoryRefreshSchedule>>(
    `/inventory/stock-source-settings/${sourceId}/refresh-schedule/`,
  )
  return response.data
}

export async function updateInventoryRefreshSchedule(
  sourceId: number,
  payload: { is_enabled?: boolean; interval_minutes?: number },
) {
  const response = await request.patch<ApiResponse<InventoryRefreshSchedule>>(
    `/inventory/stock-source-settings/${sourceId}/refresh-schedule/`,
    payload,
  )
  return response.data
}

async function readFileResponse(
  response: Awaited<ReturnType<typeof request.post<Blob>>>,
  fallback: string,
) {
  const contentType = String(response.headers['content-type'] || '')
  if (contentType.includes('application/json')) {
    const payload = JSON.parse(await response.data.text()) as { message?: string }
    throw new Error(payload.message || '导出失败，请稍后重试')
  }
  return {
    blob: response.data,
    filename: getDownloadFilename(response.headers['content-disposition'], fallback),
  }
}

async function normalizeBlobApiError(error: unknown): Promise<never> {
  if (axios.isAxiosError(error) && error.response?.data instanceof Blob) {
    try {
      const parsed = JSON.parse(await error.response.data.text()) as unknown
      ;(error.response as { data: unknown }).data = parsed
    } catch {
      // 非 JSON 文件错误保留原响应，交由全局错误处理给出回退提示。
    }
  }
  throw error
}

export async function exportInventoryStock(sourceId: number, payload: InventoryStockExportPayload) {
  try {
    const response = await request.post<Blob>(
      `/inventory/stock-sources/${sourceId}/stock/export/`,
      payload,
      { responseType: 'blob' },
    )
    return await readFileResponse(
      response,
      `inventory-stock-${sourceId}-${payload.snapshot_id}.xlsx`,
    )
  } catch (error) {
    return normalizeBlobApiError(error)
  }
}

export async function exportInventorySummary(
  datasetId: string,
  payload: { product_ids?: number[]; fields?: InventorySummaryExportField[] } = {},
) {
  try {
    const response = await request.post<Blob>(
      `/inventory/stock-summary/datasets/${datasetId}/export/`,
      payload,
      { responseType: 'blob' },
    )
    return await readFileResponse(response, `inventory-summary-${datasetId}.xlsx`)
  } catch (error) {
    return normalizeBlobApiError(error)
  }
}

export const inventoryAvailabilityValues: InventoryAvailabilityStatus[] = [
  'available',
  'low_stock',
  'out_of_stock',
  'negative',
  'unknown',
]
