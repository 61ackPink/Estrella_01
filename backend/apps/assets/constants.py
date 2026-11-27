"""
-*- coding: utf-8 -*-
@File  : constants.py
@Author: 61ackPink
@Time  : 2026/11/23
@Desc  : 图片资源业务限制
"""


# 商品图片通常需要比头像更高的清晰度，所以这里单独设置限制。
# 这些是图片资源模块的业务规则，不放进公共存储工具中，避免影响头像。
IMAGE_ASSET_MAX_SIZE = 10 * 1024 * 1024
IMAGE_ASSET_MAX_WIDTH = 8000
IMAGE_ASSET_MAX_HEIGHT = 8000
IMAGE_ASSET_ALLOWED_FORMATS = (
    "JPEG",
    "PNG",
    "WEBP",
)

IMAGE_ASSET_THUMBNAIL_MAX_WIDTH = 320
IMAGE_ASSET_THUMBNAIL_MAX_HEIGHT = 320
IMAGE_ASSET_THUMBNAIL_QUALITY = 82

IMAGE_FORMAT_NAMES = {
    "JPEG": "jpeg",
    "PNG": "png",
    "WEBP": "webp",
}

IMAGE_MIME_TYPES = {
    "JPEG": "image/jpeg",
    "PNG": "image/png",
    "WEBP": "image/webp",
}
