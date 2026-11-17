"""
-*- coding: utf-8 -*-
@File  : urls.py
@Author: 61ackPink
@Time  : 2026/11/17
@Desc  : 图片资源接口路由
"""

from django.urls import path

from apps.assets.api.views import (
    ImageAssetDetailView,
    ImageAssetListCreateView,
)


app_name = "assets"

urlpatterns = [
    # 查看和上传图片资源
    path(
        "images/",
        ImageAssetListCreateView.as_view(),
        name="image-list-create",
    ),

    # 查看和删除单张图片资源
    path(
        "images/<int:image_asset_id>/",
        ImageAssetDetailView.as_view(),
        name="image-detail",
    ),
]
