"""
-*- coding: utf-8 -*-
@File  : product_excel.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品 Excel 模板下载接口
"""

from django.http import HttpResponse
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.products.services import (
    build_product_excel_template,
    get_product_excel_template_filename,
)
from apps.products.services.product_excel_template_service import (
    PRODUCT_EXCEL_TEMPLATE_VERSION,
)
from apps.rbac.permissions import HasRBACPermission


EXCEL_CONTENT_TYPE = (
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
)


class ProductExcelTemplateDownloadView(APIView):
    """下载内部商品新增或更新 Excel 模板。"""

    permission_classes = [IsAuthenticated, HasRBACPermission]
    permission_map = {"GET": "products.import_excel"}
    audit_target_type = "product_excel_template"

    def get(self, request, template_type):
        """返回带版本和字段契约的 xlsx 文件。"""
        content = build_product_excel_template(template_type)
        filename = get_product_excel_template_filename(template_type)
        response = HttpResponse(content, content_type=EXCEL_CONTENT_TYPE)
        response["Content-Disposition"] = (
            f'attachment; filename="{filename}"'
        )
        response["X-Template-Version"] = PRODUCT_EXCEL_TEMPLATE_VERSION
        return response
