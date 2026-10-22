"""
-*- coding: utf-8 -*-
@File  : register.py
@Author: 61ackPink
@Time  : 2026/10/22
@Desc  : 用户注册接口
"""

from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from apps.users.api.serializers import UserRegisterSerializer
from common.api.responses import CustomResponse


class UserRegisterView(APIView):
    """用户注册接口。"""

    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        """创建待审核用户。"""
        serializer = UserRegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()

        return CustomResponse(
            data=serializer.data,
            message="注册成功，账号等待审核。",
            status=status.HTTP_201_CREATED,
        )