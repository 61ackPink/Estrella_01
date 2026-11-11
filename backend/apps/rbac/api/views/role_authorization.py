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

from apps.audit.services import build_audit_context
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

        try:
            role = update_role_authorization(
                role_id=role_id,
                operator=request.user,
                audit_context=build_audit_context(request),
                **serializer.validated_data,
            )
        except RoleAuthorizationError as exc:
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
