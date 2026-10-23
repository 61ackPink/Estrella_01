"""
-*- coding: utf-8 -*-
@File  : token_refresh.py
@Author: 61ackPink
@Time  : 2026/10/23
@Desc  : JWT Token刷新接口
"""

from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from apps.users.api.serializers import TokenRefreshSerializer
from common.api.responses import CustomResponse


class TokenRefreshView(APIView):
    """使用Refresh Token获取新的Access Token。"""

    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        """验证Refresh Token并返回新的Access Token。"""
        serializer = TokenRefreshSerializer(
            data=request.data,
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()

        return CustomResponse(
            data=serializer.data,
            message="Token刷新成功。",
            status=status.HTTP_200_OK,
        )