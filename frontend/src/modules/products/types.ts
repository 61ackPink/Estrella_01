// 这个文件负责：定义商品主档、图片、附件、分类标签及其请求响应结构。

export type ProductStatus = 'draft' | 'active' | 'disabled'

export interface ProductCategorySummary {
  id: number
  name: string
  code: string | null
  is_active: boolean
  sort_order: number
  is_primary: boolean
}

export interface ProductImageSummary {
  id: number
  url: string
  thumbnail_url: string | null
  original_filename: string
  image_format: 'jpeg' | 'png' | 'webp'
  width: number
  height: number
  sort_order: number
  is_primary: boolean
}

export interface ProductTagSummary {
  id: number
  name: string
  is_active: boolean
}

export interface ProductListItem {
  id: number
  sku: string | null
  name_zh: string
  name_en: string
  status: ProductStatus
  status_label: string
  primary_category: ProductCategorySummary | null
  primary_image: ProductImageSummary | null
  tags: ProductTagSummary[]
  created_at: string
  updated_at: string
}

export interface ProductUserSummary {
  id: number
  username: string
  nickname: string
}

export interface ProductDetail extends ProductListItem {
  description_zh: string
  description_en: string
  length_cm: string | null
  width_cm: string | null
  height_cm: string | null
  weight_g: string | null
  categories: ProductCategorySummary[]
  images: ProductImageSummary[]
  created_by: ProductUserSummary | null
  updated_by: ProductUserSummary | null
}

export interface ProductRelationOption {
  id: number
  name: string
  is_active: boolean
  is_system?: boolean
}

export interface ProductWritePayload {
  sku: string | null
  name_zh: string
  name_en: string
  description_zh: string
  description_en: string
  length_cm: string | null
  width_cm: string | null
  height_cm: string | null
  weight_g: string | null
  category_ids: number[]
  tag_ids: number[]
}

export type ProductUpdatePayload = Partial<ProductWritePayload>

export interface ProductImageUpdatePayload {
  image_ids: number[]
}

export interface ProductStatusUpdatePayload {
  status: Exclude<ProductStatus, 'draft'>
}

export interface ProductBatchStatusUpdatePayload extends ProductStatusUpdatePayload {
  product_ids: number[]
}

export interface ProductBatchDeletePayload {
  product_ids: number[]
}

export interface ProductBatchItemResult {
  product_id: number
  result: 'success' | 'failed'
  code: string
  message: string
  details: Record<string, unknown>
}

export interface ProductBatchOperationResult {
  batch_id: string
  requested_count: number
  success_count: number
  failed_count: number
  results: ProductBatchItemResult[]
}

export interface ProductBatchStatusResult extends ProductBatchOperationResult {
  target_status: Exclude<ProductStatus, 'draft'>
}

export type ProductBatchDeleteResult = ProductBatchOperationResult

export type ProductBatchRelationOperation = 'add' | 'remove'

export interface ProductBatchCategoryUpdatePayload {
  product_ids: number[]
  operation: ProductBatchRelationOperation
  category_ids: number[]
}

export interface ProductBatchTagUpdatePayload {
  product_ids: number[]
  operation: ProductBatchRelationOperation
  tag_ids: number[]
}

export interface ProductBatchCategoryResult extends ProductBatchOperationResult {
  operation: ProductBatchRelationOperation
  category_ids: number[]
}

export interface ProductBatchTagResult extends ProductBatchOperationResult {
  operation: ProductBatchRelationOperation
  tag_ids: number[]
}

export interface ProductDeleteResult {
  deleted_product_id: number
}

export interface ProductSensitiveInfo {
  product_id: number
  purchase_cost: string | null
  purchase_currency: string
  reference_price: string | null
  reference_currency: string
  purchase_url: string
  contact_phone: string
  purchase_notes: string
  created_at: string | null
  updated_at: string | null
}

export interface ProductSensitiveInfoUpdatePayload {
  purchase_cost?: string | null
  purchase_currency?: string
  reference_price?: string | null
  reference_currency?: string
  purchase_url?: string
  contact_phone?: string
  purchase_notes?: string
}

export type ProductAttachmentSourceType = 'file' | 'external_url'

export type ProductAttachmentType =
  | 'product_images'
  | 'design_source'
  | 'manual'
  | 'test_report'
  | 'other'

export interface ProductAttachment {
  id: number
  product_id: number
  source_type: ProductAttachmentSourceType
  source_type_label: string
  attachment_type: ProductAttachmentType
  attachment_type_label: string
  name: string
  original_filename: string
  mime_type: string
  file_size: number | null
  notes: string
  created_by_id: number | null
  created_by_username: string | null
  created_by_nickname: string | null
  updated_by_id: number | null
  updated_by_username: string | null
  updated_by_nickname: string | null
  created_at: string
  updated_at: string
}

export interface ProductAttachmentListParams {
  page?: number
  page_size?: number
}

export interface ProductAttachmentListData {
  count: number
  page: number
  page_size: number
  total_pages: number
  results: ProductAttachment[]
}

export interface ProductExternalAttachmentCreatePayload {
  source_type: 'external_url'
  attachment_type: ProductAttachmentType
  name: string
  notes?: string
  external_url: string
}

export interface ProductFileAttachmentCreatePayload {
  source_type: 'file'
  attachment_type: ProductAttachmentType
  name: string
  notes?: string
  file: File
}

export type ProductAttachmentCreatePayload =
  | ProductExternalAttachmentCreatePayload
  | ProductFileAttachmentCreatePayload

export interface ProductAttachmentUpdatePayload {
  attachment_type?: ProductAttachmentType
  name?: string
  notes?: string
}

export interface ProductAttachmentDeleteResult {
  deleted_attachment_id: number
}

export type ProductAttachmentAccessType = 'external_url' | 'signed_url'

export interface ProductAttachmentAccessData {
  attachment_id: number
  access_type: ProductAttachmentAccessType
  url: string
  expires_at: string | null
}

export interface ProductSkuSuggestion {
  prefix: string
  suggested_sku: string
}

// ============ 商品 Excel 导入 ============
export type ProductExcelTemplateType = 'create' | 'update'

export interface ProductExcelPreviewError {
  field: string
  code: string
  message: string
}

export interface ProductExcelPreviewRow {
  row_number: number
  result: 'valid' | 'invalid'
  product_id: number | null
  data: Record<string, unknown>
  errors: ProductExcelPreviewError[]
  changed_fields?: string[]
}

export interface ProductExcelPreviewData {
  template_version: string
  template_type: ProductExcelTemplateType
  total_count: number
  valid_count: number
  invalid_count: number
  can_import: boolean
  rows: ProductExcelPreviewRow[]
}

export interface ProductExcelImportResultItem {
  row_number: number
  product_id: number
  sku: string
  name_zh: string
  status: ProductStatus
  changed_fields?: string[]
}

export interface ProductExcelImportData {
  batch_id: string
  template_version: string
  template_type: ProductExcelTemplateType
  imported_count?: number
  updated_count?: number
  results: ProductExcelImportResultItem[]
}

export type ProductExcelExportScope = 'selected' | 'filtered'

export type ProductExcelExportFieldCode =
  | 'id'
  | 'sku'
  | 'name_zh'
  | 'name_en'
  | 'description_zh'
  | 'description_en'
  | 'length_cm'
  | 'width_cm'
  | 'height_cm'
  | 'weight_g'
  | 'status'
  | 'status_label'
  | 'category_names'
  | 'tag_names'
  | 'image_asset_ids'
  | 'image_urls'
  | 'created_by'
  | 'updated_by'
  | 'created_at'
  | 'updated_at'
  | 'purchase_cost'
  | 'purchase_currency'
  | 'reference_price'
  | 'reference_currency'
  | 'purchase_url'
  | 'contact_phone'
  | 'purchase_notes'

export interface ProductExcelExportFilters {
  keyword?: string
  sku?: string
  status?: ProductStatus
  category_id?: number
  tag_id?: number
}

export interface ProductExcelExportPayload {
  scope: ProductExcelExportScope
  product_ids?: number[]
  filters?: ProductExcelExportFilters
  fields: ProductExcelExportFieldCode[]
}

export interface ProductListParams {
  keyword?: string
  sku?: string
  status?: ProductStatus
  category_id?: number
  tag_id?: number
  page?: number
  page_size?: number
}

export interface ProductListData {
  count: number
  page: number
  page_size: number
  total_pages: number
  results: ProductListItem[]
}

export interface ProductTaxonomyListParams {
  keyword?: string
  is_active?: boolean
  page?: number
  page_size?: number
}

export interface ProductTaxonomyOptionItem {
  id: number
  name: string
  is_active: boolean
}

export interface ProductCategoryListItem extends ProductTaxonomyOptionItem {
  code: string | null
  description: string
  sort_order: number
  is_system: boolean
  product_count: number
  created_at: string
  updated_at: string
}

export interface ProductCategoryPayload {
  name: string
  description: string
  sort_order: number
  is_active: boolean
}

export type ProductCategoryUpdatePayload = Partial<ProductCategoryPayload>

export interface ProductTagListItem extends ProductTaxonomyOptionItem {
  description: string
  product_count: number
  created_at: string
  updated_at: string
}

export interface ProductTagPayload {
  name: string
  description: string
  is_active: boolean
}

export type ProductTagUpdatePayload = Partial<ProductTagPayload>

export interface ProductTaxonomyDeleteResult {
  affected_product_count: number
}

export interface ProductTaxonomyListData<T extends ProductTaxonomyOptionItem> {
  count: number
  page: number
  page_size: number
  total_pages: number
  results: T[]
}

export type ProductCategoryListData = ProductTaxonomyListData<ProductCategoryListItem>
export type ProductTagListData = ProductTaxonomyListData<ProductTagListItem>
