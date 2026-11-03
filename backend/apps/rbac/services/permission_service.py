"""
-*- coding: utf-8 -*-
@File  : permission_service.py
@Author: 61ackPink
@Time  : 2026/11/03
@Desc  : 操作权限业务
"""

from django.db import transaction

from apps.rbac.exceptions import PermissionManageError
from apps.rbac.models import Page, Permission


@transaction.atomic
def create_permission(
    *,
    name,
    code,
    page_id=None,
    description="",
    is_active=True,
):
    """创建操作权限。"""
    page = None

    if page_id is not None:
        try:
            page = Page.objects.get(
                pk=page_id,
            )
        except Page.DoesNotExist as exc:
            raise PermissionManageError(
                "所属页面不存在。",
                code="permission_page_not_found",
            ) from exc

        if page.page_type != Page.Type.PAGE:
            raise PermissionManageError(
                "操作权限只能关联普通页面，不能关联目录。",
                code="permission_page_must_be_page",
            )

    permission = Permission(
        name=name,
        code=code,
        page=page,
        description=description,
        is_active=is_active,
    )

    permission.full_clean()
    permission.save()

    return permission
