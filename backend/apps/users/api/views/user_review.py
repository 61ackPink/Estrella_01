"""
-*- coding: utf-8 -*-
@File  : user_review.py
@Author: 61ackPink
@Time  : 2026/10/23
@Desc  : 用户审核接口
"""

from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.audit.services import build_audit_context
from apps.rbac.permissions import HasRBACPermission
from apps.users.api.serializers import (
    UserReviewInfoSerializer,
    UserReviewSerializer,
)
from apps.users.exceptions import UserReviewError
from apps.users.services import review_user
from common.api.responses import CustomResponse


class UserReviewView(APIView):
    """审核用户。"""

    permission_classes = [
        IsAuthenticated,
        HasRBACPermission,
    ]
    permission_map = {
        "POST": "users.review",
    }

    def post(self, request, user_id):
        """保存通过或拒绝结果。"""
        serializer = UserReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            user = review_user(
                user_id=user_id,
                reviewer=request.user,
                audit_context=build_audit_context(request),
                **serializer.validated_data,
            )
        except UserReviewError as exc:
            raise ValidationError(
                {
                    "code": exc.code,
                    "message": exc.message,
                }
            ) from exc

        if serializer.validated_data["result"] == "approved":
            message = "用户审核通过。"
        else:
            message = "用户申请已拒绝。"

        return CustomResponse(
            data=UserReviewInfoSerializer(
                user,
                context={
                    "request": request,
                },
            ).data,
            message=message,
            status=status.HTTP_200_OK,
        )
