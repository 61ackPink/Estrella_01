"""
-*- coding: utf-8 -*-
@File  : __init__.py
@Author: 61ackPink
@Time  : 2026/11/20
@Desc  : 商品业务服务统一导出
"""

from apps.products.services.category_service import (
    create_product_category,
    delete_product_category,
    update_product_category,
)
from apps.products.services.product_batch_status_service import (
    change_product_status_batch,
)
from apps.products.services.product_batch_tag_service import (
    ProductTagBatchOperation,
    update_product_tags_batch,
)
from apps.products.services.product_batch_category_service import (
    ProductCategoryBatchOperation,
    update_product_categories_batch,
)
from apps.products.services.product_batch_delete_service import (
    delete_products_batch,
)
from apps.products.services.product_attachment_file_service import (
    ProductAttachmentFileMetadata,
    validate_product_attachment_file,
)
from apps.products.services.product_attachment_access_service import (
    ProductAttachmentAccessResult,
    ProductAttachmentAccessType,
    resolve_product_attachment_access,
)
from apps.products.services.product_attachment_delete_service import (
    delete_product_attachment,
)
from apps.products.services.product_attachment_service import (
    create_product_external_attachment,
    create_product_file_attachment,
)
from apps.products.services.product_attachment_update_service import (
    update_product_attachment_info,
)
from apps.products.services.product_create_service import create_product
from apps.products.services.product_delete_service import delete_product
from apps.products.services.product_excel_import_service import (
    import_products_from_create_excel,
)
from apps.products.services.product_excel_export_service import (
    ProductExcelExportField,
    ProductExcelExportPlan,
    get_product_excel_export_queryset,
    prepare_product_excel_export,
    resolve_product_excel_export_fields,
)
from apps.products.services.product_excel_export_file_service import (
    ProductExcelExportResult,
    export_products_to_excel,
)
from apps.products.services.product_excel_preview_service import (
    preview_product_excel,
)
from apps.products.services.product_excel_template_service import (
    build_product_excel_template,
    get_product_excel_template_filename,
)
from apps.products.services.product_excel_update_service import (
    import_products_from_update_excel,
)
from apps.products.services.product_image_service import replace_product_images
from apps.products.services.product_query_service import get_product_queryset
from apps.products.services.product_sensitive_service import (
    update_product_sensitive_info,
)
from apps.products.services.product_sku_service import suggest_product_sku
from apps.products.services.product_status_service import (
    change_product_status,
    validate_product_active_requirements,
)
from apps.products.services.product_update_service import update_product
from apps.products.services.tag_service import (
    create_product_tag,
    delete_product_tag,
    update_product_tag,
)


__all__ = [
    "create_product",
    "create_product_external_attachment",
    "create_product_file_attachment",
    "create_product_category",
    "create_product_tag",
    "change_product_status",
    "change_product_status_batch",
    "delete_product_category",
    "delete_product",
    "delete_product_attachment",
    "delete_products_batch",
    "delete_product_tag",
    "build_product_excel_template",
    "get_product_excel_template_filename",
    "preview_product_excel",
    "import_products_from_create_excel",
    "import_products_from_update_excel",
    "get_product_excel_export_queryset",
    "get_product_queryset",
    "export_products_to_excel",
    "prepare_product_excel_export",
    "replace_product_images",
    "ProductCategoryBatchOperation",
    "ProductAttachmentAccessResult",
    "ProductAttachmentAccessType",
    "ProductAttachmentFileMetadata",
    "ProductExcelExportField",
    "ProductExcelExportPlan",
    "ProductExcelExportResult",
    "ProductTagBatchOperation",
    "resolve_product_excel_export_fields",
    "resolve_product_attachment_access",
    "suggest_product_sku",
    "update_product",
    "update_product_attachment_info",
    "update_product_category",
    "update_product_categories_batch",
    "update_product_tags_batch",
    "update_product_tag",
    "update_product_sensitive_info",
    "validate_product_attachment_file",
    "validate_product_active_requirements",
]
