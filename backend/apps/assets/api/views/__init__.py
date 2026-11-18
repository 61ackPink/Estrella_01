"""
-*- coding: utf-8 -*-
@File  : __init__.py
@Author: 61ackPink
@Time  : 2026/11/17
@Desc  : 图片资源视图导出
"""

from apps.assets.api.views.image_asset import (
    ImageAssetDetailView,
    ImageAssetListCreateView,
    ImageAssetUploaderListView,
)


__all__ = [
    "ImageAssetDetailView",
    "ImageAssetListCreateView",
    "ImageAssetUploaderListView",
]
