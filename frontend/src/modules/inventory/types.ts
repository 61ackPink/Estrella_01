// 这个文件负责：描述库存选项和整仓库存的接口数据。

export interface InventoryConnectionOptions {
  connections: { id: number; name: string; provider_code: string }[]
  default_connection_id: number | null
}

export interface InventoryWarehouse {
  id: number
  warehouse_code: string
  name: string | null
  site_code: string | null
}

export interface IntegrationStockRow {
  product_sku: string
  erp_sku: string | null
  product_name: string | null
  product_name_en: string | null
  available_quantity: number | null
  prepare_quantity: number | null
  pending_quantity: number | null
  occupied_quantity: number | null
  image_url: string | null
}

export interface InventorySnapshot<Row> {
  connection_id: number
  warehouse: InventoryWarehouse
  count: number
  fetched_at: string
  results: Row[]
}

export interface InventoryWarehouseOptions {
  connection_id: number
  warehouses: InventoryWarehouse[]
  default_warehouse_code: string | null
}

export interface InventoryBundleItem {
  product_sku: string
  product_name: string | null
  erp_sku: string | null
  img_url: string | null
  required_quantity: number
  available_quantity: number
  status: unknown
}

export interface InventoryBundle {
  id: number
  bundle_sku: string
  bundle_name: string | null
  img_url: string | null
  available_sets: number
  items: InventoryBundleItem[]
}

export type IntegrationStockSnapshot = InventorySnapshot<IntegrationStockRow>
export type BundleStockSnapshot = InventorySnapshot<InventoryBundle>

export interface BundleSyncResult {
  count: number
  created_count: number
  updated_count: number
  unchanged_count: number
}
