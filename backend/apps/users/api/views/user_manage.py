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

from apps.audit.services import build_audit_context
from apps.users.api.serializers import UserManageUpdateSerializer
from apps.rbac.permissions import HasRBACPermission
from apps.users.exceptions import UserManageError
from apps.users.services import (
    delete_managed_user,
    update_managed_user,
)
from common.api.responses import CustomResponse

from apps.users.api.serializers import (
    UserManageInfoSerializer,
    UserManageQuerySerializer,
)
from apps.users.models import User
from common.api.pagination import (
    StandardPageNumberPagination,
)


class UserManageListView(APIView):
    """查看全部用户。"""

    permission_classes = [
        IsAuthenticated,
        HasRBACPermission,
    ]
    permission_map = {
        "GET": "users.view",
    }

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
    """修改或删除用户。"""

    permission_classes = [
        IsAuthenticated,
        HasRBACPermission,
    ]
    permission_map = {
        "PATCH": "users.update",
        "DELETE": "users.delete",
    }

    def patch(self, request, user_id):
        """修改用户状态或角色。"""
        serializer = UserManageUpdateSerializer(
            data=request.data,
        )
        serializer.is_valid(raise_exception=True)

        try:
            user = update_managed_user(
                user_id=user_id,
                operator=request.user,
                audit_context=build_audit_context(request),
                **serializer.validated_data,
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
            message="用户信息修改成功。",
            status=status.HTTP_200_OK,
        )

    def delete(self, request, user_id):
        """删除待审核或审核拒绝的用户。"""
        try:
            delete_managed_user(
                user_id=user_id,
                operator=request.user,
                audit_context=build_audit_context(request),
            )
        except UserManageError as exc:
            raise ValidationError(
                {
                    "code": exc.code,
                    "message": exc.message,
                }
            ) from exc

        return CustomResponse(
            data=None,
            message="用户删除成功。",
            status=status.HTTP_200_OK,
        )

