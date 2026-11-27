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
    ProductBatchCategoryUpdateView,
    ProductBatchDeleteView,
    ProductBatchStatusUpdateView,
    ProductBatchTagUpdateView,
    ProductAttachmentDetailView,
    ProductAttachmentListCreateView,
    ProductAttachmentAccessView,
    ProductDetailView,
    ProductExcelCreateImportView,
    ProductExcelExportView,
    ProductExcelPreviewView,
    ProductExcelTemplateDownloadView,
    ProductExcelUpdateImportView,
    ProductImageUpdateView,
    ProductListView,
    ProductSensitiveInfoView,
    ProductSkuSuggestionView,
    ProductStatusUpdateView,
    ProductTagDetailView,
    ProductTagListCreateView,
)


app_name = "products"

urlpatterns = [
    # 按选中商品或当前筛选结果导出商品 Excel
    path(
        "excel/export/",
        ProductExcelExportView.as_view(),
        name="product-excel-export",
    ),
    # 商品 Excel 新增模板确认并原子导入
    path(
        "excel/import/create/",
        ProductExcelCreateImportView.as_view(),
        name="product-excel-create-import",
    ),
    # 商品 Excel 更新模板确认并原子执行
    path(
        "excel/import/update/",
        ProductExcelUpdateImportView.as_view(),
        name="product-excel-update-import",
    ),
    # 商品 Excel 上传解析和只读预览
    path(
        "excel/preview/",
        ProductExcelPreviewView.as_view(),
        name="product-excel-preview",
    ),
    # 商品 Excel 新增和更新模板
    path(
        "excel/templates/create/",
        ProductExcelTemplateDownloadView.as_view(),
        {"template_type": "create"},
        name="product-excel-create-template",
    ),
    path(
        "excel/templates/update/",
        ProductExcelTemplateDownloadView.as_view(),
        {"template_type": "update"},
        name="product-excel-update-template",
    ),
    # 商品批量安全删除
    path(
        "batch/delete/",
        ProductBatchDeleteView.as_view(),
        name="product-batch-delete",
    ),
    # 商品批量添加或移除标签
    path(
        "batch/tags/",
        ProductBatchTagUpdateView.as_view(),
        name="product-batch-tag-update",
    ),
    # 商品批量添加或移除分类
    path(
        "batch/categories/",
        ProductBatchCategoryUpdateView.as_view(),
        name="product-batch-category-update",
    ),
    # 商品批量停用或重新启用
    path(
        "batch/status/",
        ProductBatchStatusUpdateView.as_view(),
        name="product-batch-status-update",
    ),
    # 根据已有商品编号推荐下一个标准 SKU
    path(
        "sku-suggestion/",
        ProductSkuSuggestionView.as_view(),
        name="product-sku-suggestion",
    ),
    # 商品主档列表
    path(
        "",
        ProductListView.as_view(),
        name="product-list",
    ),
    # 商品主档详情
    path(
        "<int:product_id>/",
        ProductDetailView.as_view(),
        name="product-detail",
    ),
    # 商品附件列表和创建
    path(
        "<int:product_id>/attachments/",
        ProductAttachmentListCreateView.as_view(),
        name="product-attachment-list-create",
    ),
    # 商品附件详情、展示信息修改和删除
    path(
        "<int:product_id>/attachments/<int:attachment_id>/",
        ProductAttachmentDetailView.as_view(),
        name="product-attachment-detail",
    ),
    # 独立授权访问附件，不向普通详情暴露地址
    path(
        "<int:product_id>/attachments/<int:attachment_id>/access/",
        ProductAttachmentAccessView.as_view(),
        name="product-attachment-access",
    ),
    # 商品图片关系整体替换
    path(
        "<int:product_id>/images/",
        ProductImageUpdateView.as_view(),
        name="product-image-update",
    ),
    # 商品状态流转
    path(
        "<int:product_id>/status/",
        ProductStatusUpdateView.as_view(),
        name="product-status-update",
    ),
    # 商品敏感资料独立查询和修改
    path(
        "<int:product_id>/sensitive-info/",
        ProductSensitiveInfoView.as_view(),
        name="product-sensitive-info",
    ),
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
