"""
-*- coding: utf-8 -*-
@File  : role.py
@Author: 61ackPink
@Time  : 2026/11/03
@Desc  : 角色管理接口
"""

from django.db.models import Count, Q
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.rbac.api.serializers import (
    RoleCreateSerializer,
    RoleInfoSerializer,
    RoleQuerySerializer,
)
from apps.rbac.models import Role
from apps.users.permissions import IsRootUser
from common.api.pagination import StandardPageNumberPagination
from common.api.responses import CustomResponse


class RoleListCreateView(APIView):
    """查看和创建角色。"""

    permission_classes = [
        IsAuthenticated,
        IsRootUser,
    ]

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

        role = serializer.save()

        # 新创建的角色还没有关联用户。
        role.user_count = 0

        return CustomResponse(
            data=RoleInfoSerializer(role).data,
            message="角色创建成功。",
            status=status.HTTP_201_CREATED,
        )
