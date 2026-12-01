// 这个文件负责：描述库存查询三个只读接口的数据。

export interface InventoryConnectionOptions {
  connections: { id: number; name: string; provider_code: string }[]
  default_connection_id: number | null
}

export interface InventoryWarehouse {
  warehouse_code: string
  name: string | null
  site_code: string | null
}

export interface InventoryWarehouseOptions {
  connection_id: number
  warehouses: InventoryWarehouse[]
  default_site_code: string | null
  default_warehouse_code: string | null
}

export interface InventoryStockQuery {
  connection_id: number
  warehouse_code: string
  page: number
  page_size: number
}

export interface InventoryStockPage {
  connection_id: number
  warehouse: InventoryWarehouse
  fetched_at: string
  count: number
  page: number
  page_size: number
  total_pages: number
  results: {
    external_sku: string
    product_name: string | null
    total_quantity: string | null
    available_quantity: string | null
    waiting_for_shelf_quantity: string | null
  }[]
}
