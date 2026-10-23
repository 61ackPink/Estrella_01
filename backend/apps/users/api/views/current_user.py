"""
-*- coding: utf-8 -*-
@File  : current_user.py
@Author: 61ackPink
@Time  : 2026/10/23
@Desc  : 当前登录用户信息接口
"""

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.users.api.serializers import UserInfoSerializer
from common.api.responses import CustomResponse


class CurrentUserView(APIView):
    """获取当前登录用户信息。"""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        """返回JWT对应的当前用户信息。"""
        serializer = UserInfoSerializer(
            request.user,
            context={
                "request": request,
            },
        )

        return CustomResponse(
            data=serializer.data,
            message="获取当前用户信息成功。",
            status=status.HTTP_200_OK,
        )