"""
-*- coding: utf-8 -*-
@File  : product_excel.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品 Excel 模板、上传预览和新增更新导入接口
"""

from uuid import uuid4

from django.db.models import Q
from django.http import HttpResponse
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.audit.services import build_audit_context
from apps.products.api.serializers import (
    ProductExcelCreateImportSerializer,
    ProductExcelPreviewUploadSerializer,
    ProductExcelUpdateImportSerializer,
)
from apps.products.exceptions import (
    ProductExcelImportError,
    ProductExcelPreviewError,
)
from apps.products.services import (
    build_product_excel_template,
    get_product_excel_template_filename,
    import_products_from_create_excel,
    import_products_from_update_excel,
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


class ProductExcelCreateImportView(APIView):
    """明确确认后重新校验并原子导入商品新增模板。"""

    permission_classes = [IsAuthenticated, HasRBACPermission]
    permission_map = {"POST": "products.import_excel"}
    parser_classes = [MultiPartParser, FormParser]
    audit_target_type = "product"

    def post(self, request):
        """只接受新增模板，整批成功或整批回滚。"""
        serializer = ProductExcelCreateImportSerializer(
            data=request.data,
        )
        serializer.is_valid(raise_exception=True)
        audit_context = build_audit_context(request)
        if not audit_context.get("batch_id"):
            audit_context["batch_id"] = str(uuid4())

        try:
            result = import_products_from_create_excel(
                serializer.validated_data["file"],
                operator=request.user,
                can_update_sensitive=_has_sensitive_permission(
                    request.user,
                ),
                audit_context=audit_context,
            )
        except ProductExcelPreviewError as exc:
            raise ValidationError(
                {
                    "code": exc.code,
                    "message": exc.message,
                }
            ) from exc
        except ProductExcelImportError as exc:
            return CustomResponse(
                data={
                    "code": exc.code,
                    "message": exc.message,
                    **exc.details,
                },
                message="请求数据校验失败。",
                status=status.HTTP_400_BAD_REQUEST,
                exception=True,
            )

        return CustomResponse(
            data=result,
            message="商品 Excel 新增导入成功。",
            status=status.HTTP_201_CREATED,
        )


class ProductExcelUpdateImportView(APIView):
    """明确确认后重新校验并原子执行商品更新模板。"""

    permission_classes = [IsAuthenticated, HasRBACPermission]
    permission_map = {"POST": "products.import_excel"}
    parser_classes = [MultiPartParser, FormParser]
    audit_target_type = "product"

    def post(self, request):
        """只接受更新模板，整批成功或整批回滚。"""
        serializer = ProductExcelUpdateImportSerializer(
            data=request.data,
        )
        serializer.is_valid(raise_exception=True)
        audit_context = build_audit_context(request)
        if not audit_context.get("batch_id"):
            audit_context["batch_id"] = str(uuid4())

        try:
            result = import_products_from_update_excel(
                serializer.validated_data["file"],
                operator=request.user,
                can_update_sensitive=_has_sensitive_permission(
                    request.user,
                ),
                audit_context=audit_context,
            )
        except ProductExcelPreviewError as exc:
            raise ValidationError(
                {
                    "code": exc.code,
                    "message": exc.message,
                }
            ) from exc
        except ProductExcelImportError as exc:
            return CustomResponse(
                data={
                    "code": exc.code,
                    "message": exc.message,
                    **exc.details,
                },
                message="请求数据校验失败。",
                status=status.HTTP_400_BAD_REQUEST,
                exception=True,
            )

        return CustomResponse(
            data=result,
            message="商品 Excel 更新导入成功。",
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
