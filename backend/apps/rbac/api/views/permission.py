"""
-*- coding: utf-8 -*-
@File  : permission.py
@Author: 61ackPink
@Time  : 2026/11/03
@Desc  : 操作权限管理接口
"""

from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.audit.services import build_audit_context
from apps.rbac.api.serializers import (
    PermissionCreateSerializer,
    PermissionInfoSerializer,
    PermissionQuerySerializer,
    PermissionUpdateSerializer,
)
from apps.rbac.exceptions import PermissionManageError
from apps.rbac.models import Permission
from apps.rbac.permissions import HasRBACPermission
from apps.rbac.services import delete_permission
from common.api.pagination import StandardPageNumberPagination
from common.api.responses import CustomResponse


class PermissionListCreateView(APIView):
    """查看和创建操作权限。"""

    permission_classes = [
        IsAuthenticated,
        HasRBACPermission,
    ]
    permission_map = {
        "GET": "permissions.view",
        "POST": "permissions.create",
    }

    def get(self, request):
        """查询、筛选并分页返回操作权限。"""
        query_serializer = PermissionQuerySerializer(
            data=request.query_params,
        )
        query_serializer.is_valid(raise_exception=True)

        permissions = Permission.objects.select_related(
            "page",
        ).annotate(
            role_count=Count("roles"),
        ).order_by(
            "code",
            "id",
        )

        keyword = query_serializer.validated_data.get(
            "keyword",
            "",
        )
        page_id = query_serializer.validated_data.get(
            "page_id",
        )
        is_active = query_serializer.validated_data.get(
            "is_active",
        )

        if keyword:
            permissions = permissions.filter(
                Q(name__icontains=keyword)
                | Q(code__icontains=keyword)
            )

        if page_id is not None:
            permissions = permissions.filter(
                page_id=page_id,
            )

        if is_active is not None:
            permissions = permissions.filter(
                is_active=is_active,
            )

        paginator = StandardPageNumberPagination()
        page_data = paginator.paginate_queryset(
            permissions,
            request,
            view=self,
        )

        serializer = PermissionInfoSerializer(
            page_data,
            many=True,
        )

        return paginator.get_paginated_response(
            serializer.data,
        )

    def post(self, request):
        """创建操作权限。"""
        serializer = PermissionCreateSerializer(
            data=request.data,
        )
        serializer.is_valid(raise_exception=True)

        permission = serializer.save(
            operator=request.user,
            audit_context=build_audit_context(request),
        )
        permission.role_count = 0

        return CustomResponse(
            data=PermissionInfoSerializer(
                permission,
            ).data,
            message="操作权限创建成功。",
            status=status.HTTP_201_CREATED,
        )


class PermissionDetailView(APIView):
    """查看和修改操作权限。"""

    permission_classes = [
        IsAuthenticated,
        HasRBACPermission,
    ]
    permission_map = {
        "GET": "permissions.view",
        "PATCH": "permissions.update",
        "DELETE": "permissions.delete",
    }

    def get(self, request, permission_id):
        """查看操作权限详情。"""
        permission = get_object_or_404(
            Permission.objects.select_related(
                "page",
            ).annotate(
                role_count=Count("roles"),
            ),
            pk=permission_id,
        )

        return CustomResponse(
            data=PermissionInfoSerializer(
                permission,
            ).data,
            message="获取操作权限成功。",
            status=status.HTTP_200_OK,
        )

    def patch(self, request, permission_id):
        """修改操作权限。"""
        permission = get_object_or_404(
            Permission,
            pk=permission_id,
        )

        serializer = PermissionUpdateSerializer(
            permission,
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)

        updated_permission = serializer.save(
            operator=request.user,
            audit_context=build_audit_context(request),
        )
        updated_permission.role_count = (
            updated_permission.roles.count()
        )

        return CustomResponse(
            data=PermissionInfoSerializer(
                updated_permission,
            ).data,
            message="操作权限修改成功。",
            status=status.HTTP_200_OK,
        )

    def delete(self, request, permission_id):
        """删除操作权限。"""
        get_object_or_404(
            Permission,
            pk=permission_id,
        )

        try:
            delete_permission(
                permission_id=permission_id,
                operator=request.user,
                audit_context=build_audit_context(request),
            )
        except PermissionManageError as exc:
            raise ValidationError(
                {
                    "code": exc.code,
                    "message": exc.message,
                }
            ) from exc

        return CustomResponse(
            data=None,
            message="操作权限删除成功。",
            status=status.HTTP_200_OK,
        )
