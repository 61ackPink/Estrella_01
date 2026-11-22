"""
-*- coding: utf-8 -*-
@File  : product_attachment_access.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品附件签名地址、外链和本地文件访问接口
"""

from django.http import FileResponse
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.products.exceptions import ProductAttachmentAccessError
from apps.products.services import (
    ProductAttachmentAccessType,
    resolve_product_attachment_access,
)
from apps.rbac.permissions import HasRBACPermission
from common.api.responses import CustomResponse


class ProductAttachmentAccessView(APIView):
    """独立授权访问商品附件，不改变普通附件响应。"""

    permission_classes = [IsAuthenticated, HasRBACPermission]
    permission_map = {"POST": "products.access_attachments"}
    audit_target_type = "product_attachment"
    audit_target_kwarg = "attachment_id"

    def post(self, request, product_id, attachment_id):
        """返回短期地址、外部链接或受保护的本地文件流。"""
        if request.data:
            raise ValidationError(
                {
                    "non_field_errors": [
                        "商品附件访问接口不接收请求体。"
                    ]
                }
            )

        try:
            result = resolve_product_attachment_access(
                product_id=product_id,
                attachment_id=attachment_id,
            )
        except ProductAttachmentAccessError as exc:
            return _build_attachment_access_error_response(exc)

        if result.access_type == ProductAttachmentAccessType.LOCAL_FILE:
            response = FileResponse(
                result.file,
                as_attachment=True,
                filename=result.download_name,
                content_type=(
                    result.mime_type or "application/octet-stream"
                ),
            )
            if result.file_size is not None:
                response["Content-Length"] = str(result.file_size)
            return response

        return CustomResponse(
            data={
                "attachment_id": result.attachment_id,
                "access_type": result.access_type.value,
                "url": result.url,
                "expires_at": result.expires_at,
            },
            message="获取商品附件访问方式成功。",
            status=status.HTTP_200_OK,
        )


def _build_attachment_access_error_response(exc):
    """把内部访问错误转换为稳定且不泄露存储详情的响应。"""
    not_found_codes = {
        "product_attachment_not_found",
        "product_attachment_file_missing",
    }
    status_code = (
        status.HTTP_404_NOT_FOUND
        if exc.code in not_found_codes
        else status.HTTP_503_SERVICE_UNAVAILABLE
    )
    return CustomResponse(
        data={
            "code": exc.code,
            "message": exc.message,
        },
        message=exc.message,
        status=status_code,
        exception=True,
    )
