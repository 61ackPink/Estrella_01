"""
-*- coding: utf-8 -*-
@File  : login.py
@Author: 61ackPink
@Time  : 2026/10/23
@Desc  : 用户登录接口
"""

from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from apps.users.api.serializers import UserLoginSerializer
from common.api.responses import CustomResponse


class UserLoginView(APIView):
    """用户登录接口。"""

    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        """验证用户身份并返回JWT。"""
        serializer = UserLoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()

        return CustomResponse(
            data=serializer.data,
            message="登录成功。",
            status=status.HTTP_200_OK,
        )