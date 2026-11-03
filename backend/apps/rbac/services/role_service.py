"""
-*- coding: utf-8 -*-
@File  : role_service.py
@Author: 61ackPink
@Time  : 2026/11/03
@Desc  : 角色业务
"""

from django.db import transaction

from apps.rbac.models import Role


@transaction.atomic
def create_role(
    *,
    name,
    code,
    description="",
    is_active=True,
):
    """创建角色。"""
    role = Role(
        name=name,
        code=code,
        description=description,
        is_active=is_active,
    )

    role.full_clean()
    role.save()

    return role