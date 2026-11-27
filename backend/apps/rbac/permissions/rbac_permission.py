"""
-*- coding: utf-8 -*-
@File  : rbac_permission.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : RBAC接口权限检查
"""

import logging

from django.db.models import Q
from rest_framework.permissions import BasePermission

from apps.audit.models import OperationLog
from apps.audit.services import (
    build_audit_context,
    create_operation_log,
)


logger = logging.getLogger(__name__)

HIGH_RISK_METHODS = {
    "POST",
    "PUT",
    "PATCH",
    "DELETE",
}
HIGH_RISK_PERMISSION_CODES = {
    "users.review",
    "users.update",
    "users.delete",
    "roles.create",
    "roles.update",
    "roles.delete",
    "roles.authorize",
    "pages.create",
    "pages.update",
    "pages.delete",
    "permissions.create",
    "permissions.update",
    "permissions.delete",
    "assets.upload",
    "assets.delete",
    "products.create",
    "products.update",
    "products.change_status",
    "products.delete",
    "products.update_sensitive",
    "products.manage_taxonomy",
    "products.export_excel",
    "products.access_attachments",
    "products.manage_attachments",
    "inventory.export_excel",
    "inventory.manage_mappings",
    "inventory.manage_providers",
    "inventory.manage_connections",
    "inventory.test_connections",
}
# 权限拒绝发生在视图执行之前，只能根据路由参数整理被操作对象的类型和编号。
# 上传接口没有现成的图片编号，因此 target_id 会保持为空，这是正常情况。
TARGET_CONFIG = {
    "users": ("user", "user_id"),
    "roles": ("role", "role_id"),
    "pages": ("page", "page_id"),
    "permissions": ("permission", "permission_id"),
    "assets": ("image_asset", "image_asset_id"),
}


class HasRBACPermission(BasePermission):
    """根据用户角色和权限编码检查接口访问权限。"""

    message = "没有操作权限。"
    # 额外的权限检查可单独声明自己的权限编码，默认仍读视图的配置。
    permission_map = None

    def has_permission(self, request, view):
        """检查当前用户是否拥有本次请求需要的权限。"""
        user = request.user

        if not user:
            return False

        if user.is_root:
            return True

        permission_map = self.permission_map
        if permission_map is None:
            permission_map = getattr(view, "permission_map", {})
        permission_config = permission_map.get(
            request.method,
        )
        permission_codes = _normalize_permission_codes(
            permission_config,
        )

        if not permission_codes:
            self.message = "接口没有配置操作权限。"
            return False

        role = user.role

        if role is None:
            self.message = "当前用户还没有分配角色。"
            self._record_high_risk_denial(
                request,
                view,
                permission_codes[0],
            )
            return False

        if not role.is_active:
            self.message = "当前角色已经停用。"
            self._record_high_risk_denial(
                request,
                view,
                permission_codes[0],
            )
            return False

        has_permission = role.permissions.filter(
            code__in=permission_codes,
            is_active=True,
        ).filter(
            Q(page__isnull=True)
            | Q(page__is_active=True)
        ).exists()

        if not has_permission:
            self.message = "当前角色没有这个操作权限。"
            self._record_high_risk_denial(
                request,
                view,
                permission_codes[0],
            )

        return has_permission

    def _record_high_risk_denial(
        self,
        request,
        view,
        permission_code,
    ):
        """尽力记录高风险写接口的权限拒绝。"""
        if (
            request.method not in HIGH_RISK_METHODS
            or permission_code not in HIGH_RISK_PERMISSION_CODES
        ):
            return

        module = permission_code.split(".", 1)[0]
        # 同一权限可能用于分类和标签等不同对象，视图可以显式声明审计目标。
        target_type = getattr(view, "audit_target_type", "")
        target_kwarg = getattr(view, "audit_target_kwarg", "")

        if not target_type:
            target_type, target_kwarg = TARGET_CONFIG.get(
                module,
                (module, ""),
            )

        view_kwargs = getattr(view, "kwargs", {})
        target_id = (
            view_kwargs.get(target_kwarg, "")
            if target_kwarg
            else ""
        )

        try:
            create_operation_log(
                operator=request.user,
                module="rbac",
                action=permission_code,
                action_name="接口权限拒绝",
                target_type=target_type,
                target_id=target_id,
                changes={
                    "required_permission": permission_code,
                },
                result=OperationLog.Result.FAILED,
                failure_code="rbac_permission_denied",
                failure_message=self.message,
                audit_context=build_audit_context(request),
            )
        except Exception:
            logger.exception(
                "高风险接口权限拒绝日志写入失败，"
                "permission_code=%s，user_id=%s",
                permission_code,
                request.user.pk,
            )


def _normalize_permission_codes(value):
    """把单个权限或任一满足的权限集合整理为稳定元组。"""
    if isinstance(value, str):
        normalized = value.strip()
        return (normalized,) if normalized else ()

    if not isinstance(value, (list, tuple)):
        return ()

    normalized_codes = tuple(
        str(item).strip()
        for item in value
        if str(item).strip()
    )
    return tuple(dict.fromkeys(normalized_codes))
