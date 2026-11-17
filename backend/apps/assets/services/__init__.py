"""
-*- coding: utf-8 -*-
@File  : __init__.py
@Author: 61ackPink
@Time  : 2026/11/17
@Desc  : 图片资源服务导出
"""

from apps.assets.services.image_asset_service import (
    create_image_asset,
    delete_image_asset,
)


__all__ = [
    "create_image_asset",
    "delete_image_asset",
]
