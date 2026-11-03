"""
-*- coding: utf-8 -*-
@File  : role.py
@Author: 61ackPink
@Time  : 2026/11/03
@Desc  : 角色管理接口
"""

from django.db.models import Count, Q
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.rbac.api.serializers import (
    RoleInfoSerializer,
    RoleQuerySerializer,
)
from apps.rbac.models import Role
from apps.users.permissions import IsRootUser
from common.api.pagination import StandardPageNumberPagination


class RoleListView(APIView):
    """查看角色列表。"""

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
