// 这个文件负责：查询和维护商品主档、图片关系、私有附件、分类与标签。

import axios from 'axios'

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

export type ProductAttachmentAccessDelivery =
  | {
      kind: 'url'
      data: ProductAttachmentAccessData
    }
  | {
      kind: 'download'
      blob: Blob
      filename: string
    }

export interface ProductFileDownload {
  blob: Blob
  filename: string
}

function getDownloadFilename(contentDisposition: unknown, fallback: string) {
  if (typeof contentDisposition !== 'string') return fallback

  const encodedMatch = contentDisposition.match(/filename\*=UTF-8''([^;]+)/i)
  if (encodedMatch?.[1]) {
    try {
      return decodeURIComponent(encodedMatch[1])
    } catch {
      return encodedMatch[1]
    }
  }

  return contentDisposition.match(/filename="?([^";]+)"?/i)?.[1] || fallback
}

async function normalizeBlobApiError(error: unknown): Promise<never> {
  // 访问接口为兼容本地文件流统一请求 Blob；失败响应仍需还原为普通 JSON，
  // 才能继续复用全站的 getApiErrorMessage / getApiErrorStatus。
  if (axios.isAxiosError(error) && error.response?.data instanceof Blob) {
    try {
      const parsed = JSON.parse(await error.response.data.text()) as unknown
      ;(error.response as { data: unknown }).data = parsed
    } catch {
      // 文件流或非 JSON 错误继续交给统一错误解析。
    }
  }

  throw error
}

// ============ 查询商品主档列表 ============
export async function getProductList(params: ProductListParams = {}) {
  const response = await request.get<ApiResponse<ProductListData>>('/products/', { params })

  return response.data
}

// ============ 查询商品主档详情 ============
export async function getProductDetail(productId: number) {
  const response = await request.get<ApiResponse<ProductDetail>>(`/products/${productId}/`)

  return response.data
}

// ============ 创建和修改商品普通资料 ============
export async function createProduct(payload: ProductWritePayload) {
  const response = await request.post<ApiResponse<ProductDetail>>('/products/', payload)

  return response.data
}

export async function updateProduct(productId: number, payload: ProductUpdatePayload) {
  const response = await request.patch<ApiResponse<ProductDetail>>(
    `/products/${productId}/`,
    payload,
  )

  return response.data
}

export async function deleteProduct(productId: number) {
  const response = await request.delete<ApiResponse<ProductDeleteResult>>(
    `/products/${productId}/`,
  )

  return response.data
}

export async function deleteProductsBatch(payload: ProductBatchDeletePayload) {
  const response = await request.post<ApiResponse<ProductBatchDeleteResult>>(
    '/products/batch/delete/',
    payload,
  )

  return response.data
}

// ============ 独立授权查询和修改商品敏感资料 ============
export async function getProductSensitiveInfo(productId: number) {
  const response = await request.get<ApiResponse<ProductSensitiveInfo>>(
    `/products/${productId}/sensitive-info/`,
  )

  return response.data
}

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

export async function getProductAttachmentDetail(productId: number, attachmentId: number) {
  const response = await request.get<ApiResponse<ProductAttachment>>(
    `/products/${productId}/attachments/${attachmentId}/`,
  )

  return response.data
}

export async function createProductAttachment(
  productId: number,
  payload: ProductAttachmentCreatePayload,
) {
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

export async function deleteProductAttachment(productId: number, attachmentId: number) {
  const response = await request.delete<ApiResponse<ProductAttachmentDeleteResult>>(
    `/products/${productId}/attachments/${attachmentId}/`,
  )

  return response.data
}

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

// ============ 商品 Excel 模板、预览和原子导入 ============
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

export async function previewProductExcel(file: File) {
  const formData = new FormData()
  formData.append('file', file)
  const response = await request.post<ApiResponse<ProductExcelPreviewData>>(
    '/products/excel/preview/',
    formData,
    { timeout: 60_000 },
  )

  return response.data
}

export async function importProductExcel(
  templateType: ProductExcelTemplateType,
  file: File,
) {
  const formData = new FormData()
  formData.append('file', file)
  formData.append('confirm', 'true')
  const response = await request.post<ApiResponse<ProductExcelImportData>>(
    `/products/excel/import/${templateType}/`,
    formData,
    { timeout: 120_000 },
  )

  return response.data
}

// ============ 按已选商品或当前筛选范围导出 Excel ============
export async function exportProductExcel(payload: ProductExcelExportPayload) {
  try {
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
export async function updateProductImages(productId: number, payload: ProductImageUpdatePayload) {
  const response = await request.put<ApiResponse<ProductDetail>>(
    `/products/${productId}/images/`,
    payload,
  )

  return response.data
}

// ============ 执行商品状态流转 ============
export async function updateProductStatus(productId: number, payload: ProductStatusUpdatePayload) {
  const response = await request.patch<ApiResponse<ProductDetail>>(
    `/products/${productId}/status/`,
    payload,
  )

  return response.data
}

export async function updateProductStatusBatch(payload: ProductBatchStatusUpdatePayload) {
  const response = await request.patch<ApiResponse<ProductBatchStatusResult>>(
    '/products/batch/status/',
    payload,
  )

  return response.data
}

// ============ 批量添加或移除商品分类和标签 ============
export async function updateProductCategoriesBatch(payload: ProductBatchCategoryUpdatePayload) {
  const response = await request.patch<ApiResponse<ProductBatchCategoryResult>>(
    '/products/batch/categories/',
    payload,
  )

  return response.data
}

export async function updateProductTagsBatch(payload: ProductBatchTagUpdatePayload) {
  const response = await request.patch<ApiResponse<ProductBatchTagResult>>(
    '/products/batch/tags/',
    payload,
  )

  return response.data
}

// ============ 获取不占号的 SKU 建议 ============
export async function getProductSkuSuggestion(prefix: string) {
  const response = await request.get<ApiResponse<ProductSkuSuggestion>>(
    '/products/sku-suggestion/',
    { params: { prefix } },
  )

  return response.data
}

// ============ 查询商品分类筛选选项 ============
export async function getProductCategoryList(params: ProductTaxonomyListParams = {}) {
  const response = await request.get<ApiResponse<ProductCategoryListData>>('/products/categories/', { params })

  return response.data
}

// ============ 管理商品分类 ============
export async function getProductCategoryDetail(categoryId: number) {
  const response = await request.get<ApiResponse<ProductCategoryListItem>>(
    `/products/categories/${categoryId}/`,
  )

  return response.data
}

export async function createProductCategory(payload: ProductCategoryPayload) {
  const response = await request.post<ApiResponse<ProductCategoryListItem>>(
    '/products/categories/',
    payload,
  )

  return response.data
}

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

export async function deleteProductCategory(categoryId: number) {
  const response = await request.delete<ApiResponse<ProductTaxonomyDeleteResult>>(
    `/products/categories/${categoryId}/`,
  )

  return response.data
}

// ============ 查询商品标签筛选选项 ============
export async function getProductTagList(params: ProductTaxonomyListParams = {}) {
  const response = await request.get<ApiResponse<ProductTagListData>>('/products/tags/', { params })

  return response.data
}

// ============ 管理商品标签 ============
export async function getProductTagDetail(tagId: number) {
  const response = await request.get<ApiResponse<ProductTagListItem>>(
    `/products/tags/${tagId}/`,
  )

  return response.data
}

export async function createProductTag(payload: ProductTagPayload) {
  const response = await request.post<ApiResponse<ProductTagListItem>>(
    '/products/tags/',
    payload,
  )

  return response.data
}

export async function updateProductTag(tagId: number, payload: ProductTagUpdatePayload) {
  const response = await request.patch<ApiResponse<ProductTagListItem>>(
    `/products/tags/${tagId}/`,
    payload,
  )

  return response.data
}

export async function deleteProductTag(tagId: number) {
  const response = await request.delete<ApiResponse<ProductTaxonomyDeleteResult>>(
    `/products/tags/${tagId}/`,
  )

  return response.data
}
