"""
-*- coding: utf-8 -*-
@File  : __init__.py
@Author: 61ackPink
@Time  : 2026/11/23
@Desc  : 图片资源模型导出
"""

from apps.assets.models.image_asset import (
    ImageAsset,
    image_asset_thumbnail_upload_path,
    image_asset_upload_path,
)


__all__ = [
    "ImageAsset",
    "image_asset_thumbnail_upload_path",
    "image_asset_upload_path",
]
