// 这个文件负责：描述库存查询、商品映射、海外仓设置和 Excel 导出的真实接口结构。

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

export type InventoryAvailabilityFilter = '' | 'positive' | 'zero' | 'negative' | 'unknown' | 'low'
export type InventoryAvailabilityStatus =
  'available' | 'low_stock' | 'out_of_stock' | 'negative' | 'unknown'

export interface InventorySnapshot {
  id: number
  fetched_at: string
  last_fallback_at: string | null
  last_fallback_code: string
}

export interface InventoryStockQuantities {
  total: string | null
  available: string | null
  waiting_for_shelf: string | null
  preparing: string | null
  transferring: string | null
}

export interface InventoryStockRecord extends InventoryStockQuantities {
  id: number
  position: number
  external_sku: string
  external_site_code: string
  image_url?: string | null
  availability_status: InventoryAvailabilityStatus
}

export interface InventoryLiveStockRow extends InventoryStockQuantities {
  external_sku: string
  product_name: string | null
  external_site_code: string | null
}

export interface InventoryLiveStockPage extends InventoryPageData<InventoryLiveStockRow> {
  source_id: number
  warehouse_code: string
  data_source: 'live' | 'fallback'
  fetched_at: string
  snapshot_id: number | null
  failure_code: string | null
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

export interface InventoryStockListData extends InventoryPageData<InventoryStockRecord> {
  snapshot: InventorySnapshot | null
  stock_status: 'not_synced' | 'snapshot_available'
}

export interface InventoryStockListParams {
  snapshot_id?: number
  keyword?: string
  availability?: Exclude<InventoryAvailabilityFilter, ''>
  low_stock_threshold?: string
  page?: number
  page_size?: number
}

export interface InventoryRefreshResult {
  snapshot: InventorySnapshot
  is_stale: boolean
  failure_code: string | null
}

export interface InventoryProductMapping {
  id: number
  site_id: number
  connection_id: number
  external_sku: string
  product_id: number
  product_sku: string
  product_name: string
  created_at: string
  updated_at: string
}

export interface InventoryProductMappingCreatePayload {
  source_id: number
  record_id: number
  product_id: number
}

export interface InventorySummaryTotals {
  total: string | null
  available: string | null
  waiting_for_shelf: string | null
}

export interface InventorySummaryMetricCounts {
  total: number
  available: number
  waiting_for_shelf: number
}

export interface InventorySummaryRow {
  product_id: number
  product_sku: string | null
  product_name: string
  product_status: string
  totals: InventorySummaryTotals
  metric_source_counts: InventorySummaryMetricCounts
  expected_source_count: number
  matched_source_count: number
  ambiguous_source_count: number
  unconfigured_mapping_count: number
  data_status: 'complete' | 'partial' | 'no_data'
  oldest_fetched_at: string | null
  newest_fetched_at: string | null
  availability_status: InventoryAvailabilityStatus
  fallback_source_count: number | null
}

export interface InventorySummaryFilters {
  provider_id?: number
  site_id?: number
  keyword?: string
  low_stock_threshold?: string
  availability_status?: InventoryAvailabilityStatus
}

export interface InventorySummaryDataset {
  dataset_id: string
  filters: InventorySummaryFilters
  created_at: string
  expires_at: string
  count: number
}

export interface InventorySummaryDatasetPage extends InventoryPageData<InventorySummaryRow> {
  dataset: InventorySummaryDataset
}

export type InventoryStockExportField =
  | 'id'
  | 'position'
  | 'external_sku'
  | 'external_site_code'
  | 'total'
  | 'available'
  | 'waiting_for_shelf'
  | 'preparing'
  | 'transferring'
  | 'availability_status'

export interface InventoryStockExportPayload {
  snapshot_id: number
  keyword?: string
  availability?: Exclude<InventoryAvailabilityFilter, ''>
  low_stock_threshold?: string
  record_ids?: number[]
  fields?: InventoryStockExportField[]
}

export type InventorySummaryExportField =
  | 'product_id'
  | 'product_sku'
  | 'product_name'
  | 'product_status'
  | 'data_status'
  | 'availability_status'
  | 'totals.total'
  | 'totals.available'
  | 'totals.waiting_for_shelf'
  | 'metric_source_counts.total'
  | 'metric_source_counts.available'
  | 'metric_source_counts.waiting_for_shelf'
  | 'expected_source_count'
  | 'matched_source_count'
  | 'ambiguous_source_count'
  | 'unconfigured_mapping_count'
  | 'oldest_fetched_at'
  | 'newest_fetched_at'
  | 'fallback_source_count'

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

export interface InventoryRefreshSchedule {
  source_id: number
  is_enabled: boolean
  interval_minutes: number
  next_run_at: string | null
  retry_count: number
  last_status: 'pending' | 'running' | 'success' | 'fallback' | 'failed' | 'deferred'
  last_started_at: string | null
  last_finished_at: string | null
  last_failure_code: string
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
