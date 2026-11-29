// 这个文件负责：描述实时库存、ERP 商品详情和库存配置的真实接口结构。

export interface InventoryPageData<T> {
  count: number
  page: number
  page_size: number
  total_pages: number
  results: T[]
}

export interface InventoryProvider {
  id: number
  code: string
  name: string
  is_active: boolean
  created_at: string
  updated_at: string
}

export interface InventorySite extends InventoryProvider {
  provider_id: number
  country_code: string
}

export interface InventoryConnection extends InventoryProvider {
  provider_id: number
  adapter: 'yuancang'
  credential_profile: string
}

export interface InventoryStockSource {
  id: number
  provider_id: number
  site_id: number | null
  warehouse_code: string
  external_site_code: string
}

export interface InventoryStockSourceSetting extends InventoryStockSource {
  connection_id: number
  is_active: boolean
  created_at: string
  updated_at: string
}

export interface InventoryStockQuantities {
  total: string | null
  available: string | null
  waiting_for_shelf: string | null
  preparing: string | null
  transferring: string | null
}

export interface InventoryLiveStockRow extends InventoryStockQuantities {
  external_sku: string
  product_name: string | null
  image_url: string | null
  external_site_code: string | null
}

export interface InventoryLiveStockPage extends InventoryPageData<InventoryLiveStockRow> {
  source_id: number
  warehouse_code: string
  data_source: 'live'
  fetched_at: string
  snapshot_id: null
  failure_code: null
}

export interface InventoryLiveStockParams {
  external_sku?: string
  page?: number
  page_size?: number
}

export interface InventoryErpProductSpecifications {
  length: string | null
  width: string | null
  height: string | null
  weight: string | null
  package_length: string | null
  package_width: string | null
  package_height: string | null
  package_weight: string | null
}

export interface InventoryErpProductDetail {
  product: {
    external_sku: string
    name: string | null
    english_name: string | null
    model: string | null
    unit: string | null
    images: string[]
    specifications: InventoryErpProductSpecifications
  }
  product_fetched_at: string
  stock: InventoryLiveStockPage
}

export interface InventoryProviderPayload {
  code: string
  name: string
  is_active: boolean
}

export interface InventorySitePayload extends InventoryProviderPayload {
  provider_id: number
  country_code: string
}

export interface InventoryConnectionPayload extends InventoryProviderPayload {
  provider_id: number
  adapter: 'yuancang'
  credential_profile: string
}

export interface InventoryStockSourcePayload {
  connection_id: number
  warehouse_code: string
  site_id: number | null
  external_site_code: string
}

export interface InventoryNavigationOption {
  id: number
  name: string
}

export interface InventoryProviderOption extends InventoryNavigationOption {
  code: string
}

export interface InventorySiteOption extends InventoryProviderOption {
  country_code: string
}

export interface InventoryWarehouseOption extends InventoryNavigationOption {
  warehouse_code: string
}

interface InventoryNavigationContext {
  provider_id: number | null
  site_id: number | null
  unbound_warehouse_count: number
}

export type InventoryStockNavigation = InventoryNavigationContext &
  (
    | { level: 'provider'; options: InventoryProviderOption[] }
    | { level: 'site'; options: InventorySiteOption[] }
    | { level: 'warehouse'; options: InventoryWarehouseOption[] }
  )

export type InventoryWarehouseSyncStatus =
  'new' | 'missing' | 'site_changed' | 'site_unbound' | 'code_mismatch' | 'inactive' | 'unchanged'

export interface InventoryWarehouseSyncRow {
  status: InventoryWarehouseSyncStatus
  warehouse_code: string
  warehouse_name: string | null
  source_id: number | null
  current_warehouse_code: string | null
  group_site_code: string | null
  erp_site_code: string | null
  current_external_site_code: string | null
  current_site_id: number | null
  current_site_name: string | null
  current_is_active: boolean | null
}

export interface InventoryWarehouseSyncPreview {
  connection_id: number
  provider_id: number
  previewed_at: string
  preview_token: string
  summary: Record<InventoryWarehouseSyncStatus, number>
  warehouses: InventoryWarehouseSyncRow[]
}

export type InventoryWarehouseSyncAction = { warehouse_code: string } & (
  { action: 'register' | 'bind_site'; site_id: number } | { action: 'disable' | 'enable' }
)

export interface InventoryWarehouseSyncPayload {
  preview_token: string
  actions: InventoryWarehouseSyncAction[]
}

export interface InventoryWarehouseSyncResult {
  connection_id: number
  applied: {
    source_id: number
    warehouse_code: string
    action: InventoryWarehouseSyncAction['action']
  }[]
}
