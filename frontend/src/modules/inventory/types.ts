// 这个文件负责：描述库存选项、整仓库存和分页库存的接口数据。

export interface InventoryConnectionOptions {
  connections: { id: number; name: string; provider_code: string }[]
  default_connection_id: number | null
}

export interface InventoryWarehouse {
  id?: number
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

export interface IntegrationStockSnapshot {
  connection_id: number
  warehouse: InventoryWarehouse & { id: number }
  count: number
  fetched_at: string
  results: IntegrationStockRow[]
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

export interface InventoryStockRow {
  external_sku: string
  product_name: string | null
  image_url: string | null
  total_quantity: string | null
  available_quantity: string | null
  in_transit_quantity: string | null
  waiting_for_shelf_quantity: string | null
}

export interface InventoryStockSnapshot {
  connection_id: number
  warehouse: InventoryWarehouse
  fetched_at: string
  count: number
  results: InventoryStockRow[]
}

export interface InventoryStockPage extends InventoryStockSnapshot {
  page: number
  page_size: number
  total_pages: number
}

interface InventoryBundleSummary {
  bundle_id: number
  external_id: string
  bundle_sku: string
  name: string
  image_url: string | null
  available_quantity: number
}

export interface InventoryBundleRow extends InventoryBundleSummary {
  required_quantities: Record<string, number>
}

export interface InventoryBundlePage extends Omit<InventoryStockPage, 'results'> {
  results: InventoryBundleRow[]
}

export interface InventoryBundleDetailQuery extends InventoryStockSelection {
  bundle_id: number
}

export interface InventoryBundleDetail extends InventoryBundleSummary {
  connection_id: number
  warehouse: InventoryWarehouse
  fetched_at: string
  items: {
    customer_sku: string
    image_url: string | null
    required_quantity: number
    available_quantity: number
  }[]
}

export interface InventoryProductDetail {
  customer_sku: string
  name: string | null
  images: string[]
  specifications: {
    length: string | null
    width: string | null
    height: string | null
    weight: string | null
    package_length: string | null
    package_width: string | null
    package_height: string | null
    package_weight: string | null
  }
}
