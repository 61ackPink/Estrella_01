// 这个文件负责：查询商品主档列表、详情、分类和标签列表

import request from '@/api/request'
import type {
  ProductCategoryListData,
  ProductDetail,
  ProductListData,
  ProductListParams,
  ProductTagListData,
  ProductTaxonomyListParams,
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

// ============ 查询商品分类筛选选项 ============
export async function getProductCategoryList(params: ProductTaxonomyListParams = {}) {
  const response = await request.get<ApiResponse<ProductCategoryListData>>('/products/categories/', { params })

  return response.data
}

// ============ 查询商品标签筛选选项 ============
export async function getProductTagList(params: ProductTaxonomyListParams = {}) {
  const response = await request.get<ApiResponse<ProductTagListData>>('/products/tags/', { params })

  return response.data
}
