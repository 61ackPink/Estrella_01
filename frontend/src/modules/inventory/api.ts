// 这个文件负责：读取库存账号、仓库选项和单仓实时库存。

import request from '@/api/request'
import type {
  InventoryConnectionOptions,
  InventoryStockPage,
  InventoryStockQuery,
  InventoryWarehouseOptions,
} from '@/modules/inventory/types'
import type { ApiResponse } from '@/types/api'

// ============ 读取库存账号选项 ============
/** 读取可查库存的账号和后端判定的默认账号。 */
export async function getInventoryConnectionOptions() {
  const response = await request.get<ApiResponse<InventoryConnectionOptions>>('/inventory/options/')
  return response.data
}

// ============ 读取库存仓库选项 ============
/** 读取这个账号下所有可查库存的仓库，以及有效的默认仓。 */
export async function getInventoryWarehouseOptions(connectionId: number) {
  const response = await request.get<ApiResponse<InventoryWarehouseOptions>>(
    `/inventory/connections/${connectionId}/warehouses/`,
  )
  return response.data
}

// ============ 读取单仓实时库存 ============
/** 按页读取选中仓的实时库存，仓库编码保持原始字符串。 */
export async function getInventoryStock(params: InventoryStockQuery) {
  const response = await request.get<ApiResponse<InventoryStockPage>>('/inventory/stock/', {
    params,
  })
  return response.data
}
