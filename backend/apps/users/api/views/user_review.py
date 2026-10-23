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

from apps.users.api.serializers import UserInfoSerializer
from apps.users.exceptions import UserReviewError
from apps.users.models import User
from apps.users.permissions import IsRootUser
from apps.users.services import approve_user
from common.api.responses import CustomResponse


class PendingUserListView(APIView):
    """查看待审核用户。"""

    permission_classes = [
        IsAuthenticated,
        IsRootUser,
    ]

    def get(self, request):
        """返回所有待审核用户。"""
        users = User.objects.filter(
            status=User.Status.PENDING_REVIEW,
        )

        serializer = UserInfoSerializer(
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


class UserApproveView(APIView):
    """审核通过用户。"""

    permission_classes = [
        IsAuthenticated,
        IsRootUser,
    ]

    def post(self, request, user_id):
        """把待审核用户改为正常状态。"""
        try:
            user = approve_user(
                user_id=user_id,
                reviewer=request.user,
            )
        except UserReviewError as exc:
            raise ValidationError(
                {
                    "code": exc.code,
                    "message": exc.message,
                }
            ) from exc

        serializer = UserInfoSerializer(
            user,
            context={
                "request": request,
            },
        )

        return CustomResponse(
            data=serializer.data,
            message="用户审核通过。",
            status=status.HTTP_200_OK,
        )