// 这个文件负责：读取库存账号、仓库选项和单仓实时库存。

import request from '@/api/request'
import type {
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

const LEGACY_INVENTORY_URL = '/inventory-old'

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
