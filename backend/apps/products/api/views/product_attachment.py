"""
-*- coding: utf-8 -*-
@File  : product_attachment.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品附件创建、列表、详情、修改和删除接口
"""

import logging
from pathlib import PurePosixPath

from django.http import Http404
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import APIException, NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.audit.models import OperationLog
from apps.audit.services import build_audit_context, create_operation_log
from apps.products.api.serializers import (
    ProductAttachmentCreateSerializer,
    ProductAttachmentInfoSerializer,
    ProductAttachmentUpdateSerializer,
)
from apps.products.exceptions import (
    ProductAttachmentManageError,
    ProductAttachmentStorageError,
)
from apps.products.models import Product, ProductAttachment
from apps.products.services import delete_product_attachment
from apps.rbac.permissions import HasRBACPermission
from common.api.pagination import StandardPageNumberPagination
from common.api.responses import CustomResponse


logger = logging.getLogger(__name__)


class ProductAttachmentStorageUnavailable(APIException):
    """附件私有存储暂时不可用。"""

    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = {
        "code": "product_attachment_storage_unavailable",
        "message": "商品附件存储暂时不可用，请稍后重试。",
    }
    default_code = "product_attachment_storage_unavailable"


class ProductAttachmentCreateFailed(APIException):
    """附件创建发生未预期内部异常。"""

    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    default_detail = {
        "code": "product_attachment_create_failed",
        "message": "商品附件创建失败，请稍后重试。",
    }
    default_code = "product_attachment_create_failed"


class ProductAttachmentUpdateFailed(APIException):
    """附件修改发生未预期内部异常。"""

    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    default_detail = {
        "code": "product_attachment_update_failed",
        "message": "商品附件修改失败，请稍后重试。",
    }
    default_code = "product_attachment_update_failed"


class ProductAttachmentDeleteFailed(APIException):
    """附件删除发生未预期内部异常。"""

    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    default_detail = {
        "code": "product_attachment_delete_failed",
        "message": "商品附件删除失败，请稍后重试。",
    }
    default_code = "product_attachment_delete_failed"


class ProductAttachmentListCreateView(APIView):
    """分页查看或创建指定商品的附件。"""

    permission_classes = [IsAuthenticated, HasRBACPermission]
    permission_map = {
        "GET": "products.view_attachments",
        "POST": "products.manage_attachments",
    }
    audit_target_type = "product"
    audit_target_kwarg = "product_id"

    def get(self, request, product_id):
        """按创建时间倒序分页返回附件安全元数据。"""
        product = get_object_or_404(Product, pk=product_id)
        attachments = ProductAttachment.objects.select_related(
            "created_by",
            "updated_by",
        ).filter(
            product=product,
        ).order_by(
            "-created_at",
            "-id",
        )
        paginator = StandardPageNumberPagination()
        page_data = paginator.paginate_queryset(
            attachments,
            request,
            view=self,
        )

        return paginator.get_paginated_response(
            ProductAttachmentInfoSerializer(
                page_data,
                many=True,
            ).data,
        )

    def post(self, request, product_id):
        """创建实际文件或外部链接附件。"""
        product = get_object_or_404(Product, pk=product_id)
        audit_context = build_audit_context(request)
        serializer = ProductAttachmentCreateSerializer(
            data=request.data,
            context={
                "request": request,
                "product_id": product.pk,
                "audit_context": audit_context,
            },
        )
        if not serializer.is_valid():
            _record_attachment_create_failure(
                request=request,
                product=product,
                failure_code="product_attachment_validation_failed",
                failure_message="商品附件创建参数校验失败。",
                audit_context=audit_context,
            )
            raise ValidationError(serializer.errors)

        try:
            attachment = serializer.save()
        except ValidationError as exc:
            _record_attachment_create_failure(
                request=request,
                product=product,
                failure_code=_get_error_detail(
                    exc.detail.get("code"),
                    "product_attachment_validation_failed",
                ),
                failure_message="商品附件创建被业务规则拒绝。",
                audit_context=audit_context,
            )
            raise
        except ProductAttachmentStorageError as exc:
            _record_attachment_create_failure(
                request=request,
                product=product,
                failure_code="product_attachment_storage_unavailable",
                failure_message="商品附件私有存储暂时不可用。",
                audit_context=audit_context,
            )
            raise ProductAttachmentStorageUnavailable() from exc
        except Exception as exc:
            logger.exception(
                "商品附件创建发生未预期异常，product_id=%s，user_id=%s",
                product.pk,
                request.user.pk,
            )
            _record_attachment_create_failure(
                request=request,
                product=product,
                failure_code="product_attachment_create_failed",
                failure_message="商品附件创建发生内部异常。",
                audit_context=audit_context,
            )
            raise ProductAttachmentCreateFailed() from exc

        return CustomResponse(
            data=ProductAttachmentInfoSerializer(attachment).data,
            message="商品附件创建成功。",
            status=status.HTTP_201_CREATED,
        )


class ProductAttachmentDetailView(APIView):
    """查看、修改或删除指定商品下的单个附件。"""

    permission_classes = [IsAuthenticated, HasRBACPermission]
    permission_map = {
        "GET": "products.view_attachments",
        "PATCH": "products.manage_attachments",
        "DELETE": "products.manage_attachments",
    }
    audit_target_type = "product_attachment"
    audit_target_kwarg = "attachment_id"

    def get(self, request, product_id, attachment_id):
        """附件与路径商品不匹配时按不存在处理。"""
        attachment = get_object_or_404(
            ProductAttachment.objects.select_related(
                "created_by",
                "updated_by",
            ),
            pk=attachment_id,
            product_id=product_id,
        )

        return CustomResponse(
            data=ProductAttachmentInfoSerializer(attachment).data,
            message="获取商品附件成功。",
            status=status.HTTP_200_OK,
        )

    def patch(self, request, product_id, attachment_id):
        """局部修改附件名称、类型或备注，不改变文件定位。"""
        audit_context = build_audit_context(request)
        try:
            attachment = get_object_or_404(
                ProductAttachment,
                pk=attachment_id,
                product_id=product_id,
            )
        except Http404:
            _record_attachment_update_failure(
                request=request,
                product_id=product_id,
                attachment_id=attachment_id,
                attachment=None,
                failure_code="product_attachment_not_found",
                failure_message="商品附件不存在。",
                audit_context=audit_context,
            )
            raise

        serializer = ProductAttachmentUpdateSerializer(
            attachment,
            data=request.data,
            partial=True,
            context={
                "request": request,
                "audit_context": audit_context,
            },
        )
        if not serializer.is_valid():
            _record_attachment_update_failure(
                request=request,
                product_id=product_id,
                attachment_id=attachment_id,
                attachment=attachment,
                failure_code="product_attachment_validation_failed",
                failure_message="商品附件修改参数校验失败。",
                audit_context=audit_context,
            )
            raise ValidationError(serializer.errors)

        try:
            attachment = serializer.save()
        except ValidationError as exc:
            detail = exc.detail if isinstance(exc.detail, dict) else {}
            _record_attachment_update_failure(
                request=request,
                product_id=product_id,
                attachment_id=attachment_id,
                attachment=attachment,
                failure_code=_get_error_detail(
                    detail.get("code"),
                    "product_attachment_validation_failed",
                ),
                failure_message="商品附件修改被业务规则拒绝。",
                audit_context=audit_context,
            )
            raise
        except Exception as exc:
            logger.exception(
                "商品附件修改发生未预期异常，product_id=%s，"
                "attachment_id=%s，user_id=%s",
                product_id,
                attachment_id,
                request.user.pk,
            )
            _record_attachment_update_failure(
                request=request,
                product_id=product_id,
                attachment_id=attachment_id,
                attachment=attachment,
                failure_code="product_attachment_update_failed",
                failure_message="商品附件修改发生内部异常。",
                audit_context=audit_context,
            )
            raise ProductAttachmentUpdateFailed() from exc

        return CustomResponse(
            data=ProductAttachmentInfoSerializer(attachment).data,
            message="商品附件修改成功。",
            status=status.HTTP_200_OK,
        )

    def delete(self, request, product_id, attachment_id):
        """删除商品内附件，不在响应中暴露删除前快照。"""
        audit_context = build_audit_context(request)
        try:
            snapshot = delete_product_attachment(
                product_id=product_id,
                attachment_id=attachment_id,
                operator=request.user,
                audit_context=audit_context,
            )
        except ProductAttachmentManageError as exc:
            failure_code, failure_message = (
                _normalize_attachment_delete_failure(exc)
            )
            _record_attachment_delete_failure(
                request=request,
                product_id=product_id,
                attachment_id=attachment_id,
                failure_code=failure_code,
                failure_message=failure_message,
                audit_context=audit_context,
            )
            _raise_attachment_delete_error(exc)
        except Exception as exc:
            logger.exception(
                "商品附件删除发生未预期异常，product_id=%s，"
                "attachment_id=%s，user_id=%s",
                product_id,
                attachment_id,
                request.user.pk,
            )
            _record_attachment_delete_failure(
                request=request,
                product_id=product_id,
                attachment_id=attachment_id,
                failure_code="product_attachment_delete_failed",
                failure_message="商品附件删除发生内部异常。",
                audit_context=audit_context,
            )
            raise ProductAttachmentDeleteFailed() from exc

        return CustomResponse(
            data={"deleted_attachment_id": snapshot["id"]},
            message="商品附件删除成功。",
            status=status.HTTP_200_OK,
        )


def _record_attachment_create_failure(
    *,
    request,
    product,
    failure_code,
    failure_message,
    audit_context,
):
    """尽力记录不包含名称、备注、对象键或外链内容的创建失败。"""
    try:
        create_operation_log(
            operator=request.user,
            module="products",
            action="product_attachments.create",
            action_name="新增商品附件",
            target_type="product",
            target_id=product.pk,
            target_name=(
                product.sku
                or product.name_zh
                or f"商品 {product.pk}"
            ),
            changes=_build_attachment_attempt_snapshot(request),
            result=OperationLog.Result.FAILED,
            failure_code=failure_code,
            failure_message=failure_message,
            audit_context=audit_context,
        )
    except Exception:
        logger.exception(
            "商品附件创建失败日志写入失败，product_id=%s，user_id=%s",
            product.pk,
            request.user.pk,
        )


def _build_attachment_attempt_snapshot(request):
    """只从请求中提取固定枚举、文件元数据和外链存在标记。"""
    uploaded_file = request.FILES.get("file")
    source_type = str(request.data.get("source_type", "")).strip()
    attachment_type = str(
        request.data.get("attachment_type", "")
    ).strip()
    original_filename = ""
    file_size = None

    if uploaded_file is not None:
        normalized_filename = str(
            getattr(uploaded_file, "name", "")
        ).replace("\\", "/")
        original_filename = PurePosixPath(
            normalized_filename
        ).name.strip()[:255]
        file_size = int(getattr(uploaded_file, "size", 0) or 0)

    return {
        "attempted_source_type": (
            source_type
            if source_type in ProductAttachment.SourceType.values
            else ""
        ),
        "attempted_attachment_type": (
            attachment_type
            if attachment_type in ProductAttachment.AttachmentType.values
            else ""
        ),
        "attempted_original_filename": original_filename,
        "attempted_file_size": file_size,
        "has_external_url": bool(
            str(request.data.get("external_url", "")).strip()
        ),
    }


def _record_attachment_update_failure(
    *,
    request,
    product_id,
    attachment_id,
    attachment,
    failure_code,
    failure_message,
    audit_context,
):
    """尽力记录不包含名称、备注、外链或未知字段内容的修改失败。"""
    try:
        create_operation_log(
            operator=request.user,
            module="products",
            action="product_attachments.update",
            action_name="修改商品附件",
            target_type="product_attachment",
            target_id=attachment_id,
            target_name=attachment.name if attachment else "",
            changes={
                "product_id": product_id,
                **_build_attachment_update_attempt_snapshot(request),
            },
            result=OperationLog.Result.FAILED,
            failure_code=failure_code,
            failure_message=failure_message,
            audit_context=audit_context,
        )
    except Exception:
        logger.exception(
            "商品附件修改失败日志写入失败，product_id=%s，"
            "attachment_id=%s，user_id=%s",
            product_id,
            attachment_id,
            request.user.pk,
        )


def _build_attachment_update_attempt_snapshot(request):
    """只提取修改字段编码、合法附件类型和额外字段存在标记。"""
    supported_fields = {"attachment_type", "name", "notes"}
    submitted_fields = set(request.data)
    attachment_type = str(
        request.data.get("attachment_type", "")
    ).strip()

    return {
        "attempted_fields": sorted(submitted_fields & supported_fields),
        "attempted_attachment_type": (
            attachment_type
            if attachment_type in ProductAttachment.AttachmentType.values
            else ""
        ),
        "has_unsupported_fields": bool(
            submitted_fields - supported_fields
        ),
    }


def _record_attachment_delete_failure(
    *,
    request,
    product_id,
    attachment_id,
    failure_code,
    failure_message,
    audit_context,
):
    """尽力记录不含名称、备注、外链、对象键或请求体的删除失败。"""
    try:
        create_operation_log(
            operator=request.user,
            module="products",
            action="product_attachments.delete",
            action_name="删除商品附件",
            target_type="product_attachment",
            target_id=attachment_id,
            target_name="",
            changes={"product_id": product_id},
            result=OperationLog.Result.FAILED,
            failure_code=failure_code,
            failure_message=failure_message,
            audit_context=audit_context,
        )
    except Exception:
        logger.exception(
            "商品附件删除失败日志写入失败，product_id=%s，"
            "attachment_id=%s，user_id=%s",
            product_id,
            attachment_id,
            request.user.pk,
        )


def _normalize_attachment_delete_failure(exc):
    """统一嵌套资源不存在错误，避免泄露商品或附件归属。"""
    if exc.code in {
        "product_not_found",
        "product_attachment_not_found",
    }:
        return "product_attachment_not_found", "商品附件不存在。"

    return exc.code, exc.message


def _raise_attachment_delete_error(exc):
    """把附件删除业务拒绝转换为稳定且不泄露归属的响应。"""
    failure_code, failure_message = _normalize_attachment_delete_failure(exc)
    if failure_code == "product_attachment_not_found":
        raise NotFound(
            {
                "code": failure_code,
                "message": failure_message,
            }
        ) from exc

    raise ValidationError(
        {
            "code": failure_code,
            "message": failure_message,
            **exc.details,
        }
    ) from exc


def _get_error_detail(value, default):
    """从 DRF 错误详情中取得稳定标量编码。"""
    if isinstance(value, (list, tuple)):
        value = value[0] if value else ""

    return str(value or default)
