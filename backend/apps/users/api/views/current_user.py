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

from apps.audit.services import build_audit_context
from apps.users.api.serializers import (
    UserInfoSerializer,
    UserUpdateSerializer,
)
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

    def patch(self, request):
        """修改当前用户的资料。"""
        serializer = UserUpdateSerializer(
            request.user,
            data=request.data,
            partial=True,
            context={
                "request": request,
                "audit_context": build_audit_context(request),
            },
        )
        serializer.is_valid(raise_exception=True)
        user = serializer.save()

        return CustomResponse(
            data=UserInfoSerializer(
                user,
                context={
                    "request": request,
                },
            ).data,
            message="个人资料修改成功。",
            status=status.HTTP_200_OK,
        )
