"""
-*- coding: utf-8 -*-
@File  : __init__.py
@Author: 61ackPink
@Time  : 2026/11/20
@Desc  : 商品序列化器统一导出
"""

from apps.products.api.serializers.category import (
    ProductCategoryCreateSerializer,
    ProductCategoryInfoSerializer,
    ProductCategoryQuerySerializer,
    ProductCategoryUpdateSerializer,
)
from apps.products.api.serializers.product_batch_status import (
    ProductBatchStatusUpdateSerializer,
)
from apps.products.api.serializers.product_batch_tag import (
    ProductBatchTagUpdateSerializer,
)
from apps.products.api.serializers.product_batch_category import (
    ProductBatchCategoryUpdateSerializer,
)
from apps.products.api.serializers.product_batch_delete import (
    ProductBatchDeleteSerializer,
)
from apps.products.api.serializers.product import (
    ProductCreateSerializer,
    ProductDetailInfoSerializer,
    ProductListInfoSerializer,
    ProductQuerySerializer,
    ProductUpdateSerializer,
)
from apps.products.api.serializers.product_attachment import (
    ProductAttachmentCreateSerializer,
    ProductAttachmentInfoSerializer,
    ProductAttachmentUpdateSerializer,
)
from apps.products.api.serializers.product_image import (
    ProductImageReplaceSerializer,
)
from apps.products.api.serializers.product_excel import (
    ProductExcelCreateImportSerializer,
    ProductExcelPreviewUploadSerializer,
    ProductExcelUpdateImportSerializer,
)
from apps.products.api.serializers.product_excel_export import (
    ProductExcelExportSerializer,
)
from apps.products.api.serializers.product_sensitive import (
    ProductSensitiveInfoSerializer,
    ProductSensitiveInfoUpdateSerializer,
)
from apps.products.api.serializers.product_sku import (
    ProductSkuSuggestionQuerySerializer,
)
from apps.products.api.serializers.product_status import (
    ProductStatusUpdateSerializer,
)
from apps.products.api.serializers.tag import (
    ProductTagCreateSerializer,
    ProductTagInfoSerializer,
    ProductTagQuerySerializer,
    ProductTagUpdateSerializer,
)


__all__ = [
    "ProductCategoryCreateSerializer",
    "ProductCategoryInfoSerializer",
    "ProductCategoryQuerySerializer",
    "ProductCategoryUpdateSerializer",
    "ProductBatchCategoryUpdateSerializer",
    "ProductBatchDeleteSerializer",
    "ProductBatchStatusUpdateSerializer",
    "ProductBatchTagUpdateSerializer",
    "ProductCreateSerializer",
    "ProductAttachmentCreateSerializer",
    "ProductAttachmentInfoSerializer",
    "ProductAttachmentUpdateSerializer",
    "ProductDetailInfoSerializer",
    "ProductExcelPreviewUploadSerializer",
    "ProductExcelCreateImportSerializer",
    "ProductExcelExportSerializer",
    "ProductExcelUpdateImportSerializer",
    "ProductImageReplaceSerializer",
    "ProductListInfoSerializer",
    "ProductQuerySerializer",
    "ProductSensitiveInfoSerializer",
    "ProductSensitiveInfoUpdateSerializer",
    "ProductSkuSuggestionQuerySerializer",
    "ProductStatusUpdateSerializer",
    "ProductUpdateSerializer",
    "ProductTagCreateSerializer",
    "ProductTagInfoSerializer",
    "ProductTagQuerySerializer",
    "ProductTagUpdateSerializer",
]
