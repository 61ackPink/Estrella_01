"""
-*- coding: utf-8 -*-
@File  : role_authorization.py
@Author: 61ackPink
@Time  : 2026/11/04
@Desc  : 角色授权接口
"""

from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.audit.models import OperationLog
from apps.audit.services import (
    build_audit_context,
    create_operation_log,
)
from apps.rbac.api.serializers import (
    RoleAuthorizationInfoSerializer,
    RoleAuthorizationUpdateSerializer,
)
from apps.rbac.exceptions import RoleAuthorizationError
from apps.rbac.models import Role
from apps.rbac.permissions import HasRBACPermission
from apps.rbac.services import (
    get_role_authorization_data,
    update_role_authorization,
)
from common.api.responses import CustomResponse


class RoleAuthorizationView(APIView):
    """查看角色当前授权。"""

    permission_classes = [
        IsAuthenticated,
        HasRBACPermission,
    ]
    permission_map = {
        "GET": "roles.authorize",
        "PUT": "roles.authorize",
    }

    def get(self, request, role_id):
        """返回角色当前拥有的页面和操作权限编号。"""
        role = get_object_or_404(
            Role.objects.prefetch_related(
                "pages",
                "permissions",
            ),
            pk=role_id,
        )

        authorization_data = get_role_authorization_data(
            role,
            request.user,
        )

        return CustomResponse(
            data=RoleAuthorizationInfoSerializer(
                authorization_data,
            ).data,
            message="获取角色授权成功。",
            status=status.HTTP_200_OK,
        )

    def put(self, request, role_id):
        """完整替换角色的页面和操作权限。"""
        serializer = RoleAuthorizationUpdateSerializer(
            data=request.data,
        )
        serializer.is_valid(raise_exception=True)
        audit_context = build_audit_context(request)

        try:
            role = update_role_authorization(
                role_id=role_id,
                operator=request.user,
                audit_context=audit_context,
                **serializer.validated_data,
            )
        except RoleAuthorizationError as exc:
            _record_role_authorization_failure(
                request=request,
                role_id=role_id,
                failure=exc,
                attempted=serializer.validated_data,
                audit_context=audit_context,
            )

            if exc.status_code == status.HTTP_403_FORBIDDEN:
                return CustomResponse(
                    data=None,
                    message=exc.message,
                    status=status.HTTP_403_FORBIDDEN,
                )

            if exc.code == "page_view_permission_required":
                return CustomResponse(
                    data={
                        "code": exc.code,
                        "message": exc.message,
                    },
                    message="页面访问必须包含对应的查看权限。",
                    status=status.HTTP_400_BAD_REQUEST,
                )

            raise ValidationError(
                {
                    "code": exc.code,
                    "message": exc.message,
                }
            ) from exc

        return CustomResponse(
            data=RoleAuthorizationInfoSerializer(
                get_role_authorization_data(
                    role,
                    request.user,
                ),
            ).data,
            message="角色授权保存成功。",
            status=status.HTTP_200_OK,
        )


def _record_role_authorization_failure(
    *,
    request,
    role_id,
    failure,
    attempted,
    audit_context,
):
    """记录目标角色存在的授权业务失败。"""
    if failure.code == "role_not_found":
        return

    role = Role.objects.filter(pk=role_id).first()

    if role is None:
        return

    create_operation_log(
        operator=request.user,
        module="rbac",
        action="roles.authorize",
        action_name="配置角色授权",
        summary=f"更新角色 {role.name} 的授权失败。",
        target_type="role",
        target_id=role.pk,
        target_name=role.name,
        changes={
            "attempted": {
                "page_ids": list(attempted["page_ids"]),
                "permission_ids": list(
                    attempted["permission_ids"]
                ),
            },
        },
        result=OperationLog.Result.FAILED,
        failure_code=failure.code,
        failure_message=failure.message,
        audit_context=audit_context,
    )
