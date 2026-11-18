"""
-*- coding: utf-8 -*-
@File  : urls.py
@Author: 61ackPink
@Time  : 2026/11/17
@Desc  : 图片资源和上传人选项接口路由
"""

from django.urls import path

from apps.assets.api.views import (
    ImageAssetDetailView,
    ImageAssetListCreateView,
    ImageAssetUploaderListView,
)


app_name = "assets"

urlpatterns = [
    # 查看和上传图片资源
    path(
        "images/",
        ImageAssetListCreateView.as_view(),
        name="image-list-create",
    ),

    # 为图片列表的上传人筛选器提供精简选项
    path(
        "images/uploaders/",
        ImageAssetUploaderListView.as_view(),
        name="image-uploader-list",
    ),

    # 查看和删除单张图片资源
    path(
        "images/<int:image_asset_id>/",
        ImageAssetDetailView.as_view(),
        name="image-detail",
    ),
]
