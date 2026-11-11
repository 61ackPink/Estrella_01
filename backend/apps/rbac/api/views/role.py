"""
-*- coding: utf-8 -*-
@File  : role.py
@Author: 61ackPink
@Time  : 2026/11/03
@Desc  : 角色管理接口
"""

from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.audit.services import build_audit_context
from apps.rbac.api.serializers import (
    RoleCreateSerializer,
    RoleInfoSerializer,
    RoleQuerySerializer,
    RoleUpdateSerializer,
)
from apps.rbac.exceptions import RoleManageError
from apps.rbac.models import Role
from apps.rbac.permissions import HasRBACPermission
from apps.rbac.services import delete_role
from common.api.pagination import StandardPageNumberPagination
from common.api.responses import CustomResponse


class RoleListCreateView(APIView):
    """查看和创建角色。"""

    permission_classes = [
        IsAuthenticated,
        HasRBACPermission,
    ]
    permission_map = {
        "GET": "roles.view",
        "POST": "roles.create",
    }

    def get(self, request):
        """查询、筛选并分页返回角色。"""
        query_serializer = RoleQuerySerializer(
            data=request.query_params,
        )
        query_serializer.is_valid(raise_exception=True)

        roles = Role.objects.annotate(
            user_count=Count("users"),
        ).order_by(
            "name",
            "id",
        )

        keyword = query_serializer.validated_data.get(
            "keyword",
            "",
        )
        is_active = query_serializer.validated_data.get(
            "is_active",
        )

        if keyword:
            roles = roles.filter(
                Q(name__icontains=keyword)
                | Q(code__icontains=keyword)
            )

        if is_active is not None:
            roles = roles.filter(is_active=is_active)

        paginator = StandardPageNumberPagination()
        page_roles = paginator.paginate_queryset(
            roles,
            request,
            view=self,
        )

        serializer = RoleInfoSerializer(
            page_roles,
            many=True,
        )

        return paginator.get_paginated_response(
            serializer.data,
        )

    def post(self, request):
        """创建角色。"""
        serializer = RoleCreateSerializer(
            data=request.data,
        )
        serializer.is_valid(raise_exception=True)

        role = serializer.save(
            operator=request.user,
            audit_context=build_audit_context(request),
        )

        # 新创建的角色还没有关联用户。
        role.user_count = 0

        return CustomResponse(
            data=RoleInfoSerializer(role).data,
            message="角色创建成功。",
            status=status.HTTP_201_CREATED,
        )


class RoleDetailView(APIView):
    """查看和修改角色。"""

    permission_classes = [
        IsAuthenticated,
        HasRBACPermission,
    ]
    permission_map = {
        "GET": "roles.view",
        "PATCH": "roles.update",
        "DELETE": "roles.delete",
    }

    def get(self, request, role_id):
        """查看角色详情。"""
        role = get_object_or_404(
            Role.objects.annotate(
                user_count=Count("users"),
            ),
            pk=role_id,
        )

        return CustomResponse(
            data=RoleInfoSerializer(role).data,
            message="获取角色成功。",
            status=status.HTTP_200_OK,
        )

    def patch(self, request, role_id):
        """修改角色。"""
        role = get_object_or_404(
            Role,
            pk=role_id,
        )

        serializer = RoleUpdateSerializer(
            role,
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)

        updated_role = serializer.save(
            operator=request.user,
            audit_context=build_audit_context(request),
        )
        updated_role.user_count = updated_role.users.count()

        return CustomResponse(
            data=RoleInfoSerializer(updated_role).data,
            message="角色修改成功。",
            status=status.HTTP_200_OK,
        )

    def delete(self, request, role_id):
        """删除角色。"""
        get_object_or_404(
            Role,
            pk=role_id,
        )

        try:
            delete_role(
                role_id=role_id,
                operator=request.user,
                audit_context=build_audit_context(request),
            )
        except RoleManageError as exc:
            raise ValidationError(
                {
                    "code": exc.code,
                    "message": exc.message,
                }
            ) from exc

        return CustomResponse(
            data=None,
            message="角色删除成功。",
            status=status.HTTP_200_OK,
        )
