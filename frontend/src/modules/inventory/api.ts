// 这个文件负责：读取库存账号、仓库选项和单仓实时库存。

import request from '@/api/request'
import type {
  IntegrationStockSnapshot,
  InventoryBundleDetail,
  InventoryBundleDetailQuery,
  InventoryBundlePage,
  InventoryConnectionOptions,
  InventoryProductDetail,
  InventoryStockPage,
  InventoryStockQuery,
  InventoryStockSelection,
  InventoryStockSnapshot,
  InventoryWarehouseOptions,
} from '@/modules/inventory/types'
import type { ApiResponse } from '@/types/api'
import {
  listIntegrations, listIntegrationWarehouses, readIntegrationDefaultWarehouse, type IntegrationPage,
} from '@/modules/overseas-warehouse/integrationApi'

const LEGACY_INVENTORY_URL = '/inventory-old'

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
    default_site_code: preferred?.site_code ?? null,
  } }
}

/** 新版库存仅接收连接 ID 和本地仓库 ID，返回整仓一次供前端筛选翻页。 */
export async function getIntegrationStock(params: { connection_id: number; warehouse_id: number }) {
  return (await request.get<ApiResponse<IntegrationStockSnapshot>>('/inventory/stock/', { params })).data
}

// ============ 读取库存账号选项 ============
/** 读取可查库存的账号和后端判定的默认账号。 */
export async function getInventoryConnectionOptions() {
  const response = await request.get<ApiResponse<InventoryConnectionOptions>>(
    `${LEGACY_INVENTORY_URL}/options/`,
  )
  return response.data
}

// ============ 读取库存商品详情 ============
/** 从当前连接读取商品资料。SKU 原样放入查询参数，交给请求层编码。 */
export async function getInventoryProductDetail(connectionId: number, customerSku: string) {
  const response = await request.get<ApiResponse<InventoryProductDetail>>(
    `${LEGACY_INVENTORY_URL}/connections/${connectionId}/product-detail/`,
    { params: { customer_sku: customerSku } },
  )
  return response.data
}

// ============ 读取库存仓库选项 ============
/** 读取这个账号下所有可查库存的仓库，以及有效的默认仓。 */
export async function getInventoryWarehouseOptions(connectionId: number) {
  const response = await request.get<ApiResponse<InventoryWarehouseOptions>>(
    `${LEGACY_INVENTORY_URL}/connections/${connectionId}/warehouses/`,
  )
  return response.data
}

// ============ 读取整仓实时库存 ============
/** 一次读取该仓完整库存，供页面本地搜索和分页。 */
export async function getInventoryStockAll(params: InventoryStockSelection) {
  const response = await request.get<ApiResponse<InventoryStockSnapshot>>(
    `${LEGACY_INVENTORY_URL}/stock/all/`,
    {
      params,
    },
  )
  return response.data
}

// ============ 读取单仓实时库存分页 ============
/** 整仓超限时按页读取库存，仓库编码保持原始字符串。 */
export async function getInventoryStock(params: InventoryStockQuery) {
  const response = await request.get<ApiResponse<InventoryStockPage>>(
    `${LEGACY_INVENTORY_URL}/stock/`,
    {
      params,
    },
  )
  return response.data
}

// ============ 读取当前仓组合库存 ============
/** 按页读取组合和可组套数，仓库编码原样作为查询参数。 */
export async function getInventoryBundles(params: InventoryStockQuery) {
  const response = await request.get<ApiResponse<InventoryBundlePage>>(
    `${LEGACY_INVENTORY_URL}/bundles/`,
    {
      params,
    },
  )
  return response.data
}

// ============ 读取当前仓组合详情 ============
/** 按列表里的组合 ID 和当前选仓读取详情，仓库编码按原字符串发送。 */
export async function getInventoryBundleDetail(params: InventoryBundleDetailQuery) {
  const response = await request.get<ApiResponse<InventoryBundleDetail>>(
    `${LEGACY_INVENTORY_URL}/bundle-detail/`,
    {
      params,
    },
  )
  return response.data
}
