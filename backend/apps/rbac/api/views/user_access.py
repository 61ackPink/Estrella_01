"""
-*- coding: utf-8 -*-
@File  : user_access.py
@Author: 61ackPink
@Time  : 2026/11/05
@Desc  : 当前用户页面和操作权限接口
"""

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.rbac.api.serializers import UserAccessSerializer
from apps.rbac.services import get_user_access_data
from common.api.responses import CustomResponse


class UserAccessView(APIView):
    """查看当前用户的页面和操作权限。"""

    permission_classes = [
        IsAuthenticated,
    ]

    def get(self, request):
        """返回前端菜单和按钮权限数据。"""
        access_data = get_user_access_data(
            request.user,
        )

        return CustomResponse(
            data=UserAccessSerializer(
                access_data,
            ).data,
            message="获取用户权限成功。",
            status=status.HTTP_200_OK,
        )
