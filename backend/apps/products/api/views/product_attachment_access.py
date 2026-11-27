"""
-*- coding: utf-8 -*-
@File  : product_attachment_access.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品附件签名地址、外链和本地文件访问接口
"""

import logging

from django.http import FileResponse
from rest_framework import status
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.audit.models import OperationLog
from apps.audit.services import build_audit_context, create_operation_log
from apps.products.exceptions import ProductAttachmentAccessError
from apps.products.services import (
    ProductAttachmentAccessType,
    resolve_product_attachment_access,
)
from apps.rbac.permissions import HasRBACPermission
from common.api.responses import CustomResponse


logger = logging.getLogger(__name__)


class ProductAttachmentAccessFailed(APIException):
    """附件访问发生未预期内部异常。"""

    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    default_detail = {
        "code": "product_attachment_access_failed",
        "message": "商品附件访问失败，请稍后重试。",
    }
    default_code = "product_attachment_access_failed"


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

        audit_context = build_audit_context(request)
        try:
            result = resolve_product_attachment_access(
                product_id=product_id,
                attachment_id=attachment_id,
            )
        except ProductAttachmentAccessError as exc:
            _record_attachment_access_failure(
                request=request,
                product_id=product_id,
                attachment_id=attachment_id,
                failure_code=exc.code,
                failure_message=exc.message,
                audit_context=audit_context,
            )
            return _build_attachment_access_error_response(exc)
        except Exception as exc:
            logger.exception(
                "商品附件访问解析发生未预期异常，product_id=%s，"
                "attachment_id=%s，user_id=%s",
                product_id,
                attachment_id,
                request.user.pk,
            )
            _record_attachment_access_failure(
                request=request,
                product_id=product_id,
                attachment_id=attachment_id,
                failure_code="product_attachment_access_failed",
                failure_message="商品附件访问发生内部异常。",
                audit_context=audit_context,
            )
            raise ProductAttachmentAccessFailed() from exc

        try:
            _record_attachment_access_success(
                request=request,
                result=result,
                audit_context=audit_context,
            )
        except Exception as exc:
            _close_access_file(result)
            logger.exception(
                "商品附件访问成功日志写入失败，product_id=%s，"
                "attachment_id=%s，user_id=%s",
                product_id,
                attachment_id,
                request.user.pk,
            )
            raise ProductAttachmentAccessFailed() from exc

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


def _record_attachment_access_success(*, request, result, audit_context):
    """在发放附件访问方式前写入不含地址和对象键的成功日志。"""
    create_operation_log(
        operator=request.user,
        module="products",
        action="product_attachments.access",
        action_name="访问商品附件",
        target_type="product_attachment",
        target_id=result.attachment_id,
        target_name=result.attachment_name,
        changes={
            "product_id": result.product_id,
            "source_type": result.source_type,
            "attachment_type": result.attachment_type,
            "access_type": result.access_type.value,
        },
        audit_context=audit_context,
    )


def _record_attachment_access_failure(
    *,
    request,
    product_id,
    attachment_id,
    failure_code,
    failure_message,
    audit_context,
):
    """尽力记录不包含附件位置、名称和请求内容的访问失败。"""
    try:
        create_operation_log(
            operator=request.user,
            module="products",
            action="product_attachments.access",
            action_name="访问商品附件",
            target_type="product_attachment",
            target_id=attachment_id,
            changes={"product_id": product_id},
            result=OperationLog.Result.FAILED,
            failure_code=failure_code,
            failure_message=failure_message,
            audit_context=audit_context,
        )
    except Exception:
        logger.exception(
            "商品附件访问失败日志写入失败，product_id=%s，"
            "attachment_id=%s，user_id=%s",
            product_id,
            attachment_id,
            request.user.pk,
        )


def _close_access_file(result):
    """日志失败时关闭已打开的本地文件，避免继续交付或泄漏句柄。"""
    stored_file = getattr(result, "file", None)
    if stored_file is not None:
        try:
            stored_file.close()
        except Exception:
            logger.exception(
                "商品附件本地文件关闭失败，attachment_id=%s",
                result.attachment_id,
            )
