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

from apps.users.api.serializers import (
    UserReviewInfoSerializer,
    UserReviewSerializer,
)
from apps.users.exceptions import UserReviewError
from apps.users.models import User
from apps.users.permissions import IsRootUser
from apps.users.services import review_user
from common.api.responses import CustomResponse


class PendingUserListView(APIView):
    """查看待审核用户。"""

    permission_classes = [
        IsAuthenticated,
        IsRootUser,
    ]

    def get(self, request):
        """返回待审核用户。"""
        users = User.objects.filter(
            status=User.Status.PENDING_REVIEW,
        )
        serializer = UserReviewInfoSerializer(
            users,
            many=True,
            context={
                "request": request,
            },
        )

        return CustomResponse(
            data=serializer.data,
            message="获取待审核用户成功。",
            status=status.HTTP_200_OK,
        )


class UserReviewView(APIView):
    """审核用户。"""

    permission_classes = [
        IsAuthenticated,
        IsRootUser,
    ]

    def post(self, request, user_id):
        """保存通过或拒绝结果。"""
        serializer = UserReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            user = review_user(
                user_id=user_id,
                reviewer=request.user,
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
