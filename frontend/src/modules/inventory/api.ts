// 这个文件负责加载选仓数据、查询整仓库存和组合库存，以及同步组合关系。

import request from '@/api/request'
import { readAllOptions } from '@/api/pagination'
import type { BundleStockSnapshot, BundleSyncResult, IntegrationStockSnapshot } from '@/modules/inventory/types'
import type { ApiResponse } from '@/types/api'
import {
  listIntegrations, listIntegrationWarehouses, readIntegrationDefaultWarehouse,
} from '@/modules/integrations/api'

// ============ 库存和组合查询共用的选仓数据 ============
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
 * 按连接同步组合关系，incremental 增量采集，full 重新核对全部历史组合。
 *
 * 接口：POST /api/inventory/connections/{connection_id}/bundles/sync/
 * 权限：inventory.bundles.sync
 *
 * 返回采集、新增、更新和未变化的数量，成功后由页面重新读取当前仓的组合库存。
 */
export async function syncBundles(connectionId: number, mode: 'incremental' | 'full') {
  // 同步方式只放在查询参数里，请求体必须留空。分批采集沿用两分钟超时。
  return (await request.post<ApiResponse<BundleSyncResult>>(
    `/inventory/connections/${connectionId}/bundles/sync/`, undefined,
    { params: { sync_mode: mode }, timeout: 120_000 },
  )).data
}
