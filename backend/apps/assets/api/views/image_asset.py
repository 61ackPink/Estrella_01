"""
-*- coding: utf-8 -*-
@File  : image_asset.py
@Author: 61ackPink
@Time  : 2026/11/23
@Desc  : 图片资源上传、列表、上传人选项、详情和删除接口
"""

from pathlib import Path

from django.contrib.auth import get_user_model
from django.db.models import Exists, OuterRef, Q
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import APIException, NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.assets.api.serializers import (
    ImageAssetInfoSerializer,
    ImageAssetQuerySerializer,
    ImageAssetUploaderOptionSerializer,
    ImageAssetUploaderQuerySerializer,
    ImageAssetUploadSerializer,
)
from apps.assets.exceptions import ImageAssetManageError
from apps.assets.models import ImageAsset
from apps.assets.services import delete_image_asset
from apps.audit.models import OperationLog
from apps.audit.services import (
    build_audit_context,
    create_operation_log,
)
from apps.rbac.permissions import HasRBACPermission
from common.api.pagination import StandardPageNumberPagination
from common.api.responses import CustomResponse


User = get_user_model()


class ImageAssetUploadFailed(APIException):
    """把上传链路内部失败转换为稳定且不泄露底层信息的响应。"""

    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    default_detail = {
        "code": "image_asset_upload_failed",
        "message": "图片上传失败，请稍后重试。",
    }
    default_code = "image_asset_upload_failed"


def _create_batch_failure_log(
    *,
    operator,
    action,
    action_name,
    target_id="",
    target_name="",
    failure_code,
    failure_message,
    audit_context,
):
    """为带批次编号的单项失败创建可展开的审计明细。"""
    if not audit_context.get("batch_id"):
        # 普通单项请求保持原有审计范围，不因为批次功能制造大量失败日志。
        return

    create_operation_log(
        operator=operator,
        module="assets",
        action=action,
        action_name=action_name,
        target_type="image_asset",
        target_id=target_id,
        target_name=target_name,
        changes={},
        result=OperationLog.Result.FAILED,
        failure_code=failure_code,
        failure_message=failure_message,
        audit_context=audit_context,
    )


class ImageAssetListCreateView(APIView):
    """查看和上传图片资源。"""

    permission_classes = [
        IsAuthenticated,
        HasRBACPermission,
    ]
    permission_map = {
        "GET": "assets.view",
        "POST": "assets.upload",
    }

    def get(self, request):
        """查询、筛选并分页返回图片资源。"""
        query_serializer = ImageAssetQuerySerializer(
            data=request.query_params,
        )
        query_serializer.is_valid(raise_exception=True)

        # 一次带出上传人，避免列表序列化时为每张图片单独查询用户表。
        image_assets = ImageAsset.objects.select_related(
            "uploaded_by",
        ).order_by(
            "-created_at",
            "-id",
        )

        keyword = query_serializer.validated_data.get(
            "keyword",
            "",
        )
        image_format = query_serializer.validated_data.get(
            "image_format",
        )
        uploaded_by_id = query_serializer.validated_data.get(
            "uploaded_by_id",
        )
        has_uploader = query_serializer.validated_data.get(
            "has_uploader",
        )
        created_after = query_serializer.validated_data.get(
            "created_after",
        )
        created_before = query_serializer.validated_data.get(
            "created_before",
        )

        # 所有筛选集中在同一个列表接口，前端不需要为不同条件调用多套地址。
        if keyword:
            image_assets = image_assets.filter(
                Q(original_filename__icontains=keyword)
            )

        if image_format:
            image_assets = image_assets.filter(
                image_format=image_format,
            )

        if uploaded_by_id is not None:
            image_assets = image_assets.filter(
                uploaded_by_id=uploaded_by_id,
            )

        if has_uploader is not None:
            # false 用于查找上传人已删除或未记录的历史图片；
            # true 则只保留当前仍能关联到上传人的图片。
            image_assets = image_assets.filter(
                uploaded_by__isnull=not has_uploader,
            )

        if created_after:
            image_assets = image_assets.filter(
                created_at__gte=created_after,
            )

        if created_before:
            image_assets = image_assets.filter(
                created_at__lte=created_before,
            )

        paginator = StandardPageNumberPagination()
        page_data = paginator.paginate_queryset(
            image_assets,
            request,
            view=self,
        )
        serializer = ImageAssetInfoSerializer(
            page_data,
            many=True,
            context={"request": request},
        )

        return paginator.get_paginated_response(
            serializer.data,
        )

    def post(self, request):
        """上传一张公共图片。"""
        # 审计上下文包含请求地址、方法和 IP，由服务层与上传日志一起保存。
        audit_context = build_audit_context(request)
        serializer = ImageAssetUploadSerializer(
            data=request.data,
            context={
                "request": request,
                "audit_context": audit_context,
            },
        )
        if not serializer.is_valid():
            uploaded_file = request.FILES.get("file")
            original_filename = Path(
                str(getattr(uploaded_file, "name", ""))
            ).name.strip()[:255]
            file_errors = serializer.errors.get("file", [])
            failure_message = (
                str(file_errors[0])[:500]
                if file_errors
                else "图片上传校验失败。"
            )

            # 校验失败时还没有图片资源 ID，只记录安全文件名和错误摘要，
            # 不读取或保存上传文件内容。
            _create_batch_failure_log(
                operator=request.user,
                action="assets.upload",
                action_name="上传图片资源",
                target_name=original_filename,
                failure_code="image_validation_failed",
                failure_message=failure_message,
                audit_context=audit_context,
            )
            raise ValidationError(serializer.errors)

        try:
            image_asset = serializer.save()
        except ImageAssetManageError as exc:
            _create_batch_failure_log(
                operator=request.user,
                action="assets.upload",
                action_name="上传图片资源",
                target_name=serializer.original_filename,
                failure_code=exc.code,
                failure_message=exc.message,
                audit_context=audit_context,
            )
            raise ImageAssetUploadFailed(
                detail={
                    "code": exc.code,
                    "message": exc.message,
                },
                code=exc.code,
            ) from exc
        except Exception as exc:
            _create_batch_failure_log(
                operator=request.user,
                action="assets.upload",
                action_name="上传图片资源",
                target_name=serializer.original_filename,
                failure_code="image_asset_upload_failed",
                failure_message="图片上传失败，请稍后重试。",
                audit_context=audit_context,
            )
            raise ImageAssetUploadFailed() from exc

        return CustomResponse(
            data=ImageAssetInfoSerializer(
                image_asset,
                context={"request": request},
            ).data,
            message="图片上传成功。",
            status=status.HTTP_201_CREATED,
        )


class ImageAssetUploaderListView(APIView):
    """查看图片资源中实际出现过的上传人选项。"""

    permission_classes = [
        IsAuthenticated,
        HasRBACPermission,
    ]
    permission_map = {
        "GET": "assets.view",
    }

    def get(self, request):
        """按用户名或昵称搜索上传人，并分页返回精简信息。"""
        query_serializer = ImageAssetUploaderQuerySerializer(
            data=request.query_params,
        )
        query_serializer.is_valid(raise_exception=True)

        # 只返回至少还有一张图片与其关联的用户。
        # EXISTS 从查询源头避免重复，不会因为一个人上传多张图片返回多行。
        uploaded_image_exists = ImageAsset.objects.filter(
            uploaded_by_id=OuterRef("pk"),
        )
        uploaders = User.objects.annotate(
            has_uploaded_image=Exists(uploaded_image_exists),
        ).filter(
            has_uploaded_image=True,
        )

        keyword = query_serializer.validated_data.get(
            "keyword",
            "",
        )

        if keyword:
            # 用户名用于精确识别账号，昵称用于符合页面上的日常搜索习惯。
            uploaders = uploaders.filter(
                Q(username__icontains=keyword)
                | Q(nickname__icontains=keyword)
            )

        # 追加 id 保证用户名或昵称相同时，翻页顺序仍然稳定。
        uploaders = uploaders.order_by(
            "nickname",
            "username",
            "id",
        )

        paginator = StandardPageNumberPagination()
        page_data = paginator.paginate_queryset(
            uploaders,
            request,
            view=self,
        )
        serializer = ImageAssetUploaderOptionSerializer(
            page_data,
            many=True,
        )

        return paginator.get_paginated_response(
            serializer.data,
        )


class ImageAssetDetailView(APIView):
    """查看和删除单张图片资源。"""

    permission_classes = [
        IsAuthenticated,
        HasRBACPermission,
    ]
    permission_map = {
        "GET": "assets.view",
        "DELETE": "assets.delete",
    }

    def get(self, request, image_asset_id):
        """返回图片资源详情。"""
        image_asset = get_object_or_404(
            ImageAsset.objects.select_related(
                "uploaded_by",
            ),
            pk=image_asset_id,
        )

        return CustomResponse(
            data=ImageAssetInfoSerializer(
                image_asset,
                context={"request": request},
            ).data,
            message="获取图片资源成功。",
            status=status.HTTP_200_OK,
        )

    def delete(self, request, image_asset_id):
        """删除没有被其他业务引用的图片资源。"""
        audit_context = build_audit_context(request)

        # 先取快照是为了业务失败时仍能写出可读的审计日志。
        try:
            image_asset = ImageAsset.objects.get(pk=image_asset_id)
        except ImageAsset.DoesNotExist as exc:
            # 批量删除需要保留每个不存在项的明细；路由中的资源 ID 可以安全记录。
            _create_batch_failure_log(
                operator=request.user,
                action="assets.delete",
                action_name="删除图片资源",
                target_id=image_asset_id,
                failure_code="image_asset_not_found",
                failure_message="图片资源不存在。",
                audit_context=audit_context,
            )
            raise NotFound("图片资源不存在。") from exc

        try:
            delete_image_asset(
                image_asset_id=image_asset_id,
                operator=request.user,
                audit_context=audit_context,
            )
        except ImageAssetManageError as exc:
            # 两个请求同时删除同一张图片时，它们可能都通过上面的首次查询。
            # 先拿到行锁的请求删除成功后，后一个请求会在服务层发现记录已不存在。
            # 这种情况对接口调用方仍然是“资源不存在”，必须稳定返回 404，
            # 不能因为错误发生在服务层就被包装成参数校验失败的 400。
            if exc.code == "image_asset_not_found":
                _create_batch_failure_log(
                    operator=request.user,
                    action="assets.delete",
                    action_name="删除图片资源",
                    target_id=image_asset.pk,
                    target_name=image_asset.original_filename,
                    failure_code=exc.code,
                    failure_message=exc.message,
                    audit_context=audit_context,
                )
                raise NotFound(exc.message) from exc

            # “正在使用”属于需要追溯的业务拒绝，不能只给前端报错而不留日志。
            if exc.code == "asset_in_use":
                create_operation_log(
                    operator=request.user,
                    module="assets",
                    action="assets.delete",
                    action_name="删除图片资源",
                    target_type="image_asset",
                    target_id=image_asset.pk,
                    target_name=image_asset.original_filename,
                    changes={},
                    result=OperationLog.Result.FAILED,
                    failure_code=exc.code,
                    failure_message=exc.message,
                    audit_context=audit_context,
                )

            # 转成 DRF 校验错误后，会由全局渲染器包装成统一失败响应。
            raise ValidationError(
                {
                    "code": exc.code,
                    "message": exc.message,
                }
            ) from exc

        return CustomResponse(
            data=None,
            message="图片删除成功。",
            status=status.HTTP_200_OK,
        )
