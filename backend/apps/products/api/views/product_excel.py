"""
-*- coding: utf-8 -*-
@File  : product_excel.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品 Excel 模板下载和上传预览接口
"""

from django.http import HttpResponse
from django.db.models import Q
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.products.api.serializers import (
    ProductExcelPreviewUploadSerializer,
)
from apps.products.exceptions import ProductExcelPreviewError
from apps.products.services import (
    build_product_excel_template,
    get_product_excel_template_filename,
    preview_product_excel,
)
from apps.products.services.product_excel_template_service import (
    PRODUCT_EXCEL_TEMPLATE_VERSION,
)
from apps.rbac.permissions import HasRBACPermission
from common.api.responses import CustomResponse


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


class ProductExcelPreviewView(APIView):
    """上传商品 Excel 并返回不写入数据的校验预览。"""

    permission_classes = [IsAuthenticated, HasRBACPermission]
    permission_map = {"POST": "products.import_excel"}
    parser_classes = [MultiPartParser, FormParser]
    audit_target_type = "product_excel_preview"

    def post(self, request):
        """校验文件契约和逐行业务数据，不创建或修改商品。"""
        serializer = ProductExcelPreviewUploadSerializer(
            data=request.data,
        )
        serializer.is_valid(raise_exception=True)

        try:
            result = preview_product_excel(
                serializer.validated_data["file"],
                can_update_sensitive=_has_sensitive_permission(
                    request.user,
                ),
            )
        except ProductExcelPreviewError as exc:
            raise ValidationError(
                {
                    "code": exc.code,
                    "message": exc.message,
                }
            ) from exc

        return CustomResponse(
            data=result,
            message="商品 Excel 校验预览完成。",
            status=status.HTTP_200_OK,
        )


def _has_sensitive_permission(user):
    """按现有 RBAC 口径判断是否可预览敏感字段。"""
    if user.is_root:
        return True

    role = user.role
    if role is None or not role.is_active:
        return False

    return role.permissions.filter(
        code="products.update_sensitive",
        is_active=True,
    ).filter(
        Q(page__isnull=True)
        | Q(page__is_active=True)
    ).exists()
