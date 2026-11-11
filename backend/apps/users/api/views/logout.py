"""
-*- coding: utf-8 -*-
@File  : logout.py
@Author: 61ackPink
@Time  : 2026/10/23
@Desc  : 用户退出登录接口
"""

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.audit.services import build_audit_context
from apps.users.services import logout_user
from common.api.responses import CustomResponse


class UserLogoutView(APIView):
    """用户退出登录接口。"""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        """使当前用户已经签发的Token全部失效。"""
        logout_user(
            user=request.user,
            audit_context=build_audit_context(request),
        )

        return CustomResponse(
            data=None,
            message="goodbye~。",
            status=status.HTTP_200_OK,
        )
