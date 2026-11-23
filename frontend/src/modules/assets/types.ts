// 这个文件负责：定义图片资源列表、详情和筛选参数的数据结构

export type ImageAssetFormat = 'jpeg' | 'png' | 'webp'

export interface ImageAsset {
  id: number
  url: string
  thumbnail_url: string | null
  original_filename: string
  image_format: ImageAssetFormat
  image_format_label: string
  mime_type: string
  file_size: number
  width: number
  height: number
  uploaded_by_id: number | null
  uploaded_by_username: string | null
  uploaded_by_nickname: string | null
  created_at: string
  updated_at: string
}

export interface ImageAssetListParams {
  keyword?: string
  image_format?: ImageAssetFormat | ''
  uploaded_by_id?: number
  has_uploader?: boolean
  created_after?: string
  created_before?: string
  page?: number
  page_size?: number
}

export interface ImageAssetListData {
  count: number
  page: number
  page_size: number
  total_pages: number
  results: ImageAsset[]
}

export interface ImageAssetUploaderOption {
  id: number
  username: string
  nickname: string
  display_name: string
}

export interface ImageAssetUploaderListParams {
  keyword?: string
  page?: number
  page_size?: number
}

export interface ImageAssetUploaderListData {
  count: number
  page: number
  page_size: number
  total_pages: number
  results: ImageAssetUploaderOption[]
}
