"""
-*- coding: utf-8 -*-
@File  : role_authorization.py
@Author: 61ackPink
@Time  : 2026/11/04
@Desc  : 角色授权接口
"""

from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.rbac.api.serializers import (
    RoleAuthorizationInfoSerializer,
)
from apps.rbac.models import Role
from apps.users.permissions import IsRootUser
from common.api.responses import CustomResponse


class RoleAuthorizationView(APIView):
    """查看角色当前授权。"""

    permission_classes = [
        IsAuthenticated,
        IsRootUser,
    ]

    def get(self, request, role_id):
        """返回角色当前拥有的页面和操作权限编号。"""
        role = get_object_or_404(
            Role.objects.prefetch_related(
                "pages",
                "permissions",
            ),
            pk=role_id,
        )

        authorization_data = {
            "role_id": role.pk,
            "role_name": role.name,
            "role_code": role.code,
            "page_ids": list(
                role.pages.order_by(
                    "sort_order",
                    "id",
                ).values_list(
                    "id",
                    flat=True,
                )
            ),
            "permission_ids": list(
                role.permissions.order_by(
                    "code",
                    "id",
                ).values_list(
                    "id",
                    flat=True,
                )
            ),
        }

        return CustomResponse(
            data=RoleAuthorizationInfoSerializer(
                authorization_data,
            ).data,
            message="获取角色授权成功。",
            status=status.HTTP_200_OK,
        )
