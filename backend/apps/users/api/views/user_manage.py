"""
-*- coding: utf-8 -*-
@File  : user_manage.py
@Author: 61ackPink
@Time  : 2026/10/26
@Desc  : 用户管理列表
"""

from django.db.models import Q
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from rest_framework import status
from rest_framework.exceptions import ValidationError

from apps.users.api.serializers import UserStatusUpdateSerializer
from apps.users.exceptions import UserManageError
from apps.users.services import update_user_status
from common.api.responses import CustomResponse

from apps.users.api.serializers import (
    UserManageInfoSerializer,
    UserManageQuerySerializer,
)
from apps.users.models import User
from apps.users.permissions import IsRootUser
from common.api.pagination import (
    StandardPageNumberPagination,
)


class UserManageListView(APIView):
    """查看全部用户。"""

    permission_classes = [
        IsAuthenticated,
        IsRootUser,
    ]

    def get(self, request):
        """查询、筛选并分页返回用户。"""
        query_serializer = UserManageQuerySerializer(
            data=request.query_params,
        )
        query_serializer.is_valid(raise_exception=True)

        users = User.objects.select_related(
            "role",
            "reviewed_by",
        ).all()

        user_status = query_serializer.validated_data.get(
            "status"
        )
        keyword = query_serializer.validated_data.get(
            "keyword",
            "",
        )

        if user_status:
            users = users.filter(
                status=user_status,
            )

        if keyword:
            users = users.filter(
                Q(username__icontains=keyword)
                | Q(nickname__icontains=keyword)
                | Q(email__icontains=keyword)
            )

        paginator = StandardPageNumberPagination()
        page_users = paginator.paginate_queryset(
            users,
            request,
            view=self,
        )

        serializer = UserManageInfoSerializer(
            page_users,
            many=True,
            context={
                "request": request,
            },
        )

        return paginator.get_paginated_response(
            serializer.data,
        )


class UserManageDetailView(APIView):
    """修改用户信息。"""

    permission_classes = [
        IsAuthenticated,
        IsRootUser,
    ]

    def patch(self, request, user_id):
        """停用或恢复用户。"""
        serializer = UserStatusUpdateSerializer(
            data=request.data,
        )
        serializer.is_valid(raise_exception=True)

        try:
            user = update_user_status(
                user_id=user_id,
                new_status=serializer.validated_data["status"],
                operator=request.user,
            )
        except UserManageError as exc:
            raise ValidationError(
                {
                    "code": exc.code,
                    "message": exc.message,
                }
            ) from exc

        return CustomResponse(
            data=UserManageInfoSerializer(
                user,
                context={
                    "request": request,
                },
            ).data,
            message="用户状态修改成功。",
            status=status.HTTP_200_OK,
        )
