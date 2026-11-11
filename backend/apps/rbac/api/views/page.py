"""
-*- coding: utf-8 -*-
@File  : page.py
@Author: 61ackPink
@Time  : 2026/11/03
@Desc  : 页面管理接口
"""

from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.audit.models import OperationLog
from apps.audit.services import (
    build_audit_context,
    create_operation_log,
)
from apps.rbac.api.serializers import (
    PageCreateSerializer,
    PageInfoSerializer,
    PageQuerySerializer,
    PageTreeSerializer,
    PageUpdateSerializer,
)
from apps.rbac.exceptions import PageManageError
from apps.rbac.models import Page
from apps.rbac.permissions import HasRBACPermission
from apps.rbac.services import (
    delete_page,
    get_page_tree,
)
from common.api.pagination import StandardPageNumberPagination
from common.api.responses import CustomResponse


class PageListCreateView(APIView):
    """查看和创建页面。"""

    permission_classes = [
        IsAuthenticated,
        HasRBACPermission,
    ]
    permission_map = {
        "GET": "pages.view",
        "POST": "pages.create",
    }

    def get(self, request):
        """查询、筛选并分页返回页面。"""
        query_serializer = PageQuerySerializer(
            data=request.query_params,
        )
        query_serializer.is_valid(raise_exception=True)

        pages = Page.objects.select_related(
            "parent",
        ).annotate(
            children_count=Count("children"),
        ).order_by(
            "sort_order",
            "id",
        )

        keyword = query_serializer.validated_data.get(
            "keyword",
            "",
        )
        page_type = query_serializer.validated_data.get(
            "page_type",
        )
        is_active = query_serializer.validated_data.get(
            "is_active",
        )

        if keyword:
            pages = pages.filter(
                Q(name__icontains=keyword)
                | Q(code__icontains=keyword)
            )

        if page_type:
            pages = pages.filter(
                page_type=page_type,
            )

        if is_active is not None:
            pages = pages.filter(
                is_active=is_active,
            )

        paginator = StandardPageNumberPagination()
        page_data = paginator.paginate_queryset(
            pages,
            request,
            view=self,
        )

        serializer = PageInfoSerializer(
            page_data,
            many=True,
        )

        return paginator.get_paginated_response(
            serializer.data,
        )

    def post(self, request):
        """创建目录或页面。"""
        serializer = PageCreateSerializer(
            data=request.data,
        )
        if not serializer.is_valid():
            return CustomResponse(
                data=serializer.errors,
                message="页面数据校验失败。",
                status=status.HTTP_400_BAD_REQUEST,
            )

        page = serializer.save(
            operator=request.user,
            audit_context=build_audit_context(request),
        )
        page.children_count = 0

        return CustomResponse(
            data=PageInfoSerializer(page).data,
            message="页面创建成功。",
            status=status.HTTP_201_CREATED,
        )


class PageTreeView(APIView):
    """查看页面树。"""

    permission_classes = [
        IsAuthenticated,
        HasRBACPermission,
    ]
    permission_map = {
        "GET": "pages.view",
    }

    def get(self, request):
        """返回完整的页面树。"""
        page_tree = get_page_tree()

        return CustomResponse(
            data=PageTreeSerializer(
                page_tree,
                many=True,
            ).data,
            message="获取页面树成功。",
            status=status.HTTP_200_OK,
        )


class PageDetailView(APIView):
    """查看和修改页面。"""

    permission_classes = [
        IsAuthenticated,
        HasRBACPermission,
    ]
    permission_map = {
        "GET": "pages.view",
        "PATCH": "pages.update",
        "DELETE": "pages.delete",
    }

    def get(self, request, page_id):
        """查看页面详情。"""
        page = get_object_or_404(
            Page.objects.select_related(
                "parent",
            ).annotate(
                children_count=Count("children"),
            ),
            pk=page_id,
        )

        return CustomResponse(
            data=PageInfoSerializer(page).data,
            message="获取页面成功。",
            status=status.HTTP_200_OK,
        )

    def patch(self, request, page_id):
        """修改页面。"""
        page = get_object_or_404(
            Page,
            pk=page_id,
        )

        serializer = PageUpdateSerializer(
            page,
            data=request.data,
            partial=True,
        )
        if not serializer.is_valid():
            return CustomResponse(
                data=serializer.errors,
                message="页面数据校验失败。",
                status=status.HTTP_400_BAD_REQUEST,
            )

        audit_context = build_audit_context(request)

        try:
            updated_page = serializer.save(
                operator=request.user,
                audit_context=audit_context,
            )
        except PageManageError as exc:
            _record_page_manage_failure(
                request=request,
                page=page,
                action="pages.update",
                action_name="修改页面",
                failure=exc,
                attempted=serializer.validated_data,
                audit_context=audit_context,
                recorded_codes={"page_has_children"},
            )
            raise ValidationError(
                {
                    "code": exc.code,
                    "message": exc.message,
                }
            ) from exc
        updated_page.children_count = (
            updated_page.children.count()
        )

        return CustomResponse(
            data=PageInfoSerializer(updated_page).data,
            message="页面修改成功。",
            status=status.HTTP_200_OK,
        )

    def delete(self, request, page_id):
        """删除页面。"""
        page = get_object_or_404(
            Page,
            pk=page_id,
        )
        audit_context = build_audit_context(request)

        try:
            delete_page(
                page_id=page_id,
                operator=request.user,
                audit_context=audit_context,
            )
        except PageManageError as exc:
            _record_page_manage_failure(
                request=request,
                page=page,
                action="pages.delete",
                action_name="删除页面",
                failure=exc,
                attempted={},
                audit_context=audit_context,
                recorded_codes={
                    "page_has_children",
                    "page_in_use_by_role",
                    "page_has_permissions",
                    "page_delete_protected",
                },
            )
            raise ValidationError(
                {
                    "code": exc.code,
                    "message": exc.message,
                }
            ) from exc

        return CustomResponse(
            data=None,
            message="页面删除成功。",
            status=status.HTTP_200_OK,
        )


def _record_page_manage_failure(
    *,
    request,
    page,
    action,
    action_name,
    failure,
    attempted,
    audit_context,
    recorded_codes,
):
    """记录高风险页面管理业务失败。"""
    if failure.code not in recorded_codes:
        return

    create_operation_log(
        operator=request.user,
        module="rbac",
        action=action,
        action_name=action_name,
        summary=f"{action_name} {page.name} 失败。",
        target_type="page",
        target_id=page.pk,
        target_name=page.name,
        changes={"attempted": dict(attempted)},
        result=OperationLog.Result.FAILED,
        failure_code=failure.code,
        failure_message=failure.message,
        audit_context=audit_context,
    )
