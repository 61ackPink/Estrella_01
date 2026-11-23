// 这个文件负责：统一选择图片缩略图地址，历史数据缺少缩略图时安全回退原图

export interface ImageWithThumbnail {
  url: string
  thumbnail_url: string | null
}

export function getImageThumbnailUrl(image: ImageWithThumbnail) {
  return image.thumbnail_url || image.url
}
