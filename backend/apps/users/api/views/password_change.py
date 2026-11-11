"""
-*- coding: utf-8 -*-
@File  : password_change.py
@Author: 61ackPink
@Time  : 2026/10/23
@Desc  : 用户修改密码接口
"""

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.audit.services import build_audit_context
from apps.users.api.serializers import PasswordChangeSerializer
from common.api.responses import CustomResponse


class PasswordChangeView(APIView):
    """用户修改密码接口。"""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        """修改当前用户密码并使旧Token失效。"""
        serializer = PasswordChangeSerializer(
            data=request.data,
            context={
                "request": request,
                "audit_context": build_audit_context(request),
            },
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()

        return CustomResponse(
            data=None,
            message="密码修改成功，请重新登录。",
            status=status.HTTP_200_OK,
        )
