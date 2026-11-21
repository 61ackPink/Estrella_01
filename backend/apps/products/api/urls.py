"""
-*- coding: utf-8 -*-
@File  : urls.py
@Author: 61ackPink
@Time  : 2026/11/20
@Desc  : 商品模块 API 路由
"""

from django.urls import path

from apps.products.api.views import (
    ProductCategoryDetailView,
    ProductCategoryListCreateView,
    ProductTagDetailView,
    ProductTagListCreateView,
)


app_name = "products"

urlpatterns = [
    # 商品分类列表和创建
    path(
        "categories/",
        ProductCategoryListCreateView.as_view(),
        name="category-list-create",
    ),
    # 商品分类详情、修改和删除
    path(
        "categories/<int:category_id>/",
        ProductCategoryDetailView.as_view(),
        name="category-detail",
    ),
    # 商品标签列表和创建
    path(
        "tags/",
        ProductTagListCreateView.as_view(),
        name="tag-list-create",
    ),
    # 商品标签详情、修改和删除
    path(
        "tags/<int:tag_id>/",
        ProductTagDetailView.as_view(),
        name="tag-detail",
    ),
]
