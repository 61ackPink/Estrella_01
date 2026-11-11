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

from apps.audit.models import OperationLog
from apps.audit.services import (
    build_audit_context,
    create_operation_log,
)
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
        audit_context = build_audit_context(request)

        try:
            user = update_managed_user(
                user_id=user_id,
                operator=request.user,
                audit_context=audit_context,
                **serializer.validated_data,
            )
        except UserManageError as exc:
            _record_user_manage_failure(
                request=request,
                user_id=user_id,
                action="users.update",
                action_name="修改用户",
                failure=exc,
                audit_context=audit_context,
                attempted_changes=serializer.validated_data,
                recorded_codes={
                    "root_user_protected",
                    "user_change_not_allowed",
                    "role_not_found",
                    "role_not_active",
                },
            )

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
        audit_context = build_audit_context(request)

        try:
            delete_managed_user(
                user_id=user_id,
                operator=request.user,
                audit_context=audit_context,
            )
        except UserManageError as exc:
            _record_user_manage_failure(
                request=request,
                user_id=user_id,
                action="users.delete",
                action_name="删除用户",
                failure=exc,
                audit_context=audit_context,
                attempted_changes={},
                recorded_codes={
                    "root_user_protected",
                    "user_delete_not_allowed",
                },
            )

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


def _record_user_manage_failure(
    *,
    request,
    user_id,
    action,
    action_name,
    failure,
    audit_context,
    attempted_changes,
    recorded_codes,
):
    """记录目标存在的高风险用户管理失败。"""
    if failure.code not in recorded_codes:
        return

    target_user = User.objects.filter(pk=user_id).first()

    if target_user is None:
        return

    create_operation_log(
        operator=request.user,
        module="users",
        action=action,
        action_name=action_name,
        summary=f"{action_name} {target_user.username} 失败。",
        target_type="user",
        target_id=target_user.pk,
        target_name=target_user.username,
        changes={
            "attempted": dict(attempted_changes),
        },
        result=OperationLog.Result.FAILED,
        failure_code=failure.code,
        failure_message=failure.message,
        audit_context=audit_context,
    )

