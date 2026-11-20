// 这个文件负责：获取、上传和删除图片资源

import request from '@/api/request'
import type {
  ImageAsset,
  ImageAssetListData,
  ImageAssetListParams,
  ImageAssetUploaderListData,
  ImageAssetUploaderListParams,
} from '@/modules/assets/types'
import type { ApiResponse } from '@/types/api'

function getBatchRequestConfig(batchId?: string) {
  if (!batchId) return undefined
  return { headers: { 'X-Batch-ID': batchId } }
}

// ============ 获取图片资源列表 ============
export async function getImageAssetList(params: ImageAssetListParams = {}) {
  const response = await request.get<ApiResponse<ImageAssetListData>>('/assets/images/', { params })

  return response.data
}

// ============ 分页获取图片上传人筛选选项 ============
export async function getImageAssetUploaderList(
  params: ImageAssetUploaderListParams = {},
) {
  const response = await request.get<ApiResponse<ImageAssetUploaderListData>>(
    '/assets/images/uploaders/',
    { params },
  )

  return response.data
}

// ============ 获取单张图片资源详情 ============
export async function getImageAssetDetail(imageAssetId: number) {
  const response = await request.get<ApiResponse<ImageAsset>>(`/assets/images/${imageAssetId}/`)

  return response.data
}

// ============ 上传一张图片资源 ============
export async function uploadImageAsset(file: File, batchId?: string) {
  const formData = new FormData()
  formData.append('file', file)

  // 不手动设置 Content-Type，让浏览器为 multipart 请求补上正确的 boundary。
  const response = await request.post<ApiResponse<ImageAsset>>(
    '/assets/images/',
    formData,
    getBatchRequestConfig(batchId),
  )

  return response.data
}

// ============ 删除一张图片资源 ============
export async function deleteImageAsset(imageAssetId: number, batchId?: string) {
  const response = await request.delete<ApiResponse<null>>(
    `/assets/images/${imageAssetId}/`,
    getBatchRequestConfig(batchId),
  )

  return response.data
}
