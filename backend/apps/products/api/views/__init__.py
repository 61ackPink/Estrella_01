"""
-*- coding: utf-8 -*-
@File  : __init__.py
@Author: 61ackPink
@Time  : 2026/11/20
@Desc  : 商品接口视图统一导出
"""

from apps.products.api.views.category import (
    ProductCategoryDetailView,
    ProductCategoryListCreateView,
)
from apps.products.api.views.product_batch_status import (
    ProductBatchStatusUpdateView,
)
from apps.products.api.views.product_batch_tag import (
    ProductBatchTagUpdateView,
)
from apps.products.api.views.product_batch_category import (
    ProductBatchCategoryUpdateView,
)
from apps.products.api.views.product_batch_delete import (
    ProductBatchDeleteView,
)
from apps.products.api.views.product import (
    ProductDetailView,
    ProductListView,
)
from apps.products.api.views.product_attachment import (
    ProductAttachmentDetailView,
    ProductAttachmentListCreateView,
)
from apps.products.api.views.product_attachment_access import (
    ProductAttachmentAccessView,
)
from apps.products.api.views.product_excel import (
    ProductExcelCreateImportView,
    ProductExcelExportView,
    ProductExcelPreviewView,
    ProductExcelTemplateDownloadView,
    ProductExcelUpdateImportView,
)
from apps.products.api.views.product_image import ProductImageUpdateView
from apps.products.api.views.product_sensitive import ProductSensitiveInfoView
from apps.products.api.views.product_sku import ProductSkuSuggestionView
from apps.products.api.views.product_status import ProductStatusUpdateView
from apps.products.api.views.tag import (
    ProductTagDetailView,
    ProductTagListCreateView,
)


__all__ = [
    "ProductCategoryDetailView",
    "ProductCategoryListCreateView",
    "ProductBatchCategoryUpdateView",
    "ProductBatchDeleteView",
    "ProductBatchStatusUpdateView",
    "ProductBatchTagUpdateView",
    "ProductDetailView",
    "ProductAttachmentDetailView",
    "ProductAttachmentListCreateView",
    "ProductAttachmentAccessView",
    "ProductExcelTemplateDownloadView",
    "ProductExcelPreviewView",
    "ProductExcelCreateImportView",
    "ProductExcelExportView",
    "ProductExcelUpdateImportView",
    "ProductImageUpdateView",
    "ProductListView",
    "ProductSensitiveInfoView",
    "ProductSkuSuggestionView",
    "ProductStatusUpdateView",
    "ProductTagDetailView",
    "ProductTagListCreateView",
]
