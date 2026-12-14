// 这个文件负责商品主档、敏感资料、图片、附件、Excel 导入导出和分类标签管理。

import { getDownloadFilename, normalizeBlobApiError } from '@/api/file'
import request from '@/api/request'
import type {
  ProductAttachment,
  ProductAttachmentAccessData,
  ProductAttachmentCreatePayload,
  ProductAttachmentDeleteResult,
  ProductAttachmentListData,
  ProductAttachmentListParams,
  ProductAttachmentUpdatePayload,
  ProductCategoryListData,
  ProductCategoryListItem,
  ProductCategoryPayload,
  ProductCategoryUpdatePayload,
  ProductBatchCategoryResult,
  ProductBatchCategoryUpdatePayload,
  ProductBatchDeletePayload,
  ProductBatchDeleteResult,
  ProductBatchStatusResult,
  ProductBatchStatusUpdatePayload,
  ProductBatchTagResult,
  ProductBatchTagUpdatePayload,
  ProductDeleteResult,
  ProductDetail,
  ProductImageUpdatePayload,
  ProductExcelExportPayload,
  ProductExcelImportData,
  ProductExcelPreviewData,
  ProductExcelTemplateType,
  ProductListData,
  ProductListParams,
  ProductSkuSuggestion,
  ProductStatusUpdatePayload,
  ProductSensitiveInfo,
  ProductSensitiveInfoUpdatePayload,
  ProductTagListData,
  ProductTagListItem,
  ProductTagPayload,
  ProductTagUpdatePayload,
  ProductTaxonomyDeleteResult,
  ProductTaxonomyListParams,
  ProductUpdatePayload,
  ProductWritePayload,
} from '@/modules/products/types'
import type { ApiResponse } from '@/types/api'

type ProductAttachmentAccessDelivery =
  | {
      kind: 'url'
      data: ProductAttachmentAccessData
    }
  | {
      kind: 'download'
      blob: Blob
      filename: string
    }

interface ProductFileDownload {
  blob: Blob
  filename: string
}

// ============ 查询商品主档列表 ============
/**
 * 按条件分页查询商品主档，供商品列表展示。
 *
 * 接口：GET /api/products/
 * 权限：products.view
 */
export async function getProductList(params: ProductListParams = {}) {
  const response = await request.get<ApiResponse<ProductListData>>('/products/', { params })

  return response.data
}

// ============ 查询商品主档详情 ============
/**
 * 用商品主档 ID 读取普通资料，敏感资料单独请求。
 *
 * 接口：GET /api/products/{product_id}/
 * 权限：products.view
 */
export async function getProductDetail(productId: number) {
  const response = await request.get<ApiResponse<ProductDetail>>(`/products/${productId}/`)

  return response.data
}

// ============ 创建和修改商品普通资料 ============
/**
 * 提交商品普通资料，返回新建商品的详情。
 *
 * 接口：POST /api/products/
 * 权限：products.create
 */
export async function createProduct(payload: ProductWritePayload) {
  const response = await request.post<ApiResponse<ProductDetail>>('/products/', payload)

  return response.data
}

/**
 * 按主档 ID 更新商品普通资料，状态和图片关系通过各自的接口保存。
 *
 * 接口：PATCH /api/products/{product_id}/
 * 权限：products.update
 */
export async function updateProduct(productId: number, payload: ProductUpdatePayload) {
  const response = await request.patch<ApiResponse<ProductDetail>>(
    `/products/${productId}/`,
    payload,
  )

  return response.data
}

// ============ 单个和批量删除商品 ============
/**
 * 删除指定商品，返回本次删除结果。
 *
 * 接口：DELETE /api/products/{product_id}/
 * 权限：products.delete
 */
export async function deleteProduct(productId: number) {
  const response = await request.delete<ApiResponse<ProductDeleteResult>>(
    `/products/${productId}/`,
  )

  return response.data
}

/**
 * 一次提交选中的 product_ids，按后端返回的批量结果展示处理情况。
 *
 * 接口：POST /api/products/batch/delete/
 * 权限：products.delete
 */
export async function deleteProductsBatch(payload: ProductBatchDeletePayload) {
  const response = await request.post<ApiResponse<ProductBatchDeleteResult>>(
    '/products/batch/delete/',
    payload,
  )

  return response.data
}

// ============ 独立授权查询和修改商品敏感资料 ============
/**
 * 单独读取指定商品的敏感资料，查看普通详情时无需调用。
 *
 * 接口：GET /api/products/{product_id}/sensitive-info/
 * 权限：products.view_sensitive
 */
export async function getProductSensitiveInfo(productId: number) {
  const response = await request.get<ApiResponse<ProductSensitiveInfo>>(
    `/products/${productId}/sensitive-info/`,
  )

  return response.data
}

/**
 * 单独保存商品敏感资料，按商品主档 ID 定位记录。
 *
 * 接口：PATCH /api/products/{product_id}/sensitive-info/
 * 权限：products.update_sensitive
 */
export async function updateProductSensitiveInfo(
  productId: number,
  payload: ProductSensitiveInfoUpdatePayload,
) {
  const response = await request.patch<ApiResponse<ProductSensitiveInfo>>(
    `/products/${productId}/sensitive-info/`,
    payload,
  )

  return response.data
}

// ============ 管理和授权访问商品附件 ============
/**
 * 分页查询指定商品的附件资料，实际打开文件时还要单独申请访问。
 *
 * 接口：GET /api/products/{product_id}/attachments/
 * 权限：products.view_attachments
 */
export async function getProductAttachmentList(
  productId: number,
  params: ProductAttachmentListParams = {},
) {
  const response = await request.get<ApiResponse<ProductAttachmentListData>>(
    `/products/${productId}/attachments/`,
    { params },
  )

  return response.data
}

/**
 * 给商品添加外部链接或上传文件，根据 source_type 选择提交格式。
 *
 * 接口：POST /api/products/{product_id}/attachments/
 * 权限：products.manage_attachments
 */
export async function createProductAttachment(
  productId: number,
  payload: ProductAttachmentCreatePayload,
) {
  // 外链直接提交 JSON，只有上传实际文件时才需要 FormData。
  if (payload.source_type === 'external_url') {
    const response = await request.post<ApiResponse<ProductAttachment>>(
      `/products/${productId}/attachments/`,
      payload,
    )
    return response.data
  }

  const formData = new FormData()
  formData.append('source_type', payload.source_type)
  formData.append('attachment_type', payload.attachment_type)
  formData.append('name', payload.name)
  formData.append('notes', payload.notes ?? '')
  formData.append('file', payload.file)
  const response = await request.post<ApiResponse<ProductAttachment>>(
    `/products/${productId}/attachments/`,
    formData,
  )

  return response.data
}

/**
 * 修改指定商品下的附件资料，路径同时使用商品 ID 和附件 ID。
 *
 * 接口：PATCH /api/products/{product_id}/attachments/{attachment_id}/
 * 权限：products.manage_attachments
 */
export async function updateProductAttachment(
  productId: number,
  attachmentId: number,
  payload: ProductAttachmentUpdatePayload,
) {
  const response = await request.patch<ApiResponse<ProductAttachment>>(
    `/products/${productId}/attachments/${attachmentId}/`,
    payload,
  )

  return response.data
}

/**
 * 删除指定商品下的一条附件记录，返回删除结果。
 *
 * 接口：DELETE /api/products/{product_id}/attachments/{attachment_id}/
 * 权限：products.manage_attachments
 */
export async function deleteProductAttachment(productId: number, attachmentId: number) {
  const response = await request.delete<ApiResponse<ProductAttachmentDeleteResult>>(
    `/products/${productId}/attachments/${attachmentId}/`,
  )

  return response.data
}

/**
 * 申请访问指定附件，请求体留空。
 *
 * 接口：POST /api/products/{product_id}/attachments/{attachment_id}/access/
 * 权限：products.access_attachments
 *
 * 根据响应内容返回可访问的地址或可下载的文件，调用方用 kind 区分。
 */
export async function accessProductAttachment(
  productId: number,
  attachmentId: number,
): Promise<ProductAttachmentAccessDelivery> {
  try {
    // 同一接口可能返回签名地址 JSON，也可能直接返回受保护文件流，
    // 因此先按 Blob 接收，再依据 Content-Type 分流。
    const response = await request.post<Blob>(
      `/products/${productId}/attachments/${attachmentId}/access/`,
      undefined,
      { responseType: 'blob' },
    )
    const contentType = String(response.headers['content-type'] ?? response.data.type)

    if (contentType.includes('application/json')) {
      const result = JSON.parse(await response.data.text()) as ApiResponse<ProductAttachmentAccessData>
      return { kind: 'url', data: result.data }
    }

    return {
      kind: 'download',
      blob: response.data,
      filename: getDownloadFilename(response.headers['content-disposition'], '商品附件'),
    }
  } catch (error) {
    return normalizeBlobApiError(error)
  }
}

// ============ 商品 Excel 模板、预览和确认导入 ============
/**
 * 下载 Excel 模板，templateType 传 create 下载新增模板，传 update 下载更新模板。
 *
 * 接口：GET /api/products/excel/templates/{template_type}/
 * 权限：products.import_excel
 */
export async function downloadProductExcelTemplate(
  templateType: ProductExcelTemplateType,
): Promise<ProductFileDownload> {
  try {
    const response = await request.get<Blob>(
      `/products/excel/templates/${templateType}/`,
      { responseType: 'blob' },
    )

    return {
      blob: response.data,
      filename: getDownloadFilename(
        response.headers['content-disposition'],
        `商品${templateType === 'create' ? '新增' : '更新'}模板.xlsx`,
      ),
    }
  } catch (error) {
    return normalizeBlobApiError(error)
  }
}

/**
 * 上传 Excel 文件检查数据并返回预览，这一步不保存商品。
 *
 * 接口：POST /api/products/excel/preview/
 * 权限：products.import_excel
 *
 * 涉及敏感字段时，后端还会检查 products.update_sensitive。
 */
export async function previewProductExcel(file: File) {
  const formData = new FormData()
  formData.append('file', file)
  // 后端需要逐行检查表格，预览最多等待一分钟。
  const response = await request.post<ApiResponse<ProductExcelPreviewData>>(
    '/products/excel/preview/',
    formData,
    { timeout: 60_000 },
  )

  return response.data
}

/**
 * 确认导入时重新提交文件，templateType 区分新增和更新。
 *
 * 接口：POST /api/products/excel/import/{template_type}/
 * 权限：products.import_excel
 *
 * 涉及敏感字段时，后端还会检查 products.update_sensitive。
 */
export async function importProductExcel(
  templateType: ProductExcelTemplateType,
  file: File,
) {
  const formData = new FormData()
  formData.append('file', file)
  // 预览只检查数据，确认写入时后端还要求显式提交 confirm。
  formData.append('confirm', 'true')
  // 正式导入还要写入数据，等待时间比预览更长。
  const response = await request.post<ApiResponse<ProductExcelImportData>>(
    `/products/excel/import/${templateType}/`,
    formData,
    { timeout: 120_000 },
  )

  return response.data
}

// ============ 按已选商品或当前筛选范围导出 Excel ============
/**
 * 导出商品文件，scope 为 selected 时传商品 ID，为 filtered 时传筛选条件。
 *
 * 接口：POST /api/products/excel/export/
 * 权限：products.export_excel
 *
 * 导出敏感字段还需 products.view_sensitive，实际导出数量和敏感字段标记取自响应头。
 */
export async function exportProductExcel(payload: ProductExcelExportPayload) {
  try {
    // 大批量导出需要等待文件生成，单独把超时延长到两分钟。
    const response = await request.post<Blob>(
      '/products/excel/export/',
      payload,
      { responseType: 'blob', timeout: 120_000 },
    )

    const exportedCount = Number(response.headers['x-exported-count'])
    return {
      blob: response.data,
      filename: getDownloadFilename(
        response.headers['content-disposition'],
        '商品数据.xlsx',
      ),
      exportedCount: Number.isFinite(exportedCount) ? exportedCount : null,
      includesSensitive: response.headers['x-includes-sensitive'] === 'true',
    }
  } catch (error) {
    return normalizeBlobApiError(error)
  }
}

// ============ 整体替换商品图片关系和主图顺序 ============
/**
 * 用 image_ids 整体替换商品图片关系，按展示顺序传入完整列表。
 *
 * 接口：PUT /api/products/{product_id}/images/
 * 权限：products.update
 */
export async function updateProductImages(productId: number, payload: ProductImageUpdatePayload) {
  const response = await request.put<ApiResponse<ProductDetail>>(
    `/products/${productId}/images/`,
    payload,
  )

  return response.data
}

// ============ 执行商品状态流转 ============
/**
 * 单独修改指定商品的状态，返回更新后的商品详情。
 *
 * 接口：PATCH /api/products/{product_id}/status/
 * 权限：products.change_status
 */
export async function updateProductStatus(productId: number, payload: ProductStatusUpdatePayload) {
  const response = await request.patch<ApiResponse<ProductDetail>>(
    `/products/${productId}/status/`,
    payload,
  )

  return response.data
}

/**
 * 把选中的商品改为同一个目标状态，按响应展示批量处理结果。
 *
 * 接口：PATCH /api/products/batch/status/
 * 权限：products.change_status
 */
export async function updateProductStatusBatch(payload: ProductBatchStatusUpdatePayload) {
  const response = await request.patch<ApiResponse<ProductBatchStatusResult>>(
    '/products/batch/status/',
    payload,
  )

  return response.data
}

// ============ 批量添加或移除商品分类和标签 ============
/**
 * 批量调整商品分类，operation 为 add 时添加关联，为 remove 时移除关联。
 *
 * 接口：PATCH /api/products/batch/categories/
 * 权限：products.update
 */
export async function updateProductCategoriesBatch(payload: ProductBatchCategoryUpdatePayload) {
  const response = await request.patch<ApiResponse<ProductBatchCategoryResult>>(
    '/products/batch/categories/',
    payload,
  )

  return response.data
}

/**
 * 批量调整商品标签，operation 为 add 时添加关联，为 remove 时移除关联。
 *
 * 接口：PATCH /api/products/batch/tags/
 * 权限：products.update
 */
export async function updateProductTagsBatch(payload: ProductBatchTagUpdatePayload) {
  const response = await request.patch<ApiResponse<ProductBatchTagResult>>(
    '/products/batch/tags/',
    payload,
  )

  return response.data
}

// ============ 获取不占号的 SKU 建议 ============
/**
 * 按 prefix 获取建议 SKU。建议值不会占号，保存商品时仍需校验。
 *
 * 接口：GET /api/products/sku-suggestion/
 * 权限：products.create
 */
export async function getProductSkuSuggestion(prefix: string) {
  const response = await request.get<ApiResponse<ProductSkuSuggestion>>(
    '/products/sku-suggestion/',
    { params: { prefix } },
  )

  return response.data
}

// ============ 查询商品分类筛选选项 ============
/**
 * 分页查询商品分类，供分类管理和商品筛选使用。
 *
 * 接口：GET /api/products/categories/
 * 权限：products.view 或 products_taxonomy.view
 */
export async function getProductCategoryList(params: ProductTaxonomyListParams = {}) {
  const response = await request.get<ApiResponse<ProductCategoryListData>>('/products/categories/', { params })

  return response.data
}

// ============ 管理商品分类 ============
/**
 * 按分类 ID 读取单条分类资料。
 *
 * 接口：GET /api/products/categories/{category_id}/
 * 权限：products.view 或 products_taxonomy.view
 */
export async function getProductCategoryDetail(categoryId: number) {
  const response = await request.get<ApiResponse<ProductCategoryListItem>>(
    `/products/categories/${categoryId}/`,
  )

  return response.data
}

/**
 * 创建商品分类，返回保存后的分类资料。
 *
 * 接口：POST /api/products/categories/
 * 权限：products.manage_taxonomy
 */
export async function createProductCategory(payload: ProductCategoryPayload) {
  const response = await request.post<ApiResponse<ProductCategoryListItem>>(
    '/products/categories/',
    payload,
  )

  return response.data
}

/**
 * 按分类 ID 修改分类资料，商品与分类的关联由商品接口维护。
 *
 * 接口：PATCH /api/products/categories/{category_id}/
 * 权限：products.manage_taxonomy
 */
export async function updateProductCategory(
  categoryId: number,
  payload: ProductCategoryUpdatePayload,
) {
  const response = await request.patch<ApiResponse<ProductCategoryListItem>>(
    `/products/categories/${categoryId}/`,
    payload,
  )

  return response.data
}

/**
 * 按分类 ID 删除商品分类，返回本次删除结果。
 *
 * 接口：DELETE /api/products/categories/{category_id}/
 * 权限：products.manage_taxonomy
 */
export async function deleteProductCategory(categoryId: number) {
  const response = await request.delete<ApiResponse<ProductTaxonomyDeleteResult>>(
    `/products/categories/${categoryId}/`,
  )

  return response.data
}

// ============ 查询商品标签筛选选项 ============
/**
 * 分页查询商品标签，供标签管理和商品筛选使用。
 *
 * 接口：GET /api/products/tags/
 * 权限：products.view 或 products_taxonomy.view
 */
export async function getProductTagList(params: ProductTaxonomyListParams = {}) {
  const response = await request.get<ApiResponse<ProductTagListData>>('/products/tags/', { params })

  return response.data
}

// ============ 管理商品标签 ============
/**
 * 按标签 ID 读取单条标签资料。
 *
 * 接口：GET /api/products/tags/{tag_id}/
 * 权限：products.view 或 products_taxonomy.view
 */
export async function getProductTagDetail(tagId: number) {
  const response = await request.get<ApiResponse<ProductTagListItem>>(
    `/products/tags/${tagId}/`,
  )

  return response.data
}

/**
 * 创建商品标签，返回保存后的标签资料。
 *
 * 接口：POST /api/products/tags/
 * 权限：products.manage_taxonomy
 */
export async function createProductTag(payload: ProductTagPayload) {
  const response = await request.post<ApiResponse<ProductTagListItem>>(
    '/products/tags/',
    payload,
  )

  return response.data
}

/**
 * 按标签 ID 修改标签资料，商品与标签的关联由商品接口维护。
 *
 * 接口：PATCH /api/products/tags/{tag_id}/
 * 权限：products.manage_taxonomy
 */
export async function updateProductTag(tagId: number, payload: ProductTagUpdatePayload) {
  const response = await request.patch<ApiResponse<ProductTagListItem>>(
    `/products/tags/${tagId}/`,
    payload,
  )

  return response.data
}

/**
 * 按标签 ID 删除商品标签，返回本次删除结果。
 *
 * 接口：DELETE /api/products/tags/{tag_id}/
 * 权限：products.manage_taxonomy
 */
export async function deleteProductTag(tagId: number) {
  const response = await request.delete<ApiResponse<ProductTaxonomyDeleteResult>>(
    `/products/tags/${tagId}/`,
  )

  return response.data
}
