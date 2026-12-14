// 这个文件负责加载选仓数据、查询整仓库存和组合库存，以及同步组合关系。

import request from '@/api/request'
import type { BundleStockSnapshot, BundleSyncResult, IntegrationStockSnapshot } from '@/modules/inventory/types'
import type { ApiResponse } from '@/types/api'
import {
  listIntegrations, listIntegrationWarehouses, readIntegrationDefaultWarehouse, type IntegrationPage,
} from '@/modules/integrations/api'

// ============ 库存和组合查询共用的选仓数据 ============
/** 先读第一页拿到总页数，再读齐剩余选项，避免下拉框只显示第一页。 */
async function readAllOptions<T>(readPage: (page: number) => Promise<{ data: IntegrationPage<T> }>) {
  const { data: first } = await readPage(1)
  const rows = [...first.results]
  for (let page = 2; page <= first.total_pages; page += 1) {
    const { data } = await readPage(page)
    rows.push(...data.results)
  }
  return rows
}

/**
 * 读齐所有连接，只保留启用的账号。仅有一个可用账号时自动选中。
 *
 * 接口：GET /api/integrations/connections/
 * 权限：integrations.connection.view
 */
export async function getIntegrationStockConnections() {
  const rows = await readAllOptions((page) => listIntegrations(page, 100))
  const connections = rows.filter((row) => row.is_active)
  return { data: { connections, default_connection_id: connections.length === 1 ? connections[0]!.id : null } }
}

/**
 * 同时读取该连接的仓库清单和默认仓，只保留启用仓。
 *
 * 接口：GET /api/warehouse/connections/{connection_id}/warehouses/
 * 接口：GET /api/warehouse/connections/{connection_id}/defaults/
 * 权限：warehouse.catalog.view
 *
 * 用本地 ID 核对默认仓是否有效，再把原始仓库编码交给下拉框。
 */
export async function getIntegrationStockWarehouses(connectionId: number) {
  const [rows, defaults] = await Promise.all([
    readAllOptions((page) => listIntegrationWarehouses(connectionId, page, 100)),
    readIntegrationDefaultWarehouse(connectionId),
  ])
  const warehouses = rows.filter((row) => row.is_enabled)
  const preferred = warehouses.find((row) => row.id === defaults.data.default_warehouse?.id)
  return { data: {
    connection_id: connectionId, warehouses, default_warehouse_code: preferred?.warehouse_code ?? null,
  } }
}

// ============ 单仓实时库存 ============
/**
 * 一次读取整仓实时库存，供页面本地搜索、筛选和翻页。
 *
 * 接口：GET /api/inventory/stock/
 * 权限：inventory.stock.view
 *
 * connection_id 是第三方连接 ID，warehouse_id 是本地仓库 ID，不能传仓库编码。
 */
export async function getIntegrationStock(params: { connection_id: number; warehouse_id: number }) {
  return (await request.get<ApiResponse<IntegrationStockSnapshot>>('/inventory/stock/', { params })).data
}

// ============ 组合查询 ============
/**
 * 一次读取当前仓的全部组合，直接使用 available_sets 和 items 展示套数和子商品。
 *
 * 接口：GET /api/inventory/bundles/
 * 权限：inventory.bundles.view
 *
 * connection_id 是第三方连接 ID，warehouse_id 是本地仓库 ID，无需传分页参数。
 */
export async function getBundleStock(params: { connection_id: number; warehouse_id: number }) {
  return (await request.get<ApiResponse<BundleStockSnapshot>>('/inventory/bundles/', { params })).data
}

// ============ 同步组合关系 ============
/**
 * 按第三方连接同步组合关系，同一连接的仓库共用这份关系。
 *
 * 接口：POST /api/inventory/connections/{connection_id}/bundles/sync/
 * 权限：inventory.bundles.sync
 *
 * 返回采集、新增、更新和未变化的数量，成功后由页面重新读取当前仓的组合库存。
 */
export async function syncBundles(connectionId: number) {
  // 同步可能需要分批采集，单独等待两分钟。请求体必须留空，传 {} 也会报错。
  return (await request.post<ApiResponse<BundleSyncResult>>(
    `/inventory/connections/${connectionId}/bundles/sync/`, undefined, { timeout: 120_000 },
  )).data
}
