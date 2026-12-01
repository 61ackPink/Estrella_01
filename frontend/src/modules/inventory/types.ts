// 这个文件负责：描述库存选项、整仓库存和分页库存的接口数据。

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
  synced_at: string | null
  default_site_code: string | null
  default_warehouse_code: string | null
}

export interface InventoryStockSelection {
  connection_id: number
  warehouse_code: string
}

export interface InventoryStockQuery extends InventoryStockSelection {
  page: number
  page_size: number
}

export interface InventoryStockSnapshot {
  connection_id: number
  warehouse: InventoryWarehouse
  fetched_at: string
  count: number
  results: {
    external_sku: string
    product_name: string | null
    image_url: string | null
    total_quantity: string | null
    available_quantity: string | null
    in_transit_quantity: string | null
    waiting_for_shelf_quantity: string | null
  }[]
}

export interface InventoryStockPage extends InventoryStockSnapshot {
  page: number
  page_size: number
  total_pages: number
}
