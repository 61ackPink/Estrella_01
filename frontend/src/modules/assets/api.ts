// 这个文件负责获取、上传和删除图片资源

import request from '@/api/request'
import type {
  ImageAsset,
  ImageAssetListData,
  ImageAssetListParams,
  ImageAssetUploaderListData,
  ImageAssetUploaderListParams,
} from '@/modules/assets/types'
import type { ApiResponse } from '@/types/api'

// ============ 批量操作标识 ============
/** 有批次编号时才加 X-Batch-ID，让后端可以归并同一批操作。 */
function getBatchRequestConfig(batchId?: string) {
  if (!batchId) return undefined
  return { headers: { 'X-Batch-ID': batchId } }
}

// ============ 获取图片资源列表 ============
/**
 * 按筛选条件分页读取图片资源，供图库和商品选图使用。
 *
 * 接口：GET /api/assets/images/
 * 权限：assets.view
 */
export async function getImageAssetList(params: ImageAssetListParams = {}) {
  const response = await request.get<ApiResponse<ImageAssetListData>>('/assets/images/', { params })

  return response.data
}

// ============ 分页获取图片上传人筛选选项 ============
/**
 * 分页读取上传人选项，供图库按上传人筛选。
 *
 * 接口：GET /api/assets/images/uploaders/
 * 权限：assets.view
 */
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
/**
 * 用图片资源 ID 查询单张图片的资料。
 *
 * 接口：GET /api/assets/images/{image_asset_id}/
 * 权限：assets.view
 */
export async function getImageAssetDetail(imageAssetId: number) {
  const response = await request.get<ApiResponse<ImageAsset>>(`/assets/images/${imageAssetId}/`)

  return response.data
}

// ============ 上传一张图片资源 ============
/**
 * 上传一张图片，返回保存后的图片资源。
 *
 * 接口：POST /api/assets/images/
 * 权限：assets.upload
 *
 * 批量上传时，同一批文件共用 batchId，方便在操作日志里一起查看。
 */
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
/**
 * 按图片资源 ID 删除图片。
 *
 * 接口：DELETE /api/assets/images/{image_asset_id}/
 * 权限：assets.delete
 *
 * 批量删除时，每次请求传同一个 batchId。
 */
export async function deleteImageAsset(imageAssetId: number, batchId?: string) {
  const response = await request.delete<ApiResponse<null>>(
    `/assets/images/${imageAssetId}/`,
    getBatchRequestConfig(batchId),
  )

  return response.data
}
