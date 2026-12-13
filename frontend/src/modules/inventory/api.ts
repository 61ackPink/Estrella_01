// 这个文件负责：读取库存账号、仓库选项和单仓实时库存。

import request from '@/api/request'
import type { BundleStockSnapshot, BundleSyncResult, IntegrationStockSnapshot } from '@/modules/inventory/types'
import type { ApiResponse } from '@/types/api'
import {
  listIntegrations, listIntegrationWarehouses, readIntegrationDefaultWarehouse, type IntegrationPage,
} from '@/modules/integrations/api'

// ============ 新版库存选项和实时库存 ============
/** 读齐新版选项，因为连接和仓库清单接口本身有分页。 */
async function readAllOptions<T>(readPage: (page: number) => Promise<{ data: IntegrationPage<T> }>) {
  const { data: first } = await readPage(1)
  const rows = [...first.results]
  for (let page = 2; page <= first.total_pages; page += 1) {
    const { data } = await readPage(page)
    rows.push(...data.results)
  }
  return rows
}

/** 筛除停用账号。只有一个可用账号时可以自动选中。 */
export async function getIntegrationStockConnections() {
  const rows = await readAllOptions((page) => listIntegrations(page, 100))
  const connections = rows.filter((row) => row.is_active)
  return { data: { connections, default_connection_id: connections.length === 1 ? connections[0]!.id : null } }
}

/** 筛除停用仓，只有该连接下仍启用的默认仓才能自动选中。 */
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

/** 新版库存仅接收连接 ID 和本地仓库 ID，返回整仓一次供前端筛选翻页。 */
export async function getIntegrationStock(params: { connection_id: number; warehouse_id: number }) {
  return (await request.get<ApiResponse<IntegrationStockSnapshot>>('/inventory/stock/', { params })).data
}

// ============ 组合查询 ============
/** 读取当前仓的全部组合和子商品，展开时直接用这份数据。 */
export async function getBundleStock(params: { connection_id: number; warehouse_id: number }) {
  return (await request.get<ApiResponse<BundleStockSnapshot>>('/inventory/bundles/', { params })).data
}

/** 同一连接的仓库共用组合关系。后端要求空请求体，连空对象也不能传。 */
export async function syncBundles(connectionId: number) {
  return (await request.post<ApiResponse<BundleSyncResult>>(
    `/inventory/connections/${connectionId}/bundles/sync/`, undefined, { timeout: 120_000 },
  )).data
}
