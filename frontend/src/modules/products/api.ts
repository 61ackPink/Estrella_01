// 这个文件负责：查询商品主档列表、详情、分类和标签列表

import request from '@/api/request'
import type {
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
  ProductListData,
  ProductListParams,
  ProductSkuSuggestion,
  ProductStatusUpdatePayload,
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
