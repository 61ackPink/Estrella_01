// 这个文件负责：定义海外仓连接管理接口使用的请求和响应数据。

export type OverseasWarehouseProviderCode = 'yc'

export interface OverseasWarehouseConnection {
  id: number
  name: string
  provider_code: OverseasWarehouseProviderCode
  is_active: boolean
  credentials_configured: boolean
  web_account_configured: boolean
  created_at: string
  updated_at: string
}

export interface OverseasWarehouseConnectionListParams {
  page?: number
  page_size?: number
}

export interface OverseasWarehouseConnectionListData {
  count: number
  page: number
  page_size: number
  total_pages: number
  results: OverseasWarehouseConnection[]
}

export interface OverseasWarehouseConnectionCreatePayload {
  name: string
  provider_code: OverseasWarehouseProviderCode
  app_key: string
  app_secret: string
  is_active?: boolean
}

export interface OverseasWarehouseConnectionUpdatePayload {
  name?: string
  is_active?: boolean
  app_key?: string
  app_secret?: string
}

export interface OverseasWarehouseConnectionTestResult {
  status: 'success'
  tested_at: string
}

export interface OverseasWarehouseConnectionDeleteResult {
  deleted_connection_id: number
}

export interface WarehouseStatus {
  warehouse_code: string
  is_active: boolean
}

export interface AvailableWarehouse extends WarehouseStatus {
  name: string | null
  site_code: string | null
}

export interface ConnectionWarehouseCatalog {
  synced_at: string | null
  warehouses: AvailableWarehouse[]
}

export interface WarehouseSyncResult {
  synced_at: string
  warehouse_count: number
}

export interface BundleSyncResult {
  count: number
  created_count: number
  updated_count: number
  unchanged_count: number
}

export interface ConnectionInventoryDefaults {
  default_site_code: string | null
  default_warehouse_code: string | null
}
